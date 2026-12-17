//! `naath-core` — Clean-room, single-process multi-session headless Roblox engine in Pure Rust.
//!
//! Architecture goals vs. per-process clients:
//! - Single Tokio async process hosting 100-1,200+ concurrent sessions (zero process duplication).
//! - Zero C/C++ VM, zero 3D world geometry, zero physics, zero UI/asset storage.
//! - Selective replication state: keeps only Remotes, LocalPlayer attributes, and gameplay state.
//! - Native per-session HTTP/HTTPS/SOCKS5 proxy routing & NaathFarm batched TrackStats bridge.

pub mod auth;
pub mod bridge;
pub mod filter;
pub mod fleet;
pub mod proxy;
pub mod session;
pub mod solver;
pub mod transport;
pub mod vault;

use thiserror::Error;

#[derive(Debug, Error)]
pub enum NaathError {
    #[error("authentication failed: {0}")]
    Auth(String),
    #[error("join allocation failed: {0}")]
    Join(String),
    #[error("proxy error: {0}")]
    Proxy(String),
    #[error("vault crypto error: {0}")]
    Crypto(String),
    #[error("transport error: {0}")]
    Transport(String),
    #[error("http error: {0}")]
    Http(#[from] reqwest::Error),
    #[error("io error: {0}")]
    Io(#[from] std::io::Error),
}

pub type Result<T> = std::result::Result<T, NaathError>;
