//! Estado compartido y comandos que usa la interfaz.
use crate::config::{safe_name, Config, Loader, MsAccount, Profile, Server};
use crate::content::{self, Kind};
use crate::launch::{LogLine, LogParser, Player, Target};
use crate::net::{Progress, Stage, Task};
use crate::version::check_id;
use crate::{auth, install, launch, loaders, net, servers, skins, system, worlds};
use anyhow::{anyhow, bail, Context, Result};
use base64::Engine;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_opener::OpenerExt;
use tokio::io::{AsyncBufReadExt, AsyncRead, BufReader};
use tokio_util::sync::CancellationToken;

const RELEASES: &str = "https://github.com/AstroSoftwareMoon/AstroLauncher-Minecraft/releases";
const RELEASES_API: &str = "https://api.github.com/repos/AstroSoftwareMoon/AstroLauncher-Minecraft/releases?per_page=10";

pub struct App {
    cfg: Mutex<Config>,
    http: reqwest::Client,
    job: Mutex<Option<Job>>,
}

#[derive(Clone)]
struct Job {
    cancel: CancellationToken,
    status: Status,
}

#[derive(Debug, Clone, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Status {
    Idle,
    Working { profile: String, progress: Option<Progress> },
    Running { profile: String, version: String, since: i64 },
}

type Res<T> = std::result::Result<T, String>;

fn msg(e: anyhow::Error) -> String {
    format!("{e:#}")
}

impl App {
    pub fn new() -> Self {
        Self { cfg: Mutex::new(Config::load()), http: net::client(), job: Mutex::new(None) }
    }

    fn cfg(&self) -> Config {
        self.cfg.lock().unwrap().clone()
    }

    /// Modifica la configuración y la guarda. Si no se puede guardar, no se aplica.
    fn edit<T>(&self, f: impl FnOnce(&mut Config) -> Result<T>) -> Result<T> {
        let mut guard = self.cfg.lock().unwrap();
        let mut next = guard.clone();
        let out = f(&mut next)?;
        next.save()?;
        *guard = next;
        Ok(out)
    }

    /// Evita tocar archivos mientras se instala o se juega.
    fn require_idle(&self) -> Result<()> {
        match self.job.lock().unwrap().as_ref().map(|j| &j.status) {
            Some(Status::Running { .. }) => bail!("Cierra el juego antes de hacer este cambio"),
            Some(_) => bail!("Espera a que termine la instalación en curso"),
            None => Ok(()),
        }
    }
}

/// Configuración para la interfaz, sin los tokens de la sesión.
fn view(cfg: &Config) -> Value {
    let mut v = serde_json::to_value(cfg).unwrap_or_default();
    v["ms_account"] = match &cfg.ms_account {
        Some(a) if !a.name.is_empty() => json!({ "id": a.id, "name": a.name }),
        _ => Value::Null,
    };
    // Campo de versiones antiguas que también guardaba un token.
    if let Some(map) = v.as_object_mut() {
        map.shift_remove("ms_refresh");
    }
    v["ms_ready"] = auth::client_id(&cfg.ms_client_id).is_some().into();
    v
}

// --------------------------------------------------------- Configuración --

#[tauri::command]
pub fn bootstrap(app: AppHandle, state: State<App>) -> Value {
    let cfg = state.cfg();
    allow_background(&app, &cfg.background_image);
    let status = state.job.lock().unwrap().as_ref().map_or(Status::Idle, |j| j.status.clone());
    json!({
        "config": view(&cfg),
        "status": status,
        "ram": system::total_ram_gb(),
        "version": env!("CARGO_PKG_VERSION"),
        "os": std::env::consts::OS,
    })
}

fn allow_background(app: &AppHandle, path: &str) {
    if !path.is_empty() {
        let _ = app.asset_protocol_scope().allow_file(path);
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Settings {
    theme: Option<String>,
    minecraft_dir: Option<String>,
    java_path: Option<String>,
    show_snapshots: Option<bool>,
    close_action: Option<String>,
    background_image: Option<String>,
    bg_blur: Option<f64>,
    bg_dim: Option<f64>,
    skin_variant: Option<String>,
    ms_client_id: Option<String>,
}

#[tauri::command]
pub fn save_settings(app: AppHandle, state: State<App>, patch: Settings) -> Res<Value> {
    if patch.minecraft_dir.is_some() {
        state.require_idle().map_err(msg)?;
    }
    state
        .edit(|c| {
            macro_rules! set { ($($f:ident),*) => { $(if let Some(v) = patch.$f { c.$f = v; })* } }
            if let Some(d) = &patch.minecraft_dir {
                if !d.trim().is_empty() && !Path::new(d.trim()).is_absolute() {
                    bail!("La carpeta de Minecraft debe ser una ruta completa");
                }
            }
            if let Some(b) = patch.background_image.as_ref().filter(|b| !b.is_empty()) {
                if !image_file(Path::new(b)) {
                    bail!("El fondo debe ser una imagen PNG, JPG o WebP");
                }
            }
            set!(theme, java_path, show_snapshots, close_action, background_image, bg_blur, bg_dim, skin_variant, ms_client_id);
            if let Some(d) = patch.minecraft_dir {
                c.minecraft_dir = d.trim().to_string();
                c.root_dir.clear();
            }
            // Reutiliza la normalización para validar los valores recibidos.
            let Value::Object(map) = serde_json::to_value(&*c)? else { bail!("Configuración no válida") };
            *c = Config::from_map(map);
            allow_background(&app, &c.background_image);
            Ok(view(c))
        })
        .map_err(msg)
}

fn image_file(p: &Path) -> bool {
    p.is_file()
        && p.extension().is_some_and(|e| {
            matches!(e.to_string_lossy().to_lowercase().as_str(), "png" | "jpg" | "jpeg" | "webp" | "bmp")
        })
}

#[tauri::command]
pub fn set_username(state: State<App>, name: String) -> Res<Value> {
    if !skins::valid_username(&name) {
        return Err("Usa entre 3 y 16 letras, números o guiones bajos".into());
    }
    state
        .edit(|c| {
            c.username = name;
            Ok(view(c))
        })
        .map_err(msg)
}

// -------------------------------------------------------------- Perfiles --

fn check_new_name(c: &Config, name: &str, except: Option<&str>) -> Result<String> {
    let name = name.trim();
    if name.is_empty() || name.chars().count() > 40 {
        bail!("El nombre debe tener entre 1 y 40 caracteres");
    }
    // Dos nombres distintos pueden acabar en la misma carpeta ("a b" y "a_b").
    let folder = safe_name(name).to_lowercase();
    if c.profiles.keys().any(|k| Some(k.as_str()) != except && (k == name || safe_name(k).to_lowercase() == folder)) {
        bail!("Ya existe un perfil con un nombre equivalente");
    }
    Ok(name.to_string())
}

fn unique_name(c: &Config, base: &str) -> String {
    let base: String = base.trim().chars().take(34).collect();
    let base = if base.is_empty() { "Modpack".to_string() } else { base };
    (1..)
        .map(|i| if i == 1 { base.clone() } else { format!("{base} ({i})") })
        .find(|n| check_new_name(c, n, None).is_ok() && !c.instance_dir(n).exists())
        .unwrap()
}

fn existing<'a>(c: &'a Config, name: &str) -> Result<&'a Profile> {
    c.profiles.get(name).ok_or_else(|| anyhow!("El perfil «{name}» ya no existe"))
}

#[tauri::command]
pub fn select_profile(state: State<App>, name: String) -> Res<Value> {
    state
        .edit(|c| {
            existing(c, &name)?;
            c.active_profile = name;
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub fn create_profile(state: State<App>, name: String, version: String, loader: Loader) -> Res<Value> {
    state
        .edit(|c| {
            let name = check_new_name(c, &name, None)?;
            check_id(&version)?;
            c.profiles.insert(name.clone(), Profile { version, loader, ..Default::default() });
            c.active_profile = name;
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub fn save_profile(state: State<App>, name: String, profile: Profile, rename: Option<String>) -> Res<Value> {
    state
        .edit(|c| {
            let old = existing(c, &name)?.clone();
            check_id(&profile.version)?;
            shell_words::split(&profile.jvm_args).context("Los argumentos de Java tienen comillas sin cerrar")?;
            shell_words::split(&profile.game_args).context("Los argumentos del juego tienen comillas sin cerrar")?;
            let next = Profile {
                // El tiempo jugado lo lleva el launcher, no el formulario.
                playtime_seconds: old.playtime_seconds,
                last_played: old.last_played.clone(),
                extra: old.extra.clone(),
                width: profile.width.clamp(320, 16384),
                height: profile.height.clamp(240, 16384),
                ram_gb: profile.ram_gb.clamp(1, 128),
                ..profile
            };
            let renamed = rename.filter(|r| r.trim() != name);
            if let Some(new) = renamed {
                state.require_idle()?;
                let new = check_new_name(c, &new, Some(&name))?;
                let (from, to) = (c.instance_dir(&name), c.instance_dir(&new));
                if from != to && from.exists() {
                    if to.exists() && safe_name(&new).to_lowercase() != safe_name(&name).to_lowercase() {
                        bail!("Ya existe la carpeta {}", to.display());
                    }
                    std::fs::rename(from, to).context("No se pudo renombrar la carpeta del perfil")?;
                }
                let index = c.profiles.get_index_of(&name).unwrap_or(0);
                c.profiles.shift_remove(&name);
                c.profiles.shift_insert(index, new.clone(), next);
                if c.active_profile == name {
                    c.active_profile = new;
                }
            } else {
                c.profiles.insert(name, next);
            }
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub async fn duplicate_profile(state: State<'_, App>, name: String, new_name: String) -> Res<Value> {
    let inner = async {
        let cfg = state.cfg();
        let source = existing(&cfg, &name)?.clone();
        let new = check_new_name(&cfg, &new_name, None)?;
        let (from, to) = (cfg.instance_dir(&name), cfg.instance_dir(&new));
        if to.exists() {
            bail!("Ya existe la carpeta {}", to.display());
        }
        tokio::task::spawn_blocking(move || -> Result<()> {
            for sub in ["mods", "config", "resourcepacks", "shaderpacks", "options.txt"] {
                for e in walkdir::WalkDir::new(from.join(sub)).into_iter().flatten() {
                    if e.file_type().is_file() {
                        let dest = to.join(e.path().strip_prefix(&from)?);
                        std::fs::create_dir_all(dest.parent().unwrap())?;
                        std::fs::copy(e.path(), dest)?;
                    }
                }
            }
            Ok(())
        })
        .await?
        .context("No se pudieron copiar los archivos del perfil")?;
        state.edit(|c| {
            c.profiles.insert(
                new.clone(),
                Profile { playtime_seconds: 0, last_played: String::new(), ..source },
            );
            c.active_profile = new;
            Ok(view(c))
        })
    };
    inner.await.map_err(msg)
}

#[tauri::command]
pub fn delete_profile(state: State<App>, name: String, delete_files: bool) -> Res<Value> {
    state.require_idle().map_err(msg)?;
    state
        .edit(|c| {
            existing(c, &name)?;
            if c.profiles.len() <= 1 {
                bail!("Debe quedar al menos un perfil");
            }
            let dir = c.instance_dir(&name);
            if delete_files && dir.is_dir() {
                std::fs::remove_dir_all(&dir).context("No se pudo borrar la carpeta del perfil")?;
            }
            let index = c.profiles.get_index_of(&name).unwrap_or(0);
            c.profiles.shift_remove(&name);
            if c.active_profile == name {
                let i = index.min(c.profiles.len() - 1);
                c.active_profile = c.profiles.get_index(i).unwrap().0.clone();
            }
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub async fn export_profile(state: State<'_, App>, name: String, dest: PathBuf) -> Res<()> {
    let src = state.cfg().instance_dir(&name);
    if !src.is_dir() {
        return Err("Este perfil todavía no tiene archivos que exportar".into());
    }
    tokio::task::spawn_blocking(move || worlds::zip_dir(&src, &dest, "", &["logs", "crash-reports", ".cache"]))
        .await
        .map_err(|e| e.to_string())?
        .map_err(msg)
}

// ------------------------------------------------------------- Versiones --

#[tauri::command]
pub async fn list_versions(state: State<'_, App>) -> Res<install::Manifest> {
    install::manifest(&state.http).await.map_err(msg)
}

#[tauri::command]
pub async fn installed_versions(state: State<'_, App>) -> Res<Vec<install::InstalledVersion>> {
    let cfg = state.cfg();
    tokio::task::spawn_blocking(move || {
        let mut list = install::list_installed(&cfg.mc_dir());
        for v in &mut list {
            v.used_by = cfg
                .profiles
                .iter()
                .filter(|(_, p)| {
                    p.version == v.id
                        || p.version == v.base
                            && loaders::find_installed(&cfg.mc_dir(), p.loader, &p.version, &p.loader_version)
                                .is_some_and(|id| id == v.id)
                })
                .map(|(n, _)| n.clone())
                .collect();
        }
        list
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn delete_version(state: State<'_, App>, id: String) -> Res<()> {
    state.require_idle().and_then(|()| install::delete_version(&state.cfg().mc_dir(), &id)).map_err(msg)
}

#[tauri::command]
pub async fn loader_versions(state: State<'_, App>, loader: Loader, version: String) -> Res<Vec<String>> {
    loaders::versions(&state.http, loader, &version).await.map_err(msg)
}

// ----------------------------------------------------------------- Juego --

fn set_status(app: &AppHandle, status: Status) {
    if let Some(job) = app.state::<App>().job.lock().unwrap().as_mut() {
        job.status = status.clone();
    }
    let _ = app.emit("status", status);
}

/// Reserva el único hueco de trabajo y lo libera pase lo que pase.
struct JobGuard(AppHandle);

impl JobGuard {
    fn start(app: &AppHandle, profile: &str) -> Result<(Self, CancellationToken)> {
        let state = app.state::<App>();
        let cancel = CancellationToken::new();
        let status = Status::Working { profile: profile.into(), progress: None };
        {
            let mut job = state.job.lock().unwrap();
            if job.is_some() {
                bail!("Ya hay una partida o una instalación en marcha");
            }
            *job = Some(Job { cancel: cancel.clone(), status: status.clone() });
        }
        let _ = app.emit("status", status);
        Ok((Self(app.clone()), cancel))
    }
}

impl Drop for JobGuard {
    fn drop(&mut self) {
        *self.0.state::<App>().job.lock().unwrap() = None;
        let _ = self.0.emit("status", Status::Idle);
    }
}

fn task_for(app: &AppHandle, profile: &str) -> Task {
    let (app2, name) = (app.clone(), profile.to_string());
    Task::new(app.state::<App>().http.clone(), move |p| {
        set_status(&app2, Status::Working { profile: name.clone(), progress: Some(p) });
    })
}

#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    Play,
    Install,
    Repair,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Outcome {
    kind: &'static str,
    seconds: u64,
    advice: Vec<String>,
}

#[tauri::command]
pub async fn play(app: AppHandle, mode: Mode, server: Option<String>, world: Option<String>) -> Res<Outcome> {
    let cfg = app.state::<App>().cfg();
    let name = cfg.active_profile.clone();
    let (guard, cancel) = JobGuard::start(&app, &name).map_err(msg)?;
    let run = play_inner(&app, cfg, mode, Target { server, world }, &cancel);
    let result = tokio::select! {
        r = run => r,
        () = cancel.cancelled() => Ok(Outcome { kind: "cancelled", seconds: 0, advice: vec![] }),
    };
    drop(guard);
    result.map_err(msg)
}

#[tauri::command]
pub fn cancel(state: State<App>) {
    if let Some(job) = state.job.lock().unwrap().as_ref() {
        job.cancel.cancel();
    }
}

async fn play_inner(app: &AppHandle, cfg: Config, mode: Mode, target: Target, cancel: &CancellationToken) -> Result<Outcome> {
    let state = app.state::<App>();
    let name = cfg.active_profile.clone();
    let mut profile = cfg.active().clone();
    let root = cfg.mc_dir();
    let task = task_for(app, &name);
    if let Some(s) = &target.server {
        if !servers::valid_address(s) {
            bail!("La dirección del servidor no es válida");
        }
    }
    if profile.version.is_empty() {
        let m = install::manifest(&state.http).await?;
        profile.version = m.latest.get("release").cloned().context("Elige una versión de Minecraft")?;
        let v = profile.version.clone();
        state.edit(|c| {
            if let Some(p) = c.profiles.get_mut(&name) {
                p.version = v;
            }
            Ok(())
        })?;
    }

    let custom_java = Some(cfg.java_path.trim()).filter(|j| !j.is_empty());
    let verify = mode == Mode::Repair;
    let id = loaders::ensure_loader(
        &task, &root, profile.loader, &profile.version, &profile.loader_version, custom_java, verify,
    )
    .await?;
    let ready = install::ensure(&task, &root, &id, verify).await?;
    if mode != Mode::Play {
        return Ok(Outcome { kind: "installed", seconds: 0, advice: vec![] });
    }
    launch::check_target(&ready.version, &target)?;

    task.report(Stage::Launch, "Preparando la partida", 0, 1);
    let game_dir = cfg.instance_dir(&name);
    launch::prepare_instance(&game_dir, profile.loader)?;
    let player = prepare_player(app, &cfg, &profile.version, &game_dir).await?;
    let (v, r) = (ready.version.clone(), root.clone());
    tokio::task::spawn_blocking(move || launch::extract_natives(&v, &r)).await??;

    let java = custom_java
        .map(PathBuf::from)
        .or(ready.java)
        .unwrap_or_else(|| PathBuf::from("java"));
    let args = launch::arguments(&ready.version, &root, &game_dir, &profile, &player, &target)?;
    let mut cmd = launch::command(&java);
    cmd.args(args).current_dir(&game_dir).stdin(Stdio::null());

    let now = chrono::Local::now();
    state.edit(|c| {
        c.total_launches += 1;
        if let Some(p) = c.profiles.get_mut(&name) {
            p.last_played = now.to_rfc3339();
        }
        Ok(())
    })?;

    if cfg.close_action == "close" {
        cmd.stdout(Stdio::null()).stderr(Stdio::null());
        cmd.spawn().context("No se pudo ejecutar Java")?;
        app.exit(0);
        return Ok(Outcome { kind: "closed", seconds: 0, advice: vec![] });
    }

    let mut child = cmd
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .with_context(|| format!("No se pudo ejecutar Java ({})", java.display()))?;
    let start = Instant::now();
    set_status(app, Status::Running { profile: name.clone(), version: id, since: now.timestamp_millis() });
    let window = app.get_webview_window("main");
    if cfg.close_action == "minimize" {
        window.as_ref().map(|w| w.minimize());
    }

    let (tx, rx) = tokio::sync::mpsc::unbounded_channel();
    let out = tokio::spawn(read_output(child.stdout.take().unwrap(), tx.clone()));
    let err = tokio::spawn(read_output(child.stderr.take().unwrap(), tx));
    let pump = tokio::spawn(pump_log(app.clone(), rx));
    let (code, stopped) = tokio::select! {
        s = child.wait() => (s?.code(), false),
        () = cancel.cancelled() => {
            let _ = child.kill().await;
            (None, true)
        }
    };
    let _ = tokio::time::timeout(Duration::from_secs(2), async { tokio::join!(out, err) }).await;
    let tail = tokio::time::timeout(Duration::from_secs(2), pump).await.ok().and_then(|r| r.ok()).unwrap_or_default();

    let seconds = start.elapsed().as_secs();
    state.edit(|c| {
        c.total_playtime_s += seconds;
        if let Some(p) = c.profiles.get_mut(&name) {
            p.playtime_seconds += seconds;
        }
        Ok(())
    })?;
    if cfg.close_action == "minimize" {
        window.as_ref().map(|w| w.unminimize());
    }
    let crashed = !stopped && code != Some(0);
    Ok(Outcome {
        kind: if crashed { "crashed" } else { "finished" },
        seconds,
        advice: if crashed { launch::diagnose(&tail) } else { vec![] },
    })
}

async fn prepare_player(app: &AppHandle, cfg: &Config, mc: &str, game_dir: &Path) -> Result<Player> {
    let state = app.state::<App>();
    if let Some(acc) = &cfg.ms_account {
        let mut acc = acc.clone();
        if auth::expired(&acc) && !acc.refresh_token.is_empty() {
            if let Some(client) = auth::client_id(&cfg.ms_client_id) {
                match auth::refresh(&state.http, &client, &acc).await {
                    Ok(fresh) => {
                        acc = fresh.clone();
                        state.edit(|c| {
                            c.ms_account = Some(fresh);
                            Ok(())
                        })?;
                    }
                    Err(e) => notice(app, "warn", &format!("No se renovó la sesión de Microsoft: {e:#}")),
                }
            }
        }
        if !acc.access_token.is_empty() {
            skins::remove_pack(game_dir);
            return Ok(Player { name: acc.name, uuid: acc.id, token: acc.access_token, online: true });
        }
    }
    let user = cfg.username.trim();
    if !skins::valid_username(user) {
        bail!("Tu nombre de jugador debe tener entre 3 y 16 letras, números o guiones bajos");
    }
    let skin = match skins::current(cfg) {
        Some(s) => Ok(s),
        None => skins::download(&state.http, user).await,
    };
    if let Err(e) = skin.and_then(|s| skins::inject(user, &s, mc, game_dir)) {
        notice(app, "warn", &format!("Jugarás con la skin por defecto: {e:#}"));
    }
    Ok(Player {
        name: user.into(),
        uuid: skins::offline_uuid(user, cfg.skin_variant == "slim"),
        token: "0".into(),
        online: false,
    })
}

fn notice(app: &AppHandle, level: &'static str, text: &str) {
    let _ = app.emit("log", vec![LogLine { level, text: format!("[AstroLauncher] {text}") }]);
}

async fn read_output(stream: impl AsyncRead + Unpin, tx: tokio::sync::mpsc::UnboundedSender<LogLine>) {
    let mut reader = BufReader::new(stream);
    let mut parser = LogParser::default();
    let mut buf = vec![];
    while let Ok(n) = reader.read_until(b'\n', &mut buf).await {
        if n == 0 {
            break;
        }
        for l in parser.feed(String::from_utf8_lossy(&buf).trim_end_matches(['\r', '\n'])) {
            let _ = tx.send(l);
        }
        buf.clear();
    }
}

/// Envía el registro por lotes para no saturar la interfaz y guarda el final para el diagnóstico.
async fn pump_log(app: AppHandle, mut rx: tokio::sync::mpsc::UnboundedReceiver<LogLine>) -> String {
    let mut tail = std::collections::VecDeque::new();
    let mut batch = vec![];
    while rx.recv_many(&mut batch, 500).await > 0 {
        for l in &batch {
            tail.push_back(l.text.clone());
            if tail.len() > 600 {
                tail.pop_front();
            }
        }
        let _ = app.emit("log", std::mem::take(&mut batch));
        tokio::time::sleep(Duration::from_millis(120)).await;
    }
    tail.into_iter().collect::<Vec<_>>().join("\n")
}

// ------------------------------------------------------------- Contenido --

fn content_dir(state: &App, kind: Kind, world: Option<&str>) -> Result<PathBuf> {
    let cfg = state.cfg();
    kind.folder(&cfg.instance_dir(&cfg.active_profile), world)
}

#[tauri::command]
pub async fn search_content(state: State<'_, App>, query: content::Query) -> Res<Value> {
    content::search(&state.http, &query).await.map_err(msg)
}

#[tauri::command]
pub async fn install_content(state: State<'_, App>, project: String, kind: Kind, world: Option<String>) -> Res<content::InstallReport> {
    let cfg = state.cfg();
    let p = cfg.active();
    let inner = async {
        let dir = content_dir(&state, kind, world.as_deref())?;
        content::install(&state.http, &project, kind, p.loader, &p.version, &dir).await
    };
    inner.await.map_err(msg)
}

#[tauri::command]
pub fn list_content(state: State<App>, kind: Kind, world: Option<String>) -> Res<Vec<content::LocalItem>> {
    if kind == Kind::Modpack || kind == Kind::Datapack && world.is_none() {
        return Ok(vec![]);
    }
    Ok(content::list(&content_dir(&state, kind, world.as_deref()).map_err(msg)?, kind))
}

#[tauri::command]
pub async fn identify_content(state: State<'_, App>) -> Res<std::collections::HashMap<String, content::Identity>> {
    let dir = content_dir(&state, Kind::Mod, None).map_err(msg)?;
    content::identify(&state.http, &dir).await.map_err(msg)
}

#[tauri::command]
pub fn toggle_content(state: State<App>, kind: Kind, world: Option<String>, file: String) -> Res<()> {
    content_dir(&state, kind, world.as_deref()).and_then(|d| content::toggle(&d, &file)).map_err(msg)
}

#[tauri::command]
pub fn remove_content(state: State<App>, kind: Kind, world: Option<String>, file: String) -> Res<()> {
    content_dir(&state, kind, world.as_deref()).and_then(|d| content::remove(&d, &file)).map_err(msg)
}

#[tauri::command]
pub async fn update_mods(state: State<'_, App>) -> Res<Vec<String>> {
    state.require_idle().map_err(msg)?;
    let cfg = state.cfg();
    let p = cfg.active();
    if p.loader.modrinth().is_empty() {
        return Err("Este perfil no usa mods".into());
    }
    let dir = content_dir(&state, Kind::Mod, None).map_err(msg)?;
    content::update_all(&state.http, &dir, p.loader, &p.version).await.map_err(msg)
}

/// Instala un modpack desde Modrinth (`project`) o desde un archivo local (`file`).
#[tauri::command]
pub async fn install_modpack(app: AppHandle, project: Option<String>, file: Option<PathBuf>) -> Res<Value> {
    let (guard, cancel) = JobGuard::start(&app, "Modpack").map_err(msg)?;
    let inner = async {
        let state = app.state::<App>();
        let task = task_for(&app, "Modpack");
        let tmp = tempfile::tempdir()?;
        let file = match (project, file) {
            (Some(p), _) => {
                task.report(Stage::Version, "Descargando el modpack", 0, 1);
                content::download_mrpack(&state.http, &p, tmp.path()).await?
            }
            (None, Some(f)) => f,
            (None, None) => bail!("No se ha elegido ningún modpack"),
        };
        let cfg = state.cfg();
        let name = unique_name(&cfg, &content::mrpack_name(&file)?);
        let dir = cfg.instance_dir(&name);
        // Si falla o se cancela, no debe quedar una instancia a medias.
        let cleanup = RemoveOnDrop(Some(dir.clone()));
        let profile = content::install_mrpack(&task, &file, &dir).await?;
        let view = state.edit(|c| {
            c.profiles.insert(name.clone(), profile);
            c.active_profile = name;
            Ok(view(c))
        })?;
        cleanup.keep();
        Ok(view)
    };
    let res = tokio::select! {
        r = inner => r,
        () = cancel.cancelled() => Err(anyhow!("Instalación cancelada")),
    };
    drop(guard);
    res.map_err(msg)
}

struct RemoveOnDrop(Option<PathBuf>);
impl RemoveOnDrop {
    fn keep(mut self) {
        self.0 = None;
    }
}
impl Drop for RemoveOnDrop {
    fn drop(&mut self) {
        if let Some(p) = &self.0 {
            let _ = std::fs::remove_dir_all(p);
        }
    }
}

// ---------------------------------------------------------------- Mundos --

fn world_dirs(state: &App) -> (PathBuf, PathBuf) {
    let cfg = state.cfg();
    let dir = cfg.instance_dir(&cfg.active_profile);
    (dir.join("saves"), dir.join("backups"))
}

#[tauri::command]
pub async fn list_worlds(state: State<'_, App>) -> Res<Value> {
    let (saves, backups) = world_dirs(&state);
    tokio::task::spawn_blocking(move || json!({ "worlds": worlds::list(&saves), "backups": worlds::backups(&backups) }))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn backup_world(state: State<'_, App>, world: String) -> Res<String> {
    let (saves, backups) = world_dirs(&state);
    tokio::task::spawn_blocking(move || worlds::backup(&saves, &world, &backups))
        .await
        .map_err(|e| e.to_string())?
        .map_err(msg)
}

#[tauri::command]
pub async fn restore_world(state: State<'_, App>, file: String) -> Res<String> {
    state.require_idle().map_err(msg)?;
    let (saves, backups) = world_dirs(&state);
    tokio::task::spawn_blocking(move || worlds::restore(&saves, &backups, &file))
        .await
        .map_err(|e| e.to_string())?
        .map_err(msg)
}

#[tauri::command]
pub fn delete_backup(state: State<App>, file: String) -> Res<()> {
    content::remove(&world_dirs(&state).1, &file).map_err(msg)
}

// ------------------------------------------------------------ Servidores --

#[tauri::command]
pub async fn ping_server(address: String) -> Res<servers::Status> {
    servers::ping(&address).await.map_err(|_| "Sin respuesta".into())
}

#[tauri::command]
pub fn save_server(state: State<App>, server: Server, previous: Option<String>) -> Res<Value> {
    if server.name.trim().is_empty() {
        return Err("Escribe un nombre para el servidor".into());
    }
    if !servers::valid_address(&server.address) {
        return Err("Escribe una dirección válida, por ejemplo mc.ejemplo.net".into());
    }
    state
        .edit(|c| {
            let target = previous.as_deref().unwrap_or(&server.address);
            let server = Server { address: server.address.trim().into(), name: server.name.trim().into(), ..server.clone() };
            match c.servers.iter().position(|s| s.address.eq_ignore_ascii_case(target)) {
                Some(_) if previous.is_none() => bail!("Ese servidor ya está en la lista"),
                Some(i) => c.servers[i] = server,
                None => c.servers.insert(0, server),
            }
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub fn delete_server(state: State<App>, address: String) -> Res<Value> {
    state
        .edit(|c| {
            c.servers.retain(|s| s.address != address);
            Ok(view(c))
        })
        .map_err(msg)
}

// --------------------------------------------------------- Cuenta y skins --

#[tauri::command]
pub async fn ms_login(app: AppHandle) -> Res<Value> {
    let state = app.state::<App>();
    let Some(client) = auth::client_id(&state.cfg().ms_client_id) else {
        return Err("Falta el Client ID de Azure. Añádelo en «Cuenta»".into());
    };
    let account: MsAccount = auth::login(&state.http, &client, |url| {
        app.opener().open_url(url, None::<&str>).context("No se pudo abrir el navegador")
    })
    .await
    .map_err(msg)?;
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.set_focus();
    }
    state
        .edit(|c| {
            c.ms_account = Some(account);
            Ok(view(c))
        })
        .map_err(msg)
}

#[tauri::command]
pub fn ms_logout(state: State<App>) -> Res<Value> {
    state
        .edit(|c| {
            c.ms_account = None;
            Ok(view(c))
        })
        .map_err(msg)
}

fn data_url(path: &Path) -> Result<String> {
    let bytes = std::fs::read(path)?;
    skins::parse(&bytes)?;
    Ok(format!("data:image/png;base64,{}", base64::engine::general_purpose::STANDARD.encode(bytes)))
}

/// Skin activa como imagen. Si aún no hay ninguna, busca la del jugador.
#[tauri::command]
pub async fn current_skin(state: State<'_, App>) -> Res<Option<String>> {
    let cfg = state.cfg();
    let name = cfg.ms_account.as_ref().map_or(cfg.username.clone(), |a| a.name.clone());
    let path = match skins::current(&cfg) {
        Some(p) => p,
        None => match skins::download(&state.http, &name).await {
            Ok(p) => p,
            Err(_) => return Ok(None),
        },
    };
    Ok(data_url(&path).ok())
}

#[tauri::command]
pub async fn skin_from_player(state: State<'_, App>, name: String) -> Res<String> {
    let inner = async {
        let path = skins::download(&state.http, &name).await?;
        state.edit(|c| {
            c.skin_path = path.display().to_string();
            Ok(())
        })?;
        data_url(&path)
    };
    inner.await.map_err(msg)
}

#[tauri::command]
pub fn skin_from_file(state: State<App>, path: PathBuf) -> Res<String> {
    let inner = || {
        let url = data_url(&path)?;
        // Se copia para que siga funcionando aunque se mueva el original.
        std::fs::create_dir_all(skins::skins_dir())?;
        let stem = path.file_stem().unwrap_or_default().to_string_lossy();
        let dest = skins::skins_dir().join(format!("archivo-{}.png", safe_name(&stem)));
        if dest != path {
            std::fs::copy(&path, &dest)?;
        }
        state.edit(|c| {
            c.skin_path = dest.display().to_string();
            Ok(())
        })?;
        Ok(url)
    };
    inner().map_err(msg)
}

#[tauri::command]
pub fn export_skin(state: State<App>, dest: PathBuf) -> Res<()> {
    let inner = || {
        let src = skins::current(&state.cfg()).context("Primero elige una skin")?;
        std::fs::copy(src, &dest).context("No se pudo guardar la imagen")?;
        Ok(())
    };
    inner().map_err(msg)
}

fn ms_token(cfg: &Config) -> Result<String> {
    let acc = cfg.ms_account.as_ref().filter(|a| !a.access_token.is_empty());
    Ok(acc.context("Inicia sesión con Microsoft en «Cuenta»")?.access_token.clone())
}

#[tauri::command]
pub async fn upload_skin(state: State<'_, App>) -> Res<()> {
    let cfg = state.cfg();
    let inner = async {
        let path = skins::current(&cfg).context("Primero elige una skin")?;
        auth::upload_skin(&state.http, &ms_token(&cfg)?, &path, &cfg.skin_variant).await
    };
    inner.await.map_err(msg)
}

#[tauri::command]
pub async fn list_capes(state: State<'_, App>) -> Res<Value> {
    let cfg = state.cfg();
    if cfg.ms_account.is_none() {
        return Ok(json!([]));
    }
    let inner = async { auth::capes(&state.http, &ms_token(&cfg)?).await };
    inner.await.map_err(msg)
}

#[tauri::command]
pub async fn set_cape(state: State<'_, App>, id: Option<String>) -> Res<()> {
    let cfg = state.cfg();
    let inner = async { auth::set_cape(&state.http, &ms_token(&cfg)?, id.as_deref()).await };
    inner.await.map_err(msg)
}

// ------------------------------------------------------ Registros y otros --

#[tauri::command]
pub fn list_logs(state: State<App>) -> Vec<String> {
    let cfg = state.cfg();
    let dir = cfg.instance_dir(&cfg.active_profile);
    let mut out = vec![];
    if dir.join("logs/latest.log").is_file() {
        out.push("logs/latest.log".to_string());
    }
    let mut crashes: Vec<String> = std::fs::read_dir(dir.join("crash-reports"))
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|n| n.ends_with(".txt"))
        .map(|n| format!("crash-reports/{n}"))
        .collect();
    crashes.sort_unstable_by(|a, b| b.cmp(a));
    crashes.truncate(20);
    out.extend(crashes);
    out
}

#[tauri::command]
pub fn read_log(state: State<App>, name: String) -> Res<Value> {
    let cfg = state.cfg();
    let inner = || {
        if !name.starts_with("logs/") && !name.starts_with("crash-reports/") {
            bail!("Registro no válido");
        }
        let path = net::join_inside(&cfg.instance_dir(&cfg.active_profile), &name)?;
        let text = system::read_tail(&path, 400_000)?;
        let lines: Vec<LogLine> =
            text.lines().map(|l| LogLine { level: launch::level_of(l), text: l.to_string() }).collect();
        Ok(json!({ "lines": lines, "advice": launch::diagnose(&text) }))
    };
    inner().map_err(msg)
}

#[tauri::command]
pub async fn news(state: State<'_, App>) -> Res<Value> {
    let inner = async {
        let all: Vec<Value> = net::get_json(&state.http, RELEASES_API).await?;
        let list: Vec<Value> = all
            .into_iter()
            .filter(|r| r["draft"] != true && r["prerelease"] != true)
            .filter(|r| r["html_url"].as_str().is_some_and(|u| u.starts_with(&format!("{RELEASES}/tag/"))))
            .map(|r| {
                json!({
                    "title": r["name"].as_str().filter(|s| !s.is_empty()).or(r["tag_name"].as_str()),
                    "tag": r["tag_name"], "body": r["body"], "date": r["published_at"], "url": r["html_url"],
                })
            })
            .collect();
        let newest = list.iter().filter_map(|r| r["tag"].as_str()).find(|t| newer(t, env!("CARGO_PKG_VERSION")));
        Ok(json!({ "update": newest, "items": list }))
    };
    inner.await.map_err(msg)
}

fn newer(tag: &str, current: &str) -> bool {
    let parse = |s: &str| {
        let v: Option<Vec<u32>> = s.trim_start_matches(['v', 'V']).split('.').map(|p| p.parse().ok()).collect();
        v.map(|mut v| {
            v.resize(4, 0);
            v
        })
    };
    matches!((parse(tag), parse(current)), (Some(a), Some(b)) if a > b)
}

#[tauri::command]
pub async fn test_java(path: String) -> Res<String> {
    system::java_info(&path).await.map_err(msg)
}

#[tauri::command]
pub fn create_shortcut() -> Res<String> {
    system::create_shortcut().map_err(msg)
}

#[tauri::command]
pub fn open_url(app: AppHandle, url: String) -> Res<()> {
    if !url.starts_with("https://") {
        return Err("Enlace no permitido".into());
    }
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Folder {
    Profile,
    Minecraft,
    Backups,
    Mods,
    Resourcepacks,
    Shaderpacks,
    Saves,
}

#[tauri::command]
pub fn open_folder(app: AppHandle, state: State<App>, folder: Folder, item: Option<String>) -> Res<()> {
    let cfg = state.cfg();
    let inner = || {
        let base = cfg.instance_dir(&cfg.active_profile);
        let mut dir = match folder {
            Folder::Profile => base,
            Folder::Minecraft => cfg.mc_dir(),
            Folder::Backups => base.join("backups"),
            Folder::Mods => base.join("mods"),
            Folder::Resourcepacks => base.join("resourcepacks"),
            Folder::Shaderpacks => base.join("shaderpacks"),
            Folder::Saves => base.join("saves"),
        };
        if let Some(i) = item {
            dir = net::join_inside(&dir, &i)?;
        }
        std::fs::create_dir_all(&dir)?;
        app.opener()
            .open_path(dir.to_string_lossy(), None::<&str>)
            .context("No se pudo abrir la carpeta")
    };
    inner().map_err(msg)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compares_release_tags() {
        assert!(newer("v5.0.1", "5.0.0") && newer("5.1", "5.0.9") && newer("v5.0.10", "5.0.9"));
        assert!(!newer("v5.0.0", "5.0.0") && !newer("v4.2.3", "5.0.0") && !newer("beta", "5.0.0"));
    }

    #[test]
    fn profile_names_never_share_a_folder() {
        let c = Config::from_map(json!({"profiles": {"Mi Mundo": {}}}).as_object().unwrap().clone());
        assert!(check_new_name(&c, "Mi_Mundo", None).is_err());
        assert!(check_new_name(&c, "mi mundo", None).is_err());
        assert!(check_new_name(&c, "  ", None).is_err());
        assert_eq!(check_new_name(&c, " Otro ", None).unwrap(), "Otro");
        assert!(check_new_name(&c, "Mi_Mundo", Some("Mi Mundo")).is_ok());
    }

    #[test]
    fn the_interface_never_receives_tokens() {
        let c = Config::from_map(
            json!({"ms_account": {"id": "1", "name": "A", "access_token": "SECRETO", "refresh_token": "SECRETO"}, "ms_refresh": "SECRETO"})
                .as_object().unwrap().clone(),
        );
        assert!(!view(&c).to_string().contains("SECRETO"));
        assert_eq!(view(&c)["ms_account"]["name"], "A");
    }
}
