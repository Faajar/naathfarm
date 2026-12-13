//! Flexible HTTP/HTTPS/SOCKS5 Proxy Pool with sticky per-session round-robin & health tracking.

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

#[derive(Debug, Clone)]
pub struct ProxyEntry {
    pub display: String,
    pub url: String,
    pub failures: Arc<AtomicU64>,
}

impl ProxyEntry {
    pub fn new(display: String, url: String) -> Self {
        Self {
            display,
            url,
            failures: Arc::new(AtomicU64::new(0)),
        }
    }

    pub fn record_failure(&self) {
        self.failures.fetch_add(1, Ordering::Relaxed);
    }

    pub fn failure_count(&self) -> u64 {
        self.failures.load(Ordering::Relaxed)
    }
}

/// Parse flexible proxy strings:
/// - `http://user:pass@ip:port`, `https://...`, `socks5://user:pass@ip:port`
/// - `ip:port:user:pass` -> `http://user:pass@ip:port`
/// - `user:pass@ip:port` -> `http://user:pass@ip:port`
/// - `ip:port`           -> `http://ip:port`
pub fn parse_proxy_line(raw: &str) -> Option<ProxyEntry> {
    let s = raw.trim();
    if s.is_empty() || s.starts_with('#') {
        return None;
    }

    if s.starts_with("http://") || s.starts_with("https://") || s.starts_with("socks5://") {
        let after = s.split("://").nth(1)?;
        let display = if let Some((_, host_part)) = after.split_once('@') {
            let host = host_part.split('/').next().unwrap_or(host_part);
            format!("{host} (auth)")
        } else {
            after.split('/').next().unwrap_or(after).to_string()
        };
        return Some(ProxyEntry::new(display, s.to_string()));
    }

    if let Some((_, host_part)) = s.split_once('@') {
        let host = host_part.split('/').next().unwrap_or(host_part);
        return Some(ProxyEntry::new(format!("{host} (auth)"), format!("http://{s}")));
    }

    let parts: Vec<&str> = s.split(':').map(str::trim).collect();
    if parts.len() == 4 && !parts[0].is_empty() && parts[1].parse::<u16>().is_ok() {
        let (ip, port, user, pass) = (parts[0], parts[1], parts[2], parts[3]);
        return Some(ProxyEntry::new(
            format!("{ip}:{port} (auth)"),
            format!("http://{user}:{pass}@{ip}:{port}"),
        ));
    }
    if parts.len() == 2 && !parts[0].is_empty() && parts[1].parse::<u16>().is_ok() {
        let (ip, port) = (parts[0], parts[1]);
        return Some(ProxyEntry::new(
            format!("{ip}:{port}"),
            format!("http://{ip}:{port}"),
        ));
    }
    None
}

#[derive(Debug, Default, Clone)]
pub struct ProxyPool {
    entries: Vec<ProxyEntry>,
}

impl ProxyPool {
    pub fn from_text(raw: &str) -> Self {
        let entries = raw.lines().filter_map(parse_proxy_line).collect();
        Self { entries }
    }

    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Sticky round-robin assignment: account_id maps deterministically to a proxy.
    pub fn pick(&self, account_id: usize) -> Option<&ProxyEntry> {
        if self.entries.is_empty() {
            return None;
        }
        Some(&self.entries[account_id % self.entries.len()])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_various_proxy_formats() {
        let pool = ProxyPool::from_text(
            "10.0.0.1:8080:alice:secret\n\
             socks5://bob:pw@10.0.0.2:1080\n\
             10.0.0.3:3128\n",
        );
        assert_eq!(pool.len(), 3);
        assert_eq!(pool.pick(0).unwrap().url, "http://alice:secret@10.0.0.1:8080");
        assert_eq!(pool.pick(0).unwrap().display, "10.0.0.1:8080 (auth)");
        assert_eq!(pool.pick(1).unwrap().url, "socks5://bob:pw@10.0.0.2:1080");
        assert_eq!(pool.pick(2).unwrap().url, "http://10.0.0.3:3128");
    }
}
