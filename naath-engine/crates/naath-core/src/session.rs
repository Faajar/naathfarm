//! Milestone 2 Session State Machine & Transport Lifecycle Manager.
//!
//! Coordinates per-account:
//!   Authenticating -> Allocating -> ConnectingTransport (QUIC/UDP) -> Active Loop -> Reconnecting

use serde::Serialize;
use std::net::SocketAddr;
use std::time::{Duration, Instant};

use crate::auth::JoinAllocation;
use crate::transport::{QuicConnStats, SharedQuicPool};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum SessionPhase {
    Idle,
    Authenticating,
    Allocating,
    ConnectingTransport,
    QuicConnected,
    AllocatedStandby,
    Reconnecting,
    Issue,
    Stopped,
}

impl SessionPhase {
    pub fn as_dashboard_status(self) -> &'static str {
        match self {
            SessionPhase::Idle => "idle",
            SessionPhase::Authenticating
            | SessionPhase::Allocating
            | SessionPhase::ConnectingTransport => "joining",
            SessionPhase::QuicConnected | SessionPhase::AllocatedStandby => "running",
            SessionPhase::Reconnecting => "waiting",
            SessionPhase::Issue => "issue",
            SessionPhase::Stopped => "stopped",
        }
    }
}

/// Resolve the preferred UDP/QUIC endpoint (`UdmuxEndpoints[0]` first, fallback `MachineAddress:ServerPort`).
pub fn resolve_target_endpoint(alloc: &JoinAllocation) -> Option<(SocketAddr, String)> {
    if let Some(ep) = alloc.udmux_endpoints.first() {
        let raw = format!("{}:{}", ep.address, ep.port);
        if let Ok(addr) = raw.parse::<SocketAddr>() {
            return Some((addr, raw));
        }
    }
    if !alloc.machine_address.is_empty() && alloc.server_port > 0 {
        let raw = format!("{}:{}", alloc.machine_address, alloc.server_port);
        if let Ok(addr) = raw.parse::<SocketAddr>() {
            return Some((addr, raw));
        }
    }
    None
}

/// Probe and (if accepted) hold a live QUIC session over the shared multiplexer until deadline or close.
pub async fn connect_and_monitor_quic<F>(
    quic_pool: &SharedQuicPool,
    remote: SocketAddr,
    server_name: &str,
    keep_alive: Duration,
    mut on_update: F,
) -> QuicConnStats
where
    F: FnMut(SessionPhase, &QuicConnStats),
{
    match quic_pool
        .connect_timeout(remote, server_name, Duration::from_secs(5))
        .await
    {
        Ok((conn, initial_stats)) => {
            on_update(SessionPhase::QuicConnected, &initial_stats);
            let deadline = Instant::now() + keep_alive;

            // Drain incoming datagrams/streams lightly while keeping connection stats fresh
            while Instant::now() < deadline && conn.close_reason().is_none() {
                tokio::select! {
                    _ = tokio::time::sleep(Duration::from_secs(2)) => {
                        let st = quic_pool.snapshot_stats(&conn, "QUIC keepalive active");
                        on_update(SessionPhase::QuicConnected, &st);
                    }
                    dgram = conn.read_datagram() => {
                        match dgram {
                            Ok(_bytes) => {
                                let st = quic_pool.snapshot_stats(&conn, "QUIC datagram rx");
                                on_update(SessionPhase::QuicConnected, &st);
                            }
                            Err(_) => break,
                        }
                    }
                }
            }

            let reason = conn
                .close_reason()
                .map(|r| format!("QUIC closed: {r}"))
                .unwrap_or_else(|| "QUIC session finished".into());
            let final_stats = quic_pool.snapshot_stats(&conn, &reason);
            conn.close(0u32.into(), b"naath-done");
            final_stats
        }
        Err(err_stats) => {
            on_update(SessionPhase::AllocatedStandby, &err_stats);
            err_stats
        }
    }
}
