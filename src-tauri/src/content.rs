//! Mods, texturas, shaders, data packs y modpacks de Modrinth.
use crate::config::{Loader, Profile};
use crate::net::{explain, fetch, fetch_all, get_json, join_inside, sha1_file, Download, Stage, Task};
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::io::Read;
use std::path::{Path, PathBuf};

const API: &str = "https://api.modrinth.com/v2";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Mod,
    Resourcepack,
    Shader,
    Datapack,
    Modpack,
}

impl Kind {
    fn api(self) -> &'static str {
        match self {
            Kind::Mod => "mod",
            Kind::Resourcepack => "resourcepack",
            Kind::Shader => "shader",
            Kind::Datapack => "datapack",
            Kind::Modpack => "modpack",
        }
    }

    fn extension(self) -> &'static str {
        if self == Kind::Mod { ".jar" } else { ".zip" }
    }

    /// Carpeta dentro de la instancia. Los data packs van dentro de un mundo concreto.
    pub fn folder(self, instance: &Path, world: Option<&str>) -> Result<PathBuf> {
        Ok(match self {
            Kind::Mod => instance.join("mods"),
            Kind::Resourcepack => instance.join("resourcepacks"),
            Kind::Shader => instance.join("shaderpacks"),
            Kind::Datapack => {
                let world = world.context("Elige el mundo donde instalar los data packs")?;
                join_inside(&instance.join("saves"), world)?.join("datapacks")
            }
            Kind::Modpack => bail!("Los modpacks se instalan como un perfil nuevo"),
        })
    }
}

fn enc(s: &str) -> String {
    url::form_urlencoded::byte_serialize(s.as_bytes()).collect()
}

#[derive(Debug, Deserialize)]
pub struct Query {
    pub text: String,
    pub kind: Kind,
    pub version: String,
    pub loader: Loader,
    pub sort: String,
    pub offset: u32,
}

pub async fn search(http: &reqwest::Client, q: &Query) -> Result<Value> {
    let mut facets = vec![vec![format!("project_type:{}", q.kind.api())]];
    if q.kind != Kind::Modpack && !q.version.is_empty() {
        facets.push(vec![format!("versions:{}", q.version)]);
    }
    if q.kind == Kind::Mod && !q.loader.modrinth().is_empty() {
        facets.push(q.loader.modrinth().iter().map(|l| format!("categories:{l}")).collect());
    }
    if q.kind == Kind::Modpack {
        facets.push(["fabric", "quilt", "forge", "neoforge"].iter().map(|l| format!("categories:{l}")).collect());
    }
    let sort = match q.sort.as_str() {
        s @ ("downloads" | "updated" | "newest") => s,
        _ => "relevance",
    };
    let facets = serde_json::to_string(&facets)?;
    get_json(
        http,
        &format!(
            "{API}/search?query={}&limit=24&offset={}&index={sort}&facets={}",
            enc(&q.text), q.offset, enc(&facets)
        ),
    )
    .await
}

#[derive(Debug, Clone, Deserialize)]
struct Release {
    project_id: String,
    version_number: String,
    files: Vec<ReleaseFile>,
    #[serde(default)]
    dependencies: Vec<Dependency>,
}

#[derive(Debug, Clone, Deserialize)]
struct ReleaseFile {
    url: String,
    filename: String,
    #[serde(default)]
    primary: bool,
    #[serde(default)]
    hashes: HashMap<String, String>,
    size: Option<u64>,
}

#[derive(Debug, Clone, Deserialize)]
struct Dependency {
    project_id: Option<String>,
    version_id: Option<String>,
    dependency_type: String,
}

impl Release {
    fn file(&self) -> Result<&ReleaseFile> {
        self.files
            .iter()
            .find(|f| f.primary)
            .or(self.files.first())
            .context("La publicación no incluye ningún archivo")
    }

    fn download(&self, dir: &Path) -> Result<Download> {
        let f = self.file()?;
        Ok(Download::new(&f.url, join_inside(dir, &f.filename)?)
            .sha1(f.hashes.get("sha1").cloned())
            .size(f.size))
    }
}

fn check_project(id: &str) -> Result<()> {
    if id.is_empty() || !id.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.!".contains(&b)) {
        bail!("Proyecto de Modrinth no válido");
    }
    Ok(())
}

async fn latest(http: &reqwest::Client, project: &str, loaders: &[&str], mc: &str) -> Result<Option<Release>> {
    check_project(project)?;
    let mut url = format!("{API}/project/{project}/version?");
    if !mc.is_empty() {
        url += &format!("game_versions={}&", enc(&json!([mc]).to_string()));
    }
    if !loaders.is_empty() {
        url += &format!("loaders={}", enc(&json!(loaders).to_string()));
    }
    let list: Vec<Release> = get_json(http, &url).await?;
    Ok(list.into_iter().next())
}

#[derive(Debug, Default, Serialize)]
pub struct InstallReport {
    pub installed: Vec<String>,
    pub warnings: Vec<String>,
}

/// Instala un proyecto con todas sus dependencias obligatorias.
pub async fn install(
    http: &reqwest::Client,
    project: &str,
    kind: Kind,
    loader: Loader,
    mc: &str,
    dir: &Path,
) -> Result<InstallReport> {
    let loaders: &[&str] = match kind {
        Kind::Mod => loader.modrinth(),
        Kind::Datapack => &["datapack"],
        _ => &[],
    };
    if kind == Kind::Mod && loaders.is_empty() {
        bail!("Este perfil no usa mods. Cambia su loader a Fabric, Quilt, Forge o NeoForge");
    }
    let mut report = InstallReport::default();
    let mut root = latest(http, project, loaders, mc).await?;
    if root.is_none() && matches!(kind, Kind::Resourcepack | Kind::Shader) {
        // Texturas y shaders suelen funcionar aunque no declaren la versión exacta.
        root = latest(http, project, loaders, "").await?;
        if root.is_some() {
            report.warnings.push(format!("No declara compatibilidad con {mc}; puede verse mal"));
        }
    }
    let root = root.ok_or_else(|| {
        let with = if kind == Kind::Mod { format!(" con {loader:?}") } else { String::new() };
        anyhow!("No hay ninguna versión para Minecraft {mc}{with}")
    })?;

    let present: HashSet<String> = if kind == Kind::Mod {
        identify(http, dir).await.unwrap_or_default().into_values().map(|p| p.project).collect()
    } else {
        HashSet::new()
    };
    let mut seen = HashSet::from([root.project_id.clone()]);
    let mut queue = vec![root];
    while let Some(release) = queue.pop() {
        let item = release.download(dir)?;
        if !item.path.is_file() {
            fetch(http, &item, |_| {}).await?;
        }
        report.installed.push(release.file()?.filename.clone());
        for dep in &release.dependencies {
            if dep.dependency_type != "required" {
                continue;
            }
            let found = match (&dep.project_id, &dep.version_id) {
                (Some(p), _) if seen.contains(p) || present.contains(p) => continue,
                (Some(p), _) => latest(http, p, loaders, mc).await,
                (None, Some(v)) => {
                    check_project(v)?;
                    get_json(http, &format!("{API}/version/{v}")).await.map(Some)
                }
                (None, None) => continue,
            };
            let name = dep.project_id.clone().unwrap_or_default();
            match found {
                Ok(Some(r)) => {
                    if seen.insert(r.project_id.clone()) && !present.contains(&r.project_id) {
                        queue.push(r);
                    }
                }
                Ok(None) => report.warnings.push(format!("Falta una dependencia sin versión compatible ({name})")),
                Err(e) => report.warnings.push(format!("No se pudo instalar una dependencia ({name}): {e}")),
            }
        }
    }
    Ok(report)
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LocalItem {
    pub file: String,
    pub name: String,
    pub enabled: bool,
    pub size: u64,
}

pub fn list(dir: &Path, kind: Kind) -> Vec<LocalItem> {
    let ext = kind.extension();
    let mut out: Vec<LocalItem> = std::fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| {
            let file = e.file_name().into_string().ok()?;
            let base = file.strip_suffix(".disabled").unwrap_or(&file).to_string();
            let meta = e.metadata().ok()?;
            let pack_folder = meta.is_dir() && kind != Kind::Mod && base != "AstroSkinPack";
            if !(meta.is_file() && base.to_lowercase().ends_with(ext) || pack_folder) {
                return None;
            }
            Some(LocalItem {
                enabled: base == file,
                name: base.trim_end_matches(ext).to_string(),
                size: if meta.is_file() { meta.len() } else { 0 },
                file,
            })
        })
        .collect();
    out.sort_by_key(|i| i.name.to_lowercase());
    out
}

fn single(dir: &Path, file: &str) -> Result<PathBuf> {
    if file.contains(['/', '\\']) {
        bail!("Nombre de archivo no válido");
    }
    let path = join_inside(dir, file)?;
    if path.symlink_metadata().is_err() {
        bail!("{file} ya no existe");
    }
    Ok(path)
}

pub fn toggle(dir: &Path, file: &str) -> Result<()> {
    let from = single(dir, file)?;
    let to = match file.strip_suffix(".disabled") {
        Some(base) => dir.join(base),
        None => dir.join(format!("{file}.disabled")),
    };
    if to.exists() {
        bail!("Ya existe {}", to.file_name().unwrap_or_default().to_string_lossy());
    }
    std::fs::rename(from, to).context("No se pudo cambiar el archivo. ¿Está el juego abierto?")
}

pub fn remove(dir: &Path, file: &str) -> Result<()> {
    let path = single(dir, file)?;
    let res = if path.is_dir() && !path.is_symlink() {
        std::fs::remove_dir_all(path)
    } else {
        std::fs::remove_file(path)
    };
    res.context("No se pudo borrar. ¿Está el juego abierto?")
}

async fn post<T: serde::de::DeserializeOwned>(http: &reqwest::Client, path: &str, body: &Value) -> Result<T> {
    let res = async {
        http.post(format!("{API}/{path}")).json(body).send().await?.error_for_status()?.json().await
    };
    res.await.map_err(|e| anyhow!(explain(&e)))
}

async fn hashes(dir: &Path) -> Result<HashMap<String, String>> {
    let dir = dir.to_path_buf();
    Ok(tokio::task::spawn_blocking(move || {
        list(&dir, Kind::Mod)
            .into_iter()
            .filter_map(|i| Some((sha1_file(&dir.join(&i.file)).ok()?, i.file)))
            .collect()
    })
    .await?)
}

#[derive(Debug, Clone, Serialize)]
pub struct Identity {
    pub project: String,
    pub title: String,
    pub icon: Option<String>,
    pub version: String,
}

/// Reconoce los mods instalados por su hash: archivo → proyecto de Modrinth.
pub async fn identify(http: &reqwest::Client, dir: &Path) -> Result<HashMap<String, Identity>> {
    let files = hashes(dir).await?;
    if files.is_empty() {
        return Ok(HashMap::new());
    }
    let body = json!({ "hashes": files.keys().collect::<Vec<_>>(), "algorithm": "sha1" });
    let found: HashMap<String, Release> = post(http, "version_files", &body).await?;
    if found.is_empty() {
        return Ok(HashMap::new());
    }
    let ids: HashSet<&str> = found.values().map(|r| r.project_id.as_str()).collect();
    #[derive(Deserialize)]
    struct Project {
        id: String,
        title: String,
        icon_url: Option<String>,
    }
    let list: Vec<Project> =
        get_json(http, &format!("{API}/projects?ids={}", enc(&json!(ids).to_string()))).await?;
    let info: HashMap<String, Project> = list.into_iter().map(|p| (p.id.clone(), p)).collect();
    Ok(found
        .into_iter()
        .filter_map(|(hash, r)| {
            let p = info.get(&r.project_id)?;
            Some((
                files.get(&hash)?.clone(),
                Identity {
                    project: r.project_id,
                    title: p.title.clone(),
                    icon: p.icon_url.clone(),
                    version: r.version_number,
                },
            ))
        })
        .collect())
}

/// Actualiza los mods activos y devuelve los nombres de los que han cambiado.
pub async fn update_all(http: &reqwest::Client, dir: &Path, loader: Loader, mc: &str) -> Result<Vec<String>> {
    let mut files = hashes(dir).await?;
    files.retain(|_, f| !f.ends_with(".disabled"));
    if files.is_empty() {
        return Ok(vec![]);
    }
    let body = json!({
        "hashes": files.keys().collect::<Vec<_>>(), "algorithm": "sha1",
        "loaders": loader.modrinth(), "game_versions": [mc],
    });
    let newer: HashMap<String, Release> = post(http, "version_files/update", &body).await?;
    let mut changed = vec![];
    for (hash, release) in newer {
        let Some(old) = files.get(&hash) else { continue };
        let item = release.download(dir)?;
        if item.sha1.as_deref() == Some(&hash) {
            continue;
        }
        fetch(http, &item, |_| {}).await?;
        if item.path != dir.join(old) {
            std::fs::remove_file(dir.join(old)).with_context(|| format!("No se pudo retirar {old}"))?;
        }
        changed.push(item.path.file_name().unwrap_or_default().to_string_lossy().into_owned());
    }
    Ok(changed)
}

// -------------------------------------------------------------- Modpacks --

#[derive(Deserialize)]
struct PackIndex {
    #[serde(default)]
    name: String,
    #[serde(default)]
    files: Vec<PackFile>,
    dependencies: HashMap<String, String>,
}

#[derive(Deserialize)]
struct PackFile {
    path: String,
    downloads: Vec<String>,
    #[serde(default)]
    hashes: HashMap<String, String>,
    #[serde(default)]
    env: HashMap<String, String>,
    #[serde(rename = "fileSize")]
    size: Option<u64>,
}

fn pack_loader(deps: &HashMap<String, String>) -> Result<(Loader, String)> {
    for (key, loader) in [
        ("fabric-loader", Loader::Fabric),
        ("quilt-loader", Loader::Quilt),
        ("neoforge", Loader::NeoForge),
        ("forge", Loader::Forge),
    ] {
        if let Some(v) = deps.get(key) {
            return Ok((loader, v.clone()));
        }
    }
    Ok((Loader::Vanilla, String::new()))
}

/// Direcciones de descarga permitidas por la especificación `.mrpack`.
fn trusted(url: &str) -> bool {
    url::Url::parse(url).is_ok_and(|u| {
        u.scheme() == "https"
            && matches!(
                u.host_str(),
                Some("cdn.modrinth.com" | "github.com" | "raw.githubusercontent.com" | "gitlab.com")
            )
    })
}

/// Lee el nombre del modpack sin instalarlo.
pub fn mrpack_name(file: &Path) -> Result<String> {
    Ok(read_index(&mut open_pack(file)?)?.name)
}

fn open_pack(file: &Path) -> Result<zip::ZipArchive<std::fs::File>> {
    zip::ZipArchive::new(std::fs::File::open(file)?).context("El archivo no es un modpack válido")
}

fn read_index(zip: &mut zip::ZipArchive<std::fs::File>) -> Result<PackIndex> {
    let mut text = String::new();
    zip.by_name("modrinth.index.json")
        .context("El archivo no es un modpack de Modrinth")?
        .read_to_string(&mut text)?;
    serde_json::from_str(&text).context("El índice del modpack está dañado")
}

pub async fn install_mrpack(task: &Task, file: &Path, instance: &Path) -> Result<Profile> {
    let mut zip = open_pack(file)?;
    let index = read_index(&mut zip)?;
    let mc = index.dependencies.get("minecraft").context("El modpack no indica su versión de Minecraft")?;
    crate::version::check_id(mc)?;
    let (loader, loader_version) = pack_loader(&index.dependencies)?;

    let mut items = vec![];
    for f in &index.files {
        if f.env.get("client").map(String::as_str) == Some("unsupported") {
            continue;
        }
        let path = join_inside(instance, &f.path)?;
        let urls: Vec<String> = f.downloads.iter().filter(|u| trusted(u)).cloned().collect();
        if urls.is_empty() {
            bail!("El modpack descarga {} desde un sitio no permitido", f.path);
        }
        items.push(Download { urls, path, ..Default::default() }.sha1(f.hashes.get("sha1").cloned()).size(f.size));
    }
    std::fs::create_dir_all(instance)?;
    fetch_all(task, Stage::Assets, "Contenido del modpack", items, false).await?;

    for prefix in ["overrides/", "client-overrides/"] {
        for i in 0..zip.len() {
            let mut entry = zip.by_index(i)?;
            let name = entry.name().replace('\\', "/");
            let Some(rel) = name.strip_prefix(prefix).filter(|r| !r.is_empty()) else { continue };
            if entry.is_dir() {
                continue;
            }
            let dest = join_inside(instance, rel)?;
            std::fs::create_dir_all(dest.parent().unwrap())?;
            std::io::copy(&mut entry, &mut std::fs::File::create(dest)?)?;
        }
    }
    Ok(Profile { version: mc.clone(), loader, loader_version, ram_gb: 6, ..Default::default() })
}

/// Descarga el `.mrpack` más reciente de un proyecto.
pub async fn download_mrpack(http: &reqwest::Client, project: &str, dir: &Path) -> Result<PathBuf> {
    let release = latest(http, project, &[], "").await?.context("El modpack no tiene ninguna versión publicada")?;
    let item = release.download(dir)?;
    fetch(http, &item, |_| {}).await?;
    Ok(item.path)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn pack(index: Value, extra: &[(&str, &str)]) -> tempfile::NamedTempFile {
        let f = tempfile::NamedTempFile::new().unwrap();
        let mut z = zip::ZipWriter::new(f.reopen().unwrap());
        let o = zip::write::SimpleFileOptions::default();
        z.start_file("modrinth.index.json", o).unwrap();
        z.write_all(index.to_string().as_bytes()).unwrap();
        for (n, b) in extra {
            z.start_file(*n, o).unwrap();
            z.write_all(b.as_bytes()).unwrap();
        }
        z.finish().unwrap();
        f
    }

    #[tokio::test]
    async fn installs_overrides_and_keeps_loader_version() {
        let f = pack(
            json!({"name":"P","files":[],"dependencies":{"minecraft":"1.21.1","neoforge":"21.1.80"}}),
            &[("overrides/config/a.txt", "1"), ("client-overrides/config/a.txt", "2")],
        );
        let dir = tempfile::tempdir().unwrap();
        let t = Task::silent(crate::net::client());
        let p = install_mrpack(&t, f.path(), dir.path()).await.unwrap();
        assert_eq!((p.loader, p.loader_version.as_str()), (Loader::NeoForge, "21.1.80"));
        assert_eq!(std::fs::read_to_string(dir.path().join("config/a.txt")).unwrap(), "2");
    }

    #[tokio::test]
    async fn rejects_malicious_modpacks() {
        let deps = json!({"minecraft":"1.21"});
        let t = Task::silent(crate::net::client());
        let dir = tempfile::tempdir().unwrap();
        let inst = dir.path().join("inst");
        for (index, extra) in [
            (json!({"dependencies":deps,"files":[{"path":"../fuera.jar","downloads":["https://cdn.modrinth.com/x"]}]}), vec![]),
            (json!({"dependencies":deps,"files":[{"path":"mods/a.jar","downloads":["https://evil.example/x"]}]}), vec![]),
            (json!({"dependencies":deps}), vec![("overrides/../../fuera.txt", "x")]),
        ] {
            let f = pack(index, &extra);
            assert!(install_mrpack(&t, f.path(), &inst).await.is_err());
        }
        assert!(!dir.path().join("fuera.txt").exists());
    }

    #[test]
    fn toggles_and_removes_only_inside_the_folder() {
        let dir = tempfile::tempdir().unwrap();
        std::fs::write(dir.path().join("sodium.jar"), "x").unwrap();
        toggle(dir.path(), "sodium.jar").unwrap();
        let l = list(dir.path(), Kind::Mod);
        assert_eq!((l[0].name.as_str(), l[0].enabled), ("sodium", false));
        toggle(dir.path(), "sodium.jar.disabled").unwrap();
        assert!(list(dir.path(), Kind::Mod)[0].enabled);
        assert!(remove(dir.path(), "../x").is_err());
        remove(dir.path(), "sodium.jar").unwrap();
        assert!(list(dir.path(), Kind::Mod).is_empty());
    }
}
