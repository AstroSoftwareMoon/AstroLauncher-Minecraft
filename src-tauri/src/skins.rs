//! Skins: descarga, validación e inyección como paquete de recursos para jugar sin cuenta.
use crate::config::{config_dir, safe_name, Config};
use crate::net::get_bytes;
use crate::version::release_numbers;
use anyhow::{bail, Context, Result};
use image::{imageops, Rgba, RgbaImage};
use md5::{Digest, Md5};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

const PACK: &str = "AstroSkinPack";
const DEFAULT_SKINS: [&str; 9] = ["steve", "alex", "ari", "efe", "kai", "makena", "noor", "sunny", "zuri"];

pub fn skins_dir() -> PathBuf {
    config_dir().join("skins")
}

pub fn valid_username(name: &str) -> bool {
    (3..=16).contains(&name.len()) && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
}

/// Comprueba que un PNG tiene proporciones de skin y lo devuelve decodificado.
pub fn parse(data: &[u8]) -> Result<RgbaImage> {
    let img = image::load_from_memory_with_format(data, image::ImageFormat::Png)
        .context("El archivo no es un PNG válido")?
        .to_rgba8();
    let (w, h) = img.dimensions();
    if w < 64 || w % 64 != 0 || w > 1024 || (h != w && h * 2 != w) {
        bail!("Una skin debe medir 64×64 o 64×32 píxeles; esta mide {w}×{h}");
    }
    Ok(img)
}

pub async fn download(http: &reqwest::Client, name: &str) -> Result<PathBuf> {
    if !valid_username(name) {
        bail!("«{name}» no es un nombre de Minecraft válido");
    }
    let mut last = None;
    for host in ["https://mc-heads.net/skin", "https://minotar.net/skin"] {
        match get_bytes(http, &format!("{host}/{name}")).await.and_then(|b| parse(&b).map(|_| b)) {
            Ok(bytes) => {
                std::fs::create_dir_all(skins_dir())?;
                let path = skins_dir().join(format!("{}.png", safe_name(name)));
                std::fs::write(&path, bytes)?;
                return Ok(path);
            }
            Err(e) => last = Some(e),
        }
    }
    Err(last.unwrap().context(format!("No se pudo obtener la skin de {name}")))
}

/// Skin activa: la elegida por el usuario o la guardada con su nombre.
pub fn current(cfg: &Config) -> Option<PathBuf> {
    let chosen = PathBuf::from(&cfg.skin_path);
    if !cfg.skin_path.is_empty() && chosen.is_file() {
        return Some(chosen);
    }
    Some(skins_dir().join(format!("{}.png", safe_name(&cfg.username)))).filter(|p| p.is_file())
}

/// Convierte el formato antiguo de 64×32 al actual reutilizando brazo y pierna derechos.
pub fn to_modern(img: &RgbaImage) -> RgbaImage {
    let img = if img.width() == 64 {
        img.clone()
    } else {
        imageops::resize(img, 64, 64 * img.height() / img.width(), imageops::FilterType::Nearest)
    };
    if img.height() == 64 {
        return img;
    }
    let mut out = RgbaImage::from_pixel(64, 64, Rgba([0; 4]));
    imageops::replace(&mut out, &img, 0, 0);
    // Cada cara se refleja en horizontal; las caras interior y exterior se intercambian.
    for (sx, dx, dy) in [(0u32, 16u32, 48u32), (40, 32, 48)] {
        for (fx, fy, w, h, tx) in [
            (4, 0, 4, 4, 4), (8, 0, 4, 4, 8),
            (0, 4, 4, 12, 8), (4, 4, 4, 12, 4), (8, 4, 4, 12, 0), (12, 4, 4, 12, 12),
        ] {
            let face = imageops::crop_imm(&img, sx + fx, 16 + fy, w, h).to_image();
            let face = imageops::flip_horizontal(&face);
            imageops::replace(&mut out, &face, (dx + tx) as i64, (dy + fy) as i64);
        }
    }
    out
}

fn png(img: &RgbaImage) -> Result<Vec<u8>> {
    let mut out = std::io::Cursor::new(vec![]);
    img.write_to(&mut out, image::ImageFormat::Png)?;
    Ok(out.into_inner())
}

/// Número de formato de paquete de recursos de cada versión.
fn pack_format(mc: &str) -> u32 {
    let Some((a, b, c)) = release_numbers(mc) else { return 34 };
    if a > 1 {
        return 84;
    }
    match (b, c) {
        (0..=8, _) => 1,
        (9 | 10, _) => 2,
        (11 | 12, _) => 3,
        (13 | 14, _) => 4,
        (15, _) | (16, 0..=1) => 5,
        (16, _) => 6,
        (17, _) => 7,
        (18, _) => 8,
        (19, 0..=2) => 9,
        (19, 3) => 12,
        (19, _) => 13,
        (20, 0..=1) => 15,
        (20, 2) => 18,
        (20, 3..=4) => 22,
        (20, _) => 32,
        (21, 0..=1) => 34,
        (21, 2..=3) => 42,
        (21, 4) => 46,
        (21, 5) => 55,
        (21, 6) => 63,
        (21, 7..=8) => 64,
        (21, 9..=10) => 69,
        _ => 75,
    }
}

fn pack_meta(format: u32, user: &str) -> Value {
    let mut pack = json!({
        "pack_format": format,
        "description": format!("Skin de {user} (AstroLauncher)"),
    });
    if format >= 65 {
        pack["min_format"] = json!(format);
        pack["max_format"] = json!(9999);
    } else if format >= 18 {
        pack["supported_formats"] = json!({ "min_inclusive": 16, "max_inclusive": 9999 });
    }
    json!({ "pack": pack })
}

pub fn remove_pack(game_dir: &Path) {
    let _ = std::fs::remove_dir_all(game_dir.join("resourcepacks").join(PACK));
}

/// Hace que la skin se vea dentro del juego sin cuenta sustituyendo las skins por defecto.
pub fn inject(user: &str, skin: &Path, mc: &str, game_dir: &Path) -> Result<()> {
    let original = parse(&std::fs::read(skin)?)?;
    let modern = to_modern(&original);
    let modern_png = png(&modern)?;
    let numbers = release_numbers(mc);
    let format = pack_format(mc);

    remove_pack(game_dir);
    let pack = game_dir.join("resourcepacks").join(PACK);
    let entity = pack.join("assets/minecraft/textures/entity");
    // Desde la 1.19.3 el juego elige entre nueve skins, cada una con brazos anchos o finos.
    if numbers.map_or(true, |n| n >= (1, 19, 3)) {
        for model in ["wide", "slim"] {
            let dir = entity.join("player").join(model);
            std::fs::create_dir_all(&dir)?;
            for name in DEFAULT_SKINS {
                std::fs::write(dir.join(format!("{name}.png")), &modern_png)?;
            }
        }
    } else {
        std::fs::create_dir_all(&entity)?;
        // Hasta la 1.7 la textura del jugador medía 64×32.
        let steve = if numbers.is_some_and(|n| n < (1, 8, 0)) {
            png(&imageops::crop_imm(&modern, 0, 0, 64, 32).to_image())?
        } else {
            modern_png.clone()
        };
        std::fs::write(entity.join("steve.png"), steve)?;
        std::fs::write(entity.join("alex.png"), &modern_png)?;
    }
    std::fs::write(pack.join("pack.mcmeta"), serde_json::to_vec_pretty(&pack_meta(format, user))?)?;
    let mut icon = imageops::crop_imm(&modern, 8, 8, 8, 8).to_image();
    imageops::overlay(&mut icon, &imageops::crop_imm(&modern, 40, 8, 8, 8).to_image(), 0, 0);
    std::fs::write(pack.join("pack.png"), png(&imageops::resize(&icon, 64, 64, imageops::FilterType::Nearest))?)?;

    let options = game_dir.join("options.txt");
    let text = std::fs::read(&options).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    std::fs::write(options, enable_pack(&text, format))?;
    Ok(())
}

/// Activa el paquete en `options.txt` respetando los demás ajustes del jugador.
fn enable_pack(options: &str, format: u32) -> String {
    let entry = if format <= 3 { PACK.to_string() } else { format!("file/{PACK}") };
    let edit = |raw: Option<&str>, base: &[&str], add: bool| {
        let mut list: Vec<String> = raw
            .and_then(|r| serde_json::from_str(r.trim()).ok())
            .unwrap_or_default();
        list.retain(|x| x != PACK && x != &format!("file/{PACK}"));
        for b in base.iter().rev() {
            if !list.iter().any(|x| x == b) {
                list.insert(0, b.to_string());
            }
        }
        if add {
            list.push(entry.clone());
        }
        serde_json::to_string(&list).unwrap()
    };
    // Antes de la 1.13 el juego no lista "vanilla" como paquete.
    let base: &[&str] = if format <= 3 { &[] } else { &["vanilla"] };
    let mut out = vec![];
    let mut done = false;
    for line in options.lines() {
        if let Some(v) = line.strip_prefix("resourcePacks:") {
            out.push(format!("resourcePacks:{}", edit(Some(v), base, true)));
            done = true;
        } else if let Some(v) = line.strip_prefix("incompatibleResourcePacks:") {
            out.push(format!("incompatibleResourcePacks:{}", edit(Some(v), &[], false)));
        } else {
            out.push(line.to_string());
        }
    }
    if !done {
        out.push(format!("resourcePacks:{}", edit(None, base, true)));
    }
    out.join("\n") + "\n"
}

/// UUID sin conexión cuyo hash hace que Minecraft elija los brazos deseados.
pub fn offline_uuid(name: &str, slim: bool) -> String {
    let make = |seed: String| {
        let mut b: [u8; 16] = Md5::digest(seed.as_bytes()).into();
        b[6] = (b[6] & 0x0F) | 0x30;
        b[8] = (b[8] & 0x3F) | 0x80;
        uuid::Uuid::from_bytes(b)
    };
    let first = make(format!("OfflinePlayer:{name}"));
    for salt in 0..128 {
        let u = if salt == 0 { first } else { make(format!("OfflinePlayer:{name}:{salt}")) };
        let (hi, lo) = u.as_u64_pair();
        let x = hi ^ lo;
        let hash = ((x >> 32) as u32 ^ x as u32) as i32;
        if (hash & 1 == 1) == slim && (hash.rem_euclid(18) < 9) == slim {
            return u.to_string();
        }
    }
    first.to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn offline_uuids_match_4x() {
        // Valores generados con offline_uuid_for_variant() de la versión 4.2.3.
        for (name, slim, want) in include!("../tests/uuids.in") {
            assert_eq!(offline_uuid(name, slim), want, "{name} {slim}");
        }
    }

    #[test]
    fn options_keep_other_packs() {
        let out = enable_pack("fov:0.5\nresourcePacks:[\"vanilla\",\"file/Fiel.zip\",\"file/AstroSkinPack\"]\n", 34);
        assert_eq!(out, "fov:0.5\nresourcePacks:[\"vanilla\",\"file/Fiel.zip\",\"file/AstroSkinPack\"]\n");
        assert_eq!(enable_pack("", 3), "resourcePacks:[\"AstroSkinPack\"]\n");
    }

    #[test]
    fn injects_the_right_files_for_each_version() {
        let tmp = tempfile::tempdir().unwrap();
        let skin = tmp.path().join("s.png");
        std::fs::write(&skin, png(&RgbaImage::from_pixel(64, 32, Rgba([9, 9, 9, 255]))).unwrap()).unwrap();
        let entity = tmp.path().join("resourcepacks/AstroSkinPack/assets/minecraft/textures/entity");
        let size = |p: &str| image::image_dimensions(entity.join(p)).ok();
        inject("Alex", &skin, "1.21.4", tmp.path()).unwrap();
        assert_eq!(size("player/slim/zuri.png"), Some((64, 64)));
        assert!(size("steve.png").is_none());
        // La 4.x confundía 1.12.2 con 1.1 y le daba una textura antigua.
        inject("Alex", &skin, "1.12.2", tmp.path()).unwrap();
        assert_eq!(size("steve.png"), Some((64, 64)));
        assert!(size("player/slim/zuri.png").is_none());
        inject("Alex", &skin, "1.7.10", tmp.path()).unwrap();
        assert_eq!(size("steve.png"), Some((64, 32)));
    }

    #[test]
    fn rejects_images_that_are_not_skins() {
        assert!(parse(b"no").is_err());
        assert!(parse(&png(&RgbaImage::new(100, 100)).unwrap()).is_err());
        assert!(parse(&png(&RgbaImage::new(128, 64)).unwrap()).is_ok());
        assert!(valid_username("Alex_99") && !valid_username("a b") && !valid_username("ab"));
    }
}
