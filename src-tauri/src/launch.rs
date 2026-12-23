//! Construcción del comando de Minecraft, ejecución y lectura de su salida.
use crate::config::{Loader, Profile};
use crate::install::legacy_assets;
use crate::version::{allowed, classpath_separator, Arg, OneOrMany, VersionJson};
use anyhow::{anyhow, Context, Result};
use serde::Serialize;
use std::collections::{HashMap, HashSet};
use std::path::Path;

#[derive(Debug, Clone)]
pub struct Player {
    pub name: String,
    pub uuid: String,
    pub token: String,
    pub online: bool,
}

#[derive(Debug, Clone, Default)]
pub struct Target {
    pub server: Option<String>,
    pub world: Option<String>,
}

const G1: &[&str] = &[
    "-XX:+UnlockExperimentalVMOptions",
    "-XX:+UseG1GC",
    "-XX:MaxGCPauseMillis=50",
    "-XX:G1NewSizePercent=20",
    "-XX:G1ReservePercent=20",
    "-XX:+DisableExplicitGC",
];
const AIKAR: &[&str] = &[
    "-XX:+UnlockExperimentalVMOptions",
    "-XX:+UseG1GC",
    "-XX:+ParallelRefProcEnabled",
    "-XX:MaxGCPauseMillis=200",
    "-XX:+DisableExplicitGC",
    "-XX:+AlwaysPreTouch",
    "-XX:G1NewSizePercent=30",
    "-XX:G1MaxNewSizePercent=40",
    "-XX:G1HeapRegionSize=8M",
    "-XX:G1ReservePercent=20",
    "-XX:G1HeapWastePercent=5",
    "-XX:G1MixedGCCountTarget=4",
    "-XX:InitiatingHeapOccupancyPercent=15",
    "-XX:G1MixedGCLiveThresholdPercent=90",
    "-XX:G1RSetUpdatingPauseTimePercent=5",
    "-XX:SurvivorRatio=32",
    "-XX:+PerfDisableSharedMem",
    "-XX:MaxTenuringThreshold=1",
];

/// Proceso hijo sin consola en Windows y sin el entorno propio de la AppImage,
/// cuyas librerías romperían Java y las utilidades del sistema.
pub fn command(program: impl AsRef<std::ffi::OsStr>) -> tokio::process::Command {
    #[allow(unused_mut)]
    let mut cmd = tokio::process::Command::new(program);
    #[cfg(windows)]
    cmd.creation_flags(0x0800_0000);
    #[cfg(target_os = "linux")]
    if std::env::var_os("APPIMAGE").is_some() {
        for key in [
            "LD_LIBRARY_PATH", "LD_PRELOAD", "GTK_PATH", "GTK_EXE_PREFIX", "GTK_DATA_PREFIX",
            "GTK_IM_MODULE_FILE", "GDK_PIXBUF_MODULE_FILE", "GIO_EXTRA_MODULES", "GSETTINGS_SCHEMA_DIR",
            "GDK_BACKEND", "PYTHONHOME", "PYTHONPATH", "GST_PLUGIN_SYSTEM_PATH", "GST_PLUGIN_SYSTEM_PATH_1_0",
        ] {
            cmd.env_remove(key);
        }
    }
    cmd
}

fn supports_quick_play(v: &VersionJson) -> bool {
    v.arguments.as_ref().is_some_and(|a| {
        a.game.iter().any(|a| match a {
            Arg::Conditional { rules, .. } => {
                rules.iter().any(|r| r.features.contains_key("is_quick_play_multiplayer"))
            }
            Arg::Plain(_) => false,
        })
    })
}

/// Argumentos completos de Java para lanzar `v`.
pub fn arguments(
    v: &VersionJson,
    root: &Path,
    game_dir: &Path,
    profile: &Profile,
    player: &Player,
    target: &Target,
) -> Result<Vec<String>> {
    let libraries = root.join("libraries");
    let mut classpath = vec![];
    let mut seen = HashSet::new();
    for lib in v.active_libraries() {
        if let Some(d) = lib.artifact(&libraries)? {
            if seen.insert(d.path.clone()) {
                classpath.push(d.path.display().to_string());
            }
        }
    }
    classpath.push(crate::install::client_jar(root, &v.id).display().to_string());
    let natives = natives_dir(root, &v.id).display().to_string();
    let assets = root.join("assets").display().to_string();
    let quick = supports_quick_play(v);

    let vars: HashMap<&str, String> = HashMap::from([
        ("natives_directory", natives.clone()),
        ("launcher_name", "AstroLauncher".into()),
        ("launcher_version", env!("CARGO_PKG_VERSION").into()),
        ("classpath", classpath.join(classpath_separator())),
        ("classpath_separator", classpath_separator().into()),
        ("library_directory", libraries.display().to_string()),
        ("primary_jar_name", format!("{}.jar", v.id)),
        ("auth_player_name", player.name.clone()),
        ("version_name", v.id.clone()),
        ("game_directory", game_dir.display().to_string()),
        ("assets_root", assets),
        ("assets_index_name", v.assets.clone().unwrap_or_else(|| "legacy".into())),
        ("game_assets", legacy_assets(root).display().to_string()),
        ("auth_uuid", player.uuid.replace('-', "")),
        ("auth_access_token", player.token.clone()),
        ("auth_session", player.token.clone()),
        ("auth_xuid", String::new()),
        ("clientid", String::new()),
        ("user_type", if player.online { "msa" } else { "legacy" }.into()),
        ("version_type", v.kind.clone()),
        ("user_properties", "{}".into()),
        ("resolution_width", profile.width.to_string()),
        ("resolution_height", profile.height.to_string()),
        ("quickPlayMultiplayer", target.server.clone().unwrap_or_default()),
        ("quickPlaySingleplayer", target.world.clone().unwrap_or_default()),
        ("quickPlayPath", String::new()),
        ("quickPlayRealms", String::new()),
    ]);
    let mut features = HashSet::from(["has_custom_resolution"]);
    if target.server.is_some() {
        features.insert("is_quick_play_multiplayer");
    } else if target.world.is_some() {
        features.insert("is_quick_play_singleplayer");
    }

    let mut out = vec![
        format!("-Xmx{}G", profile.ram_gb),
        format!("-Xms{}G", (profile.ram_gb / 2).max(1)),
    ];
    let preset = match profile.jvm_preset.as_str() {
        "none" => &[],
        "aikar" => AIKAR,
        _ => G1,
    };
    out.extend(preset.iter().map(|s| s.to_string()));

    match v.arguments.as_ref().filter(|a| !a.jvm.is_empty()) {
        Some(a) => push_args(&mut out, &a.jvm, &vars, &features),
        None => {
            out.push(format!("-Djava.library.path={natives}"));
            out.push("-cp".into());
            out.push(vars["classpath"].clone());
        }
    }
    if let Some(log) = v.logging.get("client") {
        // Configuración de Mojang que cierra el fallo Log4Shell en las versiones antiguas.
        let file = root.join("assets/log_configs").join(&log.file.id);
        out.push(log.argument.replace("${path}", &file.display().to_string()));
    }
    out.push("-Dlog4j2.formatMsgNoLookups=true".into());
    out.extend(shell_words::split(&profile.jvm_args).context("Los argumentos de Java tienen comillas sin cerrar")?);

    out.push(v.main_class.clone().context("La versión no indica su clase principal")?);
    if let Some(old) = &v.minecraft_arguments {
        out.extend(old.split_whitespace().map(|a| fill(a, &vars)));
        out.extend(["--width".into(), profile.width.to_string(), "--height".into(), profile.height.to_string()]);
    } else if let Some(a) = &v.arguments {
        push_args(&mut out, &a.game, &vars, &features);
    }
    if let Some(server) = target.server.as_ref().filter(|_| !quick) {
        let (host, port) = crate::servers::split_address(server);
        out.extend(["--server".into(), host, "--port".into(), port.unwrap_or(25565).to_string()]);
    }
    if profile.fullscreen {
        out.push("--fullscreen".into());
    }
    out.extend(shell_words::split(&profile.game_args).context("Los argumentos del juego tienen comillas sin cerrar")?);
    Ok(out)
}

fn push_args(out: &mut Vec<String>, args: &[Arg], vars: &HashMap<&str, String>, features: &HashSet<&str>) {
    for a in args {
        match a {
            Arg::Plain(s) => out.push(fill(s, vars)),
            Arg::Conditional { rules, value } if allowed(rules, features) => match value {
                OneOrMany::One(s) => out.push(fill(s, vars)),
                OneOrMany::Many(list) => out.extend(list.iter().map(|s| fill(s, vars))),
            },
            Arg::Conditional { .. } => {}
        }
    }
}

/// Sustituye `${clave}` en una sola pasada: un nombre de jugador no puede inyectar variables.
fn fill(s: &str, vars: &HashMap<&str, String>) -> String {
    let mut out = String::new();
    let mut rest = s;
    while let Some(start) = rest.find("${") {
        let Some(len) = rest[start..].find('}') else { break };
        out.push_str(&rest[..start]);
        let key = &rest[start + 2..start + len];
        match vars.get(key) {
            Some(v) => out.push_str(v),
            None => out.push_str(&rest[start..=start + len]),
        }
        rest = &rest[start + len + 1..];
    }
    out + rest
}

pub fn natives_dir(root: &Path, id: &str) -> std::path::PathBuf {
    root.join("versions").join(id).join("natives")
}

/// Extrae las librerías nativas de las versiones anteriores a la 1.19.
pub fn extract_natives(v: &VersionJson, root: &Path) -> Result<()> {
    let dest = natives_dir(root, &v.id);
    std::fs::create_dir_all(&dest)?;
    for lib in v.active_libraries() {
        let Some(d) = lib.native(&root.join("libraries"))? else { continue };
        let file = std::fs::File::open(&d.path)
            .with_context(|| format!("Falta {}. Usa «Reparar»", d.path.display()))?;
        let mut zip = zip::ZipArchive::new(file)?;
        let skip = lib.extract.clone().unwrap_or_default().exclude;
        for i in 0..zip.len() {
            let mut entry = zip.by_index(i)?;
            let name = entry.name().to_string();
            if entry.is_dir() || name.starts_with("META-INF/") || skip.iter().any(|s| name.starts_with(s.as_str())) {
                continue;
            }
            let path = crate::net::join_inside(&dest, &name)?;
            if std::fs::metadata(&path).map(|m| m.len()).ok() == Some(entry.size()) {
                continue;
            }
            std::fs::create_dir_all(path.parent().unwrap())?;
            std::io::copy(&mut entry, &mut std::fs::File::create(path)?)?;
        }
    }
    Ok(())
}

// --------------------------------------------------------------- Registro --

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct LogLine {
    pub level: &'static str,
    pub text: String,
}

pub fn level_of(text: &str) -> &'static str {
    let up = text;
    if up.contains("ERROR") || up.contains("FATAL") || up.contains("Exception") || up.starts_with("\tat ") {
        "error"
    } else if up.contains("WARN") {
        "warn"
    } else {
        "info"
    }
}

/// Convierte en líneas legibles los eventos XML que emite la configuración de Mojang.
#[derive(Default)]
pub struct LogParser {
    level: String,
    thread: String,
    field: Option<&'static str>,
    buffer: String,
}

impl LogParser {
    pub fn feed(&mut self, line: &str) -> Vec<LogLine> {
        let mut out = vec![];
        let trimmed = line.trim_start();
        if self.field.is_none() {
            if trimmed.starts_with("<log4j:Event ") {
                self.level = attr(trimmed, "level");
                self.thread = attr(trimmed, "thread");
                return out;
            }
            if trimmed.starts_with("</log4j:Event") {
                return out;
            }
            for (tag, end) in [("<log4j:Message>", "</log4j:Message>"), ("<log4j:Throwable>", "</log4j:Throwable>")] {
                if let Some(rest) = trimmed.strip_prefix(tag) {
                    self.field = Some(end);
                    self.buffer = String::new();
                    self.take(rest, &mut out);
                    return out;
                }
            }
            let text = line.trim_end().to_string();
            if !text.is_empty() {
                out.push(LogLine { level: level_of(&text), text });
            }
            return out;
        }
        self.buffer.push('\n');
        self.take(line, &mut out);
        out
    }

    fn take(&mut self, text: &str, out: &mut Vec<LogLine>) {
        let end = self.field.unwrap_or_default();
        let Some(pos) = text.find(end) else {
            self.buffer.push_str(text);
            return;
        };
        self.buffer.push_str(&text[..pos]);
        self.field = None;
        let body = self.buffer.trim().trim_start_matches("<![CDATA[").trim_end_matches("]]>").to_string();
        let level = match self.level.as_str() {
            "ERROR" | "FATAL" => "error",
            "WARN" => "warn",
            _ => "info",
        };
        for (i, l) in body.lines().enumerate() {
            let text = if i == 0 && end == "</log4j:Message>" {
                format!("[{}/{}] {l}", self.thread, self.level)
            } else {
                l.to_string()
            };
            out.push(LogLine { level, text });
        }
    }
}

fn attr(tag: &str, name: &str) -> String {
    tag.split(&format!("{name}=\""))
        .nth(1)
        .and_then(|s| s.split('"').next())
        .unwrap_or_default()
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
}

/// Explica los errores más comunes de un registro y qué hacer con ellos.
pub fn diagnose(text: &str) -> Vec<String> {
    const RULES: &[(&[&str], &str)] = &[
        (&["OutOfMemoryError", "Could not reserve enough space"],
         "Falta memoria: ajusta la RAM asignada en el perfil."),
        (&["UnsupportedClassVersionError", "has been compiled by a more recent version"],
         "La versión de Java no sirve para este Minecraft. Deja vacío «Java» en Ajustes y se usará la correcta."),
        (&["Could not find or load main class", "NoClassDefFoundError: net/minecraft"],
         "La instalación está incompleta. Usa «Reparar» en la versión."),
        (&["ModResolutionException", "Incompatible mods found", "Missing or unsupported mandatory dependencies", "requires any version of"],
         "Falta la dependencia de un mod, o dos mods no son compatibles. El registro indica cuáles."),
        (&["DuplicateModsFoundException", "Duplicate mod"],
         "Hay un mod repetido en la carpeta de mods. Quita una de las copias."),
        (&["MixinApplyError", "Mixin apply failed", "MixinTransformerError"],
         "Dos mods entran en conflicto. Desactiva los últimos que instalaste y prueba de nuevo."),
        (&["GLFW error", "Pixel format not accelerated", "WGL: The driver does not appear to support OpenGL", "Failed to create window", "No supported graphics backend"],
         "Error gráfico: actualiza los controladores de tu tarjeta gráfica."),
        (&["LinuxDisplay.getAvailableDisplayModes"],
         "Las versiones hasta 1.12.2 necesitan «xrandr». Instala el paquete x11-xserver-utils (o xorg-xrandr) y vuelve a abrir el juego."),
        (&["Unrecognized VM option", "Unrecognized option:", "Invalid maximum heap size"],
         "Java no reconoce uno de los argumentos adicionales del perfil."),
        (&["No space left on device", "There is not enough space on the disk"],
         "No queda espacio en el disco."),
        (&["Failed to verify username", "Invalid session", "multiplayer.disconnect.unverified_username"],
         "El servidor exige una cuenta de Microsoft con Minecraft comprado."),
    ];
    RULES
        .iter()
        .filter(|(keys, _)| keys.iter().any(|k| text.contains(k)))
        .map(|(_, msg)| msg.to_string())
        .collect()
}

pub fn check_target(v: &VersionJson, target: &Target) -> Result<()> {
    if target.world.is_some() && !supports_quick_play(v) {
        return Err(anyhow!("Entrar directamente a un mundo solo funciona desde Minecraft 1.20"));
    }
    Ok(())
}

/// Los loaders de mods usan su propia carpeta aunque el juego no la haya creado aún.
pub fn prepare_instance(dir: &Path, loader: Loader) -> Result<()> {
    std::fs::create_dir_all(dir)?;
    if !matches!(loader, Loader::Vanilla | Loader::OptiFine) {
        std::fs::create_dir_all(dir.join("mods"))?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn player() -> Player {
        Player { name: "Alex".into(), uuid: "0-1".into(), token: "0".into(), online: false }
    }

    fn modern() -> VersionJson {
        serde_json::from_value(json!({
            "id":"1.21","type":"release","mainClass":"Main","assets":"17",
            "libraries":[{"name":"a.b:c:1"},{"name":"a.b:c:1"}],
            "arguments":{
                "jvm":["-Djava.library.path=${natives_directory}","-cp","${classpath}"],
                "game":["--username","${auth_player_name}",
                    {"rules":[{"action":"allow","features":{"is_demo_user":true}}],"value":"--demo"},
                    {"rules":[{"action":"allow","features":{"has_custom_resolution":true}}],"value":["--width","${resolution_width}"]},
                    {"rules":[{"action":"allow","features":{"is_quick_play_multiplayer":true}}],"value":["--quickPlayMultiplayer","${quickPlayMultiplayer}"]}]
            }
        })).unwrap()
    }

    fn build(v: &VersionJson, p: &Profile, t: &Target) -> Vec<String> {
        arguments(v, Path::new("/mc"), Path::new("/mc/instances/x"), p, &player(), t).unwrap()
    }

    #[test]
    fn modern_versions_join_servers_with_quick_play() {
        let t = Target { server: Some("mc.hypixel.net".into()), world: None };
        let a = build(&modern(), &Profile::default(), &t);
        let main = a.iter().position(|x| x == "Main").unwrap();
        assert_eq!(
            a[main + 1..],
            ["--username", "Alex", "--width", "1280", "--quickPlayMultiplayer", "mc.hypixel.net"]
        );
        let cp = &a[a.iter().position(|x| x == "-cp").unwrap() + 1];
        assert_eq!(cp.matches("c-1.jar").count(), 1);
        assert!(cp.ends_with("1.21.jar"));
        assert_eq!(a[0], "-Xmx4G");
    }

    #[test]
    fn old_versions_use_server_and_port() {
        let v: VersionJson = serde_json::from_value(json!({
            "id":"1.8.9","type":"release","mainClass":"Main",
            "minecraftArguments":"--username ${auth_player_name} --uuid ${auth_uuid}"
        })).unwrap();
        let t = Target { server: Some("play.x.com:25570".into()), world: None };
        let p = Profile { jvm_args: "-Da='b c'".into(), fullscreen: true, ..Default::default() };
        let a = build(&v, &p, &t);
        let s = a.join(" ");
        assert!(s.contains("--server play.x.com --port 25570 --fullscreen"));
        assert!(a.contains(&"-Da=b c".to_string()));
        assert!(a.contains(&"-cp".to_string()));
        assert!(check_target(&v, &Target { world: Some("w".into()), server: None }).is_err());
    }

    #[test]
    fn placeholders_are_not_expanded_twice() {
        let vars = HashMap::from([("a", "${b}".to_string()), ("b", "secreto".to_string())]);
        assert_eq!(fill("x${a}y${zz}", &vars), "x${b}y${zz}");
    }

    #[test]
    fn parses_log4j_xml_and_plain_output() {
        let mut p = LogParser::default();
        let mut out = vec![];
        for l in [
            "Texto normal",
            r#"<log4j:Event logger="a" timestamp="1" level="ERROR" thread="Render thread">"#,
            "  <log4j:Message><![CDATA[Hola]]></log4j:Message>",
            "  <log4j:Throwable><![CDATA[java.lang.Error: x",
            "\tat a.b",
            "]]></log4j:Throwable>",
            "</log4j:Event>",
            r#"<log4j:Event logger="a" timestamp="1" level="INFO" thread="main">"#,
            "  <log4j:Message><![CDATA[Otra]]></log4j:Message>",
        ] {
            out.extend(p.feed(l));
        }
        let text: Vec<_> = out.iter().map(|l| (l.level, l.text.as_str())).collect();
        assert_eq!(text, [
            ("info", "Texto normal"),
            ("error", "[Render thread/ERROR] Hola"),
            ("error", "java.lang.Error: x"),
            ("error", "\tat a.b"),
            ("info", "[main/INFO] Otra"),
        ]);
    }

    #[test]
    fn diagnoses_common_crashes() {
        assert!(diagnose("java.lang.OutOfMemoryError: Java heap")[0].contains("memoria"));
        assert!(diagnose("at org.lwjgl.opengl.LinuxDisplay.getAvailableDisplayModes(LinuxDisplay.java:951)")[0].contains("xrandr"));
        assert!(diagnose("todo bien").is_empty());
    }
}
