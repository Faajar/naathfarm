//! Pure-Rust Async QUIC (`quinn`) + UDP Transport Multiplexer & Wire Framing Pipeline.
//!
//! Milestone 2 architecture:
//! - ONE shared `quinn::Endpoint` (`SharedQuicPool`) multiplexes 100-1,200+ concurrent QUIC
//!   connections over a single OS UDP socket + Tokio reactor.
//! - Ultra-lean per-connection flow-control windows (64 KiB stream / 256 KiB conn / 32 KiB dgram)
//!   so 1,200 sessions stay lightweight in RAM.
//! - Pure-Rust Zstd frame decompression (`ruzstd`, bounded output cap) + binary `WireFrame` codec.

use bytes::{Buf, BufMut, Bytes, BytesMut};
use quinn::{ClientConfig, Connection, Endpoint, TransportConfig, VarInt};
use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::{DigitallySignedStruct, SignatureScheme};
use ruzstd::StreamingDecoder;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::io::Read;
use std::net::{IpAddr, Ipv4Addr, SocketAddr};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tokio::net::UdpSocket;

use crate::{NaathError, Result};

/// WireFrame flags
pub const FRAME_FLAG_ZSTD: u8 = 0x01;

/// Pure-Rust Zstd decompression with hard output cap to prevent zip-bomb OOM across 1,200 tabs.
pub fn decompress_zstd_bounded(compressed: &[u8], max_output_bytes: usize) -> Result<Vec<u8>> {
    let mut decoder = StreamingDecoder::new(compressed)
        .map_err(|e| NaathError::Transport(format!("zstd header error: {e}")))?;
    let mut out = Vec::with_capacity(compressed.len().saturating_mul(2).min(max_output_bytes));
    let mut chunk = [0u8; 4096];
    loop {
        let n = decoder
            .read(&mut chunk)
            .map_err(|e| NaathError::Transport(format!("zstd decode error: {e}")))?;
        if n == 0 {
            break;
        }
        if out.len() + n > max_output_bytes {
            return Err(NaathError::Transport(format!(
                "zstd payload exceeded {max_output_bytes} byte cap"
            )));
        }
        out.extend_from_slice(&chunk[..n]);
    }
    Ok(out)
}

/// Binary framed message envelope for Milestone 2/3 channels.
/// Layout: `[app: u8][flags: u8][channel: u32 BE][len: u32 BE][payload: len bytes]`
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WireFrame {
    pub application: u8,
    pub flags: u8,
    pub channel: u32,
    pub payload: Bytes,
}

impl WireFrame {
    pub const HEADER_LEN: usize = 10;

    pub fn new(application: u8, channel: u32, payload: impl Into<Bytes>) -> Self {
        Self {
            application,
            flags: 0,
            channel,
            payload: payload.into(),
        }
    }

    pub fn encode(&self) -> Bytes {
        let mut buf = BytesMut::with_capacity(Self::HEADER_LEN + self.payload.len());
        buf.put_u8(self.application);
        buf.put_u8(self.flags);
        buf.put_u32(self.channel);
        buf.put_u32(self.payload.len() as u32);
        buf.extend_from_slice(&self.payload);
        buf.freeze()
    }

    pub fn decode(mut data: Bytes, max_payload_bytes: usize) -> Result<Self> {
        if data.len() < Self::HEADER_LEN {
            return Err(NaathError::Transport("wire frame truncated header".into()));
        }
        let application = data.get_u8();
        let flags = data.get_u8();
        let channel = data.get_u32();
        let len = data.get_u32() as usize;
        if len > max_payload_bytes || data.len() < len {
            return Err(NaathError::Transport(format!(
                "wire frame invalid length {len} (avail={}, max={max_payload_bytes})",
                data.len()
            )));
        }
        let raw_payload = data.split_to(len);
        let payload = if (flags & FRAME_FLAG_ZSTD) != 0 {
            Bytes::from(decompress_zstd_bounded(&raw_payload, max_payload_bytes)?)
        } else {
            raw_payload
        };
        Ok(Self {
            application,
            flags: flags & !FRAME_FLAG_ZSTD,
            channel,
            payload,
        })
    }
}

/// Diagnostic TLS certificate observer for game-server QUIC endpoints (which often use ephemeral
/// or internal PKI certificates not signed by public WebPKI roots).
#[derive(Debug)]
struct DiagnosticCertVerifier {
    last_cert_sha256: Arc<Mutex<Option<String>>>,
}

impl ServerCertVerifier for DiagnosticCertVerifier {
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        _intermediates: &[CertificateDer<'_>],
        _server_name: &ServerName<'_>,
        _ocsp_response: &[u8],
        _now: UnixTime,
    ) -> std::result::Result<ServerCertVerified, rustls::Error> {
        let mut hasher = Sha256::new();
        hasher.update(end_entity.as_ref());
        let fp = format!("{:x}", hasher.finalize());
        if let Ok(mut guard) = self.last_cert_sha256.lock() {
            *guard = Some(fp[..16].to_string());
        }
        Ok(ServerCertVerified::assertion())
    }

    fn verify_tls12_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, rustls::Error> {
        Ok(HandshakeSignatureValid::assertion())
    }

    fn verify_tls13_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, rustls::Error> {
        Ok(HandshakeSignatureValid::assertion())
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        vec![
            SignatureScheme::RSA_PKCS1_SHA256,
            SignatureScheme::ECDSA_NISTP256_SHA256,
            SignatureScheme::RSA_PSS_SHA256,
            SignatureScheme::ED25519,
            SignatureScheme::ECDSA_NISTP384_SHA384,
            SignatureScheme::RSA_PSS_SHA384,
        ]
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct QuicConnStats {
    pub remote: String,
    pub connected: bool,
    pub rtt_ms: f64,
    pub alpn: Option<String>,
    pub cert_fp: Option<String>,
    pub max_datagram_size: Option<usize>,
    pub tx_dgrams: u64,
    pub rx_dgrams: u64,
    pub tx_bytes: u64,
    pub rx_bytes: u64,
    pub lost_packets: u64,
    pub note: String,
}

/// Shared single-socket QUIC client multiplexer capable of hosting 1,200+ connections in ONE process.
#[derive(Clone)]
pub struct SharedQuicPool {
    endpoint: Endpoint,
    last_cert_sha256: Arc<Mutex<Option<String>>>,
}

impl SharedQuicPool {
    pub fn new(alpn_protocols: &[&[u8]]) -> Result<Self> {
        let _ = rustls::crypto::ring::default_provider().install_default();

        let last_cert_sha256 = Arc::new(Mutex::new(None));
        let verifier = Arc::new(DiagnosticCertVerifier {
            last_cert_sha256: Arc::clone(&last_cert_sha256),
        });

        let mut tls_cfg = rustls::ClientConfig::builder()
            .dangerous()
            .with_custom_certificate_verifier(verifier)
            .with_no_client_auth();

        if !alpn_protocols.is_empty() {
            tls_cfg.alpn_protocols = alpn_protocols.iter().map(|p| p.to_vec()).collect();
        }

        let quic_crypto = quinn::crypto::rustls::QuicClientConfig::try_from(tls_cfg)
            .map_err(|e| NaathError::Transport(format!("QUIC TLS config error: {e}")))?;

        let mut transport = TransportConfig::default();
        // Ultra-lean memory windows so 1,200 concurrent connections stay tiny in RAM
        transport.max_concurrent_bidi_streams(VarInt::from_u32(16));
        transport.max_concurrent_uni_streams(VarInt::from_u32(16));
        transport.stream_receive_window(VarInt::from_u32(64 * 1024));
        transport.receive_window(VarInt::from_u32(256 * 1024));
        transport.datagram_receive_buffer_size(Some(32 * 1024));
        transport.keep_alive_interval(Some(Duration::from_secs(5)));
        if let Ok(idle) = Duration::from_secs(30).try_into() {
            transport.max_idle_timeout(Some(idle));
        }

        let mut client_cfg = ClientConfig::new(Arc::new(quic_crypto));
        client_cfg.transport_config(Arc::new(transport));

        let bind_addr = SocketAddr::new(IpAddr::V4(Ipv4Addr::UNSPECIFIED), 0);
        let mut endpoint = Endpoint::client(bind_addr)
            .map_err(|e| NaathError::Transport(format!("QUIC bind error: {e}")))?;
        endpoint.set_default_client_config(client_cfg);

        Ok(Self {
            endpoint,
            last_cert_sha256,
        })
    }

    /// Connect to a remote QUIC endpoint with a bounded timeout and return live handle or diagnostics.
    pub async fn connect_timeout(
        &self,
        remote: SocketAddr,
        server_name: &str,
        timeout: Duration,
    ) -> std::result::Result<(Connection, QuicConnStats), QuicConnStats> {
        let started = Instant::now();
        let connecting = match self.endpoint.connect(remote, server_name) {
            Ok(c) => c,
            Err(e) => {
                return Err(QuicConnStats {
                    remote: remote.to_string(),
                    connected: false,
                    rtt_ms: started.elapsed().as_secs_f64() * 1000.0,
                    alpn: None,
                    cert_fp: None,
                    max_datagram_size: None,
                    tx_dgrams: 0,
                    rx_dgrams: 0,
                    tx_bytes: 0,
                    rx_bytes: 0,
                    lost_packets: 0,
                    note: format!("connect init error: {e}"),
                });
            }
        };

        match tokio::time::timeout(timeout, connecting).await {
            Ok(Ok(conn)) => {
                let stats = self.snapshot_stats(&conn, "QUIC handshake established");
                Ok((conn, stats))
            }
            Ok(Err(e)) => {
                let fp = self.last_cert_sha256.lock().ok().and_then(|g| g.clone());
                Err(QuicConnStats {
                    remote: remote.to_string(),
                    connected: false,
                    rtt_ms: (started.elapsed().as_secs_f64() * 1000.0 * 10.0).round() / 10.0,
                    alpn: None,
                    cert_fp: fp,
                    max_datagram_size: None,
                    tx_dgrams: 0,
                    rx_dgrams: 0,
                    tx_bytes: 0,
                    rx_bytes: 0,
                    lost_packets: 0,
                    note: format!("QUIC peer response: {e}"),
                })
            }
            Err(_) => {
                let fp = self.last_cert_sha256.lock().ok().and_then(|g| g.clone());
                Err(QuicConnStats {
                    remote: remote.to_string(),
                    connected: false,
                    rtt_ms: (started.elapsed().as_secs_f64() * 1000.0 * 10.0).round() / 10.0,
                    alpn: None,
                    cert_fp: fp,
                    max_datagram_size: None,
                    tx_dgrams: 0,
                    rx_dgrams: 0,
                    tx_bytes: 0,
                    rx_bytes: 0,
                    lost_packets: 0,
                    note: format!("QUIC handshake timed out ({}ms)", timeout.as_millis()),
                })
            }
        }
    }

    pub fn snapshot_stats(&self, conn: &Connection, note: &str) -> QuicConnStats {
        let s = conn.stats();
        let alpn = conn
            .handshake_data()
            .and_then(|d| d.downcast::<quinn::crypto::rustls::HandshakeData>().ok())
            .and_then(|hd| hd.protocol)
            .map(|p| String::from_utf8_lossy(&p).to_string());
        let fp = self.last_cert_sha256.lock().ok().and_then(|g| g.clone());
        let rtt_ms = (conn.rtt().as_secs_f64() * 1000.0 * 10.0).round() / 10.0;
        QuicConnStats {
            remote: conn.remote_address().to_string(),
            connected: conn.close_reason().is_none(),
            rtt_ms,
            alpn,
            cert_fp: fp,
            max_datagram_size: conn.max_datagram_size(),
            tx_dgrams: s.udp_tx.datagrams,
            rx_dgrams: s.udp_rx.datagrams,
            tx_bytes: s.udp_tx.bytes,
            rx_bytes: s.udp_rx.bytes,
            lost_packets: s.path.lost_packets,
            note: note.to_string(),
        }
    }
}

/// Lightweight raw async UDP endpoint handle (one socket per session, shared Tokio epoll/IOCP reactor).
pub struct UdpSessionSocket {
    socket: UdpSocket,
    remote: SocketAddr,
    created: Instant,
}

impl UdpSessionSocket {
    pub async fn bind_and_connect(remote: SocketAddr) -> Result<Self> {
        let bind_addr = if remote.is_ipv4() {
            "0.0.0.0:0"
        } else {
            "[::]:0"
        };
        let socket = UdpSocket::bind(bind_addr).await?;
        socket.connect(remote).await?;
        Ok(Self {
            socket,
            remote,
            created: Instant::now(),
        })
    }

    pub fn remote_addr(&self) -> SocketAddr {
        self.remote
    }

    pub fn elapsed(&self) -> Duration {
        self.created.elapsed()
    }

    pub async fn send_datagram(&self, data: &[u8]) -> Result<usize> {
        Ok(self.socket.send(data).await?)
    }

    pub async fn recv_datagram_timeout(
        &self,
        buf: &mut [u8],
        timeout: Duration,
    ) -> Result<Option<usize>> {
        match tokio::time::timeout(timeout, self.socket.recv(buf)).await {
            Ok(Ok(n)) => Ok(Some(n)),
            Ok(Err(e)) => Err(NaathError::Io(e)),
            Err(_) => Ok(None),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wire_frame_roundtrip() {
        let frame = WireFrame::new(4, 6, Bytes::from_static(b"hello-naath-m2"));
        let encoded = frame.encode();
        let decoded = WireFrame::decode(encoded, 4096).unwrap();
        assert_eq!(decoded, frame);
    }

    #[test]
    fn wire_frame_rejects_oversize() {
        let frame = WireFrame::new(4, 6, Bytes::from_static(b"1234567890"));
        let encoded = frame.encode();
        assert!(WireFrame::decode(encoded, 4).is_err());
    }
}
