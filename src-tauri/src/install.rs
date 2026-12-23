//! Instalación de versiones de Minecraft, sus recursos y el Java que necesitan.
use crate::config::config_dir;
use crate::net::{fetch_all, get_bytes, get_json, join_inside, Download, Stage, Task};
use crate::version::{check_id, VersionJson};
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

const MANIFEST: &str = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json";
const JAVA_MANIFEST: &str = "https://piston-meta.mojang.com/v1/products/java-runtime/2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json";
const RESOURCES: &str = "https://resources.download.minecraft.net";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ManifestVersion {
    pub id: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub url: String,
    pub release_time: String,
    #[serde(default)]
    pub sha1: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Manifest {
    pub latest: HashMap<String, String>,
    pub versions: Vec<ManifestVersion>,
}

/// Catálogo de Mojang. Sin conexión se usa la última copia guardada.
pub async fn manifest(http: &reqwest::Client) -> Result<Manifest> {
    let cache = config_dir().join("cache/version_manifest_v2.json");
    let online = async {
        let bytes = get_bytes(http, MANIFEST).await?;
        let m: Manifest = serde_json::from_slice(&bytes).context("Catálogo de versiones no válido")?;
        if let Some(d) = cache.parent() {
            let _ = std::fs::create_dir_all(d);
        }
        let _ = std::fs::write(&cache, &bytes);
        Ok::<_, anyhow::Error>(m)
    };
    match online.await {
        Ok(m) => Ok(m),
        Err(e) => std::fs::read(&cache)
            .ok()
            .and_then(|b| serde_json::from_slice(&b).ok())
            .ok_or_else(|| e.context("No se pudo cargar el catálogo de versiones")),
    }
}

/// Lee la versión (descargando su ficha si falta) y aplica la cadena de herencia.
pub async fn resolve(task: &Task, root: &Path, id: &str) -> Result<VersionJson> {
    let mut chain = vec![];
    let mut next = Some(id.to_string());
    while let Some(id) = next {
        check_id(&id)?;
        if chain.len() > 4 {
            bail!("La versión hereda de demasiadas versiones");
        }
        if !VersionJson::path(root, &id).is_file() {
            let all = manifest(&task.http).await?;
            let entry = all
                .versions
                .into_iter()
                .find(|v| v.id == id)
                .ok_or_else(|| anyhow!("Minecraft {id} no existe en el catálogo de Mojang"))?;
            let item = Download::new(entry.url, VersionJson::path(root, &id)).sha1(Some(entry.sha1));
            fetch_all(task, Stage::Version, "Ficha de la versión", vec![item], false).await?;
        }
        let v = VersionJson::read(root, &id)?;
        next = v.inherits_from.clone();
        chain.push(v);
    }
    let mut merged = chain.pop().expect("al menos una versión");
    while let Some(child) = chain.pop() {
        merged = child.merge_onto(merged);
    }
    Ok(merged)
}

#[derive(Deserialize)]
struct AssetIndex {
    objects: HashMap<String, AssetObject>,
    #[serde(default, rename = "virtual")]
    is_virtual: bool,
    #[serde(default)]
    map_to_resources: bool,
}

#[derive(Deserialize)]
struct AssetObject {
    hash: String,
    size: u64,
}

pub struct Installed {
    pub version: VersionJson,
    /// Java de Mojang para esta versión, si existe para este sistema.
    pub java: Option<PathBuf>,
}

/// Deja una versión lista para jugar. Solo descarga lo que falta; con `verify`
/// recalcula los hashes y sustituye lo que esté dañado.
pub async fn ensure(task: &Task, root: &Path, id: &str, verify: bool) -> Result<Installed> {
    task.report(Stage::Version, format!("Preparando {id}"), 0, 1);
    let version = resolve(task, root, id).await?;
    task.report(Stage::Version, format!("Preparando {id}"), 1, 1);
    let java = ensure_java(task, root, &version, verify).await?;

    let libraries = root.join("libraries");
    let mut items = vec![];
    for lib in version.active_libraries() {
        items.extend(lib.artifact(&libraries)?);
        items.extend(lib.native(&libraries)?);
    }
    if let Some(client) = version.downloads.get("client") {
        // Los loaders lanzan una copia del JAR original con su propio nombre.
        let own = client_jar(root, &version.id);
        let base = VersionJson::read(root, &version.id)?.inherits_from.map(|b| client_jar(root, &b));
        if let Some(base) = base.filter(|b| b.is_file()) {
            if std::fs::metadata(&own).map_or(true, |m| m.len() == 0) {
                std::fs::copy(base, &own)?;
            }
        }
        items.push(
            Download::new(&client.url, client_jar(root, &version.id))
                .sha1(client.sha1.clone())
                .size(client.size),
        );
    }
    // Un loader puede traer su propio JAR (OptiFine) o librerías ya colocadas en disco.
    items.retain(|i| {
        let own_jar = i.path == client_jar(root, &version.id) && version.id.contains("OptiFine");
        !(i.path.is_file() && (own_jar || i.urls.is_empty()))
    });
    if let Some(log) = version.logging.get("client") {
        let path = join_inside(&root.join("assets/log_configs"), &log.file.id)?;
        items.push(Download::new(&log.file.url, path).sha1(log.file.sha1.clone()).size(log.file.size));
    }
    fetch_all(task, Stage::Libraries, "Librerías del juego", items, verify).await?;

    if let Some(index) = &version.asset_index {
        let path = join_inside(&root.join("assets/indexes"), &format!("{}.json", index.id))?;
        let item = Download::new(&index.url, &path).sha1(index.sha1.clone()).size(index.size);
        fetch_all(task, Stage::Assets, "Índice de recursos", vec![item], verify).await?;
        let assets: AssetIndex = serde_json::from_slice(&std::fs::read(&path)?)
            .context("El índice de recursos está dañado; usa «Reparar»")?;
        let mut items = vec![];
        for o in assets.objects.values() {
            if o.hash.len() != 40 || !o.hash.bytes().all(|b| b.is_ascii_hexdigit()) {
                bail!("El índice de recursos contiene un hash no válido");
            }
            let rel = format!("{}/{}", &o.hash[..2], o.hash);
            items.push(
                Download::new(format!("{RESOURCES}/{rel}"), root.join("assets/objects").join(&rel))
                    .sha1(Some(o.hash.clone()))
                    .size(Some(o.size)),
            );
        }
        fetch_all(task, Stage::Assets, "Sonidos, idiomas y texturas", items, verify).await?;
        if assets.is_virtual || assets.map_to_resources {
            let base = legacy_assets(root);
            for (name, o) in &assets.objects {
                let dest = join_inside(&base, name)?;
                if std::fs::metadata(&dest).map(|m| m.len()).ok() != Some(o.size) {
                    std::fs::create_dir_all(dest.parent().unwrap())?;
                    std::fs::copy(root.join("assets/objects").join(&o.hash[..2]).join(&o.hash), &dest)?;
                }
            }
        }
    }
    Ok(Installed { version, java })
}

pub fn client_jar(root: &Path, id: &str) -> PathBuf {
    root.join("versions").join(id).join(format!("{id}.jar"))
}

/// Recursos con su nombre real, como los esperan las versiones anteriores a la 1.7.
pub fn legacy_assets(root: &Path) -> PathBuf {
    root.join("assets/virtual/legacy")
}

// ------------------------------------------------------------------ Java --

#[derive(Deserialize)]
struct RuntimeEntry {
    manifest: RuntimeManifestRef,
    version: RuntimeVersion,
}
#[derive(Deserialize)]
struct RuntimeManifestRef {
    url: String,
}
#[derive(Deserialize)]
struct RuntimeVersion {
    name: String,
}
#[derive(Deserialize)]
struct RuntimeFiles {
    files: HashMap<String, RuntimeFile>,
}
#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "lowercase")]
enum RuntimeFile {
    File {
        downloads: RuntimeDownloads,
        #[serde(default)]
        executable: bool,
    },
    Directory,
    Link {
        target: String,
    },
}
#[derive(Deserialize)]
struct RuntimeDownloads {
    raw: crate::version::Artifact,
}

/// Plataformas de Mojang aceptables, por orden de preferencia.
fn java_platforms() -> &'static [&'static str] {
    match (std::env::consts::OS, std::env::consts::ARCH) {
        ("windows", "x86") => &["windows-x86"],
        ("windows", "aarch64") => &["windows-arm64", "windows-x64"],
        ("windows", _) => &["windows-x64"],
        // Java 8 no existe para Apple Silicon: Rosetta ejecuta la versión Intel.
        ("macos", "aarch64") => &["mac-os-arm64", "mac-os"],
        ("macos", _) => &["mac-os"],
        ("linux", "x86_64") => &["linux"],
        ("linux", "x86") => &["linux-i386"],
        _ => &[],
    }
}

fn java_binary(home: &Path) -> PathBuf {
    if cfg!(windows) {
        home.join("bin/java.exe")
    } else if cfg!(target_os = "macos") {
        home.join("jre.bundle/Contents/Home/bin/java")
    } else {
        home.join("bin/java")
    }
}

async fn ensure_java(task: &Task, root: &Path, v: &VersionJson, verify: bool) -> Result<Option<PathBuf>> {
    let component = v.java_version.as_ref().map_or("jre-legacy", |j| j.component.as_str());
    check_id(component)?;
    let home_of = |p: &str| root.join("runtime").join(component).join(p);
    if !verify {
        for p in java_platforms() {
            let bin = java_binary(&home_of(p).join(component));
            if home_of(p).join(".version").is_file() && bin.is_file() {
                return Ok(Some(bin));
            }
        }
    }
    if java_platforms().is_empty() {
        return Ok(None);
    }
    task.report(Stage::Java, "Java para esta versión", 0, 1);
    let mut all: HashMap<String, HashMap<String, Vec<RuntimeEntry>>> =
        get_json(&task.http, JAVA_MANIFEST).await?;
    let found = java_platforms().iter().find_map(|p| {
        let e = all.get_mut(*p)?.get_mut(component)?;
        (!e.is_empty()).then(|| (*p, e.remove(0)))
    });
    let Some((platform, entry)) = found else { return Ok(None) };
    let list: RuntimeFiles = get_json(&task.http, &entry.manifest.url).await?;
    let home = home_of(platform).join(component);
    let mut items = vec![];
    let mut links = vec![];
    for (name, file) in list.files {
        let path = join_inside(&home, &name)?;
        match file {
            RuntimeFile::File { downloads, executable } => {
                let raw = downloads.raw;
                let mut d = Download::new(raw.url, path).sha1(raw.sha1).size(raw.size);
                d.executable = executable;
                items.push(d);
            }
            RuntimeFile::Directory => std::fs::create_dir_all(path)?,
            RuntimeFile::Link { target } => links.push((path, target)),
        }
    }
    fetch_all(task, Stage::Java, "Java para esta versión", items, verify).await?;
    #[cfg(unix)]
    for (path, target) in links {
        // El destino es relativo al enlace y debe quedar dentro del propio Java.
        let mut depth = path.strip_prefix(&home)?.components().count() as i32 - 1;
        let inside = !target.starts_with('/')
            && target.split('/').all(|p| {
                depth += if p == ".." { -1 } else { 1 };
                depth >= 0
            });
        if inside && path.symlink_metadata().is_err() {
            std::fs::create_dir_all(path.parent().unwrap())?;
            std::os::unix::fs::symlink(target, path)?;
        }
    }
    #[cfg(not(unix))]
    drop(links);
    std::fs::write(home_of(platform).join(".version"), entry.version.name)?;
    Ok(Some(java_binary(&home)))
}

// ------------------------------------------------- Versiones instaladas --

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct InstalledVersion {
    pub id: String,
    pub base: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub size: u64,
    pub used_by: Vec<String>,
}

pub fn list_installed(root: &Path) -> Vec<InstalledVersion> {
    let mut out: Vec<_> = std::fs::read_dir(root.join("versions"))
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| {
            let id = e.file_name().into_string().ok()?;
            let v = VersionJson::read(root, &id).ok()?;
            Some(InstalledVersion {
                base: v.inherits_from.unwrap_or_else(|| id.clone()),
                id,
                kind: v.kind,
                size: dir_size(&e.path()),
                used_by: vec![],
            })
        })
        .collect();
    out.sort_by(|a, b| b.id.cmp(&a.id));
    out
}

pub fn dir_size(path: &Path) -> u64 {
    walkdir::WalkDir::new(path)
        .into_iter()
        .flatten()
        .filter_map(|e| e.metadata().ok())
        .filter(|m| m.is_file())
        .map(|m| m.len())
        .sum()
}

pub fn delete_version(root: &Path, id: &str) -> Result<()> {
    check_id(id)?;
    let dir = root.join("versions").join(id);
    if dir.is_symlink() || !dir.is_dir() {
        bail!("La versión {id} no está instalada");
    }
    std::fs::remove_dir_all(dir).with_context(|| format!("No se pudo borrar {id}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lists_and_deletes_versions_safely() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        for (id, body) in [
            ("1.21", r#"{"id":"1.21","type":"release"}"#),
            ("fabric-loader-0.16-1.21", r#"{"id":"x","inheritsFrom":"1.21","type":"release"}"#),
        ] {
            std::fs::create_dir_all(root.join("versions").join(id)).unwrap();
            std::fs::write(VersionJson::path(root, id), body).unwrap();
        }
        std::fs::create_dir_all(root.join("versions/rota")).unwrap();
        let list = list_installed(root);
        assert_eq!(list.len(), 2);
        assert_eq!(list[0].base, "1.21");
        assert!(delete_version(root, "..").is_err());
        assert!(delete_version(root, "../versions").is_err());
        delete_version(root, "1.21").unwrap();
        assert_eq!(list_installed(root).len(), 1);
    }
}
