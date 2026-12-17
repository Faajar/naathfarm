//! Auto-solver helpers for Roblox `captchav2` (PerimeterX press & hold) on game join.
//!
//! The join flow mirrors the open-source reference (takionapi `roblox_join.py`):
//! join-game answers flagged accounts with `rblx-challenge-*` headers; the
//! challenge page seeds the pre-challenge PX cookies, `apis.roblox.com/v2/captcha`
//! hands out the PX block, FunSolver `PXPressHoldTask` solves the press, a second
//! `/v2/captcha` call redeems the solved cookies for a `redemption_token`, and the
//! join is replayed with that token. Billing only happens on a successful solve.

use reqwest::header::{HeaderMap, SET_COOKIE};
use reqwest::Client;
use serde_json::{json, Value};
use std::env;
use std::time::{Duration, Instant};

use crate::{NaathError, Result};

pub const FUNSOLVER_API: &str = "https://api.funsolver.com";
pub const CAPTCHA_URL: &str = "https://apis.roblox.com/v2/captcha";
pub const CONTINUE_URL: &str = "https://apis.roblox.com/challenge/v1/continue";
pub const CHALLENGE_PAGE: &str = "https://www.roblox.com/challenge/cdn/hybrid";

/// Launcher-style browser UA used for the challenge page + /v2/captcha calls
/// (the desktop launcher shows the captcha in a WebKit view with this UA).
pub const PAGE_UA: &str = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Roblox/DarwinRobloxApp/0.748.0.7481526 (GlobalDist; RobloxDirectDownload)";

/// Read the FunSolver API key from the environment. Set `FUNSOLVER_KEY` on the
/// worker process / systemd unit; the engine subprocess inherits it. When unset,
/// challenged joins fall back to the old behaviour (account flagged).
pub fn funsolver_key() -> Option<String> {
    env::var("FUNSOLVER_KEY")
        .ok()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
}

/// Extract the pre-challenge PX cookies (`_px*`, `pxcts`) from a response's
/// Set-Cookie headers.
pub fn px_cookie_pairs(headers: &HeaderMap) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for v in headers.get_all(SET_COOKIE) {
        if let Ok(s) = v.to_str() {
            if let Some(pair) = s.split(';').next() {
                if let Some((name, value)) = pair.split_once('=') {
                    let name = name.trim();
                    if (name.starts_with("_px") || name == "pxcts") && !value.trim().is_empty() {
                        out.push((name.to_string(), value.trim().to_string()));
                    }
                }
            }
        }
    }
    out
}

/// Render cookie pairs as a `Cookie:` header value.
pub fn cookie_header_value(pairs: &[(String, String)]) -> String {
    pairs
        .iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join("; ")
}

/// Base64-encode a string (standard alphabet, padded).
pub fn b64_encode(s: &str) -> String {
    use base64::Engine as _;
    base64::engine::general_purpose::STANDARD.encode(s)
}

/// Base64-decode (tolerant of missing padding) and parse JSON.
pub fn b64_decode_json(s: &str) -> Result<Value> {
    use base64::Engine as _;
    let s = s.trim();
    let pad = (4 - s.len() % 4) % 4;
    let mut padded = String::with_capacity(s.len() + pad);
    padded.push_str(s);
    for _ in 0..pad {
        padded.push('=');
    }
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(&padded)
        .map_err(|e| NaathError::Join(format!("challenge metadata b64: {e}")))?;
    serde_json::from_slice(&bytes).map_err(|e| NaathError::Join(format!("challenge metadata json: {e}")))
}

/// Solve a press & hold via FunSolver `PXPressHoldTask`.
///
/// Returns the solved session cookies plus the User-Agent Roblox expects for
/// the session. The task is bound to `proxy` (the account's sticky exit) — PX
/// requires cookies, press and replay to come from one IP.
pub async fn funsolver_press_hold(
    key: &str,
    block_script: &str,
    proxy: Option<&str>,
) -> Result<(Vec<(String, String)>, String)> {
    let http = Client::builder()
        .timeout(Duration::from_secs(30))
        .build()
        .map_err(|e| NaathError::Join(format!("solver client: {e}")))?;

    let mut task = json!({
        "type": "PXPressHoldTask",
        "blockScript": block_script,
    });
    if let Some(p) = proxy.map(str::trim).filter(|s| !s.is_empty()) {
        task["proxy"] = json!(p);
    }

    let created: Value = http
        .post(format!("{FUNSOLVER_API}/createTask"))
        .json(&json!({ "clientKey": key, "task": task }))
        .send()
        .await
        .map_err(|e| NaathError::Join(format!("solver createTask: {e}")))?
        .json()
        .await
        .map_err(|e| NaathError::Join(format!("solver createTask json: {e}")))?;

    if created["errorId"].as_i64().unwrap_or(1) !=  0 {
        let desc = created["error"]["description"]
            .as_str()
            .or_else(|| created["error"]["message"].as_str())
            .unwrap_or("unknown");
        return Err(NaathError::Join(format!("solver createTask error: {desc}")));
    }
    let task_id = created["taskId"]
        .as_str()
        .ok_or_else(|| NaathError::Join("solver: missing taskId".into()))?;

    // Poll getTaskResult — PX solves on joins take ~10-60s.
    let deadline = Instant::now() + Duration::from_secs(120);
    loop {
        let res: Value = http
            .post(format!("{FUNSOLVER_API}/getTaskResult"))
            .json(&json!({ "clientKey": key, "taskId": task_id }))
            .send()
            .await
            .map_err(|e| NaathError::Join(format!("solver getTaskResult: {e}")))?
            .json()
            .await
            .map_err(|e| NaathError::Join(format!("solver result json: {e}")))?;

        if res["errorId"].as_i64().unwrap_or(1) != 0 {
            let desc = res["error"]["description"]
                .as_str()
                .or_else(|| res["error"]["message"].as_str())
                .unwrap_or("unknown");
            return Err(NaathError::Join(format!("solver error: {desc}")));
        }
        let status = res["status"].as_str().unwrap_or("");
        if status == "ready" {
            let sol = &res["solution"];
            let mut cookies = Vec::new();
            if let Some(obj) = sol["cookies"].as_object() {
                for (k, v) in obj {
                    if let Some(v) = v.as_str() {
                        cookies.push((k.clone(), v.to_string()));
                    }
                }
            }
            if cookies.is_empty() {
                return Err(NaathError::Join("solver: ready but returned no cookies".into()));
            }
            let ua = sol["userAgent"].as_str().unwrap_or("").to_string();
            return Ok((cookies, ua));
        }
        if status != "processing" {
            return Err(NaathError::Join(format!("solver: unexpected status '{status}'")));
        }
        if Instant::now() > deadline {
            return Err(NaathError::Join("solver: timed out after 120s".into()));
        }
        tokio::time::sleep(Duration::from_secs(3)).await;
    }
}