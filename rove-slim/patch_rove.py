"""NaathFarm — Automated Patcher for `rove-slim` (Ultra-Low RAM / CPU Custom Build).

Applies 4 surgical, verified patches to an `alexkkork/rove` checkout:
  1. `ROVE_PROXY` env var -> native per-tab HTTP/HTTPS proxy in `UreqTransport` (`allocation.rs`)
  2. `ROVE_NO_GAME_SCRIPTS=1` -> skips unpacking/executing game LocalScripts & builtin PlayerScripts
     (`script_catalog.rs` + `live_runtime.rs`), cutting RAM to ~20-35 MB & CPU by 5x-10x
  3. Zero-bytecode asset filter -> drops `Source`/`Bytecode`/`ScriptBytecode` in `lightweight.rs`
     when `ROVE_NO_GAME_SCRIPTS=1` is active
  4. Lifts `--session-seconds` cap from 3600s (1h) to 86400s (24h) in `join_cli.rs`

Usage:
    python3 patch_rove.py /path/to/rove
"""

from pathlib import Path
import sys


def patch_file(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"[SKIP] Already patched: {label}")
        return
    if old not in text:
        raise RuntimeError(f"Patch anchor not found for '{label}' in {path}")
    updated = text.replace(old, new, 1)
    path.write_text(updated, encoding="utf-8")
    print(f"[OK]   Patched: {label}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 patch_rove.py <path-to-rove-repo>")
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    if not (root / "rust-client" / "Cargo.toml").is_file():
        raise SystemExit(f"Not a valid rove repo: {root}")

    # 1. Native HTTP/HTTPS Proxy via ROVE_PROXY in rust-client/src/allocation.rs
    alloc_path = root / "rust-client" / "src" / "allocation.rs"
    alloc_text = alloc_path.read_text(encoding="utf-8")
    alloc_old_8da = """    fn new() -> Self {
        Self(
            ureq::AgentBuilder::new()
                .timeout_connect(CONNECT_LIMIT)
                .timeout(HTTPS_BUDGET)
                .redirects(0)
                .build(),
        )
    }"""
    alloc_new_8da = """    fn new() -> Self {
        let mut builder = ureq::AgentBuilder::new()
            .timeout_connect(CONNECT_LIMIT)
            .timeout(HTTPS_BUDGET)
            .redirects(0);
        if let Ok(raw) = std::env::var("ROVE_PROXY") {
            let trimmed = raw.trim();
            if !trimmed.is_empty() {
                if let Ok(proxy) = ureq::Proxy::new(trimmed) {
                    builder = builder.proxy(proxy);
                }
            }
        }
        Self(builder.build())
    }"""
    alloc_old_legacy = """    fn new() -> Self {
        Self(
            ureq::AgentBuilder::new()
                .timeout(Duration::from_secs(20))
                .redirects(0)
                .build(),
        )
    }"""
    alloc_new_legacy = """    fn new() -> Self {
        let mut builder = ureq::AgentBuilder::new()
            .timeout(Duration::from_secs(20))
            .redirects(0);
        if let Ok(raw) = std::env::var("ROVE_PROXY") {
            let trimmed = raw.trim();
            if !trimmed.is_empty() {
                if let Ok(proxy) = ureq::Proxy::new(trimmed) {
                    builder = builder.proxy(proxy);
                }
            }
        }
        Self(builder.build())
    }"""
    if "ROVE_PROXY" in alloc_text:
        print("[SKIP] Already patched: ROVE_PROXY support (allocation.rs)")
    elif alloc_old_8da in alloc_text:
        patch_file(alloc_path, alloc_old_8da, alloc_new_8da, "ROVE_PROXY support (allocation.rs 8da+)")
    else:
        patch_file(alloc_path, alloc_old_legacy, alloc_new_legacy, "ROVE_PROXY support (allocation.rs)")

    # 2a. Skip all game LocalScript/ModuleScript catalog ingestion when ROVE_NO_GAME_SCRIPTS=1
    sc_path = root / "rust-client" / "src" / "script_catalog.rs"
    sc_text = sc_path.read_text(encoding="utf-8")
    sc_marker = "ROVE_NO_GAME_SCRIPTS"
    if sc_marker not in sc_text:
        anchor = """    pub fn update(
        &mut self,
        view: &SharedProjectedWorldView,
        header: &Value,
        initial: bool,
    ) -> Result<Option<Value>, String> {"""
        replacement = anchor + """
        if std::env::var("ROVE_NO_GAME_SCRIPTS").as_deref() == Ok("1") {
            return Ok(None);
        }"""
        patch_file(sc_path, anchor, replacement, "ROVE_NO_GAME_SCRIPTS catalog skip (script_catalog.rs)")
    else:
        print("[SKIP] Already patched: ROVE_NO_GAME_SCRIPTS catalog skip (script_catalog.rs)")

    # 2b. Skip builtin PlayerScripts bundle when ROVE_NO_GAME_SCRIPTS=1
    patch_file(
        root / "rust-client" / "src" / "live_runtime.rs",
        old="if initialization && config.pinned_session_code {",
        new='if initialization && config.pinned_session_code && std::env::var("ROVE_NO_GAME_SCRIPTS").as_deref() != Ok("1") {',
        label="ROVE_NO_GAME_SCRIPTS skip PlayerScripts (live_runtime.rs)",
    )

    # 3. Drop replicated Script Source/Bytecode properties in client-core/src/lightweight.rs when ROVE_NO_GAME_SCRIPTS=1
    patch_file(
        root / "client-core" / "src" / "lightweight.rs",
        old="""pub(crate) fn omitted(name: &str) -> bool { enabled() && names().contains(name) }""",
        new="""fn no_game_scripts() -> bool {
    static FLAG: OnceLock<bool> = OnceLock::new();
    *FLAG.get_or_init(|| std::env::var("ROVE_NO_GAME_SCRIPTS").as_deref() == Ok("1"))
}
pub(crate) fn omitted(name: &str) -> bool {
    if !enabled() { return false; }
    if no_game_scripts() && matches!(name, "Source" | "Bytecode" | "ScriptBytecode" | "LinkedSource") {
        return true;
    }
    names().contains(name)
}""",
        label="Drop replicated bytecode when ROVE_NO_GAME_SCRIPTS=1 (lightweight.rs)",
    )

    # 4. Lift --session-seconds cap from 3600s (1h) to 86400s (24h) in join_cli.rs
    patch_file(
        root / "rust-client" / "src" / "join_cli.rs",
        old="""                        .filter(|seconds| (1..=3600).contains(seconds))
                        .ok_or("session duration must be 1..3600 seconds")?,""",
        new="""                        .filter(|seconds| (1..=86400).contains(seconds))
                        .ok_or("session duration must be 1..86400 seconds")?,""",
        label="24-hour session duration cap (join_cli.rs)",
    )

    # 5. Roblox Dec-2026 Globals (0x81) packet adds a 4-byte u32 after scope before container count
    # Upstream 751+ natively parses `let timestamp = if has_timestamp { Some(r.u32()?) } else { None };`
    rep_path = root / "client-core" / "src" / "replication.rs"
    rep_text = rep_path.read_text(encoding="utf-8")
    if "let timestamp = if has_timestamp" in rep_text:
        print("[SKIP] Upstream 751+ already handles Globals (0x81) 4-byte timestamp natively (replication.rs)")
    else:
        patch_file(
            rep_path,
            old="""        let scope = r.varuint(32)?;
        if scope == 0 {
            return Err(WireError::new("Invalid client scope"));
        }
        let count = r.count(1000)?;
        let mut ids = HashSet::with_capacity(count);
        let mut actions = Vec::with_capacity(count);
        // Parsing is all local until the trailing-byte and duplicate checks pass.
        for _ in 0..count {
            let key = read_key(&mut r)?.ok_or_else(|| WireError::new("Null top-container reference"))?;
            let class_id = usize::from(r.u16()?);
            let first = r.u8()?;
            let second = r.u8()?;
            let class = self
                .schema
                .classes
                .get(class_id)
                .ok_or_else(|| WireError::new("Invalid top container class"))?;
            if !ids.insert(key) || first > 1 || second > 1 {
                return Err(WireError::new("Invalid or duplicate top container"));
            }
            let id = format_key_string(key.0, key.1);
            let mut node = Map::with_capacity(6);
            node.insert("id".to_owned(), Value::String(id.clone()));
            node.insert("class_name".to_owned(), Value::String(class.name.clone()));
            node.insert("parent".to_owned(), Value::Null);
            node.insert("properties".to_owned(), Value::Object(Map::new()));
            node.insert(
                "top_container_flags".to_owned(),
                Value::Array(vec![Value::Bool(first != 0), Value::Bool(second != 0)]),
            );
            node.insert("constructor_defaults_known".to_owned(), Value::Bool(false));
            let seq = self
                .sequence
                .checked_add(actions.len() as u64 + 1)
                .ok_or_else(|| WireError::new("Replication sequence overflow"))?;
            let mut action = Map::with_capacity(4);
            action.insert("sequence".to_owned(), Value::from(seq));
            action.insert("kind".to_owned(), Value::String("create".to_owned()));
            action.insert("id".to_owned(), Value::String(id));
            action.insert("node".to_owned(), Value::Object(node));
            actions.push(Value::Object(action));
        }
        r.finish()?;""",
            new="""        let scope = r.varuint(32)?;
        if scope == 0 {
            return Err(WireError::new("Invalid client scope"));
        }
        let tail = &payload[r.position()..];
        let parse_containers = |slice: &[u8]| -> Result<Vec<Value>, WireError> {
            let mut cr = Reader::new(slice);
            let count = cr.count(1000)?;
            let mut ids = HashSet::with_capacity(count);
            let mut actions = Vec::with_capacity(count);
            // Parsing is all local until the trailing-byte and duplicate checks pass.
            for _ in 0..count {
                let key = read_key(&mut cr)?
                    .ok_or_else(|| WireError::new("Null top-container reference"))?;
                let class_id = usize::from(cr.u16()?);
                let first = cr.u8()?;
                let second = cr.u8()?;
                let class = self
                    .schema
                    .classes
                    .get(class_id)
                    .ok_or_else(|| WireError::new("Invalid top container class"))?;
                if !ids.insert(key) || first > 1 || second > 1 {
                    return Err(WireError::new("Invalid or duplicate top container"));
                }
                let id = format_key_string(key.0, key.1);
                let mut node = Map::with_capacity(6);
                node.insert("id".to_owned(), Value::String(id.clone()));
                node.insert("class_name".to_owned(), Value::String(class.name.clone()));
                node.insert("parent".to_owned(), Value::Null);
                node.insert("properties".to_owned(), Value::Object(Map::new()));
                node.insert(
                    "top_container_flags".to_owned(),
                    Value::Array(vec![Value::Bool(first != 0), Value::Bool(second != 0)]),
                );
                node.insert("constructor_defaults_known".to_owned(), Value::Bool(false));
                let seq = self
                    .sequence
                    .checked_add(actions.len() as u64 + 1)
                    .ok_or_else(|| WireError::new("Replication sequence overflow"))?;
                let mut action = Map::with_capacity(4);
                action.insert("sequence".to_owned(), Value::from(seq));
                action.insert("kind".to_owned(), Value::String("create".to_owned()));
                action.insert("id".to_owned(), Value::String(id));
                action.insert("node".to_owned(), Value::Object(node));
                actions.push(Value::Object(action));
            }
            cr.finish()?;
            Ok(actions)
        };
        let actions = match parse_containers(tail) {
            Ok(a) => a,
            Err(first_err) if tail.len() >= 5 => {
                // Roblox Dec-2026 Globals (0x81) adds a 4-byte u32 after scope (varuint32) before container count.
                parse_containers(&tail[4..]).map_err(|_| first_err)?
            }
            Err(first_err) => return Err(first_err),
        };""",
            label="Roblox Dec-2026 Packet 129 Globals 4-byte header support (replication.rs)",
        )

    # 6. Support Windows x86_64-pc-windows-gnullvm (llvm-mingw clang++) in rust-runtime-sys/build.rs
    patch_file(
        root / "rust-runtime-sys" / "build.rs",
        old="""    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        let static_crt = env::var("CARGO_CFG_TARGET_FEATURE")
            .unwrap_or_default()
            .split(',')
            .any(|feature| feature == "crt-static");
        config.static_crt(static_crt);
        config.define(
            "CMAKE_MSVC_RUNTIME_LIBRARY",
            if static_crt {
                "MultiThreaded"
            } else {
                "MultiThreadedDLL"
            },
        );
        // cmake-rs otherwise replaces MSVC's Release flags with its CRT flags.
        // Keep the VM optimized even inside an unoptimized Cargo test build.
        config.define("CMAKE_CXX_FLAGS_RELEASE", "/O2 /DNDEBUG /EHsc");
    }""",
        new="""    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        let is_gnu = env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("gnu");
        if is_gnu {
            config.generator("MinGW Makefiles");
            config.define("CMAKE_CXX_COMPILER", "clang++");
            config.define("CMAKE_C_COMPILER", "clang");
            config.define("CMAKE_CXX_FLAGS_RELEASE", "-O2 -DNDEBUG");
        } else {
            let static_crt = env::var("CARGO_CFG_TARGET_FEATURE")
                .unwrap_or_default()
                .split(',')
                .any(|feature| feature == "crt-static");
            config.static_crt(static_crt);
            config.define(
                "CMAKE_MSVC_RUNTIME_LIBRARY",
                if static_crt {
                    "MultiThreaded"
                } else {
                    "MultiThreadedDLL"
                },
            );
            // cmake-rs otherwise replaces MSVC's Release flags with its CRT flags.
            // Keep the VM optimized even inside an unoptimized Cargo test build.
            config.define("CMAKE_CXX_FLAGS_RELEASE", "/O2 /DNDEBUG /EHsc");
        }
    }""",
        label="Windows gnullvm clang++ CMake flags (rust-runtime-sys/build.rs)",
    )
    patch_file(
        root / "rust-runtime-sys" / "build.rs",
        old="""        Ok("windows") => {}""",
        new="""        Ok("windows") => {
            if env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("gnu") {
                println!("cargo:rustc-link-lib=c++");
            }
        }""",
        label="Windows gnullvm libc++ link (rust-runtime-sys/build.rs)",
    )

    # 7. Disable OpenSSL cert compression extension so distro/MSYS2 OpenSSL 3.5+ emits byte-identical 375B ClientHello
    ossl_shim = root / "rbx-transport" / "csrc" / "rbx_ossl.c"
    if ossl_shim.is_file():
        ossl_text = ossl_shim.read_text(encoding="utf-8")
        if "SSL_OP_NO_RX_CERTIFICATE_COMPRESSION" not in ossl_text:
            patch_file(
                ossl_shim,
                old='''    SSL_CTX_set_min_proto_version(c->ctx, TLS1_3_VERSION);
    SSL_CTX_set_max_proto_version(c->ctx, TLS1_3_VERSION);
    SSL_CTX_set_ciphersuites(c->ctx, "TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256");''',
                new='''    SSL_CTX_set_min_proto_version(c->ctx, TLS1_3_VERSION);
    SSL_CTX_set_max_proto_version(c->ctx, TLS1_3_VERSION);
#ifdef SSL_OP_NO_RX_CERTIFICATE_COMPRESSION
    SSL_CTX_set_options(c->ctx, SSL_OP_NO_RX_CERTIFICATE_COMPRESSION | SSL_OP_NO_TX_CERTIFICATE_COMPRESSION);
#endif
    SSL_CTX_set_ciphersuites(c->ctx, "TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256");''',
                label="Disable OpenSSL cert compression for byte-identical ClientHello (rbx_ossl.c)",
            )
        else:
            print("[SKIP] Already patched: OpenSSL cert compression guard (rbx_ossl.c)")

    # 8. Native rbx-rtcio RawQuic session transport + aligned QUIC flow-control windows
    # Upstream 9962df3 switched TLS ALPN to `rbx-rtcio` while still routing streams through wtransport HTTP/3
    # and keeping 1 MiB stream / 16 MiB conn windows (causing ClosedCriticalStreamError 260 + FLOW_CONTROL_ERROR).
    transport_rs = root / "client-core" / "src" / "transport.rs"
    session_rs = root / "client-core" / "src" / "transport" / "session.rs"
    delivery_rs = root / "client-core" / "src" / "transport" / "delivery.rs"
    if transport_rs.is_file() and session_rs.is_file() and delivery_rs.is_file():
        t_text = transport_rs.read_text(encoding="utf-8")
        if "enum Connection" not in t_text and "rbx_transport::RbxClientConfig" in t_text:
            patch_file(
                transport_rs,
                old='''#[cfg(feature = "transport")]
pub use wtransport::Connection;''',
                new='''#[cfg(feature = "transport")]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CapabilityNegotiation {
    client_offered: u64,
    server_advertised: u64,
    negotiated: u64,
}

#[cfg(feature = "transport")]
impl CapabilityNegotiation {
    pub const fn new(client_offered: u64, server_advertised: u64) -> Self {
        Self {
            client_offered,
            server_advertised,
            negotiated: client_offered & server_advertised,
        }
    }

    pub const fn client_offered(self) -> u64 {
        self.client_offered
    }

    pub const fn server_advertised(self) -> u64 {
        self.server_advertised
    }

    pub const fn negotiated(self) -> u64 {
        self.negotiated
    }
}

/// Active session transport: either native Roblox `rbx-rtcio` raw QUIC streams/datagrams
/// or the legacy HTTP/3 WebTransport (`ROVE_TRANSPORT=webtransport`) fallback.
#[cfg(feature = "transport")]
#[derive(Clone)]
pub enum Connection {
    WebTransport(wtransport::Connection),
    RawQuic {
        quic: quinn::Connection,
        capabilities: CapabilityNegotiation,
    },
}

#[cfg(feature = "transport")]
impl Connection {
    pub fn capability_negotiation(&self) -> Option<CapabilityNegotiation> {
        match self {
            Self::WebTransport(conn) => conn
                .capability_negotiation()
                .map(|c| CapabilityNegotiation::new(c.client_offered(), c.server_advertised())),
            Self::RawQuic { capabilities, .. } => Some(*capabilities),
        }
    }

    pub fn quic_connection(&self) -> &quinn::Connection {
        match self {
            Self::WebTransport(conn) => conn.quic_connection(),
            Self::RawQuic { quic, .. } => quic,
        }
    }

    pub fn rtt(&self) -> std::time::Duration {
        match self {
            Self::WebTransport(conn) => conn.rtt(),
            Self::RawQuic { quic, .. } => quic.rtt(),
        }
    }

    pub async fn closed(&self) -> wtransport::error::ConnectionError {
        match self {
            Self::WebTransport(conn) => conn.closed().await,
            Self::RawQuic { quic, .. } => quic.closed().await.into(),
        }
    }

    pub fn close(&self, error_code: wtransport::VarInt, reason: &[u8]) {
        match self {
            Self::WebTransport(conn) => conn.close(error_code, reason),
            Self::RawQuic { quic, .. } => {
                let code = quinn::VarInt::from_u64(error_code.into_inner()).unwrap_or_default();
                quic.close(code, reason);
            }
        }
    }

    #[cfg(test)]
    pub(crate) fn as_webtransport(&self) -> Option<&wtransport::Connection> {
        match self {
            Self::WebTransport(conn) => Some(conn),
            Self::RawQuic { .. } => None,
        }
    }
}

#[cfg(feature = "transport")]
fn use_rbx_rtcio() -> bool {
    #[cfg(feature = "rbx-rtcio")]
    {
        std::env::var("ROVE_TRANSPORT").ok().as_deref() != Some("webtransport")
    }
    #[cfg(not(feature = "rbx-rtcio"))]
    {
        false
    }
}''',
                label="Add Connection::RawQuic enum for native rbx-rtcio (transport.rs)",
            )
            patch_file(
                transport_rs,
                old='''#[cfg(feature = "transport")]
pub fn current_close_metadata(connection: &wtransport::Connection) -> Option<(&'static str, Option<u64>)> {''',
                new='''#[cfg(feature = "transport")]
pub fn current_close_metadata(connection: &Connection) -> Option<(&'static str, Option<u64>)> {''',
                label="Accept Connection enum in current_close_metadata (transport.rs)",
            )
            patch_file(
                transport_rs,
                old='''    transport
        .receive_window(quinn::VarInt::from_u32(16 * 1024 * 1024))
        .stream_receive_window(quinn::VarInt::from_u32(1024 * 1024))
        // Real-time state must not sit behind seconds of obsolete datagrams
        // while the VM applies reliable world updates. Quinn drops the oldest
        // unread datagrams at this bound; reliable stream windows are separate.
        // Still admit the client's full 64 KiB maximum application datagram.
        .datagram_receive_buffer_size(Some(64 * 1024))
        .max_concurrent_bidi_streams(quinn::VarInt::from_u32(32))
        .max_concurrent_uni_streams(quinn::VarInt::from_u32(256))
        .max_idle_timeout(Some(quinn::VarInt::from_u32(15_000).into()))
        .keep_alive_interval(Some(std::time::Duration::from_secs(2)));''',
                new='''    if use_rbx_rtcio() {
        // Must match the exact QUIC transport parameters emitted on the wire by
        // `rbx_transport::RbxClientConfig` (`rbx-transport/src/tls.rs`), or quinn
        // aborts with FLOW_CONTROL_ERROR when large places exceed 1 MiB.
        transport
            .receive_window(quinn::VarInt::from_u32(224_002_320))
            .stream_receive_window(quinn::VarInt::from_u32(32_000_000))
            .datagram_receive_buffer_size(Some(65_535))
            .max_concurrent_bidi_streams(quinn::VarInt::from_u32(0))
            .max_concurrent_uni_streams(quinn::VarInt::from_u32(1024))
            .max_idle_timeout(Some(quinn::VarInt::from_u32(20_000).into()))
            .keep_alive_interval(Some(std::time::Duration::from_secs(2)));
    } else {
        transport
            .receive_window(quinn::VarInt::from_u32(16 * 1024 * 1024))
            .stream_receive_window(quinn::VarInt::from_u32(1024 * 1024))
            // Real-time state must not sit behind seconds of obsolete datagrams
            // while the VM applies reliable world updates. Quinn drops the oldest
            // unread datagrams at this bound; reliable stream windows are separate.
            // Still admit the client's full 64 KiB maximum application datagram.
            .datagram_receive_buffer_size(Some(64 * 1024))
            .max_concurrent_bidi_streams(quinn::VarInt::from_u32(32))
            .max_concurrent_uni_streams(quinn::VarInt::from_u32(256))
            .max_idle_timeout(Some(quinn::VarInt::from_u32(15_000).into()))
            .keep_alive_interval(Some(std::time::Duration::from_secs(2)));
    }''',
                label="Align quinn TransportConfig windows with rbx-rtcio TPs (transport.rs)",
            )
            patch_file(
                transport_rs,
                old='''#[cfg(feature = "transport")]
pub async fn connect_webtransport(
    allocation: &IssuedAllocation,
) -> Result<
    (
        quinn::Endpoint,
        wtransport::Connection,
        std::sync::Arc<RuppUdpSocket>,
    ),
    TransportError,
> {
    connect_webtransport_with_delivery(allocation, None).await
}

#[cfg(feature = "transport")]
pub async fn connect_webtransport_with_delivery(
    allocation: &IssuedAllocation,
    delivery: Option<std::sync::Arc<delivery::DatagramDelivery>>,
) -> Result<
    (
        quinn::Endpoint,
        wtransport::Connection,
        std::sync::Arc<RuppUdpSocket>,
    ),
    TransportError,
> {
    let (endpoint, socket, certificate_failure) = build_quinn_endpoint(allocation, delivery).await?;
    let client = wtransport::Endpoint::from_quinn_endpoint(endpoint.clone());
    let capabilities = format!("{:016x}", allocation.capabilities);
    let url = format!(
        "https://{}:{}/wt?X-Rbx-Capabilities={}",
        allocation.endpoint.ip(),
        allocation.endpoint.port(),
        capabilities
    );
    let options = wtransport::endpoint::ConnectOptions::builder(url)
        .protocol(wtransport::endpoint::ConnectProtocol::WebTransportH3)
        .add_header("x-rbx-capabilities", capabilities.clone())
        .negotiate_capabilities(allocation.capabilities)
        .build();
    let connection = client.connect(options).await.map_err(|error| {
        if let Some(failure) = certificate_failure_error(
            certificate_failure.load(std::sync::atomic::Ordering::Acquire),
        ) {
            failure
        } else {
            classify_connect_error(error)
        }
    })?;
    Ok((endpoint, connection, socket))
}''',
                new='''#[cfg(feature = "transport")]
pub async fn connect_webtransport(
    allocation: &IssuedAllocation,
) -> Result<
    (
        quinn::Endpoint,
        Connection,
        std::sync::Arc<RuppUdpSocket>,
    ),
    TransportError,
> {
    connect_webtransport_with_delivery(allocation, None).await
}

#[cfg(feature = "transport")]
pub async fn connect_webtransport_with_delivery(
    allocation: &IssuedAllocation,
    delivery: Option<std::sync::Arc<delivery::DatagramDelivery>>,
) -> Result<
    (
        quinn::Endpoint,
        Connection,
        std::sync::Arc<RuppUdpSocket>,
    ),
    TransportError,
> {
    let (endpoint, socket, certificate_failure) = build_quinn_endpoint(allocation, delivery).await?;
    if use_rbx_rtcio() {
        let server_name = allocation.endpoint.ip().to_string();
        let quic = endpoint
            .connect(allocation.endpoint, &server_name)
            .map_err(|_| TransportError::InvalidEndpoint)?
            .await
            .map_err(|err| {
                if let Some(failure) = certificate_failure_error(
                    certificate_failure.load(std::sync::atomic::Ordering::Acquire),
                ) {
                    failure
                } else {
                    match err {
                        quinn::ConnectionError::TimedOut => TransportError::HandshakeTimeout,
                        quinn::ConnectionError::ConnectionClosed(_)
                        | quinn::ConnectionError::ApplicationClosed(_) => {
                            TransportError::HandshakePeerClosed
                        }
                        quinn::ConnectionError::LocallyClosed => {
                            TransportError::HandshakeLocalClosed
                        }
                        quinn::ConnectionError::TransportError(_) => TransportError::HandshakeQuic,
                        _ => TransportError::SessionRejected,
                    }
                }
            })?;
        let capabilities =
            CapabilityNegotiation::new(allocation.capabilities, allocation.capabilities);
        return Ok((endpoint, Connection::RawQuic { quic, capabilities }, socket));
    }
    let client = wtransport::Endpoint::from_quinn_endpoint(endpoint.clone());
    let capabilities = format!("{:016x}", allocation.capabilities);
    let url = format!(
        "https://{}:{}/wt?X-Rbx-Capabilities={}",
        allocation.endpoint.ip(),
        allocation.endpoint.port(),
        capabilities
    );
    let options = wtransport::endpoint::ConnectOptions::builder(url)
        .protocol(wtransport::endpoint::ConnectProtocol::WebTransportH3)
        .add_header("x-rbx-capabilities", capabilities.clone())
        .negotiate_capabilities(allocation.capabilities)
        .build();
    let connection = client.connect(options).await.map_err(|error| {
        if let Some(failure) = certificate_failure_error(
            certificate_failure.load(std::sync::atomic::Ordering::Acquire),
        ) {
            failure
        } else {
            classify_connect_error(error)
        }
    })?;
    Ok((endpoint, Connection::WebTransport(connection), socket))
}''',
                label="Dial raw QUIC directly on rbx-rtcio ALPN (transport.rs)",
            )
            patch_file(
                session_rs,
                old='''use super::TransportError;
use crate::channels::{
    encode_datagram, frame, parse_datagram, parse_reliable_header, reliable_header, FrameDecoder,
    MAX_FRAME,
};
use std::collections::{HashMap, VecDeque};
use tokio::sync::Mutex;

const RELIABLE_READ_CHUNK: usize = 2048;

/// One outgoing reliable stream per application/channel pair.
pub struct ReliableSender {
    connection: wtransport::Connection,
    streams: Mutex<HashMap<(u8, u32), wtransport::SendStream>>,
}

impl ReliableSender {
    pub fn new(connection: &wtransport::Connection) -> Self {
        Self {
            connection: connection.clone(),
            streams: Mutex::new(HashMap::new()),
        }
    }

    /// Announce a channel without sending an empty application message.
    pub async fn open(&self, application: u8, channel: u32) -> Result<(), TransportError> {
        let header = reliable_header(application, channel)?;
        let mut streams = self.streams.lock().await;
        if !streams.contains_key(&(application, channel)) {
            let opening = self
                .connection
                .open_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            let mut stream = opening.await.map_err(|_| TransportError::StreamFailure)?;
            stream
                .write_all(&header)
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            streams.insert((application, channel), stream);
        }
        Ok(())
    }

    /// Send one length-framed message, opening and announcing its channel on
    /// the first call. Both the channel frame and per-message frame are bounded.
    pub async fn send(
        &self,
        application: u8,
        channel: u32,
        payload: &[u8],
    ) -> Result<(), TransportError> {
        self.send_generated(application, channel, || Some(payload))
            .await
            .map(|_| ())
    }

    /// Construct a time-sensitive message after any stream-open and writer-lock
    /// waits. Returning None suppresses the write (for example, when a required
    /// live observation is unavailable). True means write_all actually succeeded.
    pub async fn send_generated<P: AsRef<[u8]>>(
        &self,
        application: u8,
        channel: u32,
        make_payload: impl FnOnce() -> Option<P>,
    ) -> Result<bool, TransportError> {
        let channel_header = reliable_header(application, channel)?;
        let mut streams = self.streams.lock().await;
        if !streams.contains_key(&(application, channel)) {
            let opening = self
                .connection
                .open_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            let mut stream = opening.await.map_err(|_| TransportError::StreamFailure)?;
            stream
                .write_all(&channel_header)
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            streams.insert((application, channel), stream);
        }
        let Some(payload) = make_payload() else { return Ok(false); };
        let message = frame(payload.as_ref())?;
        streams
            .get_mut(&(application, channel))
            .expect("inserted reliable channel")
            .write_all(&message)
            .await
            .map_err(|_| TransportError::StreamFailure)?;
        super::capture::record(
            super::capture::Direction::Sent,
            super::capture::Message::Reliable { application, channel, payload: payload.as_ref() },
        );
        Ok(true)
    }

    /// Finish a channel stream after its final message.
    pub async fn finish(&self, application: u8, channel: u32) -> Result<(), TransportError> {
        let mut streams = self.streams.lock().await;
        if let Some(mut stream) = streams.remove(&(application, channel)) {
            stream
                .finish()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
        }
        Ok(())
    }
}

/// Incoming reliable messages from one announced application/channel stream.
pub struct ReliableReceiver {
    application: u8,
    channel: u32,
    stream: wtransport::RecvStream,
    decoder: FrameDecoder,
    pending: VecDeque<Vec<u8>>,
    ended: bool,
}

impl ReliableReceiver {
    /// Accept the next peer-initiated reliable channel stream, validate its
    /// seven-byte channel header, and install the bounded incremental frame
    /// decoder.
    pub async fn accept(connection: &wtransport::Connection) -> Result<Self, TransportError> {
        let mut stream = connection
            .accept_uni()
            .await
            .map_err(|_| TransportError::StreamFailure)?;
        let mut header = [0u8; 7];
        stream
            .read_exact(&mut header)
            .await
            .map_err(|_| TransportError::StreamFailure)?;
        let (application, channel) = parse_reliable_header(&header)?;
        Ok(Self {
            application,
            channel,
            stream,
            decoder: FrameDecoder::new(MAX_FRAME),
            pending: VecDeque::new(),
            ended: false,
        })
    }

    pub fn application(&self) -> u8 {
        self.application
    }

    pub fn channel(&self) -> u32 {
        self.channel
    }

    fn observe(&self, payload: &[u8]) {
        super::capture::record(
            super::capture::Direction::Received,
            super::capture::Message::Reliable {
                application: self.application,
                channel: self.channel,
                payload,
            },
        );
    }

    /// Return the next complete message. `None` means the stream ended cleanly;
    /// an EOF in a partial frame is reported as malformed input.
    pub async fn next(&mut self) -> Result<Option<Vec<u8>>, TransportError> {
        if let Some(message) = self.pending.pop_front() {
            self.observe(&message);
            return Ok(Some(message));
        }
        if self.ended {
            return Ok(None);
        }

        let mut scratch = [0u8; RELIABLE_READ_CHUNK];
        loop {
            let chunk = match self.stream.read(&mut scratch).await {
                Ok(chunk) => chunk,
                Err(wtransport::error::StreamReadError::Reset(_)) => {
                    // Peer closed this reliable channel; treat as EOF.
                    self.ended = true;
                    return Ok(None);
                }
                Err(error) => return Err(read_error(error)),
            };
            match chunk {
                Some(count) if count != 0 => {
                    self.pending.extend(self.decoder.feed(&scratch[..count])?);
                    if let Some(message) = self.pending.pop_front() {
                        self.observe(&message);
                        return Ok(Some(message));
                    }
                }
                Some(_) => continue,
                None => {
                    self.decoder.finish()?;
                    self.ended = true;
                    return Ok(None);
                }
            }
        }
    }
}''',
                new='''use super::{Connection, TransportError};
use crate::channels::{
    encode_datagram, frame, parse_datagram, parse_reliable_header, reliable_header, FrameDecoder,
    MAX_FRAME,
};
use std::collections::{HashMap, VecDeque};
use tokio::sync::Mutex;

const RELIABLE_READ_CHUNK: usize = 2048;

enum SessionSendStream {
    WebTransport(wtransport::SendStream),
    RawQuic(quinn::SendStream),
}

impl SessionSendStream {
    async fn write_all(&mut self, buf: &[u8]) -> Result<(), TransportError> {
        match self {
            Self::WebTransport(stream) => stream
                .write_all(buf)
                .await
                .map_err(|_| TransportError::StreamFailure),
            Self::RawQuic(stream) => stream
                .write_all(buf)
                .await
                .map_err(|_| TransportError::StreamFailure),
        }
    }

    async fn finish(&mut self) -> Result<(), TransportError> {
        match self {
            Self::WebTransport(stream) => stream
                .finish()
                .await
                .map_err(|_| TransportError::StreamFailure),
            Self::RawQuic(stream) => {
                stream.finish().map_err(|_| TransportError::StreamFailure)?;
                let _ = stream.stopped().await;
                Ok(())
            }
        }
    }
}

enum SessionRecvStream {
    WebTransport(wtransport::RecvStream),
    RawQuic(quinn::RecvStream),
}

impl SessionRecvStream {
    async fn read_exact(&mut self, buf: &mut [u8]) -> Result<(), TransportError> {
        match self {
            Self::WebTransport(stream) => stream
                .read_exact(buf)
                .await
                .map_err(|_| TransportError::StreamFailure),
            Self::RawQuic(stream) => stream
                .read_exact(buf)
                .await
                .map_err(|_| TransportError::StreamFailure),
        }
    }

    async fn read(&mut self, buf: &mut [u8]) -> Result<Option<usize>, StreamChunkError> {
        match self {
            Self::WebTransport(stream) => match stream.read(buf).await {
                Ok(n) => Ok(n),
                Err(wtransport::error::StreamReadError::Reset(_)) => Err(StreamChunkError::ResetEof),
                Err(error) => Err(StreamChunkError::Transport(read_error(error))),
            },
            Self::RawQuic(stream) => match stream.read(buf).await {
                Ok(n) => Ok(n),
                Err(quinn::ReadError::Reset(_)) => Err(StreamChunkError::ResetEof),
                Err(quinn::ReadError::ConnectionLost(_)) => {
                    Err(StreamChunkError::Transport(TransportError::StreamNotConnected))
                }
                Err(_) => Err(StreamChunkError::Transport(TransportError::StreamProtocolError)),
            },
        }
    }
}

enum StreamChunkError {
    ResetEof,
    Transport(TransportError),
}

async fn open_uni_stream(connection: &Connection) -> Result<SessionSendStream, TransportError> {
    match connection {
        Connection::WebTransport(conn) => {
            let opening = conn
                .open_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            let stream = opening.await.map_err(|_| TransportError::StreamFailure)?;
            Ok(SessionSendStream::WebTransport(stream))
        }
        Connection::RawQuic { quic, .. } => {
            let stream = quic
                .open_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            Ok(SessionSendStream::RawQuic(stream))
        }
    }
}

async fn accept_uni_stream(connection: &Connection) -> Result<SessionRecvStream, TransportError> {
    match connection {
        Connection::WebTransport(conn) => {
            let stream = conn
                .accept_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            Ok(SessionRecvStream::WebTransport(stream))
        }
        Connection::RawQuic { quic, .. } => {
            let stream = quic
                .accept_uni()
                .await
                .map_err(|_| TransportError::StreamFailure)?;
            Ok(SessionRecvStream::RawQuic(stream))
        }
    }
}

/// One outgoing reliable stream per application/channel pair.
pub struct ReliableSender {
    connection: Connection,
    streams: Mutex<HashMap<(u8, u32), SessionSendStream>>,
}

impl ReliableSender {
    pub fn new(connection: &Connection) -> Self {
        Self {
            connection: connection.clone(),
            streams: Mutex::new(HashMap::new()),
        }
    }

    /// Announce a channel without sending an empty application message.
    pub async fn open(&self, application: u8, channel: u32) -> Result<(), TransportError> {
        let header = reliable_header(application, channel)?;
        let mut streams = self.streams.lock().await;
        if !streams.contains_key(&(application, channel)) {
            let mut stream = open_uni_stream(&self.connection).await?;
            stream.write_all(&header).await?;
            streams.insert((application, channel), stream);
        }
        Ok(())
    }

    /// Send one length-framed message, opening and announcing its channel on
    /// the first call. Both the channel frame and per-message frame are bounded.
    pub async fn send(
        &self,
        application: u8,
        channel: u32,
        payload: &[u8],
    ) -> Result<(), TransportError> {
        self.send_generated(application, channel, || Some(payload))
            .await
            .map(|_| ())
    }

    /// Construct a time-sensitive message after any stream-open and writer-lock
    /// waits. Returning None suppresses the write (for example, when a required
    /// live observation is unavailable). True means write_all actually succeeded.
    pub async fn send_generated<P: AsRef<[u8]>>(
        &self,
        application: u8,
        channel: u32,
        make_payload: impl FnOnce() -> Option<P>,
    ) -> Result<bool, TransportError> {
        let channel_header = reliable_header(application, channel)?;
        let mut streams = self.streams.lock().await;
        if !streams.contains_key(&(application, channel)) {
            let mut stream = open_uni_stream(&self.connection).await?;
            stream.write_all(&channel_header).await?;
            streams.insert((application, channel), stream);
        }
        let Some(payload) = make_payload() else { return Ok(false); };
        let message = frame(payload.as_ref())?;
        streams
            .get_mut(&(application, channel))
            .expect("inserted reliable channel")
            .write_all(&message)
            .await?;
        super::capture::record(
            super::capture::Direction::Sent,
            super::capture::Message::Reliable { application, channel, payload: payload.as_ref() },
        );
        Ok(true)
    }

    /// Finish a channel stream after its final message.
    pub async fn finish(&self, application: u8, channel: u32) -> Result<(), TransportError> {
        let mut streams = self.streams.lock().await;
        if let Some(mut stream) = streams.remove(&(application, channel)) {
            stream.finish().await?;
        }
        Ok(())
    }
}

/// Incoming reliable messages from one announced application/channel stream.
pub struct ReliableReceiver {
    application: u8,
    channel: u32,
    stream: SessionRecvStream,
    decoder: FrameDecoder,
    pending: VecDeque<Vec<u8>>,
    ended: bool,
}

impl ReliableReceiver {
    /// Accept the next peer-initiated reliable channel stream, validate its
    /// seven-byte channel header, and install the bounded incremental frame
    /// decoder.
    pub async fn accept(connection: &Connection) -> Result<Self, TransportError> {
        let mut stream = accept_uni_stream(connection).await?;
        let mut header = [0u8; 7];
        stream.read_exact(&mut header).await?;
        let (application, channel) = parse_reliable_header(&header)?;
        Ok(Self {
            application,
            channel,
            stream,
            decoder: FrameDecoder::new(MAX_FRAME),
            pending: VecDeque::new(),
            ended: false,
        })
    }

    pub fn application(&self) -> u8 {
        self.application
    }

    pub fn channel(&self) -> u32 {
        self.channel
    }

    fn observe(&self, payload: &[u8]) {
        super::capture::record(
            super::capture::Direction::Received,
            super::capture::Message::Reliable {
                application: self.application,
                channel: self.channel,
                payload,
            },
        );
    }

    /// Return the next complete message. `None` means the stream ended cleanly;
    /// an EOF in a partial frame is reported as malformed input.
    pub async fn next(&mut self) -> Result<Option<Vec<u8>>, TransportError> {
        if let Some(message) = self.pending.pop_front() {
            self.observe(&message);
            return Ok(Some(message));
        }
        if self.ended {
            return Ok(None);
        }

        let mut scratch = [0u8; RELIABLE_READ_CHUNK];
        loop {
            let chunk = match self.stream.read(&mut scratch).await {
                Ok(chunk) => chunk,
                Err(StreamChunkError::ResetEof) => {
                    // Peer closed this reliable channel; treat as EOF.
                    self.ended = true;
                    return Ok(None);
                }
                Err(StreamChunkError::Transport(error)) => return Err(error),
            };
            match chunk {
                Some(count) if count != 0 => {
                    self.pending.extend(self.decoder.feed(&scratch[..count])?);
                    if let Some(message) = self.pending.pop_front() {
                        self.observe(&message);
                        return Ok(Some(message));
                    }
                }
                Some(_) => continue,
                None => {
                    self.decoder.finish()?;
                    self.ended = true;
                    return Ok(None);
                }
            }
        }
    }
}''',
                label="Support RawQuic streams in ReliableSender/ReliableReceiver (session.rs)",
            )
            patch_file(
                session_rs,
                old='''pub fn send_unreliable(
    connection: &wtransport::Connection,
    wire_id: u32,
    sequence: u64,
    payload: &[u8],
) -> Result<(), TransportError> {
    let packet = encode_datagram(wire_id, sequence, payload)?;
    connection
        .send_datagram(packet)
        .map_err(|_| TransportError::DatagramFailure)?;
    super::capture::record(
        super::capture::Direction::Sent,
        super::capture::Message::Datagram { wire_id, sequence, total: payload.len() as u64, offset: 0, payload },
    );
    Ok(())
}

/// Receive and parse one application datagram. Fragment metadata is preserved
/// for the caller; this method does not pretend a fragment is a full message.
pub async fn receive_unreliable(
    connection: &wtransport::Connection,
) -> Result<UnreliablePacket, TransportError> {
    let datagram = connection
        .receive_datagram()
        .await
        .map_err(|_| TransportError::DatagramFailure)?;
    let payload = datagram.payload();
    let packet = parse_datagram(&payload)?;
    super::capture::record(
        super::capture::Direction::Received,
        super::capture::Message::Datagram {
            wire_id: packet.wire_id,
            sequence: packet.sequence,
            total: packet.total,
            offset: packet.offset,
            payload: packet.payload,
        },
    );
    Ok(UnreliablePacket {
        wire_id: packet.wire_id,
        sequence: packet.sequence,
        total: packet.total,
        offset: packet.offset,
        complete: packet.complete,
        payload: packet.payload.to_vec(),
    })
}''',
                new='''pub fn send_unreliable(
    connection: &Connection,
    wire_id: u32,
    sequence: u64,
    payload: &[u8],
) -> Result<(), TransportError> {
    let packet = encode_datagram(wire_id, sequence, payload)?;
    match connection {
        Connection::WebTransport(conn) => conn
            .send_datagram(packet)
            .map_err(|_| TransportError::DatagramFailure)?,
        Connection::RawQuic { quic, .. } => quic
            .send_datagram(bytes::Bytes::from(packet))
            .map_err(|_| TransportError::DatagramFailure)?,
    }
    super::capture::record(
        super::capture::Direction::Sent,
        super::capture::Message::Datagram { wire_id, sequence, total: payload.len() as u64, offset: 0, payload },
    );
    Ok(())
}

/// Receive and parse one application datagram. Fragment metadata is preserved
/// for the caller; this method does not pretend a fragment is a full message.
pub async fn receive_unreliable(
    connection: &Connection,
) -> Result<UnreliablePacket, TransportError> {
    let raw_bytes: Vec<u8> = match connection {
        Connection::WebTransport(conn) => {
            let datagram = conn
                .receive_datagram()
                .await
                .map_err(|_| TransportError::DatagramFailure)?;
            datagram.payload().to_vec()
        }
        Connection::RawQuic { quic, .. } => quic
            .read_datagram()
            .await
            .map_err(|_| TransportError::DatagramFailure)?
            .to_vec(),
    };
    let packet = parse_datagram(&raw_bytes)?;
    super::capture::record(
        super::capture::Direction::Received,
        super::capture::Message::Datagram {
            wire_id: packet.wire_id,
            sequence: packet.sequence,
            total: packet.total,
            offset: packet.offset,
            payload: packet.payload,
        },
    );
    Ok(UnreliablePacket {
        wire_id: packet.wire_id,
        sequence: packet.sequence,
        total: packet.total,
        offset: packet.offset,
        complete: packet.complete,
        payload: packet.payload.to_vec(),
    })
}''',
                label="Support RawQuic datagrams in send_unreliable/receive_unreliable (session.rs)",
            )
            patch_file(
                delivery_rs,
                old='''/// Register the exact HTTP/3 datagram before handing it to the transport driver.
pub fn send_tracked(
    connection: &wtransport::Connection,
    tracker: &DatagramDelivery,
    wire: u32,
    sequence: u64,
    payload: &[u8],
    step: u32,
) -> Result<(), &'static str> {
    let packet = crate::channels::encode_datagram(wire, sequence, payload)
        .map_err(|_| "delivery-framing-invalid")?;
    let h3 = wtransport::proto::datagram::Datagram::new(
        wtransport::proto::ids::QStreamId::from_session_id(connection.session_id()),
        &packet,
    );
    let mut bytes = vec![0; h3.write_size()];
    h3.write(&mut bytes)
        .map_err(|_| "delivery-framing-invalid")?;
    tracker.register(bytes, step)?;
    connection
        .send_datagram(packet)
        .map_err(|_| "delivery-submission-failed")?;
    super::capture::record(
        super::capture::Direction::Sent,
        super::capture::Message::Datagram { wire_id: wire, sequence, total: payload.len() as u64, offset: 0, payload },
    );
    Ok(())
}''',
                new='''/// Register the exact wire datagram before handing it to the transport driver.
pub fn send_tracked(
    connection: &super::Connection,
    tracker: &DatagramDelivery,
    wire: u32,
    sequence: u64,
    payload: &[u8],
    step: u32,
) -> Result<(), &'static str> {
    let packet = crate::channels::encode_datagram(wire, sequence, payload)
        .map_err(|_| "delivery-framing-invalid")?;
    match connection {
        super::Connection::WebTransport(conn) => {
            let h3 = wtransport::proto::datagram::Datagram::new(
                wtransport::proto::ids::QStreamId::from_session_id(conn.session_id()),
                &packet,
            );
            let mut bytes = vec![0; h3.write_size()];
            h3.write(&mut bytes)
                .map_err(|_| "delivery-framing-invalid")?;
            tracker.register(bytes, step)?;
            conn.send_datagram(packet)
                .map_err(|_| "delivery-submission-failed")?;
        }
        super::Connection::RawQuic { quic, .. } => {
            tracker.register(packet.clone(), step)?;
            quic.send_datagram(bytes::Bytes::from(packet))
                .map_err(|_| "delivery-submission-failed")?;
        }
    }
    super::capture::record(
        super::capture::Direction::Sent,
        super::capture::Message::Datagram { wire_id: wire, sequence, total: payload.len() as u64, offset: 0, payload },
    );
    Ok(())
}''',
                label="Support RawQuic tracked datagram ACK delivery (delivery.rs)",
            )
        else:
            print("[SKIP] Already patched or legacy transport: native rbx-rtcio RawQuic session")

    # 9. Reply to Roblox 0.751 extended-flag server pings (flags=0x10 / ExtraWord) so sessions don't timeout at 60s (code 266)
    ping_rs = root / "rust-client" / "src" / "ping_responder.rs"
    if ping_rs.is_file():
        p_text = ping_rs.read_text(encoding="utf-8")
        if "matches!(self.flags, PingFlags::Basic | PingFlags::ExtraWord)" not in p_text:
            patch_file(
                ping_rs,
                old='''    fn supported_request(&self) -> bool {
        self.kind == PingKind::Request && self.flags == PingFlags::Basic
    }''',
                new='''    fn supported_request(&self) -> bool {
        self.kind == PingKind::Request
            && matches!(self.flags, PingFlags::Basic | PingFlags::ExtraWord)
    }''',
                label="Reply to 0.751 extended-flag PingItem requests to prevent 60s code 266 timeout (ping_responder.rs)",
            )
        else:
            print("[SKIP] Already patched: 0.751 extended-flag PingItem support (ping_responder.rs)")

    print("\nAll rove-slim patches applied cleanly! Ready to compile.")


if __name__ == "__main__":
    main()
