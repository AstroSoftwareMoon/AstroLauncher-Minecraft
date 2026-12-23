//! Fabric, Quilt, Forge, NeoForge y OptiFine.
use crate::config::Loader;
use crate::install::{client_jar, ensure};
use crate::net::{fetch_all, get_bytes, get_json, join_inside, sha1_file, Download, Stage, Task};
use crate::version::{check_id, classpath_separator, maven_path, release_numbers, Library, VersionJson};
use anyhow::{anyhow, bail, Context, Result};
use serde::Deserialize;
use std::collections::HashMap;
use std::io::Read;
use std::path::{Path, PathBuf};

const FABRIC_META: &str = "https://meta.fabricmc.net/v2";
const QUILT_META: &str = "https://meta.quiltmc.org/v3";
const FORGE_MAVEN: &str = "https://maven.minecraftforge.net/net/minecraftforge/forge";
const NEOFORGE_MAVEN: &str = "https://maven.neoforged.net/releases/net/neoforged/neoforge";

/// Clave numérica para ordenar "47.4.0" por encima de "47.10.0" correctamente.
fn sort_key(v: &str) -> Vec<u32> {
    v.split(|c: char| !c.is_ascii_digit()).filter_map(|p| p.parse().ok()).collect()
}

fn xml_versions(xml: &str) -> Vec<String> {
    xml.split("<version>")
        .skip(1)
        .filter_map(|s| s.split("</version>").next())
        .map(|s| s.trim().to_string())
        .collect()
}

/// Prefijo de NeoForge para una versión de Minecraft: 1.21.1 → "21.1.", 26.1 → "26.1.0.".
fn neoforge_prefix(mc: &str) -> Option<String> {
    let (a, b, c) = release_numbers(mc)?;
    match a {
        1 if (b, c) >= (20, 2) => Some(format!("{b}.{c}.")),
        1 => None,
        _ => Some(format!("{a}.{b}.{c}.")),
    }
}

/// Versiones del loader compatibles con `mc`, de más nueva a más antigua.
pub async fn versions(http: &reqwest::Client, loader: Loader, mc: &str) -> Result<Vec<String>> {
    check_id(mc)?;
    #[derive(Deserialize)]
    struct Entry {
        loader: Inner,
    }
    #[derive(Deserialize)]
    struct Inner {
        version: String,
    }
    let enc = mc.replace(' ', "%20");
    Ok(match loader {
        Loader::Vanilla | Loader::OptiFine => vec![],
        Loader::Fabric | Loader::Quilt => {
            let base = if loader == Loader::Fabric { FABRIC_META } else { QUILT_META };
            // Quilt responde 404 cuando no admite la versión; Fabric, una lista vacía.
            let res = http.get(format!("{base}/versions/loader/{enc}")).send().await;
            let res = res.map_err(|e| anyhow!(crate::net::explain(&e)))?;
            if res.status() == 404 || res.status() == 400 {
                return Ok(vec![]);
            }
            let list: Vec<Entry> = res.json().await.context("Respuesta inesperada del loader")?;
            let all: Vec<String> = list.into_iter().map(|e| e.loader.version).collect();
            let stable: Vec<String> = all.iter().filter(|v| !v.contains("beta")).cloned().collect();
            if stable.is_empty() { all } else { stable }
        }
        Loader::Forge => {
            let xml = get_bytes(http, &format!("{FORGE_MAVEN}/maven-metadata.xml")).await?;
            let mut v: Vec<String> = xml_versions(&String::from_utf8_lossy(&xml))
                .into_iter()
                .filter_map(|v| v.strip_prefix(&format!("{mc}-")).map(str::to_string))
                .collect();
            v.sort_by_key(|v| std::cmp::Reverse(sort_key(v)));
            v
        }
        Loader::NeoForge => {
            let Some(prefix) = neoforge_prefix(mc) else { return Ok(vec![]) };
            let xml = get_bytes(http, &format!("{NEOFORGE_MAVEN}/maven-metadata.xml")).await?;
            let mut v: Vec<String> = xml_versions(&String::from_utf8_lossy(&xml))
                .into_iter()
                .filter(|v| v.starts_with(&prefix))
                .collect();
            v.sort_by_key(|v| (v.contains("beta"), std::cmp::Reverse(sort_key(v))));
            v
        }
    })
}

/// Busca en disco una versión ya instalada del loader para poder jugar sin conexión.
pub fn find_installed(root: &Path, loader: Loader, mc: &str, wanted: &str) -> Option<String> {
    let mark = match loader {
        Loader::Vanilla => return None,
        Loader::Fabric => "fabric-loader",
        Loader::Quilt => "quilt-loader",
        Loader::Forge => "forge",
        Loader::NeoForge => "neoforge",
        Loader::OptiFine => "optifine",
    };
    let mut found: Vec<String> = std::fs::read_dir(root.join("versions"))
        .ok()?
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|id| {
            let low = id.to_lowercase();
            low.contains(mark)
                && (loader != Loader::Forge || !low.contains("neoforge"))
                && (wanted.is_empty() || id.contains(wanted))
        })
        .filter(|id| {
            VersionJson::read(root, id).is_ok_and(|v| v.inherits_from.as_deref() == Some(mc))
        })
        .collect();
    found.sort_by_key(|id| sort_key(&id.replace(mc, "")));
    found.pop()
}

/// Instala el loader (si hace falta) y devuelve el identificador de versión que hay que lanzar.
pub async fn ensure_loader(
    task: &Task,
    root: &Path,
    loader: Loader,
    mc: &str,
    wanted: &str,
    java: Option<&str>,
    verify: bool,
) -> Result<String> {
    if loader == Loader::Vanilla {
        return Ok(mc.to_string());
    }
    if !verify {
        if let Some(id) = find_installed(root, loader, mc, wanted) {
            return Ok(id);
        }
    }
    if loader == Loader::OptiFine {
        return find_installed(root, loader, mc, "").ok_or_else(|| {
            anyhow!(
                "OptiFine para {mc} no está instalado. Descárgalo de optifine.net, ejecuta el \
                 instalador y elige esta carpeta: {}",
                root.display()
            )
        });
    }
    let version = if wanted.is_empty() {
        task.report(Stage::Version, format!("Buscando {loader:?} para {mc}"), 0, 1);
        versions(&task.http, loader, mc)
            .await?
            .into_iter()
            .next()
            .ok_or_else(|| anyhow!("{loader:?} todavía no es compatible con Minecraft {mc}"))?
    } else {
        wanted.to_string()
    };
    check_id(&version)?;
    match loader {
        Loader::Fabric | Loader::Quilt => {
            let base = if loader == Loader::Fabric { FABRIC_META } else { QUILT_META };
            let enc = mc.replace(' ', "%20");
            let url = format!("{base}/versions/loader/{enc}/{version}/profile/json");
            let json: serde_json::Value = get_json(&task.http, &url).await?;
            let id = json["id"].as_str().context("Perfil de loader sin identificador")?.to_string();
            save_version(root, &id, &json)?;
            Ok(id)
        }
        Loader::Forge => {
            let full = format!("{mc}-{version}");
            let url = format!("{FORGE_MAVEN}/{full}/forge-{full}-installer.jar");
            run_installer(task, root, mc, &url, java, verify).await
        }
        Loader::NeoForge => {
            let url = format!("{NEOFORGE_MAVEN}/{version}/neoforge-{version}-installer.jar");
            run_installer(task, root, mc, &url, java, verify).await
        }
        Loader::Vanilla | Loader::OptiFine => unreachable!(),
    }
}

fn save_version(root: &Path, id: &str, json: &serde_json::Value) -> Result<()> {
    check_id(id)?;
    let path = VersionJson::path(root, id);
    std::fs::create_dir_all(path.parent().unwrap())?;
    let tmp = path.with_extension("json.tmp");
    std::fs::write(&tmp, serde_json::to_vec_pretty(json)?)?;
    std::fs::rename(tmp, path)?;
    Ok(())
}

// ------------------------------------------------ Instalador Forge/NeoForge --

#[derive(Deserialize, Default)]
#[serde(default)]
struct InstallProfile {
    minecraft: String,
    json: String,
    data: HashMap<String, Sided>,
    processors: Vec<Processor>,
    libraries: Vec<Library>,
    // Formato anterior a la 1.13.
    install: Option<OldInstall>,
    #[serde(rename = "versionInfo")]
    version_info: Option<serde_json::Value>,
}

#[derive(Deserialize)]
struct Sided {
    client: String,
}

#[derive(Deserialize)]
struct Processor {
    #[serde(default)]
    sides: Option<Vec<String>>,
    jar: String,
    classpath: Vec<String>,
    args: Vec<String>,
    #[serde(default)]
    outputs: HashMap<String, String>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct OldInstall {
    path: String,
    file_path: String,
}

type Installer = zip::ZipArchive<std::fs::File>;

fn read_entry(zip: &mut Installer, name: &str) -> Result<Vec<u8>> {
    let mut out = vec![];
    zip.by_name(name.trim_start_matches('/'))
        .with_context(|| format!("El instalador no contiene {name}"))?
        .read_to_end(&mut out)?;
    Ok(out)
}

fn write_file(path: &Path, data: &[u8]) -> Result<()> {
    std::fs::create_dir_all(path.parent().unwrap())?;
    Ok(std::fs::write(path, data)?)
}

async fn run_installer(
    task: &Task,
    root: &Path,
    mc: &str,
    url: &str,
    java: Option<&str>,
    verify: bool,
) -> Result<String> {
    // La versión base aporta el JAR que se parchea y el Java con el que hacerlo.
    let base = ensure(task, root, mc, verify).await?;
    let java = java
        .map(PathBuf::from)
        .or(base.java)
        .unwrap_or_else(|| PathBuf::from("java"));

    let tmp = tempfile::tempdir()?;
    let installer = tmp.path().join("installer.jar");
    let item = Download::new(url, &installer);
    fetch_all(task, Stage::Loader, "Instalador del loader", vec![item], false)
        .await
        .context("No se pudo obtener el instalador del loader")?;
    let mut zip = zip::ZipArchive::new(std::fs::File::open(&installer)?)?;
    let profile: InstallProfile =
        serde_json::from_slice(&read_entry(&mut zip, "install_profile.json")?)
            .context("Este instalador usa un formato que no se reconoce")?;
    let libraries = root.join("libraries");

    if let (Some(old), Some(info)) = (&profile.install, &profile.version_info) {
        let id = info["id"].as_str().context("Instalador sin identificador de versión")?.to_string();
        let jar = read_entry(&mut zip, &old.file_path)?;
        write_file(&join_inside(&libraries, &maven_path(&old.path)?)?, &jar)?;
        let mut info = info.clone();
        if info.get("inheritsFrom").is_none() {
            info["inheritsFrom"] = mc.into();
        }
        save_version(root, &id, &info)?;
        return Ok(id);
    }
    if profile.minecraft != mc {
        bail!("El instalador es para Minecraft {}, no para {mc}", profile.minecraft);
    }

    let json_name = if profile.json.is_empty() { "version.json" } else { &profile.json };
    let raw: serde_json::Value = serde_json::from_slice(&read_entry(&mut zip, json_name)?)?;
    let version: VersionJson = serde_json::from_value(raw.clone())?;
    check_id(&version.id)?;

    let bundled: Vec<String> = zip
        .file_names()
        .filter(|n| n.starts_with("maven/") && !n.ends_with('/'))
        .map(str::to_string)
        .collect();
    for name in bundled {
        let data = read_entry(&mut zip, &name)?;
        write_file(&join_inside(&libraries, &name["maven/".len()..])?, &data)?;
    }

    let mut items = vec![];
    for lib in profile.libraries.iter().chain(version.active_libraries()) {
        // Sin URL = la incluye el instalador o la genera un procesador.
        items.extend(lib.artifact(&libraries)?.filter(|d| !d.urls.is_empty()));
    }
    fetch_all(task, Stage::Loader, "Librerías del loader", items, verify).await?;

    let mut vars: HashMap<String, String> = HashMap::from([
        ("SIDE".into(), "client".into()),
        ("MINECRAFT_JAR".into(), client_jar(root, mc).display().to_string()),
        ("MINECRAFT_VERSION".into(), mc.into()),
        ("ROOT".into(), root.display().to_string()),
        ("INSTALLER".into(), installer.display().to_string()),
        ("LIBRARY_DIR".into(), libraries.display().to_string()),
    ]);
    for (key, value) in &profile.data {
        let value = &value.client;
        let resolved = if value.starts_with('/') {
            let data = read_entry(&mut zip, value)?;
            let path = join_inside(&tmp.path().join("data"), value.trim_start_matches('/'))?;
            write_file(&path, &data)?;
            path.display().to_string()
        } else {
            literal(value, &libraries)?
        };
        vars.insert(key.clone(), resolved);
    }

    let steps: Vec<&Processor> = profile
        .processors
        .iter()
        .filter(|p| p.sides.as_ref().map_or(true, |s| s.iter().any(|x| x == "client")))
        .collect();
    let total = steps.len() as u64;
    for (i, step) in steps.into_iter().enumerate() {
        task.report(Stage::Loader, format!("Preparando el loader, paso {} de {total}", i + 1), i as u64, total);
        run_processor(step, &vars, &libraries, &java, root).await?;
    }
    // Se guarda al final: una instalación a medias no se da nunca por buena.
    save_version(root, &version.id, &raw)?;
    task.report(Stage::Loader, "Loader listo", 1, 1);
    Ok(version.id)
}

/// `[coordenada]` es una ruta de librería, `'texto'` un literal y el resto se usa tal cual.
fn literal(value: &str, libraries: &Path) -> Result<String> {
    if let Some(coord) = value.strip_prefix('[').and_then(|v| v.strip_suffix(']')) {
        return Ok(join_inside(libraries, &maven_path(coord)?)?.display().to_string());
    }
    if let Some(text) = value.strip_prefix('\'').and_then(|v| v.strip_suffix('\'')) {
        return Ok(text.to_string());
    }
    Ok(value.to_string())
}

fn expand(arg: &str, vars: &HashMap<String, String>, libraries: &Path) -> Result<String> {
    if arg.starts_with('[') {
        return literal(arg, libraries);
    }
    let mut out = String::new();
    let mut rest = arg;
    while let Some(start) = rest.find('{') {
        let Some(len) = rest[start..].find('}') else { break };
        out.push_str(&rest[..start]);
        let key = &rest[start + 1..start + len];
        out.push_str(vars.get(key).with_context(|| format!("El instalador usa una variable desconocida: {key}"))?);
        rest = &rest[start + len + 1..];
    }
    out.push_str(rest);
    Ok(out)
}

fn main_class(jar: &Path) -> Result<String> {
    let mut zip = zip::ZipArchive::new(std::fs::File::open(jar)?)?;
    let manifest = String::from_utf8(read_entry(&mut zip, "META-INF/MANIFEST.MF")?)?;
    manifest
        .lines()
        .find_map(|l| l.strip_prefix("Main-Class:"))
        .map(|s| s.trim().to_string())
        .context("El instalador incluye una herramienta sin clase principal")
}

async fn run_processor(
    step: &Processor,
    vars: &HashMap<String, String>,
    libraries: &Path,
    java: &Path,
    root: &Path,
) -> Result<()> {
    let mut outputs = vec![];
    for (path, hash) in &step.outputs {
        outputs.push((expand(path, vars, libraries)?, literal(&expand(hash, vars, libraries)?, libraries)?));
    }
    let up_to_date = |o: &[(String, String)]| {
        o.iter().all(|(p, h)| sha1_file(Path::new(p)).is_ok_and(|got| &got == h))
    };
    if !outputs.is_empty() && up_to_date(&outputs) {
        return Ok(());
    }
    let jar = join_inside(libraries, &maven_path(&step.jar)?)?;
    let mut cp = vec![jar.display().to_string()];
    for c in &step.classpath {
        cp.push(join_inside(libraries, &maven_path(c)?)?.display().to_string());
    }
    let mut cmd = crate::launch::command(java);
    cmd.current_dir(root)
        .arg("-cp")
        .arg(cp.join(classpath_separator()))
        .arg(main_class(&jar)?)
        .kill_on_drop(true);
    for a in &step.args {
        cmd.arg(expand(a, vars, libraries)?);
    }
    let out = cmd.output().await.context("No se pudo ejecutar Java para instalar el loader")?;
    if !out.status.success() {
        let text = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
        let tail: Vec<&str> = text.lines().rev().take(6).collect();
        bail!(
            "Falló un paso de la instalación del loader ({}):\n{}",
            step.jar,
            tail.into_iter().rev().collect::<Vec<_>>().join("\n")
        );
    }
    if !up_to_date(&outputs) {
        bail!("La instalación del loader generó un archivo incorrecto ({})", step.jar);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sorts_versions_numerically() {
        let mut v = vec!["47.9.1", "47.10.0", "46.0.1"];
        v.sort_by_key(|v| std::cmp::Reverse(sort_key(v)));
        assert_eq!(v, ["47.10.0", "47.9.1", "46.0.1"]);
    }

    #[test]
    fn neoforge_naming() {
        assert_eq!(neoforge_prefix("1.21.1").as_deref(), Some("21.1."));
        assert_eq!(neoforge_prefix("1.21").as_deref(), Some("21.0."));
        assert_eq!(neoforge_prefix("26.1").as_deref(), Some("26.1.0."));
        assert_eq!(neoforge_prefix("1.20.1"), None);
        assert_eq!(neoforge_prefix("24w14a"), None);
    }

    #[test]
    fn expands_installer_arguments() {
        let libs = Path::new("/l");
        let vars = HashMap::from([("ROOT".to_string(), "/r".to_string())]);
        assert_eq!(expand("{ROOT}/x", &vars, libs).unwrap(), "/r/x");
        assert_eq!(expand("[a.b:c:1@txt]", &vars, libs).unwrap(), libs.join("a").join("b").join("c").join("1").join("c-1.txt").display().to_string());
        assert_eq!(expand("--task", &vars, libs).unwrap(), "--task");
        assert!(expand("{NOPE}", &vars, libs).is_err());
        assert_eq!(literal("'abc'", libs).unwrap(), "abc");
    }

    #[test]
    fn finds_newest_installed_loader_for_that_minecraft_only() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        for (id, mc) in [
            ("fabric-loader-0.16.9-1.21", "1.21"),
            ("fabric-loader-0.16.14-1.21", "1.21"),
            ("fabric-loader-0.17.0-1.21.4", "1.21.4"),
            ("neoforge-21.0.5", "1.21"),
        ] {
            write_file(&VersionJson::path(root, id), format!(r#"{{"id":"{id}","inheritsFrom":"{mc}"}}"#).as_bytes()).unwrap();
        }
        let f = |l, w| find_installed(root, l, "1.21", w);
        assert_eq!(f(Loader::Fabric, "").as_deref(), Some("fabric-loader-0.16.14-1.21"));
        assert_eq!(f(Loader::Fabric, "0.16.9").as_deref(), Some("fabric-loader-0.16.9-1.21"));
        assert_eq!(f(Loader::Forge, ""), None);
        assert_eq!(f(Loader::NeoForge, "").as_deref(), Some("neoforge-21.0.5"));
    }
}
