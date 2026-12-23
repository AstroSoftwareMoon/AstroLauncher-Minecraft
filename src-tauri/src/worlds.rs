//! Mundos y copias de seguridad.
use crate::net::join_inside;
use anyhow::{bail, Context, Result};
use base64::Engine;
use flate2::read::GzDecoder;
use serde::{Deserialize, Serialize};
use std::fs::File;
use std::io::{BufReader, Read, Write};
use std::path::{Path, PathBuf};
use zip::write::SimpleFileOptions;

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct World {
    pub folder: String,
    pub name: String,
    pub icon: Option<String>,
    pub last_played: i64,
    pub mode: &'static str,
    pub version: Option<String>,
    pub size: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct Backup {
    pub file: String,
    pub world: String,
    pub created: i64,
    pub size: u64,
}

#[derive(Deserialize)]
struct LevelFile {
    #[serde(rename = "Data")]
    data: LevelData,
}
#[derive(Deserialize, Default)]
#[serde(rename_all = "PascalCase", default)]
struct LevelData {
    level_name: Option<String>,
    last_played: i64,
    game_type: i32,
    #[serde(rename = "hardcore")]
    hardcore: i8,
    version: Option<LevelVersion>,
}
#[derive(Deserialize)]
#[serde(rename_all = "PascalCase")]
struct LevelVersion {
    name: String,
}

fn read_level(dir: &Path) -> Option<LevelData> {
    let mut raw = vec![];
    GzDecoder::new(File::open(dir.join("level.dat")).ok()?).take(16 << 20).read_to_end(&mut raw).ok()?;
    fastnbt::from_bytes::<LevelFile>(&raw).ok().map(|l| l.data)
}

pub fn list(saves: &Path) -> Vec<World> {
    let mut out: Vec<World> = std::fs::read_dir(saves)
        .into_iter()
        .flatten()
        .flatten()
        .filter(|e| e.path().join("level.dat").is_file())
        .filter_map(|e| {
            let dir = e.path();
            let folder = e.file_name().into_string().ok()?;
            let level = read_level(&dir).unwrap_or_default();
            let icon = std::fs::read(dir.join("icon.png")).ok().filter(|b| b.len() < 1 << 20).map(|b| {
                format!("data:image/png;base64,{}", base64::engine::general_purpose::STANDARD.encode(b))
            });
            Some(World {
                name: level.level_name.filter(|n| !n.is_empty()).unwrap_or_else(|| folder.clone()),
                icon,
                last_played: level.last_played,
                mode: match (level.hardcore, level.game_type) {
                    (1, _) => "Extremo",
                    (_, 1) => "Creativo",
                    (_, 2) => "Aventura",
                    (_, 3) => "Espectador",
                    _ => "Supervivencia",
                },
                version: level.version.map(|v| v.name),
                size: crate::install::dir_size(&dir),
                folder,
            })
        })
        .collect();
    out.sort_by_key(|w| std::cmp::Reverse(w.last_played));
    out
}

pub fn backups(dir: &Path) -> Vec<Backup> {
    let mut out: Vec<Backup> = std::fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| {
            let file = e.file_name().into_string().ok()?;
            let stem = file.strip_suffix(".zip")?;
            let world = stem.rsplit_once("__").map_or(stem, |(w, _)| w).to_string();
            let meta = e.metadata().ok()?;
            let created = meta.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()?.as_millis();
            Some(Backup { world, created: created as i64, size: meta.len(), file })
        })
        .collect();
    out.sort_by_key(|b| std::cmp::Reverse(b.created));
    out
}

/// Comprime `src` en `dest`. `skip` excluye carpetas del primer nivel.
pub fn zip_dir(src: &Path, dest: &Path, prefix: &str, skip: &[&str]) -> Result<()> {
    let mut tmp = dest.as_os_str().to_owned();
    tmp.push(".part");
    let tmp = PathBuf::from(tmp);
    let write = || -> Result<()> {
        let mut zip = zip::ZipWriter::new(File::create(&tmp).context("No se pudo crear el archivo ZIP")?);
        let walk = walkdir::WalkDir::new(src).into_iter().filter_entry(|e| {
            !(e.depth() == 1 && skip.contains(&e.file_name().to_string_lossy().as_ref())) && e.path() != tmp
        });
        for entry in walk {
            let entry = entry?;
            if !entry.file_type().is_file() || entry.file_name() == "session.lock" || entry.path() == dest {
                continue;
            }
            let rel = entry.path().strip_prefix(src)?.to_string_lossy().replace('\\', "/");
            let name = if prefix.is_empty() { rel } else { format!("{prefix}/{rel}") };
            zip.start_file(name, SimpleFileOptions::default().large_file(true))?;
            std::io::copy(&mut BufReader::new(File::open(entry.path())?), &mut zip)?;
        }
        zip.finish()?.flush()?;
        Ok(())
    };
    let res = write().and_then(|()| Ok(std::fs::rename(&tmp, dest)?));
    if res.is_err() {
        let _ = std::fs::remove_file(&tmp);
    }
    res
}

pub fn backup(saves: &Path, world: &str, dir: &Path) -> Result<String> {
    let src = join_inside(saves, world)?;
    if !src.join("level.dat").is_file() {
        bail!("El mundo «{world}» ya no existe");
    }
    std::fs::create_dir_all(dir)?;
    let file = format!("{world}__{}.zip", chrono::Local::now().format("%Y%m%d-%H%M%S"));
    zip_dir(&src, &join_inside(dir, &file)?, world, &[])?;
    Ok(file)
}

/// Extrae primero a una carpeta temporal: si la copia está dañada, el mundo actual no se toca.
pub fn restore(saves: &Path, dir: &Path, file: &str) -> Result<String> {
    let path = join_inside(dir, file)?;
    let mut zip = zip::ZipArchive::new(File::open(&path)?).context("La copia de seguridad está dañada")?;
    std::fs::create_dir_all(saves)?;
    let tmp = tempfile::Builder::new().prefix(".restaurando-").tempdir_in(saves)?;
    for i in 0..zip.len() {
        let mut entry = zip.by_index(i)?;
        if entry.is_dir() {
            continue;
        }
        let dest = join_inside(tmp.path(), entry.name())?;
        std::fs::create_dir_all(dest.parent().unwrap())?;
        std::io::copy(&mut entry, &mut File::create(dest)?).context("La copia de seguridad está dañada")?;
    }
    let (world, source) = if tmp.path().join("level.dat").is_file() {
        let stem = file.trim_end_matches(".zip");
        (stem.rsplit_once("__").map_or(stem, |(w, _)| w).to_string(), tmp.path().to_path_buf())
    } else {
        let folder = std::fs::read_dir(tmp.path())?
            .flatten()
            .find(|e| e.path().join("level.dat").is_file())
            .context("La copia no contiene ningún mundo")?;
        (folder.file_name().to_string_lossy().into_owned(), folder.path())
    };
    let target = join_inside(saves, &world)?;
    let old = saves.join(format!(".anterior-{}", std::process::id()));
    if target.exists() {
        std::fs::rename(&target, &old).context("No se pudo reemplazar el mundo. ¿Está el juego abierto?")?;
    }
    if let Err(e) = std::fs::rename(&source, &target) {
        let _ = std::fs::rename(&old, &target);
        return Err(e).context("No se pudo restaurar el mundo");
    }
    let _ = std::fs::remove_dir_all(old);
    Ok(world)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn backup_and_restore_round_trip() {
        let t = tempfile::tempdir().unwrap();
        let (saves, backups_dir) = (t.path().join("saves"), t.path().join("backups"));
        let w = saves.join("Mi mundo");
        std::fs::create_dir_all(w.join("region")).unwrap();
        std::fs::write(w.join("level.dat"), "v1").unwrap();
        std::fs::write(w.join("region/r.mca"), "chunks").unwrap();
        let file = backup(&saves, "Mi mundo", &backups_dir).unwrap();
        assert_eq!(backups(&backups_dir)[0].world, "Mi mundo");

        std::fs::write(w.join("level.dat"), "v2").unwrap();
        std::fs::write(w.join("nuevo.txt"), "x").unwrap();
        assert_eq!(restore(&saves, &backups_dir, &file).unwrap(), "Mi mundo");
        assert_eq!(std::fs::read_to_string(w.join("level.dat")).unwrap(), "v1");
        assert!(w.join("region/r.mca").is_file() && !w.join("nuevo.txt").exists());
        assert_eq!(std::fs::read_dir(&saves).unwrap().count(), 1);
    }

    #[test]
    fn a_damaged_backup_leaves_the_world_untouched() {
        let t = tempfile::tempdir().unwrap();
        let saves = t.path().join("saves");
        std::fs::create_dir_all(saves.join("w")).unwrap();
        std::fs::write(saves.join("w/level.dat"), "bien").unwrap();
        std::fs::write(t.path().join("w__1.zip"), "basura").unwrap();
        assert!(restore(&saves, t.path(), "w__1.zip").is_err());
        assert!(restore(&saves, t.path(), "../w__1.zip").is_err());
        assert_eq!(std::fs::read_to_string(saves.join("w/level.dat")).unwrap(), "bien");
    }
}
