//! Integración con el sistema: memoria, Java, carpetas y acceso directo.
use anyhow::{bail, Context, Result};
use std::path::{Path, PathBuf};

pub fn total_ram_gb() -> u32 {
    let mut s = sysinfo::System::new();
    s.refresh_memory();
    ((s.total_memory() as f64 / (1u64 << 30) as f64).round() as u32).max(2)
}

pub async fn java_info(path: &str) -> Result<String> {
    let program = if path.trim().is_empty() { "java" } else { path.trim() };
    let run = crate::launch::command(program).arg("-version").kill_on_drop(true).output();
    let out = tokio::time::timeout(std::time::Duration::from_secs(15), run)
        .await
        .context("Java no respondió")?
        .context("No se encontró Java en esa ruta")?;
    let text = format!("{}{}", String::from_utf8_lossy(&out.stderr), String::from_utf8_lossy(&out.stdout));
    let line = text.lines().find(|l| l.contains("version"));
    line.map(str::to_string).context("Ese archivo no parece un ejecutable de Java")
}

/// Ejecutable visible para el usuario: la propia AppImage o el programa instalado.
fn launcher_path() -> Result<PathBuf> {
    match std::env::var_os("APPIMAGE") {
        Some(p) => Ok(PathBuf::from(p)),
        None => Ok(std::env::current_exe()?),
    }
}

pub fn create_shortcut() -> Result<String> {
    let exe = launcher_path()?;
    let desktop = dirs::desktop_dir().context("No se encontró la carpeta Escritorio")?;
    #[cfg(target_os = "linux")]
    {
        let icon = crate::config::config_dir().join("astrolauncher.png");
        std::fs::create_dir_all(crate::config::config_dir())?;
        std::fs::write(&icon, include_bytes!("../icons/128x128@2x.png"))?;
        let exec = exe.display().to_string().replace('\\', "\\\\").replace('"', "\\\"");
        let entry = format!(
            "[Desktop Entry]\nType=Application\nName=AstroLauncher\nComment=Launcher de Minecraft\n\
             Exec=\"{exec}\"\nIcon={}\nTerminal=false\nCategories=Game;\n",
            icon.display()
        );
        let apps = dirs::data_dir().context("No se encontró la carpeta de aplicaciones")?.join("applications");
        std::fs::create_dir_all(&apps)?;
        let mut targets = vec![apps.join("astrolauncher.desktop")];
        if desktop.is_dir() {
            targets.push(desktop.join("AstroLauncher.desktop"));
        }
        for t in targets {
            use std::os::unix::fs::PermissionsExt;
            std::fs::write(&t, &entry)?;
            std::fs::set_permissions(&t, std::fs::Permissions::from_mode(0o755))?;
        }
    }
    #[cfg(windows)]
    {
        // Las rutas viajan como variables de entorno: nunca se interpretan como código.
        let script = "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:ASTRO_LNK);\
                      $s.TargetPath=$env:ASTRO_EXE;$s.Save()";
        use std::os::windows::process::CommandExt;
        let ok = std::process::Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .env("ASTRO_LNK", desktop.join("AstroLauncher.lnk"))
            .env("ASTRO_EXE", &exe)
            .creation_flags(0x0800_0000)
            .status()?
            .success();
        if !ok {
            bail!("Windows no pudo crear el acceso directo");
        }
    }
    #[cfg(target_os = "macos")]
    {
        let app = exe.ancestors().find(|p| p.extension().is_some_and(|e| e == "app")).unwrap_or(&exe);
        let link = desktop.join("AstroLauncher");
        if link.symlink_metadata().is_ok() {
            bail!("Ya existe un acceso directo en el Escritorio");
        }
        std::os::unix::fs::symlink(app, link)?;
    }
    Ok("Acceso directo creado en el Escritorio".into())
}

/// Últimos bytes de un registro, sin cargar archivos enormes en la interfaz.
pub fn read_tail(path: &Path, max: u64) -> Result<String> {
    use std::io::{Read, Seek, SeekFrom};
    let mut f = std::fs::File::open(path).context("No se pudo abrir el registro")?;
    let len = f.metadata()?.len();
    if len > max {
        f.seek(SeekFrom::Start(len - max))?;
    }
    let mut buf = vec![];
    f.take(max).read_to_end(&mut buf)?;
    if buf.is_empty() {
        bail!("El registro está vacío");
    }
    Ok(String::from_utf8_lossy(&buf).into_owned())
}
