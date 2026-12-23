//! Configuración persistente. Lee y escribe el mismo `config.json` que AstroLauncher 4.x,
//! de modo que los perfiles, servidores y mundos existentes siguen funcionando.
use anyhow::{Context, Result};
use indexmap::IndexMap;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use std::path::{Path, PathBuf};

pub const SERVERS_VERSION: u32 = 3;
pub const DEFAULT_PROFILE_NAME: &str = "Principal";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
pub enum Loader {
    #[default]
    Vanilla,
    Fabric,
    Quilt,
    Forge,
    NeoForge,
    OptiFine,
}

impl Loader {
    /// Identificadores de loader compatibles en Modrinth, por orden de preferencia.
    pub fn modrinth(self) -> &'static [&'static str] {
        match self {
            Loader::Fabric => &["fabric"],
            Loader::Quilt => &["quilt", "fabric"],
            Loader::Forge => &["forge"],
            Loader::NeoForge => &["neoforge"],
            Loader::Vanilla | Loader::OptiFine => &[],
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Profile {
    pub version: String,
    pub loader: Loader,
    pub loader_version: String,
    pub ram_gb: u32,
    pub jvm_preset: String,
    pub jvm_args: String,
    pub width: u32,
    pub height: u32,
    pub fullscreen: bool,
    pub game_args: String,
    pub playtime_seconds: u64,
    pub last_played: String,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

impl Default for Profile {
    fn default() -> Self {
        Self {
            version: String::new(),
            loader: Loader::Vanilla,
            loader_version: String::new(),
            ram_gb: 4,
            jvm_preset: "g1".into(),
            jvm_args: String::new(),
            width: 1280,
            height: 720,
            fullscreen: false,
            game_args: String::new(),
            playtime_seconds: 0,
            last_played: String::new(),
            extra: Map::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Server {
    pub name: String,
    pub address: String,
    #[serde(default = "other_category")]
    pub category: String,
    #[serde(default)]
    pub favorite: bool,
}

fn other_category() -> String {
    "Otros".into()
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct MsAccount {
    pub id: String,
    pub name: String,
    pub access_token: String,
    pub refresh_token: String,
    /// Segundos Unix en los que caduca `access_token` (0 = desconocido).
    pub expires_at: i64,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    pub theme: String,
    pub username: String,
    pub active_profile: String,
    pub selected_profile: String,
    pub profiles: IndexMap<String, Profile>,
    pub servers: Vec<Server>,
    pub servers_version: u32,
    pub minecraft_dir: String,
    pub root_dir: String,
    pub java_path: String,
    pub show_snapshots: bool,
    pub close_action: String,
    pub background_image: String,
    pub bg_blur: f64,
    pub bg_dim: f64,
    pub skin_path: String,
    pub skin_variant: String,
    pub ms_client_id: String,
    pub ms_account: Option<MsAccount>,
    pub total_playtime_s: u64,
    pub total_launches: u64,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

impl Default for Config {
    fn default() -> Self {
        let mc = default_minecraft_dir().to_string_lossy().into_owned();
        let mut profiles = IndexMap::new();
        profiles.insert(DEFAULT_PROFILE_NAME.to_string(), Profile::default());
        Self {
            theme: "dark".into(),
            username: "Steve".into(),
            active_profile: String::new(),
            selected_profile: DEFAULT_PROFILE_NAME.into(),
            profiles,
            servers: default_servers(),
            servers_version: SERVERS_VERSION,
            minecraft_dir: String::new(),
            root_dir: mc,
            java_path: String::new(),
            show_snapshots: false,
            close_action: "keep".into(),
            background_image: String::new(),
            bg_blur: 0.0,
            bg_dim: 1.0,
            skin_path: String::new(),
            skin_variant: "classic".into(),
            ms_client_id: String::new(),
            ms_account: None,
            total_playtime_s: 0,
            total_launches: 0,
            extra: Map::new(),
        }
    }
}

pub fn home() -> PathBuf {
    dirs::home_dir().unwrap_or_else(|| PathBuf::from("."))
}

pub fn default_minecraft_dir() -> PathBuf {
    home().join(".astrolauncher")
}

/// Mismas rutas que la versión 4.x en cada sistema.
pub fn config_dir() -> PathBuf {
    if let Some(dir) = std::env::var_os("ASTROLAUNCHER_CONFIG_DIR") {
        return PathBuf::from(dir);
    }
    if cfg!(target_os = "windows") {
        dirs::config_dir().unwrap_or_else(home).join("astrolauncher")
    } else if cfg!(target_os = "macos") {
        home().join("Library/Application Support/astrolauncher")
    } else {
        home().join(".config/astrolauncher")
    }
}

fn config_file() -> PathBuf {
    config_dir().join("config.json")
}

impl Config {
    pub fn load() -> Self {
        let legacy = home().join(".config/astrolauncher/config.json");
        for path in [config_file(), legacy] {
            let Ok(text) = std::fs::read_to_string(&path) else { continue };
            match serde_json::from_str::<Value>(&text) {
                Ok(Value::Object(map)) => return Self::from_map(map),
                _ => {
                    // No se pisa nunca un archivo ilegible: se conserva para poder recuperarlo.
                    let _ = std::fs::copy(&path, path.with_extension("json.corrupto"));
                }
            }
        }
        Self::from_map(Map::new())
    }

    /// Aplica los valores guardados uno a uno: un campo inválido no descarta el resto.
    pub fn from_map(map: Map<String, Value>) -> Self {
        let mut cfg = match serde_json::from_value::<Config>(Value::Object(map.clone())) {
            Ok(cfg) => cfg,
            Err(_) => {
                let mut good = Map::new();
                for (key, value) in map {
                    let previous = good.insert(key.clone(), value);
                    if serde_json::from_value::<Config>(Value::Object(good.clone())).is_err() {
                        match previous {
                            Some(p) => good.insert(key, p),
                            None => good.shift_remove(&key),
                        };
                    }
                }
                serde_json::from_value(Value::Object(good)).unwrap_or_default()
            }
        };
        cfg.normalize();
        cfg
    }

    fn normalize(&mut self) {
        if self.profiles.is_empty() {
            self.profiles.insert(DEFAULT_PROFILE_NAME.into(), Profile::default());
        }
        if self.active_profile.is_empty() {
            self.active_profile = self.selected_profile.clone();
        }
        if !self.profiles.contains_key(&self.active_profile) {
            self.active_profile = self.profiles.keys().next().cloned().unwrap_or_default();
        }
        if self.minecraft_dir.trim().is_empty() {
            self.minecraft_dir = if self.root_dir.trim().is_empty() {
                default_minecraft_dir().to_string_lossy().into_owned()
            } else {
                self.root_dir.clone()
            };
        }
        for p in self.profiles.values_mut() {
            if p.playtime_seconds == 0 {
                p.playtime_seconds = p.extra.get("playtime_s").and_then(Value::as_u64).unwrap_or(0);
            }
            p.extra.shift_remove("playtime_s");
            if p.width == 0 {
                p.width = 1280;
            }
            if p.height == 0 {
                p.height = 720;
            }
            p.ram_gb = p.ram_gb.clamp(1, 128);
            // La 4.x siempre aplicaba G1 aunque el perfil dijera "Ninguno".
            p.jvm_preset = match p.jvm_preset.as_str() {
                "none" => "none",
                "aikar" | "Aikar (servidores / modpacks)" => "aikar",
                _ => "g1",
            }
            .into();
        }
        // La 4.x guardaba la ruta de su propio fondo.jpg; ahora vacío = fondo incluido.
        let bg = Path::new(&self.background_image);
        let builtin = bg
            .file_name()
            .map(|n| matches!(n.to_string_lossy().to_lowercase().as_str(), "fondo.jpg" | "astrolc.png"))
            .unwrap_or(true);
        if builtin || !bg.is_file() {
            self.background_image.clear();
        }
        self.bg_blur = self.bg_blur.clamp(0.0, 20.0);
        self.bg_dim = self.bg_dim.clamp(0.3, 1.0);
        if !matches!(self.theme.as_str(), "dark" | "light") {
            self.theme = "dark".into();
        }
        if !matches!(self.close_action.as_str(), "keep" | "minimize" | "close") {
            self.close_action = "keep".into();
        }
        if self.skin_variant != "slim" {
            self.skin_variant = "classic".into();
        }
        if self.servers_version < SERVERS_VERSION {
            for srv in default_servers() {
                if !self.servers.iter().any(|s| s.address.eq_ignore_ascii_case(&srv.address)) {
                    self.servers.push(srv);
                }
            }
            self.servers_version = SERVERS_VERSION;
        }
    }

    pub fn save(&mut self) -> Result<()> {
        self.selected_profile = self.active_profile.clone();
        self.root_dir = self.minecraft_dir.clone();
        let file = config_file();
        std::fs::create_dir_all(config_dir()).context("No se pudo crear la carpeta de configuración")?;
        let tmp = file.with_extension("json.tmp");
        write_private(&tmp, serde_json::to_string_pretty(self)?.as_bytes())
            .context("No se pudo guardar la configuración")?;
        std::fs::rename(&tmp, &file).context("No se pudo guardar la configuración")?;
        Ok(())
    }

    pub fn active(&self) -> &Profile {
        &self.profiles[&self.active_profile]
    }

    pub fn mc_dir(&self) -> PathBuf {
        PathBuf::from(&self.minecraft_dir)
    }

    pub fn instance_dir(&self, profile: &str) -> PathBuf {
        self.mc_dir().join("instances").join(safe_name(profile))
    }
}

/// El archivo contiene tokens de sesión: solo debe poder leerlo su dueño.
fn write_private(path: &Path, data: &[u8]) -> std::io::Result<()> {
    use std::io::Write;
    let mut opts = std::fs::OpenOptions::new();
    opts.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(path)?;
    f.write_all(data)?;
    f.sync_all()
}

/// Nombre de carpeta de un perfil (idéntico al de la 4.x para reutilizar las instancias).
pub fn safe_name(s: &str) -> String {
    let mut out = String::new();
    let mut gap = false;
    for c in s.chars() {
        if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') {
            out.push(c);
            gap = false;
        } else if !gap {
            out.push('_');
            gap = true;
        }
    }
    let out = out.trim_matches('_');
    if out.is_empty() || out.chars().all(|c| c == '.') {
        "perfil".into()
    } else {
        out.to_string()
    }
}

pub fn default_servers() -> Vec<Server> {
    const LIST: &[(&str, &str, &str, bool)] = &[
        ("2b2t", "2b2t.org", "Anarquía", true),
        ("Minewind", "mcbs.minewind.net", "Anarquía", true),
        ("8b8t", "8b8t.me", "Anarquía", false),
        ("3b9t", "play.3b9t.com", "Anarquía", false),
        ("6b6t", "join.6b6t.org", "Anarquía", false),
        ("Nova Anarchy", "nova-anarchy.net", "Anarquía", false),
        ("LBLT", "lblt.xyz", "Anarquía", false),
        ("Anarchy.ae", "anarchy.ae", "Anarquía", false),
        ("VolcanWare Anarchy", "play.volcanware.xyz", "Anarquía", false),
        ("Constantiam", "constantiam.net", "Anarquía", false),
        ("9b9t", "9b9t.com", "Anarquía", false),
        ("Hypixel", "mc.hypixel.net", "Minijuegos", true),
        ("CubeCraft", "play.cubecraft.net", "Minijuegos", false),
        ("PikaNetwork", "play.pika-network.net", "Minijuegos", false),
        ("JartexNetwork", "play.jartexnetwork.com", "Minijuegos", false),
        ("Minehut", "minehut.com", "Minijuegos", false),
        ("LoyisaCraft", "play.loyisa.cn", "Minijuegos", false),
        ("Minemen Club", "minemen.club", "PvP", false),
        ("Hoplite", "hoplite.gg", "PvP", false),
        ("Bridger Land", "bridger.land", "PvP", false),
        ("DonutSMP", "donutsmp.net", "SMP", true),
        ("Wynncraft", "play.wynncraft.com", "MMORPG", true),
        ("Mineberry", "go.mineberry.org", "SMP", false),
        ("ManaCube", "play.manacube.com", "SMP", false),
        ("Complex Gaming", "hub.mc-complex.com", "SMP", false),
        ("Purple Prison", "purpleprison.net", "SMP", false),
        ("Mineplex (legacy)", "mineplex.com", "Clásicos", false),
    ];
    LIST.iter()
        .map(|(n, a, c, f)| Server {
            name: n.to_string(),
            address: a.to_string(),
            category: c.to_string(),
            favorite: *f,
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn load(v: Value) -> Config {
        Config::from_map(v.as_object().unwrap().clone())
    }

    #[test]
    fn migrates_a_4x_config() {
        let cfg = load(json!({
            "selected_profile": "Mods", "root_dir": "/juegos/mc", "username": "Alex",
            "mode": "offline",
            "profiles": {
                "Principal": {"version": "1.8.9", "loader": "Vanilla", "width": 0, "height": 0},
                "Mods": {"version": "1.20.1", "loader": "Forge", "playtime_s": 90, "jvm_preset": "Ninguno"}
            },
            "servers": [{"name": "Mío", "address": "2B2T.org"}], "servers_version": 1,
            "background_image": "/opt/astro/fondo.jpg"
        }));
        assert_eq!(cfg.active_profile, "Mods");
        assert_eq!(cfg.minecraft_dir, "/juegos/mc");
        assert_eq!(cfg.active().loader, Loader::Forge);
        assert_eq!(cfg.active().playtime_seconds, 90);
        assert_eq!(cfg.active().jvm_preset, "g1");
        assert_eq!(cfg.profiles["Principal"].width, 1280);
        assert_eq!(cfg.servers[0].category, "Otros");
        // El servidor ya existente no se duplica aunque cambien las mayúsculas.
        assert_eq!(cfg.servers.len(), default_servers().len());
        assert!(cfg.background_image.is_empty());
        // Los campos desconocidos se conservan al guardar.
        assert_eq!(cfg.extra["mode"], "offline");
    }

    #[test]
    fn one_bad_field_does_not_lose_the_profiles() {
        let cfg = load(json!({
            "profiles": {"Hardcore": {"version": "1.21"}},
            "active_profile": "Hardcore", "bg_blur": "mucho", "show_snapshots": 7
        }));
        assert_eq!(cfg.active_profile, "Hardcore");
        assert_eq!(cfg.active().version, "1.21");
        assert_eq!(cfg.bg_blur, 0.0);
    }

    #[test]
    fn folder_names_match_4x_and_cannot_escape() {
        assert_eq!(safe_name("Mi perfil (2)"), "Mi_perfil_2");
        assert_eq!(safe_name("ñ"), "perfil");
        assert_eq!(safe_name(".."), "perfil");
        assert_eq!(safe_name("../../etc"), ".._.._etc");
    }
}
