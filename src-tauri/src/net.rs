//! Descargas: reintentos, verificación SHA-1, escritura atómica y progreso.
use anyhow::{anyhow, bail, Context, Result};
use futures::{stream, TryStreamExt};
use serde::{de::DeserializeOwned, Serialize};
use sha1::{Digest, Sha1};
use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tokio::io::AsyncWriteExt;

pub const USER_AGENT: &str = concat!(
    "AstroSoftwareMoon/AstroLauncher-Minecraft/",
    env!("CARGO_PKG_VERSION")
);

pub fn client() -> reqwest::Client {
    reqwest::Client::builder()
        .user_agent(USER_AGENT)
        .connect_timeout(Duration::from_secs(12))
        .read_timeout(Duration::from_secs(30))
        .build()
        .expect("cliente HTTP")
}

/// Fases del despegue. Cada una ocupa un tramo fijo del progreso total.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Stage {
    Version,
    Java,
    Libraries,
    Assets,
    Loader,
    Launch,
}

impl Stage {
    fn range(self) -> (f64, f64) {
        match self {
            Stage::Version => (0.0, 0.04),
            Stage::Java => (0.04, 0.22),
            Stage::Libraries => (0.22, 0.42),
            Stage::Assets => (0.42, 0.84),
            Stage::Loader => (0.84, 0.97),
            Stage::Launch => (0.97, 1.0),
        }
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct Progress {
    pub stage: Stage,
    pub label: String,
    pub fraction: f64,
    pub done: u64,
    pub total: u64,
}

type Sink = Arc<dyn Fn(Progress) + Send + Sync>;

/// Contexto de una tarea larga: cliente HTTP y destino del progreso.
#[derive(Clone)]
pub struct Task {
    pub http: reqwest::Client,
    sink: Sink,
    best: Arc<Mutex<f64>>,
}

impl Task {
    pub fn new(http: reqwest::Client, sink: impl Fn(Progress) + Send + Sync + 'static) -> Self {
        Self { http, sink: Arc::new(sink), best: Arc::new(Mutex::new(0.0)) }
    }

    #[cfg(test)]
    pub fn silent(http: reqwest::Client) -> Self {
        Self::new(http, |_| {})
    }

    pub fn report(&self, stage: Stage, label: impl Into<String>, done: u64, total: u64) {
        let (a, b) = stage.range();
        let part = if total == 0 { 0.0 } else { (done as f64 / total as f64).min(1.0) };
        // Los loaders repiten fases (base y luego loader): el avance nunca retrocede.
        let mut best = self.best.lock().unwrap();
        *best = best.max(a + (b - a) * part);
        (self.sink)(Progress { stage, label: label.into(), fraction: *best, done, total });
    }
}

pub fn explain(err: &reqwest::Error) -> String {
    let host = err.url().and_then(|u| u.host_str()).unwrap_or("el servidor").to_string();
    if let Some(s) = err.status() {
        format!("{host} respondió {}", s.as_u16())
    } else if err.is_timeout() {
        format!("{host} tardó demasiado en responder")
    } else if err.is_connect() {
        format!("No se pudo conectar con {host}. Revisa tu conexión a Internet")
    } else {
        format!("Se cortó la conexión con {host}")
    }
}

pub async fn get_bytes(http: &reqwest::Client, url: &str) -> Result<Vec<u8>> {
    let res = async { http.get(url).send().await?.error_for_status()?.bytes().await };
    Ok(res.await.map_err(|e| anyhow!(explain(&e)))?.to_vec())
}

pub async fn get_json<T: DeserializeOwned>(http: &reqwest::Client, url: &str) -> Result<T> {
    let bytes = get_bytes(http, url).await?;
    serde_json::from_slice(&bytes).with_context(|| format!("Respuesta inesperada de {url}"))
}

#[cfg(test)]
pub fn sha1_hex(data: &[u8]) -> String {
    hex::encode(Sha1::digest(data))
}

pub fn sha1_file(path: &Path) -> std::io::Result<String> {
    let mut hasher = Sha1::new();
    std::io::copy(&mut std::fs::File::open(path)?, &mut hasher)?;
    Ok(hex::encode(hasher.finalize()))
}

#[derive(Debug, Clone, Default)]
pub struct Download {
    /// Se prueban por orden hasta que una funcione.
    pub urls: Vec<String>,
    pub path: PathBuf,
    pub sha1: Option<String>,
    pub size: Option<u64>,
    pub executable: bool,
}

impl Download {
    pub fn new(url: impl Into<String>, path: impl Into<PathBuf>) -> Self {
        Self { urls: vec![url.into()], path: path.into(), ..Default::default() }
    }

    pub fn sha1(mut self, sha1: Option<String>) -> Self {
        self.sha1 = sha1.filter(|s| s.len() == 40);
        self
    }

    pub fn size(mut self, size: Option<u64>) -> Self {
        self.size = size;
        self
    }

    /// `verify` comprueba el hash completo; si no, basta con existencia y tamaño.
    fn is_ready(&self, verify: bool) -> bool {
        let Ok(meta) = std::fs::metadata(&self.path) else { return false };
        if !meta.is_file() || self.size.is_some_and(|s| s != meta.len()) {
            return false;
        }
        match &self.sha1 {
            Some(want) if verify => {
                sha1_file(&self.path).is_ok_and(|got| got.eq_ignore_ascii_case(want))
            }
            Some(_) => true,
            None => meta.len() > 0,
        }
    }
}

pub async fn fetch(http: &reqwest::Client, item: &Download, on_bytes: impl Fn(u64)) -> Result<()> {
    let mut last = anyhow!("No hay ninguna dirección de descarga");
    for url in &item.urls {
        for attempt in 0..3u32 {
            if attempt > 0 {
                tokio::time::sleep(Duration::from_millis(400 * u64::from(attempt * attempt))).await;
            }
            match fetch_once(http, url, item, &on_bytes).await {
                Ok(()) => return Ok(()),
                Err((e, retry)) => {
                    last = e;
                    if !retry {
                        break;
                    }
                }
            }
        }
    }
    let name = item.path.file_name().unwrap_or_default().to_string_lossy().into_owned();
    Err(last.context(format!("No se pudo descargar {name}")))
}

async fn fetch_once(
    http: &reqwest::Client,
    url: &str,
    item: &Download,
    on_bytes: &impl Fn(u64),
) -> std::result::Result<(), (anyhow::Error, bool)> {
    let net = |e: reqwest::Error| {
        let retry = e.status().map_or(true, |s| s.is_server_error() || s.as_u16() == 429);
        (anyhow!(explain(&e)), retry)
    };
    let disk = |e: std::io::Error| {
        (anyhow::Error::new(e).context("No se pudo escribir en el disco"), false)
    };

    let res = http.get(url).send().await.and_then(|r| r.error_for_status()).map_err(net)?;
    if let Some(dir) = item.path.parent() {
        tokio::fs::create_dir_all(dir).await.map_err(disk)?;
    }
    let mut part = item.path.clone().into_os_string();
    part.push(".part");
    let part = PathBuf::from(part);
    let mut file = tokio::fs::File::create(&part).await.map_err(disk)?;
    let mut hasher = Sha1::new();
    let mut body = res.bytes_stream();
    while let Some(chunk) = body.try_next().await.map_err(net)? {
        hasher.update(&chunk);
        file.write_all(&chunk).await.map_err(disk)?;
        on_bytes(chunk.len() as u64);
    }
    file.flush().await.map_err(disk)?;
    drop(file);

    let got = hex::encode(hasher.finalize());
    if item.sha1.as_ref().is_some_and(|want| !want.eq_ignore_ascii_case(&got)) {
        let _ = tokio::fs::remove_file(&part).await;
        return Err((anyhow!("El archivo llegó dañado"), true));
    }
    #[cfg(unix)]
    if item.executable {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&part, std::fs::Permissions::from_mode(0o755)).map_err(disk)?;
    }
    tokio::fs::rename(&part, &item.path).await.map_err(disk)
}

/// Descarga en paralelo lo que falte e informa del avance por bytes.
pub async fn fetch_all(
    task: &Task,
    stage: Stage,
    label: &str,
    mut items: Vec<Download>,
    verify: bool,
) -> Result<()> {
    let mut seen = HashSet::new();
    items.retain(|i| seen.insert(i.path.clone()));
    if verify {
        task.report(stage, format!("Comprobando {}", label.to_lowercase()), 0, 1);
    }
    let pending = tokio::task::spawn_blocking(move || {
        items.into_iter().filter(|i| !i.is_ready(verify)).collect::<Vec<_>>()
    })
    .await?;
    if pending.is_empty() {
        task.report(stage, label, 1, 1);
        return Ok(());
    }
    if let Some(bad) = pending.iter().find(|i| i.urls.is_empty()) {
        bail!(
            "Falta {} y no se puede descargar automáticamente",
            bad.path.file_name().unwrap_or_default().to_string_lossy()
        );
    }

    const GUESS: u64 = 200_000; // Peso estimado cuando no se conoce el tamaño.
    let total: u64 = pending.iter().map(|i| i.size.unwrap_or(GUESS)).sum();
    let done = AtomicU64::new(0);
    let last = Mutex::new(Instant::now() - Duration::from_secs(1));
    task.report(stage, label, 0, total);
    let tick = || {
        let mut last = last.lock().unwrap();
        if last.elapsed() > Duration::from_millis(90) {
            *last = Instant::now();
            task.report(stage, label, done.load(Ordering::Relaxed).min(total), total);
        }
    };
    stream::iter(pending.iter().map(Ok::<_, anyhow::Error>))
        .try_for_each_concurrent(20, |item| {
            let (done, tick) = (&done, &tick);
            async move {
                let known = item.size.is_some();
                fetch(&task.http, item, |n| {
                    if known {
                        done.fetch_add(n, Ordering::Relaxed);
                        tick();
                    }
                })
                .await?;
                if !known {
                    done.fetch_add(GUESS, Ordering::Relaxed);
                    tick();
                }
                Ok(())
            }
        })
        .await?;
    task.report(stage, label, total, total);
    Ok(())
}

/// Une una ruta relativa que viene de fuera impidiendo que salga de `base`.
pub fn join_inside(base: &Path, relative: &str) -> Result<PathBuf> {
    let rel = relative.replace('\\', "/");
    let mut out = base.to_path_buf();
    let mut any = false;
    for part in rel.split('/') {
        match part {
            "" | "." if any => continue,
            "" | "." | ".." => bail!("Ruta no válida: {relative}"),
            p if p.contains(':') || p.contains('\0') => bail!("Ruta no válida: {relative}"),
            p => {
                out.push(p);
                any = true;
            }
        }
    }
    if !any {
        bail!("Ruta no válida: {relative}");
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};

    #[test]
    fn external_paths_stay_inside() {
        let base = Path::new("/inst");
        assert_eq!(join_inside(base, "mods/a.jar").unwrap(), Path::new("/inst/mods/a.jar"));
        for bad in ["../x", "mods/../../x", "/etc/passwd", "C:/x", "..\\x", "", "."] {
            assert!(join_inside(base, bad).is_err(), "{bad}");
        }
    }

    /// Servidor mínimo que responde siempre con el mismo cuerpo.
    fn serve(body: &'static [u8]) -> String {
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/f", l.local_addr().unwrap());
        std::thread::spawn(move || {
            for s in l.incoming().flatten() {
                let mut s = s;
                let _ = s.read(&mut [0; 2048]);
                let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len());
                let _ = s.write_all(body);
            }
        });
        url
    }

    #[tokio::test]
    async fn downloads_verify_hash_and_leave_no_partial_file() {
        let dir = tempfile::tempdir().unwrap();
        let http = reqwest::Client::builder().no_proxy().build().unwrap();
        let url = serve(b"hola");
        let ok = Download::new(&url, dir.path().join("a/b.txt")).sha1(Some(sha1_hex(b"hola")));
        fetch_all(&Task::silent(http.clone()), Stage::Assets, "x", vec![ok.clone(), ok.clone()], false)
            .await
            .unwrap();
        assert_eq!(std::fs::read(&ok.path).unwrap(), b"hola");
        assert!(ok.is_ready(true));

        let bad = Download::new(&url, dir.path().join("mal.txt")).sha1(Some(sha1_hex(b"otra")));
        assert!(fetch(&http, &bad, |_| {}).await.is_err());
        assert!(!bad.path.exists());
        assert_eq!(std::fs::read_dir(dir.path()).unwrap().count(), 1);
    }

    #[test]
    fn overall_progress_never_goes_backwards() {
        let seen = Arc::new(Mutex::new(vec![]));
        let s = seen.clone();
        let t = Task::new(client(), move |p| s.lock().unwrap().push(p.fraction));
        t.report(Stage::Assets, "", 1, 1);
        t.report(Stage::Libraries, "", 0, 1);
        t.report(Stage::Launch, "", 1, 1);
        let v = seen.lock().unwrap();
        assert!(v.windows(2).all(|w| w[0] <= w[1]));
        assert_eq!(*v.last().unwrap(), 1.0);
    }
}
