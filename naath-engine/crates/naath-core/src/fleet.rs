//! Single-Process Multi-Session Async Tokio Supervisor (`100 - 1,200+` sessions in ONE process).

use dashmap::DashMap;
use serde::{Deserialize, Serialize};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use sysinfo::{Pid, ProcessesToUpdate, System};
use tokio::sync::Semaphore;

use crate::auth::RobloxHttpClient;
use crate::bridge::{BridgeTabTelemetry, NaathBridge};
use crate::filter::SelectiveState;
use crate::proxy::ProxyPool;
use crate::session::{connect_and_monitor_quic, resolve_target_endpoint, SessionPhase};
use crate::transport::SharedQuicPool;
use crate::vault::ParsedAccount;

#[derive(Debug, Clone, Deserialize)]
pub struct ManifestAccount {
    pub account_id: Option<u64>,
    pub label: String,
    #[serde(default = "default_group")]
    pub group_name: String,
    pub cookie: String,
    #[serde(default)]
    pub proxy: Option<String>,
}

fn default_group() -> String {
    "NaathEngine".to_string()
}

#[derive(Debug, Clone, Deserialize)]
pub struct FleetManifest {
    pub place_id: u64,
    #[serde(default)]
    pub job_id: Option<String>,
    #[serde(default = "default_max_concurrent")]
    pub max_concurrent: usize,
    #[serde(default = "default_stagger_ms")]
    pub stagger_ms: u64,
    #[serde(default = "default_session_seconds")]
    pub session_seconds: u64,
    #[serde(default)]
    pub panel_url: Option<String>,
    #[serde(default)]
    pub panel_token: Option<String>,
    #[serde(default = "default_node_name")]
    pub node_name: String,
    pub accounts: Vec<ManifestAccount>,
}

fn default_max_concurrent() -> usize {
    25
}
fn default_stagger_ms() -> u64 {
    250
}
fn default_session_seconds() -> u64 {
    3600
}
fn default_node_name() -> String {
    "NaathEngine-Local".to_string()
}

#[derive(Debug, Clone, Serialize)]
pub struct SessionSnapshot {
    pub id: usize,
    pub account_id: Option<u64>,
    pub label: String,
    pub group_name: String,
    pub status: String,
    pub proxy_display: String,
    pub primary: String,
    pub secondary: String,
    pub activity: String,
    pub uptime_sec: u64,
    pub approx_state_bytes: usize,
    pub last_error: String,
    pub pending_logs: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ProcessStats {
    pub pid: u32,
    pub rss_mb: f64,
    pub cpu_pct: f32,
    pub logical_cpus: usize,
    pub total_sessions: usize,
    pub running_sessions: usize,
    pub issue_sessions: usize,
    pub kb_per_session: f64,
}

pub fn sample_current_process(
    sys: &mut System,
    total_sessions: usize,
    running_sessions: usize,
    issue_sessions: usize,
) -> ProcessStats {
    let raw_pid = std::process::id();
    let pid = Pid::from_u32(raw_pid);
    sys.refresh_processes(ProcessesToUpdate::Some(&[pid]), true);
    let logical_cpus = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(1);

    let (rss_bytes, cpu_pct) = sys
        .process(pid)
        .map(|p| (p.memory(), p.cpu_usage() / (logical_cpus as f32)))
        .unwrap_or((0, 0.0));

    let rss_mb = rss_bytes as f64 / (1024.0 * 1024.0);
    let kb_per_session = if total_sessions > 0 {
        (rss_bytes as f64 / 1024.0) / (total_sessions as f64)
    } else {
        0.0
    };

    ProcessStats {
        pid: raw_pid,
        rss_mb: (rss_mb * 100.0).round() / 100.0,
        cpu_pct: (cpu_pct * 100.0).round() / 100.0,
        logical_cpus,
        total_sessions,
        running_sessions,
        issue_sessions,
        kb_per_session: (kb_per_session * 10.0).round() / 10.0,
    }
}

/// Run a pure single-process multi-session concurrency & memory benchmark (e.g. 1,200 concurrent tasks).
pub async fn run_scale_benchmark(session_count: usize, duration_secs: u64) -> ProcessStats {
    let sessions: Arc<DashMap<usize, SessionSnapshot>> = Arc::new(DashMap::with_capacity(session_count));
    let mut sys = System::new();
    let baseline = sample_current_process(&mut sys, 0, 0, 0);
    println!(
        "[BENCH] Baseline empty process: PID={} | RSS={:.2} MB | CPUs={}",
        baseline.pid, baseline.rss_mb, baseline.logical_cpus
    );

    let started = Instant::now();
    let mut handles = Vec::with_capacity(session_count);

    for id in 1..=session_count {
        let map = Arc::clone(&sessions);
        handles.push(tokio::spawn(async move {
            let mut state = SelectiveState::default();
            // Simulate realistic Anime Pixel Legends selective replication:
            // 1,900 visual/part/UI nodes dropped, 59 Remotes kept, 4 Attributes kept!
            for n in 0..1900u64 {
                state.ingest_node(n, "Part", "Decor");
            }
            for (i, rname) in ["Story", "Roll", "Claim", "Code", "Level", "Gear", "Pet", "Raid", "WorldBoss", "SetTeam", "Setting", "Data", "Battle", "Afk"]
                .iter()
                .enumerate()
            {
                state.ingest_node(10_000 + i as u64, "RemoteFunction", rname);
            }
            state.set_attribute("Power", serde_json::json!(2500 + id));
            state.set_attribute("Level", serde_json::json!(3));

            map.insert(
                id,
                SessionSnapshot {
                    id,
                    account_id: None,
                    label: format!("naath_{id:04}"),
                    group_name: "Bench".into(),
                    status: "running".into(),
                    proxy_display: format!("proxy-{:03}", id % 60),
                    primary: format!("Story 1-1 | {} gems | 30 heroes", 500 + id),
                    secondary: format!("Lv.3 | Pwr {}", 2500 + id),
                    activity: "Async Tick (2s)".into(),
                    uptime_sec: 0,
                    approx_state_bytes: state.approx_bytes(),
                    last_error: String::new(),
                    pending_logs: Vec::new(),
                },
            );

            // Simulate low-power 2s async heartbeat loop
            let deadline = Instant::now() + Duration::from_secs(duration_secs);
            let mut tick = 0u64;
            while Instant::now() < deadline {
                tokio::time::sleep(Duration::from_secs(2)).await;
                tick += 1;
                if let Some(mut entry) = map.get_mut(&id) {
                    entry.uptime_sec = tick * 2;
                    entry.primary = format!("Story 1-1 | {} gems | 30 heroes", 500 + id + (tick as usize * 15));
                }
            }
        }));
    }

    // Let all tasks initialize & tick
    tokio::time::sleep(Duration::from_millis(1200)).await;
    let mid = sample_current_process(&mut sys, session_count, sessions.len(), 0);
    println!(
        "[BENCH] {session_count} active async sessions (1 process): RSS={:.2} MB ({:.1} KB/tab!) | CPU={:.2}% | spawn_time={:.2}s",
        mid.rss_mb,
        mid.kb_per_session,
        mid.cpu_pct,
        started.elapsed().as_secs_f64()
    );

    for h in handles {
        let _ = h.await;
    }

    sample_current_process(&mut sys, session_count, sessions.len(), 0)
}

/// Real multi-account fleet supervisor (Web Auth + Proxy + Join Allocation + Batched NaathFarm Bridge).
pub async fn run_live_allocation_fleet(
    accounts: Vec<ParsedAccount>,
    proxies: ProxyPool,
    place_id: u64,
    job_id: Option<String>,
    max_concurrent_joins: usize,
    stagger_ms: u64,
    bridge: Option<NaathBridge>,
) {
    let manifest_accounts: Vec<ManifestAccount> = accounts
        .into_iter()
        .enumerate()
        .map(|(idx, acc)| ManifestAccount {
            account_id: None,
            label: acc.label,
            group_name: "NaathEngine".into(),
            cookie: acc.cookie,
            proxy: proxies.pick(idx).map(|p| p.url.clone()),
        })
        .collect();

    run_manifest_fleet_inner(
        manifest_accounts,
        place_id,
        job_id,
        max_concurrent_joins,
        stagger_ms,
        0,
        bridge,
    )
    .await;
}

/// Run a NaathFarm-integrated fleet from a JSON manifest (1 single Rust process, live 2s telemetry push).
pub async fn run_manifest_fleet(manifest: FleetManifest) {
    let bridge = match (&manifest.panel_url, &manifest.panel_token) {
        (Some(u), Some(t)) if !u.is_empty() && !t.is_empty() => {
            NaathBridge::new(u, t, &manifest.node_name).ok()
        }
        _ => None,
    };
    run_manifest_fleet_inner(
        manifest.accounts,
        manifest.place_id,
        manifest.job_id,
        manifest.max_concurrent,
        manifest.stagger_ms,
        manifest.session_seconds,
        bridge,
    )
    .await;
}

fn mask_proxy_display(raw: Option<&str>) -> String {
    let Some(s) = raw.map(str::trim).filter(|v| !v.is_empty()) else {
        return "direct".into();
    };
    let after = s.split("://").nth(1).unwrap_or(s);
    if let Some((_, host)) = after.split_once('@') {
        format!("{} (auth)", host.split('/').next().unwrap_or(host))
    } else {
        after.split('/').next().unwrap_or(after).to_string()
    }
}

async fn run_manifest_fleet_inner(
    accounts: Vec<ManifestAccount>,
    place_id: u64,
    job_id: Option<String>,
    max_concurrent_joins: usize,
    stagger_ms: u64,
    keep_alive_seconds: u64,
    bridge: Option<NaathBridge>,
) {
    let total = accounts.len();
    let sessions: Arc<DashMap<usize, SessionSnapshot>> = Arc::new(DashMap::with_capacity(total));
    let sem = Arc::new(Semaphore::new(max_concurrent_joins.max(1)));
    let done_flag = Arc::new(AtomicBool::new(false));
    let proxy_count = accounts
        .iter()
        .filter(|a| a.proxy.as_deref().map(|s| !s.trim().is_empty()).unwrap_or(false))
        .count();

    // ONE shared QUIC multiplexer for the entire fleet (100-1,200+ sessions on 1 UDP socket)
    let quic_pool = SharedQuicPool::new(&[b"raknet", b"rbx", b"h3"])
        .ok()
        .map(Arc::new);

    println!(
        "[NAATH-ENGINE M2] Launching {total} accounts in 1 Rust process (PID={}, place_id={place_id}, proxied={proxy_count}/{total}, quic_mux={}, max_concurrent={max_concurrent_joins}, stagger={stagger_ms}ms)",
        std::process::id(),
        quic_pool.is_some()
    );

    // Background telemetry pusher (every 2s -> ONE batched HTTP POST to NaathFarm)
    let pusher_handle = if let Some(br) = bridge.clone() {
        let map_push = Arc::clone(&sessions);
        let flag = Arc::clone(&done_flag);
        Some(tokio::spawn(async move {
            let mut sys = System::new();
            let vm_total_gb = {
                sys.refresh_memory();
                (sys.total_memory() as f64) / (1024.0 * 1024.0 * 1024.0)
            };
            while !flag.load(Ordering::Relaxed) {
                tokio::time::sleep(Duration::from_secs(2)).await;
                let running = map_push
                    .iter()
                    .filter(|e| e.status == "running" || e.status == "joining")
                    .count();
                let issues = map_push.iter().filter(|e| e.status == "issue").count();
                let stats = sample_current_process(&mut sys, total, running, issues);
                let per_tab_ram = if running > 0 {
                    ((stats.rss_mb / (running as f64)) * 100.0).round() / 100.0
                } else {
                    0.0
                };
                let per_tab_cpu = if running > 0 {
                    (((stats.cpu_pct as f64) / (running as f64)) * 100.0).round() / 100.0
                } else {
                    0.0
                };
                let mut tabs = Vec::with_capacity(map_push.len());
                for mut entry in map_push.iter_mut() {
                    let logs = std::mem::take(&mut entry.pending_logs);
                    let is_active = entry.status == "running" || entry.status == "joining";
                    tabs.push(BridgeTabTelemetry {
                        account_id: entry.account_id,
                        label: entry.label.clone(),
                        group_name: entry.group_name.clone(),
                        status: entry.status.clone(),
                        primary: entry.primary.clone(),
                        secondary: entry.secondary.clone(),
                        activity: entry.activity.clone(),
                        ram_mb: if is_active { per_tab_ram } else { 0.0 },
                        cpu_pct: if is_active { per_tab_cpu } else { 0.0 },
                        uptime_sec: entry.uptime_sec,
                        last_error: entry.last_error.clone(),
                        logs,
                    });
                }
                let _ = br
                    .push_batch(
                        stats.logical_cpus,
                        (stats.rss_mb / 1024.0 * 1000.0).round() / 1000.0,
                        (vm_total_gb * 10.0).round() / 10.0,
                        &tabs,
                        None,
                    )
                    .await;
            }
        }))
    } else {
        None
    };

    let mut handles = Vec::with_capacity(total);
    for (idx, acc) in accounts.into_iter().enumerate() {
        let id = idx + 1;
        let proxy_url = acc
            .proxy
            .as_deref()
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_string);
        let proxy_disp = mask_proxy_display(proxy_url.as_deref());
        let map = Arc::clone(&sessions);
        let permit_sem = Arc::clone(&sem);
        let jid = job_id.clone();
        let qpool = quic_pool.clone();

        map.insert(
            id,
            SessionSnapshot {
                id,
                account_id: acc.account_id,
                label: acc.label.clone(),
                group_name: acc.group_name.clone(),
                status: "waiting".into(),
                proxy_display: proxy_disp.clone(),
                primary: "-".into(),
                secondary: format!("Proxy: {proxy_disp}"),
                activity: "Queued (Rust 1-Proc)".into(),
                uptime_sec: 0,
                approx_state_bytes: 0,
                last_error: String::new(),
                pending_logs: vec![format!(
                    "[NAATH-ENGINE] Antre di single-process Tokio (Place {place_id}, proxy={proxy_disp})"
                )],
            },
        );

        handles.push(tokio::spawn(async move {
            if stagger_ms > 0 && idx > 0 {
                tokio::time::sleep(Duration::from_millis(stagger_ms * (idx as u64))).await;
            }
            let _permit = permit_sem.acquire().await.ok();
            let started = Instant::now();

            if let Some(mut s) = map.get_mut(&id) {
                s.status = "joining".into();
                s.activity = format!("Auth via {proxy_disp}");
                s.pending_logs
                    .push(format!("[NAATH-ENGINE] Validasi cookie Roblox via {proxy_disp}..."));
            }

            let mut client = match RobloxHttpClient::new(&acc.cookie, proxy_url.as_deref()) {
                Ok(c) => c,
                Err(e) => {
                    let msg = e.to_string();
                    if let Some(mut s) = map.get_mut(&id) {
                        s.status = "issue".into();
                        s.last_error = msg.clone();
                        s.activity = "Proxy/Client Error".into();
                        s.pending_logs.push(format!("[ERROR] {msg}"));
                    }
                    return;
                }
            };

            let ident = match client.validate_session().await {
                Ok(i) => i,
                Err(e) => {
                    let msg = e.to_string();
                    if let Some(mut s) = map.get_mut(&id) {
                        s.status = "issue".into();
                        s.last_error = msg.clone();
                        s.activity = "Auth Failed".into();
                        s.pending_logs.push(format!("[AUTH ERROR] {msg}"));
                    }
                    return;
                }
            };

            if let Some(mut s) = map.get_mut(&id) {
                s.primary = format!("@{} (UID {})", ident.username, ident.user_id);
                s.activity = format!("Allocating Place {place_id}");
                s.pending_logs.push(format!(
                    "[AUTH OK] {} (UID {}) -> request gamejoin Place {place_id}...",
                    ident.username, ident.user_id
                ));
            }

            let alloc = match client.request_join(place_id, jid.as_deref()).await {
                Ok(a) => a,
                Err(e) => {
                    let msg = e.to_string();
                    if let Some(mut s) = map.get_mut(&id) {
                        s.status = "issue".into();
                        s.last_error = msg.clone();
                        s.activity = "Join Failed".into();
                        s.pending_logs.push(format!("[JOIN ERROR] {msg}"));
                    }
                    return;
                }
            };

            let ep = alloc
                .udmux_endpoints
                .first()
                .map(|u| format!("{}:{}", u.address, u.port))
                .unwrap_or_else(|| format!("{}:{}", alloc.machine_address, alloc.server_port));

            let is_ok = alloc.status == 2;
            let status_msg = alloc
                .raw_message
                .clone()
                .unwrap_or_else(|| {
                    if is_ok {
                        "Allocated (M2 QUIC)".into()
                    } else {
                        format!("Join status {}", alloc.status)
                    }
                });

            if let Some(mut s) = map.get_mut(&id) {
                s.status = if is_ok { "running".into() } else { "issue".into() };
                s.primary = format!("@{} | {}", ident.username, ep);
                s.secondary = format!(
                    "Job {} | {}",
                    &alloc.job_id.chars().take(8).collect::<String>(),
                    proxy_disp
                );
                s.activity = status_msg.clone();
                if !is_ok {
                    s.last_error = status_msg.clone();
                }
                s.uptime_sec = started.elapsed().as_secs();
                s.pending_logs.push(format!(
                    "[JOIN {}] status={} endpoint={} job={} ticket={}",
                    if is_ok { "OK" } else { "WARN" },
                    alloc.status,
                    ep,
                    alloc.job_id,
                    alloc.client_ticket_present
                ));
            }

            // Milestone 2: Connect/probe the allocated UDMUX/QUIC endpoint via the shared QUIC multiplexer
            if is_ok {
                let mut quic_held_full = false;
                if let (Some(pool), Some((target_addr, ep_str))) =
                    (qpool.as_ref(), resolve_target_endpoint(&alloc))
                {
                    if let Some(mut s) = map.get_mut(&id) {
                        s.activity = format!("QUIC Handshake -> {ep_str}");
                        s.pending_logs
                            .push(format!("[QUIC] Connecting to {ep_str} via shared multiplexer..."));
                    }
                    let hold_dur = Duration::from_secs(keep_alive_seconds.max(1));
                    let map_cb = Arc::clone(&map);
                    let proxy_cb = proxy_disp.clone();
                    let final_q = connect_and_monitor_quic(
                        pool,
                        target_addr,
                        "roblox.com",
                        hold_dur,
                        |phase, qst| {
                            if let Some(mut s) = map_cb.get_mut(&id) {
                                s.status = phase.as_dashboard_status().into();
                                s.uptime_sec = started.elapsed().as_secs();
                                if phase == SessionPhase::QuicConnected {
                                    s.secondary = format!(
                                        "QUIC {:.1}ms · TX {}B/RX {}B | {}",
                                        qst.rtt_ms, qst.tx_bytes, qst.rx_bytes, proxy_cb
                                    );
                                    s.activity = format!(
                                        "QUIC Live ({:.1}ms · alpn={})",
                                        qst.rtt_ms,
                                        qst.alpn.as_deref().unwrap_or("none")
                                    );
                                } else {
                                    let short_note: String = qst.note.chars().take(48).collect();
                                    s.secondary = format!(
                                        "RTT {:.1}ms · {} | {}",
                                        qst.rtt_ms,
                                        qst.cert_fp.as_deref().unwrap_or("no-cert"),
                                        proxy_cb
                                    );
                                    s.activity = format!("M2 Probed: {short_note}");
                                }
                            }
                        },
                    )
                    .await;

                    if let Some(mut s) = map.get_mut(&id) {
                        s.pending_logs.push(format!(
                            "[QUIC RESULT] connected={} rtt={:.1}ms alpn={} cert={} tx={}d/{}B rx={}d/{}B note={}",
                            final_q.connected,
                            final_q.rtt_ms,
                            final_q.alpn.as_deref().unwrap_or("-"),
                            final_q.cert_fp.as_deref().unwrap_or("-"),
                            final_q.tx_dgrams,
                            final_q.tx_bytes,
                            final_q.rx_dgrams,
                            final_q.rx_bytes,
                            final_q.note
                        ));
                    }
                    if final_q.connected && started.elapsed().as_secs() >= keep_alive_seconds {
                        quic_held_full = true;
                    }
                }

                // Keep lightweight async session alive for remaining keep_alive_seconds
                if !quic_held_full && keep_alive_seconds > 0 {
                    let remaining = keep_alive_seconds.saturating_sub(started.elapsed().as_secs());
                    let deadline = Instant::now() + Duration::from_secs(remaining);
                    while Instant::now() < deadline {
                        tokio::time::sleep(Duration::from_secs(2)).await;
                        if let Some(mut s) = map.get_mut(&id) {
                            s.uptime_sec = started.elapsed().as_secs();
                        }
                    }
                }
            }
        }));
    }

    // Wait for all tasks or Ctrl+C
    tokio::select! {
        _ = async {
            for h in handles {
                let _ = h.await;
            }
        } => {}
        _ = tokio::signal::ctrl_c() => {
            println!("[NAATH-ENGINE] Shutdown signal received.");
        }
    }

    done_flag.store(true, Ordering::Relaxed);
    if let Some(ph) = pusher_handle {
        ph.abort();
    }

    let mut sys = System::new();
    let running = sessions.iter().filter(|e| e.status == "running").count();
    let issues = sessions.iter().filter(|e| e.status == "issue").count();
    let stats = sample_current_process(&mut sys, total, running, issues);
    println!(
        "[NAATH-ENGINE DONE] total={} running={} issues={} | RSS={:.2} MB ({:.1} KB/tab) | CPU={:.2}%",
        total, running, issues, stats.rss_mb, stats.kb_per_session, stats.cpu_pct
    );

    if let Some(br) = bridge {
        let tabs: Vec<BridgeTabTelemetry> = sessions
            .iter_mut()
            .map(|mut e| BridgeTabTelemetry {
                account_id: e.account_id,
                label: e.label.clone(),
                group_name: e.group_name.clone(),
                status: e.status.clone(),
                primary: e.primary.clone(),
                secondary: e.secondary.clone(),
                activity: e.activity.clone(),
                ram_mb: if e.status == "running" {
                    (stats.rss_mb / (running.max(1) as f64) * 100.0).round() / 100.0
                } else {
                    0.0
                },
                cpu_pct: 0.0,
                uptime_sec: e.uptime_sec,
                last_error: e.last_error.clone(),
                logs: std::mem::take(&mut e.pending_logs),
            })
            .collect();
        let _ = br
            .push_batch(
                stats.logical_cpus,
                stats.rss_mb / 1024.0,
                0.0,
                &tabs,
                Some(&format!(
                    "NaathEngine selesai: {running}/{total} aktif, RSS {:.2} MB",
                    stats.rss_mb
                )),
            )
            .await;
    }
}
