//! Roblox Web Authentication & Join Allocation over native HTTP/HTTPS/SOCKS5 proxies.

use reqwest::{
    header::{HeaderMap, HeaderValue, CONTENT_TYPE, COOKIE, USER_AGENT},
    Client, Proxy,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::time::Duration;

use crate::{NaathError, Result};

pub const DEFAULT_ROBLOX_UA: &str = "Roblox/WinInet";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthIdentity {
    pub user_id: u64,
    pub username: String,
    pub display_name: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UdmuxEndpoint {
    pub address: String,
    pub port: u16,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct JoinAllocation {
    pub status: i64,
    pub job_id: String,
    pub place_id: u64,
    pub universe_id: u64,
    pub machine_address: String,
    pub server_port: u16,
    pub udmux_endpoints: Vec<UdmuxEndpoint>,
    pub session_id: String,
    pub client_ticket_present: bool,
    pub raw_message: Option<String>,
}

pub struct RobloxHttpClient {
    http: Client,
    cookie_header: String,
    csrf_token: Option<String>,
}

impl RobloxHttpClient {
    pub fn new(roblosecurity: &str, proxy_url: Option<&str>) -> Result<Self> {
        let mut builder = Client::builder()
            .timeout(Duration::from_secs(20))
            .connect_timeout(Duration::from_secs(10))
            .pool_max_idle_per_host(4);

        if let Some(p) = proxy_url.map(str::trim).filter(|s| !s.is_empty()) {
            let proxy = Proxy::all(p).map_err(|e| NaathError::Proxy(e.to_string()))?;
            builder = builder.proxy(proxy);
        }

        let http = builder.build()?;
        let cleaned = roblosecurity.trim();
        let cookie_header = if cleaned.starts_with(".ROBLOSECURITY=") {
            cleaned.to_string()
        } else {
            format!(".ROBLOSECURITY={cleaned}")
        };

        Ok(Self {
            http,
            cookie_header,
            csrf_token: None,
        })
    }

    fn base_headers(&self) -> Result<HeaderMap> {
        let mut headers = HeaderMap::new();
        headers.insert(USER_AGENT, HeaderValue::from_static(DEFAULT_ROBLOX_UA));
        headers.insert(
            COOKIE,
            HeaderValue::from_str(&self.cookie_header)
                .map_err(|e| NaathError::Auth(format!("invalid cookie header: {e}")))?,
        );
        if let Some(ref tok) = self.csrf_token {
            if let Ok(v) = HeaderValue::from_str(tok) {
                headers.insert("x-csrf-token", v);
            }
        }
        Ok(headers)
    }

    /// Validate cookie against `users.roblox.com/v1/users/authenticated`.
    pub async fn validate_session(&self) -> Result<AuthIdentity> {
        let resp = self
            .http
            .get("https://users.roblox.com/v1/users/authenticated")
            .headers(self.base_headers()?)
            .send()
            .await?;

        if !resp.status().is_success() {
            let status = resp.status();
            let raw = resp.text().await.unwrap_or_default();
            let detail = serde_json::from_str::<Value>(&raw)
                .ok()
                .and_then(|v| {
                    v["errors"][0]["message"]
                        .as_str()
                        .or_else(|| v["message"].as_str())
                        .map(str::to_string)
                })
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| {
                    if status.as_u16() == 401 {
                        "cookie expired/invalid".into()
                    } else if status.as_u16() == 429 {
                        "rate-limited (rotate proxy)".into()
                    } else {
                        raw.chars().take(120).collect()
                    }
                });
            return Err(NaathError::Auth(format!("HTTP {status}: {detail}")));
        }

        let body: Value = resp.json().await?;
        let user_id = body["id"]
            .as_u64()
            .ok_or_else(|| NaathError::Auth("missing user id in response".into()))?;
        let username = body["name"].as_str().unwrap_or("unknown").to_string();
        let display_name = body["displayName"]
            .as_str()
            .unwrap_or(&username)
            .to_string();

        Ok(AuthIdentity {
            user_id,
            username,
            display_name,
        })
    }

    /// POST with automatic `x-csrf-token` 403 retry.
    async fn post_json_csrf(&mut self, url: &str, payload: &Value) -> Result<(u16, Value)> {
        for attempt in 0..2 {
            let mut headers = self.base_headers()?;
            headers.insert(CONTENT_TYPE, HeaderValue::from_static("application/json"));

            let resp = self
                .http
                .post(url)
                .headers(headers)
                .json(payload)
                .send()
                .await?;

            let status = resp.status().as_u16();
            if status == 403 && attempt == 0 {
                if let Some(tok) = resp.headers().get("x-csrf-token").and_then(|v| v.to_str().ok())
                {
                    self.csrf_token = Some(tok.to_string());
                    continue;
                }
            }
            let text = resp.text().await.unwrap_or_default();
            let val = serde_json::from_str(&text).unwrap_or_else(|_| json!({ "raw": text }));
            return Ok((status, val));
        }
        Err(NaathError::Join("CSRF retry exhausted".into()))
    }

    /// Request a Roblox game server allocation from `gamejoin.roblox.com/v1/join-game`.
    pub async fn request_join(
        &mut self,
        place_id: u64,
        job_id: Option<&str>,
    ) -> Result<JoinAllocation> {
        let (url, payload) = if let Some(jid) = job_id.filter(|s| !s.trim().is_empty()) {
            (
                "https://gamejoin.roblox.com/v1/join-game-instance",
                json!({
                    "placeId": place_id,
                    "gameId": jid.trim(),
                    "isTeleport": false,
                    "gameJoinAttemptId": format!("{:032x}", rand::random::<u128>()),
                }),
            )
        } else {
            (
                "https://gamejoin.roblox.com/v1/join-game",
                json!({
                    "placeId": place_id,
                    "isTeleport": false,
                    "gameJoinAttemptId": format!("{:032x}", rand::random::<u128>()),
                }),
            )
        };

        let (http_status, body) = self.post_json_csrf(url, &payload).await?;
        if http_status == 429 {
            return Err(NaathError::Join("HTTP 429 rate-limited (rotate proxy)".into()));
        }
        if http_status != 200 {
            return Err(NaathError::Join(format!(
                "join HTTP {http_status}: {}",
                body.to_string().chars().take(180).collect::<String>()
            )));
        }

        let status = body["status"].as_i64().unwrap_or(-1);
        let msg = body["message"].as_str().map(str::to_string);
        let js = &body["joinScript"];

        let mut udmux = Vec::new();
        if let Some(arr) = js["UdmuxEndpoints"].as_array() {
            for ep in arr {
                if let (Some(addr), Some(port)) = (ep["Address"].as_str(), ep["Port"].as_u64()) {
                    udmux.push(UdmuxEndpoint {
                        address: addr.to_string(),
                        port: port as u16,
                    });
                }
            }
        }

        Ok(JoinAllocation {
            status,
            job_id: body["jobId"]
                .as_str()
                .or_else(|| js["GameId"].as_str())
                .unwrap_or("")
                .to_string(),
            place_id: js["PlaceId"].as_u64().unwrap_or(place_id),
            universe_id: js["UniverseId"].as_u64().unwrap_or(0),
            machine_address: js["MachineAddress"].as_str().unwrap_or("").to_string(),
            server_port: js["ServerPort"].as_u64().unwrap_or(0) as u16,
            udmux_endpoints: udmux,
            session_id: js["SessionId"].as_str().unwrap_or("").to_string(),
            client_ticket_present: js["ClientTicket"]
                .as_str()
                .map(|s| !s.is_empty())
                .unwrap_or(false),
            raw_message: msg,
        })
    }
}
