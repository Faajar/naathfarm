//! Roblox Web Authentication & Join Allocation over native HTTP/HTTPS/SOCKS5 proxies.

use reqwest::{
    header::{HeaderMap, HeaderValue, ACCEPT, CONTENT_TYPE, COOKIE, USER_AGENT},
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
    /// The account's sticky proxy exit (None = direct). PX requires the solve,
    /// the redeem and the replay to come from this same IP.
    proxy_url: Option<String>,
    /// Raw .ROBLOSECURITY value (no prefix), for challenge-page sessions.
    roblosecurity: String,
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
        let roblosecurity = cleaned
            .strip_prefix(".ROBLOSECURITY=")
            .unwrap_or(cleaned)
            .to_string();

        Ok(Self {
            http,
            cookie_header,
            csrf_token: None,
            proxy_url: proxy_url
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(str::to_string),
            roblosecurity,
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

    /// POST with automatic `x-csrf-token` 403 retry, returning the response
    /// headers too — the captchav2 challenge arrives in `rblx-challenge-*`
    /// response headers, which the plain body-only variant would drop.
    async fn post_json_csrf_hdrs(
        &mut self,
        url: &str,
        payload: &Value,
        extra: &HeaderMap,
    ) -> Result<(u16, Value, HeaderMap)> {
        for attempt in 0..2 {
            let mut headers = self.base_headers()?;
            headers.insert(CONTENT_TYPE, HeaderValue::from_static("application/json"));
            for (k, v) in extra {
                headers.insert(k.clone(), v.clone());
            }

            let resp = self
                .http
                .post(url)
                .headers(headers)
                .json(payload)
                .send()
                .await?;

            let status = resp.status().as_u16();
            let resp_headers = resp.headers().clone();
            if status == 403 && attempt == 0 {
                if let Some(tok) = resp_headers.get("x-csrf-token").and_then(|v| v.to_str().ok())
                {
                    self.csrf_token = Some(tok.to_string());
                    continue;
                }
            }
            let text = resp.text().await.unwrap_or_default();
            let val = serde_json::from_str(&text).unwrap_or_else(|_| json!({ "raw": text }));
            return Ok((status, val, resp_headers));
        }
        Err(NaathError::Join("CSRF retry exhausted".into()))
    }

    /// POST `apis.roblox.com/v2/captcha` with launcher-style headers and csrf
    /// retry. `extra_cookie` appends PX cookies to the Cookie header (block and
    /// redeem steps). A csrf-missing 403 carries no blockScript; the real PX
    /// block does, so only the former is retried.
    async fn post_v2_captcha(
        &mut self,
        ch_id: &str,
        extra_cookie: Option<&str>,
    ) -> Result<(u16, Value)> {
        for attempt in 0..2 {
            let mut cookie = format!(".ROBLOSECURITY={}", self.roblosecurity);
            if let Some(extra) = extra_cookie.map(str::trim).filter(|s| !s.is_empty()) {
                cookie.push_str("; ");
                cookie.push_str(extra);
            }
            let mut headers = HeaderMap::new();
            headers.insert(USER_AGENT, HeaderValue::from_static(crate::solver::PAGE_UA));
            headers.insert(ACCEPT, HeaderValue::from_static("application/json"));
            headers.insert(
                CONTENT_TYPE,
                HeaderValue::from_static("application/json;charset=utf-8"),
            );
            headers.insert("origin", HeaderValue::from_static("https://www.roblox.com"));
            headers.insert("referer", HeaderValue::from_static("https://www.roblox.com/"));
            headers.insert("sec-fetch-site", HeaderValue::from_static("same-site"));
            headers.insert("sec-fetch-mode", HeaderValue::from_static("cors"));
            headers.insert("sec-fetch-dest", HeaderValue::from_static("empty"));
            headers.insert(
                COOKIE,
                HeaderValue::from_str(&cookie)
                    .map_err(|e| NaathError::Join(format!("invalid cookie header: {e}")))?,
            );
            if let Some(ref tok) = self.csrf_token {
                if let Ok(v) = HeaderValue::from_str(tok) {
                    headers.insert("x-csrf-token", v);
                }
            }

            let resp = self
                .http
                .post(crate::solver::CAPTCHA_URL)
                .headers(headers)
                .json(&json!({ "challenge_id": ch_id }))
                .send()
                .await
                .map_err(|e| NaathError::Join(format!("/v2/captcha: {e}")))?;

            let status = resp.status().as_u16();
            let resp_headers = resp.headers().clone();
            let text = resp.text().await.unwrap_or_default();
            if status == 403 && attempt == 0 && !text.contains("blockScript") {
                if let Some(tok) = resp_headers.get("x-csrf-token").and_then(|v| v.to_str().ok()) {
                    self.csrf_token = Some(tok.to_string());
                    continue;
                }
            }
            let val = serde_json::from_str(&text).unwrap_or_else(|_| json!({ "raw": text }));
            return Ok((status, val));
        }
        Err(NaathError::Join("captcha CSRF retry exhausted".into()))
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

        let mut last_err = String::new();
        // A flagged account gets a captchav2 challenge (rblx-challenge-* headers)
        // instead of an allocation. A refused or expired challenge spends it, so
        // each attempt joins again for a fresh one (max 3).
        for _attempt in 1..=3 {
            let (http_status, body, resp_headers) =
                self.post_json_csrf_hdrs(&url, &payload, &HeaderMap::new()).await?;

            let ch_type = resp_headers
                .get("rblx-challenge-type")
                .and_then(|v| v.to_str().ok())
                .unwrap_or("");
            let ch_id = resp_headers
                .get("rblx-challenge-id")
                .and_then(|v| v.to_str().ok())
                .unwrap_or("");

            if ch_type == "captchav2" && !ch_id.is_empty() {
                if crate::solver::funsolver_key().is_none() {
                    return Err(NaathError::Join(
                        "join challenged with captchav2 but FUNSOLVER_KEY is not set".into(),
                    ));
                }
                let ch_meta = resp_headers
                    .get("rblx-challenge-metadata")
                    .and_then(|v| v.to_str().ok())
                    .unwrap_or("");
                match self
                    .solve_and_replay_join(&url, &payload, place_id, ch_id, ch_meta)
                    .await
                {
                    Ok(alloc) => return Ok(alloc),
                    Err(e) => {
                        last_err = e.to_string();
                        continue;
                    }
                }
            }

            if http_status == 429 {
                return Err(NaathError::Join("HTTP 429 rate-limited (rotate proxy)".into()));
            }
            if http_status != 200 {
                return Err(NaathError::Join(format!(
                    "join HTTP {http_status}: {}",
                    body.to_string().chars().take(180).collect::<String>()
                )));
            }
            return Ok(parse_allocation(&body, place_id));
        }
        Err(NaathError::Join(format!(
            "join captchav2 challenge not cleared within 3 attempts (last: {last_err})"
        )))
    }

    /// Full captchav2 solve for a challenged join:
    /// challenge page (seed PX cookies) -> /v2/captcha block -> FunSolver press &
    /// hold -> redeem -> (continue) -> replay join with the redemption token.
    async fn solve_and_replay_join(
        &mut self,
        url: &str,
        payload: &Value,
        place_id: u64,
        ch_id: &str,
        ch_meta: &str,
    ) -> Result<JoinAllocation> {
        let key = crate::solver::funsolver_key()
            .ok_or_else(|| NaathError::Join("FUNSOLVER_KEY not set".into()))?;

        // [1] Challenge page — seeds the pre-challenge PX cookies.
        let page_url = format!(
            "{}?generic-challenge-type=captchav2&app-type=osx&generic-challenge-id={ch_id}&challenge-metadata-json={ch_meta}&challenge-type=generic&dark-mode=false",
            crate::solver::CHALLENGE_PAGE
        );
        let mut page_headers = HeaderMap::new();
        page_headers.insert(USER_AGENT, HeaderValue::from_static(crate::solver::PAGE_UA));
        page_headers.insert(
            ACCEPT,
            HeaderValue::from_static("text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
        );
        page_headers.insert(
            COOKIE,
            HeaderValue::from_str(&format!(
                ".ROBLOSECURITY={}; RBXThemeOverride=light",
                self.roblosecurity
            ))
            .map_err(|e| NaathError::Join(format!("invalid cookie header: {e}")))?,
        );
        let page_resp = self
            .http
            .get(&page_url)
            .headers(page_headers)
            .send()
            .await
            .map_err(|e| NaathError::Join(format!("challenge page: {e}")))?;
        let px_cookies = crate::solver::px_cookie_pairs(page_resp.headers());
        let px_cookie_str = crate::solver::cookie_header_value(&px_cookies);

        // [2] /v2/captcha -> PX block. An empty 404 means the challenge expired
        // (~60s TTL); a response without blockScript surfaces as an error.
        let (b_status, b_body) = self.post_v2_captcha(ch_id, Some(&px_cookie_str)).await?;
        let block_script = b_body["blockScript"].as_str().ok_or_else(|| {
            NaathError::Join(format!(
                "/v2/captcha returned {b_status} without a PX block (expired challenge?)"
            ))
        })?;

        // [3] FunSolver solves the press on the account's sticky proxy — PX binds
        // the solve, the redeem and the replay to that one exit IP.
        let (solved, _solved_ua) =
            crate::solver::funsolver_press_hold(&key, block_script, self.proxy_url.as_deref())
                .await?;
        let solved_cookie_str = crate::solver::cookie_header_value(&solved);

        // [4] Redeem: /v2/captcha again, now carrying the solved cookies -> token.
        let (r_status, r_body) = self
            .post_v2_captcha(ch_id, Some(&solved_cookie_str))
            .await?;
        let token = r_body["redemption_token"].as_str().ok_or_else(|| {
            NaathError::Join(format!("redeem refused [{r_status}]"))
        })?;
        let proof = json!({ "redemptionToken": token });

        // [5] Continue — skipped when the challenge metadata sets
        // useContinueMode=false (then the replay goes straight away).
        let meta = crate::solver::b64_decode_json(ch_meta)?;
        let use_continue = meta["sharedParameters"]["useContinueMode"]
            .as_bool()
            .unwrap_or(true);
        if use_continue {
            let _ = self
                .post_json_csrf_hdrs(
                    crate::solver::CONTINUE_URL,
                    &json!({
                        "challengeId": ch_id,
                        "challengeType": "captchav2",
                        "challengeMetadata": proof.to_string(),
                    }),
                    &HeaderMap::new(),
                )
                .await;
        }

        // [6] Replay the join with the challenge answered; status 2 = server.
        let mut extra = HeaderMap::new();
        extra.insert(
            "rblx-challenge-id",
            HeaderValue::from_str(ch_id)
                .map_err(|e| NaathError::Join(format!("challenge id header: {e}")))?,
        );
        extra.insert("rblx-challenge-type", HeaderValue::from_static("captchav2"));
        extra.insert(
            "rblx-challenge-metadata",
            HeaderValue::from_str(&crate::solver::b64_encode(&proof.to_string()))
                .map_err(|e| NaathError::Join(format!("challenge metadata header: {e}")))?,
        );
        extra.insert("x-retry-attempt", HeaderValue::from_static("1"));
        let (j_status, j_body, _) = self.post_json_csrf_hdrs(url, payload, &extra).await?;
        if j_status == 200 && j_body["status"].as_i64() == Some(2) {
            return Ok(parse_allocation(&j_body, place_id));
        }
        Err(NaathError::Join(format!(
            "join replay refused [{j_status}] status={}",
            j_body["status"].as_i64().unwrap_or(-1)
        )))
    }
}

/// Parse a successful join-game body into a JoinAllocation.
fn parse_allocation(body: &Value, place_id: u64) -> JoinAllocation {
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

    JoinAllocation {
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
    }
}
