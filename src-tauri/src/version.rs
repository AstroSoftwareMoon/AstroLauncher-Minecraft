//! Formato `version.json` de Mojang: reglas, herencia entre versiones y librerías.
use crate::net::{join_inside, Download};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct VersionJson {
    pub id: String,
    pub inherits_from: Option<String>,
    #[serde(rename = "type")]
    pub kind: String,
    pub release_time: String,
    pub main_class: Option<String>,
    pub minecraft_arguments: Option<String>,
    pub arguments: Option<Arguments>,
    pub libraries: Vec<Library>,
    pub asset_index: Option<AssetIndexRef>,
    pub assets: Option<String>,
    pub downloads: HashMap<String, Artifact>,
    pub java_version: Option<JavaVersion>,
    pub logging: HashMap<String, Logging>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Arguments {
    pub game: Vec<Arg>,
    pub jvm: Vec<Arg>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Arg {
    Plain(String),
    Conditional {
        #[serde(alias = "compatibilityRules", default)]
        rules: Vec<Rule>,
        value: OneOrMany,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum OneOrMany {
    One(String),
    Many(Vec<String>),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Rule {
    pub action: String,
    #[serde(default)]
    pub os: Option<OsRule>,
    #[serde(default)]
    pub features: HashMap<String, bool>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct OsRule {
    pub name: Option<String>,
    pub arch: Option<String>,
    pub version: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Library {
    pub name: String,
    pub url: Option<String>,
    pub sha1: Option<String>,
    pub downloads: Option<LibraryDownloads>,
    pub natives: HashMap<String, String>,
    pub rules: Vec<Rule>,
    pub extract: Option<Extract>,
    pub clientreq: Option<bool>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct LibraryDownloads {
    pub artifact: Option<Artifact>,
    pub classifiers: HashMap<String, Artifact>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Artifact {
    pub path: Option<String>,
    pub sha1: Option<String>,
    pub size: Option<u64>,
    pub url: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Extract {
    pub exclude: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AssetIndexRef {
    pub id: String,
    pub url: String,
    pub sha1: Option<String>,
    #[serde(default)]
    pub size: Option<u64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct JavaVersion {
    pub component: String,
    #[serde(default)]
    pub major_version: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Logging {
    pub argument: String,
    pub file: LogFile,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LogFile {
    pub id: String,
    pub url: String,
    pub sha1: Option<String>,
    pub size: Option<u64>,
}

pub fn os_name() -> &'static str {
    match std::env::consts::OS {
        "windows" => "windows",
        "macos" => "osx",
        _ => "linux",
    }
}

pub fn classpath_separator() -> &'static str {
    if cfg!(windows) { ";" } else { ":" }
}

/// Sin reglas se permite; con reglas manda la última que encaje.
pub fn allowed(rules: &[Rule], features: &HashSet<&str>) -> bool {
    let mut ok = rules.is_empty();
    for rule in rules {
        let os_ok = rule.os.as_ref().map_or(true, |os| {
            os.name.as_deref().map_or(true, |n| n == os_name())
                && os.arch.as_deref().map_or(true, |a| match a {
                    "x86" => cfg!(target_arch = "x86"),
                    "arm64" => cfg!(target_arch = "aarch64"),
                    a => a == std::env::consts::ARCH,
                })
                // Solo existen dos patrones: "^10\\." (Windows 10+) y OS X 10.5, ya sin uso.
                && os.version.as_deref().map_or(true, |v| cfg!(windows) && v.starts_with("^10"))
        });
        let features_ok = rule.features.iter().all(|(k, want)| features.contains(k.as_str()) == *want);
        if os_ok && features_ok {
            ok = rule.action == "allow";
        }
    }
    ok
}

/// `grupo:artefacto:versión[:clasificador][@ext]` → ruta relativa dentro de `libraries`.
pub fn maven_path(coord: &str) -> Result<String> {
    let (coord, ext) = coord.split_once('@').unwrap_or((coord, "jar"));
    let parts: Vec<&str> = coord.split(':').collect();
    if parts.len() < 3 || parts.iter().any(|p| p.is_empty() || p.contains("..")) {
        bail!("Coordenada de librería no válida: {coord}");
    }
    let extra: String = parts[3..].iter().map(|c| format!("-{c}")).collect();
    let (group, name, version) = (parts[0].replace('.', "/"), parts[1], parts[2]);
    Ok(format!("{group}/{name}/{version}/{name}-{version}{extra}.{ext}"))
}

impl Library {
    pub fn applies(&self) -> bool {
        self.clientreq != Some(false) && allowed(&self.rules, &HashSet::new())
    }

    /// Identidad sin versión: la librería del loader sustituye a la de Mojang.
    fn key(&self) -> String {
        let parts: Vec<&str> = self.name.split('@').next().unwrap_or("").split(':').collect();
        let classifier = parts.get(3).unwrap_or(&"");
        let natives = if self.natives.is_empty() { "" } else { "#natives" };
        format!("{}:{}:{classifier}{natives}", parts[0], parts.get(1).unwrap_or(&""))
    }

    fn native_classifier(&self) -> Option<String> {
        let bits = if cfg!(target_pointer_width = "32") { "32" } else { "64" };
        self.natives.get(os_name()).map(|c| c.replace("${arch}", bits))
    }

    /// JAR principal. Las librerías que solo traen nativos no tienen.
    pub fn artifact(&self, libraries: &Path) -> Result<Option<Download>> {
        if let Some(d) = &self.downloads {
            let Some(a) = &d.artifact else {
                return Ok(None);
            };
            let path = match &a.path {
                Some(p) => crate::net::join_inside(libraries, p)?,
                None => join_inside(libraries, &maven_path(&self.name)?)?,
            };
            let urls = if a.url.is_empty() { vec![] } else { vec![a.url.clone()] };
            return Ok(Some(Download { urls, path, ..Default::default() }.sha1(a.sha1.clone()).size(a.size)));
        }
        let rel = maven_path(&self.name)?;
        let mut bases = vec![];
        if let Some(u) = &self.url {
            let u = u.trim_end_matches('/');
            // El antiguo repositorio de Forge ya no existe con ese nombre.
            bases.push(if u.contains("files.minecraftforge.net") {
                "https://maven.minecraftforge.net".to_string()
            } else {
                u.replacen("http://", "https://", 1)
            });
        }
        for b in ["https://libraries.minecraft.net", "https://maven.minecraftforge.net"] {
            if !bases.iter().any(|x| x == b) {
                bases.push(b.into());
            }
        }
        let only_natives = !self.natives.is_empty();
        if only_natives {
            return Ok(None);
        }
        Ok(Some(
            Download {
                urls: bases.iter().map(|b| format!("{b}/{rel}")).collect(),
                path: libraries.join(&rel),
                ..Default::default()
            }
            .sha1(self.sha1.clone()),
        ))
    }

    pub fn native(&self, libraries: &Path) -> Result<Option<Download>> {
        let Some(classifier) = self.native_classifier() else { return Ok(None) };
        let base = self.name.split('@').next().unwrap_or(&self.name);
        let rel = maven_path(&format!("{base}:{classifier}"))?;
        if let Some(d) = &self.downloads {
            return Ok(d.classifiers.get(&classifier).map(|a| {
                Download::new(&a.url, libraries.join(&rel)).sha1(a.sha1.clone()).size(a.size)
            }));
        }
        Ok(Some(Download::new(
            format!("https://libraries.minecraft.net/{rel}"),
            libraries.join(rel),
        )))
    }
}

impl VersionJson {
    pub fn path(root: &Path, id: &str) -> PathBuf {
        root.join("versions").join(id).join(format!("{id}.json"))
    }

    pub fn read(root: &Path, id: &str) -> Result<Self> {
        let path = Self::path(root, id);
        let text = std::fs::read_to_string(&path)
            .with_context(|| format!("La versión {id} no está instalada"))?;
        let mut v: Self =
            serde_json::from_str(&text).with_context(|| format!("El archivo {id}.json está dañado"))?;
        if v.id.is_empty() {
            v.id = id.to_string();
        }
        Ok(v)
    }

    /// Combina la versión de un loader (`self`) con la versión de la que hereda.
    pub fn merge_onto(self, parent: VersionJson) -> VersionJson {
        let own: HashSet<String> = self.libraries.iter().map(Library::key).collect();
        let mut libraries = self.libraries;
        libraries.extend(parent.libraries.into_iter().filter(|l| !own.contains(&l.key())));
        let arguments = match (parent.arguments, self.arguments) {
            (Some(mut p), Some(c)) => {
                p.game.extend(c.game);
                p.jvm.extend(c.jvm);
                Some(p)
            }
            (p, c) => c.or(p),
        };
        let mut downloads = parent.downloads;
        downloads.extend(self.downloads);
        VersionJson {
            id: self.id,
            inherits_from: None,
            kind: if self.kind.is_empty() { parent.kind } else { self.kind },
            release_time: parent.release_time,
            main_class: self.main_class.or(parent.main_class),
            minecraft_arguments: self.minecraft_arguments.or(parent.minecraft_arguments),
            arguments,
            libraries,
            asset_index: self.asset_index.or(parent.asset_index),
            assets: self.assets.or(parent.assets),
            downloads,
            java_version: self.java_version.or(parent.java_version),
            logging: if self.logging.is_empty() { parent.logging } else { self.logging },
        }
    }

    pub fn active_libraries(&self) -> impl Iterator<Item = &Library> {
        self.libraries.iter().filter(|l| l.applies())
    }
}

/// Los identificadores vienen de archivos y de la red: deben ser un único nombre de carpeta.
pub fn check_id(id: &str) -> Result<()> {
    let bad = id.is_empty()
        || id.len() > 128
        || id.starts_with('.')
        || id.contains(['/', '\\', ':', '\0', '*', '?', '"', '<', '>', '|']);
    if bad {
        bail!("Identificador de versión no válido: «{id}»");
    }
    Ok(())
}

/// Descompone "1.21.4" en números. Las snapshots devuelven `None`.
pub fn release_numbers(id: &str) -> Option<(u32, u32, u32)> {
    let base = id.split(['-', ' ']).next()?;
    let mut it = base.split('.').map(|p| p.parse::<u32>());
    let a = it.next()?.ok()?;
    let b = it.next()?.ok()?;
    let c = match it.next() {
        Some(c) => c.ok()?,
        None => 0,
    };
    Some((a, b, c))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn rules(v: serde_json::Value) -> Vec<Rule> {
        serde_json::from_value(v).unwrap()
    }

    #[test]
    fn rules_follow_mojang_semantics() {
        let none = HashSet::new();
        assert!(allowed(&[], &none));
        let other = if os_name() == "osx" { "linux" } else { "osx" };
        assert!(allowed(&rules(json!([{"action":"allow"},{"action":"disallow","os":{"name":other}}])), &none));
        assert!(!allowed(&rules(json!([{"action":"allow"},{"action":"disallow","os":{"name":os_name()}}])), &none));
        assert!(!allowed(&rules(json!([{"action":"allow","os":{"name":other}}])), &none));
        let demo = rules(json!([{"action":"allow","features":{"is_demo_user":true}}]));
        assert!(!allowed(&demo, &none));
        assert!(allowed(&demo, &HashSet::from(["is_demo_user"])));
    }

    #[test]
    fn maven_coordinates() {
        assert_eq!(maven_path("net.fabricmc:tiny:0.3").unwrap(), "net/fabricmc/tiny/0.3/tiny-0.3.jar");
        assert_eq!(
            maven_path("de.oceanlabs.mcp:mcp_config:1.20.1-2023:mappings@txt").unwrap(),
            "de/oceanlabs/mcp/mcp_config/1.20.1-2023/mcp_config-1.20.1-2023-mappings.txt"
        );
        assert!(maven_path("a:../../b:1").is_err());
        assert!(maven_path("a:b").is_err());
    }

    #[test]
    fn loader_overrides_parent_libraries_but_keeps_natives() {
        let parent: VersionJson = serde_json::from_value(json!({
            "id":"1.20.1","type":"release","mainClass":"net.minecraft.client.main.Main",
            "assets":"5","arguments":{"game":["--a"],"jvm":["-A"]},
            "javaVersion":{"component":"java-runtime-gamma","majorVersion":17},
            "libraries":[{"name":"org.ow2.asm:asm:9.3"},{"name":"org.lwjgl:lwjgl:3.3.1"},
                         {"name":"org.lwjgl:lwjgl:3.3.1:natives-linux"}]
        })).unwrap();
        let child: VersionJson = serde_json::from_value(json!({
            "id":"fabric-loader-0.15-1.20.1","inheritsFrom":"1.20.1","mainClass":"Knot",
            "arguments":{"game":[],"jvm":["-F"]},
            "libraries":[{"name":"org.ow2.asm:asm:9.6","url":"https://maven.fabricmc.net/"}]
        })).unwrap();
        let v = child.merge_onto(parent);
        let names: Vec<_> = v.libraries.iter().map(|l| l.name.as_str()).collect();
        assert_eq!(names, ["org.ow2.asm:asm:9.6", "org.lwjgl:lwjgl:3.3.1", "org.lwjgl:lwjgl:3.3.1:natives-linux"]);
        assert_eq!(v.main_class.as_deref(), Some("Knot"));
        assert_eq!(v.java_version.unwrap().major_version, 17);
        assert_eq!(v.arguments.unwrap().jvm.len(), 2);
        assert_eq!(v.assets.as_deref(), Some("5"));
    }

    #[test]
    fn version_ids() {
        for ok in ["1.21.4", "1.14 Pre-Release 1", "b1.7.3", "24w14potato", "1.20.1-forge-47.2.0"] {
            assert!(check_id(ok).is_ok(), "{ok}");
        }
        for bad in ["", "..", ".hidden", "a/b", "a\\b", "C:x"] {
            assert!(check_id(bad).is_err(), "{bad}");
        }
        assert_eq!(release_numbers("1.21"), Some((1, 21, 0)));
        assert_eq!(release_numbers("1.21.10-pre1"), Some((1, 21, 10)));
        assert_eq!(release_numbers("25w14a"), None);
    }
}
