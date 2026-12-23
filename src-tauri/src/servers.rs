//! Consulta del estado de un servidor con el protocolo Server List Ping.
use anyhow::{bail, Context, Result};
use serde::Serialize;
use serde_json::Value;
use std::time::{Duration, Instant};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpStream;

#[derive(Debug, Serialize)]
pub struct Status {
    pub motd: String,
    pub online: i64,
    pub max: i64,
    pub version: String,
    pub icon: Option<String>,
    pub ms: u64,
}

pub fn split_address(address: &str) -> (String, Option<u16>) {
    let a = address.trim();
    if a.matches(':').count() == 1 {
        if let Some((host, port)) = a.rsplit_once(':') {
            if let Ok(p) = port.parse() {
                return (host.to_string(), Some(p));
            }
        }
    }
    (a.to_string(), None)
}

pub fn valid_address(address: &str) -> bool {
    let (host, _) = split_address(address);
    !host.is_empty()
        && host.len() < 254
        && !host.starts_with('-')
        && host.chars().all(|c| c.is_alphanumeric() || matches!(c, '.' | '-' | '_'))
}

fn varint(mut n: u32, out: &mut Vec<u8>) {
    loop {
        let b = (n & 0x7F) as u8;
        n >>= 7;
        if n == 0 {
            out.push(b);
            return;
        }
        out.push(b | 0x80);
    }
}

async fn read_varint(s: &mut TcpStream) -> Result<u32> {
    let mut n = 0;
    for i in 0..5 {
        let b = s.read_u8().await?;
        n |= u32::from(b & 0x7F) << (7 * i);
        if b & 0x80 == 0 {
            return Ok(n);
        }
    }
    bail!("Respuesta no válida")
}

/// Muchos servidores publican su puerto real en un registro SRV.
async fn srv(host: &str) -> Option<(String, u16)> {
    let r = hickory_resolver::TokioAsyncResolver::tokio_from_system_conf().ok()?;
    let found = r.srv_lookup(format!("_minecraft._tcp.{host}.")).await.ok()?;
    let rec = found.iter().next()?;
    Some((rec.target().to_utf8().trim_end_matches('.').to_string(), rec.port()))
}

pub async fn ping(address: &str) -> Result<Status> {
    tokio::time::timeout(Duration::from_secs(6), ping_inner(address)).await.context("Sin respuesta")?
}

async fn ping_inner(address: &str) -> Result<Status> {
    if !valid_address(address) {
        bail!("Dirección no válida");
    }
    let (host, port) = split_address(address);
    let (real, port) = match port {
        Some(p) => (host.clone(), p),
        None => srv(&host).await.unwrap_or((host.clone(), 25565)),
    };
    let start = Instant::now();
    let mut s = TcpStream::connect((real.as_str(), port)).await?;
    let ms = start.elapsed().as_millis() as u64;
    let mut hs = vec![0];
    varint(765, &mut hs);
    varint(host.len() as u32, &mut hs);
    hs.extend(host.as_bytes());
    hs.extend(port.to_be_bytes());
    hs.push(1);
    let mut packet = vec![];
    varint(hs.len() as u32, &mut packet);
    packet.extend(hs);
    packet.extend([1, 0]);
    s.write_all(&packet).await?;
    read_varint(&mut s).await?;
    read_varint(&mut s).await?;
    let len = read_varint(&mut s).await? as usize;
    if len > 1 << 20 {
        bail!("Respuesta demasiado grande");
    }
    let mut buf = vec![0; len];
    s.read_exact(&mut buf).await?;
    let j: Value = serde_json::from_slice(&buf)?;
    let mut motd = String::new();
    flatten(&j["description"], &mut motd);
    Ok(Status {
        motd: strip_codes(&motd),
        online: j["players"]["online"].as_i64().unwrap_or(0),
        max: j["players"]["max"].as_i64().unwrap_or(0),
        version: strip_codes(j["version"]["name"].as_str().unwrap_or("")),
        icon: j["favicon"]
            .as_str()
            .filter(|f| f.starts_with("data:image/png;base64,"))
            .map(|f| f.replace('\n', "")),
        ms,
    })
}

fn flatten(v: &Value, out: &mut String) {
    match v {
        Value::String(s) => out.push_str(s),
        Value::Array(a) => a.iter().for_each(|x| flatten(x, out)),
        Value::Object(o) => {
            for key in ["text", "extra"] {
                if let Some(x) = o.get(key) {
                    flatten(x, out);
                }
            }
        }
        _ => {}
    }
}

/// Quita los códigos de color «§x» y los espacios de relleno.
fn strip_codes(s: &str) -> String {
    let mut out = String::new();
    let mut it = s.chars();
    while let Some(c) = it.next() {
        if c == '§' {
            it.next();
        } else {
            out.push(c);
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn addresses() {
        assert_eq!(split_address(" mc.x.net:25570 "), ("mc.x.net".into(), Some(25570)));
        assert_eq!(split_address("mc.x.net"), ("mc.x.net".into(), None));
        assert!(valid_address("2b2t.org") && valid_address("10.0.0.1:25565"));
        assert!(!valid_address("a b") && !valid_address("") && !valid_address("--demo"));
    }

    #[tokio::test]
    async fn reads_a_real_status_response() {
        let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = l.local_addr().unwrap().to_string();
        tokio::spawn(async move {
            let (mut s, _) = l.accept().await.unwrap();
            let _ = s.read(&mut [0; 256]).await;
            let json = r#"{"description":{"text":"§aHola  ","extra":["mundo",{"text":"!"}]},"players":{"online":3,"max":20},"version":{"name":"1.21"}}"#;
            let mut body = vec![0];
            varint(json.len() as u32, &mut body);
            body.extend(json.as_bytes());
            let mut p = vec![];
            varint(body.len() as u32, &mut p);
            p.extend(body);
            s.write_all(&p).await.unwrap();
        });
        let st = ping(&addr).await.unwrap();
        assert_eq!((st.motd.as_str(), st.online, st.max), ("Hola mundo!", 3, 20));
        assert_eq!(st.version, "1.21");
    }
}
