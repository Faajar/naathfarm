//! Batched Telemetry Bridge to NaathFarm Web Dashboard (`POST /api/remote/push`).
//!
//! Instead of 1,200 processes making 1,200 separate HTTP requests, `NaathBridge`
//! aggregates all active sessions into ONE compact JSON batch every few seconds!

use reqwest::Client;
use serde::Serialize;
use std::time::Duration;

use crate::Result;

#[derive(Debug, Clone, Serialize)]
pub struct BridgeTabTelemetry {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub account_id: Option<u64>,
    pub label: String,
    pub group_name: String,
    pub status: String,
    pub primary: String,
    pub secondary: String,
    pub activity: String,
    pub ram_mb: f64,
    pub cpu_pct: f64,
    pub uptime_sec: u64,
    pub last_error: String,
    pub logs: Vec<String>,
}

#[derive(Debug, Serialize)]
struct PushEnvelope<'a> {
    node_name: &'a str,
    cpus: usize,
    ram_used_gb: f64,
    ram_total_gb: f64,
    active_tabs: usize,
    tabs: &'a [BridgeTabTelemetry],
    #[serde(skip_serializing_if = "Option::is_none")]
    event_message: Option<&'a str>,
    event_level: &'a str,
}

#[derive(Clone)]
pub struct NaathBridge {
    client: Client,
    push_url: String,
    token: String,
    node_name: String,
}

impl NaathBridge {
    pub fn new(panel_url: &str, token: &str, node_name: &str) -> Result<Self> {
        let client = Client::builder()
            .timeout(Duration::from_secs(10))
            .build()?;
        let push_url = format!("{}/api/remote/push", panel_url.trim_end_matches('/'));
        Ok(Self {
            client,
            push_url,
            token: token.trim().to_string(),
            node_name: node_name.to_string(),
        })
    }

    pub async fn push_batch(
        &self,
        cpus: usize,
        ram_used_gb: f64,
        ram_total_gb: f64,
        tabs: &[BridgeTabTelemetry],
        event_message: Option<&str>,
    ) -> Result<()> {
        let active_tabs = tabs
            .iter()
            .filter(|t| t.status == "running" || t.status == "joining")
            .count();

        let body = PushEnvelope {
            node_name: &self.node_name,
            cpus,
            ram_used_gb,
            ram_total_gb,
            active_tabs,
            tabs,
            event_message,
            event_level: "info",
        };

        let _ = self
            .client
            .post(&self.push_url)
            .header("X-Ingest-Token", &self.token)
            .json(&body)
            .send()
            .await?;
        Ok(())
    }
}
