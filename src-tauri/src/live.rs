//! Prueba real contra los servidores de Mojang y de los loaders: instala y abre el juego.
//!
//! No corre con `cargo test` porque descarga cientos de MB. Uso:
//! `LIVE="Fabric 1.21.4" LIVE_DIR=/ruta cargo test live -- --ignored --nocapture`
use crate::{config::{Loader, Profile}, install, launch, loaders, net, skins};
use std::{path::PathBuf, process::Stdio, time::Duration};

#[tokio::test(flavor = "multi_thread")]
#[ignore = "descarga y abre Minecraft"]
async fn install_and_launch() {
    let spec = std::env::var("LIVE").expect("LIVE=\"Loader versión\"");
    let (loader, mc) = spec.split_once(' ').unwrap();
    let loader: Loader = serde_json::from_value(loader.into()).unwrap();
    let base = PathBuf::from(std::env::var("LIVE_DIR").unwrap());
    let (root, game) = (base.join("mc"), base.join("instances").join(spec.replace(' ', "-")));
    let task = net::Task::silent(net::client());

    let started = std::time::Instant::now();
    let id = loaders::ensure_loader(&task, &root, loader, mc, "", None, false).await.unwrap();
    let ready = install::ensure(&task, &root, &id, false).await.unwrap();
    println!("[{spec}] instalado {id} en {:?}, java {:?}", started.elapsed(), ready.java);

    launch::prepare_instance(&game, loader).unwrap();
    launch::extract_natives(&ready.version, &root).unwrap();
    let player = launch::Player {
        name: "Astro".into(), uuid: skins::offline_uuid("Astro", false), token: "0".into(), online: false,
    };
    let profile = Profile { version: mc.into(), loader, ram_gb: 2, ..Default::default() };
    let target = launch::Target { server: None, world: None };
    let args = launch::arguments(&ready.version, &root, &game, &profile, &player, &target).unwrap();
    let log = std::fs::File::create(base.join(format!("{}.log", spec.replace(' ', "-")))).unwrap();
    let mut child = launch::command(ready.java.unwrap_or_else(|| "java".into()))
        .args(args).current_dir(&game).stdin(Stdio::null())
        .stdout(log.try_clone().unwrap()).stderr(log).spawn().unwrap();
    let secs = std::env::var("LIVE_SECS").ok().and_then(|s| s.parse().ok()).unwrap_or(60);
    let early = tokio::time::timeout(Duration::from_secs(secs), child.wait()).await;
    if let Ok(status) = early {
        panic!("[{spec}] el juego se cerró antes de tiempo: {status:?}");
    }
    let text = std::fs::read_to_string(base.join(format!("{}.log", spec.replace(' ', "-")))).unwrap_or_default();
    let problems = launch::diagnose(&text);
    println!("[{spec}] sigue abierto tras {secs} s");
    if let Ok(shot) = std::env::var("LIVE_SHOT") {
        let _ = std::process::Command::new("import").args(["-window", "root", &shot]).status();
    }
    child.kill().await.unwrap();
    // Seguir abierto no basta: el juego puede estar mostrando una ventana de error.
    assert!(problems.is_empty(), "[{spec}] {problems:?}");
}

#[tokio::test(flavor = "multi_thread")]
#[ignore = "descarga contenido de Modrinth"]
async fn modrinth() {
    use crate::content::{self, Kind};
    let base = tempfile::tempdir().unwrap();
    let (http, mods) = (net::client(), base.path().join("mods"));
    let query = content::Query {
        text: "mod menu".into(), kind: Kind::Mod, version: "1.21.4".into(), loader: Loader::Fabric,
        sort: "relevance".into(), offset: 0,
    };
    let found = content::search(&http, &query).await.unwrap();
    println!("búsqueda: {}", found.to_string().chars().take(200).collect::<String>());

    let report = content::install(&http, "modmenu", Kind::Mod, Loader::Fabric, "1.21.4", &mods).await.unwrap();
    println!("instalado: {report:?}");
    assert!(report.installed.len() > 1, "Mod Menu arrastra dependencias");
    assert_eq!(content::identify(&http, &mods).await.unwrap().len(), content::list(&mods, Kind::Mod).len());
    println!("actualizados: {:?}", content::update_all(&http, &mods, Loader::Fabric, "1.21.4").await.unwrap());

    let file = content::download_mrpack(&http, "fabulously-optimized", base.path()).await.unwrap();
    let instance = base.path().join("pack");
    let task = net::Task::silent(http);
    let p = content::install_mrpack(&task, &file, &instance).await.unwrap();
    println!("modpack: {} {:?} {}, {} mods", p.version, p.loader, p.loader_version,
        content::list(&instance.join("mods"), Kind::Mod).len());
}
