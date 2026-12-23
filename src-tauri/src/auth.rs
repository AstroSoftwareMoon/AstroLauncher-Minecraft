//! Inicio de sesión con Microsoft (OAuth con PKCE) y perfil de Minecraft.
use crate::config::MsAccount;
use crate::net::explain;
use anyhow::{anyhow, bail, Context, Result};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use rand::RngCore;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::path::Path;
use std::time::Duration;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

const AUTHORIZE: &str = "https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize";
const TOKEN: &str = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token";
const SCOPE: &str = "XboxLive.signin offline_access";
const SERVICES: &str = "https://api.minecraftservices.com";

fn random() -> String {
    let mut b = [0u8; 32];
    rand::rngs::OsRng.fill_bytes(&mut b);
    URL_SAFE_NO_PAD.encode(b)
}

fn now() -> i64 {
    chrono::Utc::now().timestamp()
}

/// Client ID de Azure: variable de entorno, ajustes o el incluido al compilar.
pub fn client_id(configured: &str) -> Option<String> {
    std::env::var("ASTRO_MS_CLIENT_ID")
        .ok()
        .or_else(|| Some(configured.to_string()))
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .or_else(|| option_env!("ASTRO_MS_CLIENT_ID").filter(|s| !s.is_empty()).map(str::to_string))
}

/// Abre el navegador y espera la respuesta en un puerto local.
pub async fn login(http: &reqwest::Client, client: &str, open: impl FnOnce(&str) -> Result<()>) -> Result<MsAccount> {
    let listener = TcpListener::bind("127.0.0.1:0").await?;
    let redirect = format!("http://localhost:{}", listener.local_addr()?.port());
    let (state, verifier) = (random(), random());
    let challenge = URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()));
    let url = url::Url::parse_with_params(
        AUTHORIZE,
        [
            ("client_id", client), ("response_type", "code"), ("redirect_uri", &redirect),
            ("response_mode", "query"), ("scope", SCOPE), ("state", &state),
            ("code_challenge", &challenge), ("code_challenge_method", "S256"), ("prompt", "select_account"),
        ],
    )?;
    open(url.as_str())?;
    let code = tokio::time::timeout(Duration::from_secs(300), wait_code(listener, &state))
        .await
        .context("Se agotó el tiempo para iniciar sesión")??;
    let form = [
        ("client_id", client), ("scope", SCOPE), ("code", &code), ("redirect_uri", &redirect),
        ("grant_type", "authorization_code"), ("code_verifier", &verifier),
    ];
    exchange(http, &form).await
}

async fn wait_code(listener: TcpListener, state: &str) -> Result<String> {
    loop {
        let (mut s, _) = listener.accept().await?;
        let mut buf = vec![0; 8192];
        let n = match tokio::time::timeout(Duration::from_secs(5), s.read(&mut buf)).await {
            Ok(Ok(n)) => n,
            _ => continue,
        };
        let request = String::from_utf8_lossy(&buf[..n]).into_owned();
        let result = parse_callback(&request, state);
        let (status, text) = match &result {
            None => ("404 Not Found", ""),
            Some(Ok(_)) => ("200 OK", "Sesión iniciada. Ya puedes volver a AstroLauncher."),
            Some(Err(_)) => ("400 Bad Request", "No se pudo iniciar sesión. Vuelve a AstroLauncher e inténtalo de nuevo."),
        };
        let body = format!(
            "<!doctype html><html lang=es><meta charset=utf-8><title>AstroLauncher</title>\
             <body style='margin:0;height:100vh;display:grid;place-items:center;background:#060b1c;\
             color:#eef2fb;font:600 20px system-ui'><p>{text}</p>"
        );
        let head = format!(
            "HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
            body.len()
        );
        let _ = s.write_all((head + &body).as_bytes()).await;
        let _ = s.shutdown().await;
        if let Some(r) = result {
            return r;
        }
    }
}

/// `None` si la petición no es la respuesta de Microsoft (por ejemplo, el favicon).
fn parse_callback(request: &str, state: &str) -> Option<Result<String>> {
    let path = request.strip_prefix("GET ")?.split(' ').next()?;
    let url = url::Url::parse("http://localhost").ok()?.join(path).ok()?;
    let get = |k: &str| url.query_pairs().find(|(q, _)| q == k).map(|(_, v)| v.into_owned());
    if get("state").as_deref() != Some(state) {
        return None;
    }
    if let Some(code) = get("code") {
        return Some(Ok(code));
    }
    Some(Err(match get("error").as_deref() {
        Some("access_denied") => anyhow!("Has cancelado el inicio de sesión"),
        other => anyhow!("Microsoft rechazó el inicio de sesión ({})", other.unwrap_or("sin detalles")),
    }))
}

pub async fn refresh(http: &reqwest::Client, client: &str, acc: &MsAccount) -> Result<MsAccount> {
    let form = [
        ("client_id", client), ("scope", SCOPE), ("refresh_token", &acc.refresh_token),
        ("grant_type", "refresh_token"),
    ];
    exchange(http, &form).await
}

async fn send(req: reqwest::RequestBuilder) -> Result<(u16, Value)> {
    let res = req.header("Accept", "application/json").send().await.map_err(|e| anyhow!(explain(&e)))?;
    let status = res.status().as_u16();
    Ok((status, res.json().await.unwrap_or(Value::Null)))
}

fn text<'a>(v: &'a Value, what: &str) -> Result<&'a str> {
    v.as_str().filter(|s| !s.is_empty()).with_context(|| format!("Respuesta incompleta al {what}"))
}

async fn exchange(http: &reqwest::Client, form: &[(&str, &str)]) -> Result<MsAccount> {
    let (_, ms) = send(http.post(TOKEN).form(form)).await?;
    if let Some(e) = ms["error"].as_str() {
        bail!("Microsoft rechazó la sesión ({e}). Vuelve a iniciar sesión");
    }
    let ms_token = text(&ms["access_token"], "conectar con Microsoft")?;
    let (_, xbl) = send(http.post("https://user.auth.xboxlive.com/user/authenticate").json(&json!({
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": format!("d={ms_token}")},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"
    }))).await?;
    let xbl_token = text(&xbl["Token"], "conectar con Xbox Live")?;
    let hash = text(&xbl["DisplayClaims"]["xui"][0]["uhs"], "conectar con Xbox Live")?;
    let (_, xsts) = send(http.post("https://xsts.auth.xboxlive.com/xsts/authorize").json(&json!({
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl_token]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"
    }))).await?;
    match xsts["XErr"].as_u64() {
        Some(2148916233) => bail!("Esta cuenta no tiene perfil de Xbox. Créalo en xbox.com y vuelve a intentarlo"),
        Some(2148916235) => bail!("Xbox Live no está disponible en tu país"),
        Some(2148916236 | 2148916237) => bail!("La cuenta necesita verificar la edad en xbox.com"),
        Some(2148916238) => bail!("Es una cuenta infantil: un adulto debe añadirla a su grupo familiar"),
        Some(e) => bail!("Xbox Live rechazó la cuenta (código {e})"),
        None => {}
    }
    let xsts_token = text(&xsts["Token"], "autorizar en Xbox Live")?;
    let (code, mc) = send(http.post(format!("{SERVICES}/authentication/login_with_xbox")).json(&json!({
        "identityToken": format!("XBL3.0 x={hash};{xsts_token}")
    }))).await?;
    if code == 403 {
        bail!("La aplicación de Azure no tiene permiso para usar la API de Minecraft. Solicítalo en aka.ms/AppRegInfo");
    }
    let token = text(&mc["access_token"], "entrar en Minecraft")?;
    let (code, profile) = send(http.get(format!("{SERVICES}/minecraft/profile")).bearer_auth(token)).await?;
    if code == 404 {
        bail!("Esta cuenta de Microsoft no tiene Minecraft: Java Edition");
    }
    Ok(MsAccount {
        id: text(&profile["id"], "leer el perfil de Minecraft")?.into(),
        name: text(&profile["name"], "leer el perfil de Minecraft")?.into(),
        access_token: token.into(),
        refresh_token: ms["refresh_token"].as_str().unwrap_or_default().into(),
        expires_at: now() + mc["expires_in"].as_i64().unwrap_or(86400) - 300,
        extra: Default::default(),
    })
}

pub fn expired(acc: &MsAccount) -> bool {
    acc.expires_at <= now()
}

pub async fn upload_skin(http: &reqwest::Client, token: &str, path: &Path, variant: &str) -> Result<()> {
    let data = std::fs::read(path)?;
    crate::skins::parse(&data)?;
    let part = reqwest::multipart::Part::bytes(data).file_name("skin.png").mime_str("image/png")?;
    let form = reqwest::multipart::Form::new().text("variant", variant.to_string()).part("file", part);
    let (code, body) =
        send(http.post(format!("{SERVICES}/minecraft/profile/skins")).bearer_auth(token).multipart(form)).await?;
    match code {
        200..=299 => Ok(()),
        401 => bail!("La sesión ha caducado. Vuelve a iniciar sesión en «Cuenta»"),
        _ => bail!("Mojang rechazó la skin ({code}) {}", body["errorMessage"].as_str().unwrap_or("")),
    }
}

/// Capas de la cuenta: identificador, nombre, imagen y si está puesta.
pub async fn capes(http: &reqwest::Client, token: &str) -> Result<Value> {
    let (code, p) = send(http.get(format!("{SERVICES}/minecraft/profile")).bearer_auth(token)).await?;
    if code != 200 {
        bail!("No se pudieron cargar las capas ({code})");
    }
    Ok(Value::Array(
        p["capes"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|c| {
                json!({
                    "id": c["id"], "name": c["alias"], "active": c["state"] == "ACTIVE",
                    "url": c["url"].as_str().unwrap_or("").replacen("http://", "https://", 1),
                })
            })
            .collect(),
    ))
}

pub async fn set_cape(http: &reqwest::Client, token: &str, id: Option<&str>) -> Result<()> {
    let url = format!("{SERVICES}/minecraft/profile/capes/active");
    let req = match id {
        Some(id) => http.put(url).json(&json!({ "capeId": id })),
        None => http.delete(url),
    };
    let (code, _) = send(req.bearer_auth(token)).await?;
    if !(200..300).contains(&code) {
        bail!("Mojang no aceptó el cambio de capa ({code})");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn callback_requires_our_state() {
        let ok = parse_callback("GET /?code=abc&state=s1 HTTP/1.1\r\n", "s1");
        assert_eq!(ok.unwrap().unwrap(), "abc");
        assert!(parse_callback("GET /?code=abc&state=otro HTTP/1.1\r\n", "s1").is_none());
        assert!(parse_callback("GET /favicon.ico HTTP/1.1\r\n", "s1").is_none());
        assert!(parse_callback("GET /?error=access_denied&state=s1 HTTP/1.1", "s1").unwrap().is_err());
    }
}
