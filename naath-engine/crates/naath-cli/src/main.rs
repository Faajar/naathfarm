//! `naath-engine` CLI — Pure-Rust single-process multi-session headless engine.

use clap::{Parser, Subcommand};
use naath_core::{
    auth::RobloxHttpClient,
    bridge::NaathBridge,
    fleet::{run_live_allocation_fleet, run_manifest_fleet, run_scale_benchmark, FleetManifest},
    proxy::ProxyPool,
    transport::SharedQuicPool,
    vault::{parse_account_line, ParsedAccount},
};
use std::net::SocketAddr;
use std::path::PathBuf;
use std::time::Duration;

#[derive(Parser)]
#[command(
    name = "naath-engine",
    version,
    about = "Clean-room Pure-Rust single-process multi-session headless Roblox engine"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Benchmark N concurrent async sessions inside ONE single OS process (e.g. 1200 tabs)
    Bench {
        #[arg(long, default_value_t = 1200)]
        sessions: usize,
        #[arg(long, default_value_t = 6)]
        seconds: u64,
    },
    /// Authenticate a single Roblox cookie (optionally through HTTP/HTTPS/SOCKS5 proxy)
    Auth {
        #[arg(long)]
        cookie_file: PathBuf,
        #[arg(long)]
        proxy: Option<String>,
    },
    /// Authenticate and request a Roblox game server allocation (Place ID + optional Job ID)
    Join {
        #[arg(long)]
        place_id: u64,
        #[arg(long)]
        job_id: Option<String>,
        #[arg(long)]
        cookie_file: PathBuf,
        #[arg(long)]
        proxy: Option<String>,
    },
    /// Probe a remote QUIC/UDP endpoint (e.g. UDMUX ip:port) using the Pure-Rust shared QUIC multiplexer
    Probe {
        #[arg(long)]
        endpoint: String,
        #[arg(long, default_value = "roblox.com")]
        sni: String,
        #[arg(long, default_value_t = 5000)]
        timeout_ms: u64,
    },
    /// Run a multi-account allocation fleet in 1 single Tokio process with Proxy Pool + NaathFarm Bridge
    Fleet {
        /// Optional NaathFarm JSON manifest file (contains accounts, proxies, place_id, and panel bridge config)
        #[arg(long)]
        manifest: Option<PathBuf>,
        /// Delete and zero-overwrite the manifest file immediately after reading (recommended for secrets)
        #[arg(long, default_value_t = false)]
        delete_manifest: bool,
        #[arg(long)]
        accounts_file: Option<PathBuf>,
        #[arg(long)]
        proxies_file: Option<PathBuf>,
        #[arg(long, default_value_t = 0)]
        place_id: u64,
        #[arg(long)]
        job_id: Option<String>,
        #[arg(long, default_value_t = 25)]
        max_concurrent: usize,
        #[arg(long, default_value_t = 250)]
        stagger_ms: u64,
        #[arg(long)]
        panel_url: Option<String>,
        #[arg(long)]
        panel_token: Option<String>,
        #[arg(long, default_value = "NaathEngine-Node1")]
        node_name: String,
    },
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::from_default_env())
        .init();

    let cli = Cli::parse();
    match cli.command {
        Commands::Bench { sessions, seconds } => {
            let final_stats = run_scale_benchmark(sessions, seconds).await;
            println!(
                "{}",
                serde_json::to_string_pretty(&final_stats).unwrap_or_default()
            );
        }
        Commands::Auth { cookie_file, proxy } => {
            let raw = std::fs::read_to_string(&cookie_file).expect("failed to read cookie_file");
            let parsed = parse_account_line(&raw, 1).expect("no valid cookie line found");
            let client = RobloxHttpClient::new(&parsed.cookie, proxy.as_deref())
                .expect("failed to build HTTP client");
            match client.validate_session().await {
                Ok(id) => println!("{}", serde_json::to_string_pretty(&id).unwrap()),
                Err(e) => {
                    eprintln!("Auth error: {e}");
                    std::process::exit(1);
                }
            }
        }
        Commands::Join {
            place_id,
            job_id,
            cookie_file,
            proxy,
        } => {
            let raw = std::fs::read_to_string(&cookie_file).expect("failed to read cookie_file");
            let parsed = parse_account_line(&raw, 1).expect("no valid cookie line found");
            let mut client = RobloxHttpClient::new(&parsed.cookie, proxy.as_deref())
                .expect("failed to build HTTP client");
            let identity = client
                .validate_session()
                .await
                .expect("Roblox authentication failed");
            let alloc = client
                .request_join(place_id, job_id.as_deref())
                .await
                .expect("Roblox join allocation failed");
            let out = serde_json::json!({
                "ok": alloc.status == 2,
                "identity": identity,
                "allocation": alloc,
            });
            println!("{}", serde_json::to_string_pretty(&out).unwrap());
        }
        Commands::Probe {
            endpoint,
            sni,
            timeout_ms,
        } => {
            let addr: SocketAddr = endpoint
                .parse()
                .expect("endpoint must be ip:port (e.g. 128.116.54.33:58778)");
            let pool = SharedQuicPool::new(&[b"raknet", b"rbx", b"h3"])
                .expect("failed to init SharedQuicPool");
            match pool
                .connect_timeout(addr, &sni, Duration::from_millis(timeout_ms))
                .await
            {
                Ok((conn, stats)) => {
                    println!("{}", serde_json::to_string_pretty(&stats).unwrap());
                    conn.close(0u32.into(), b"probe-done");
                }
                Err(stats) => {
                    println!("{}", serde_json::to_string_pretty(&stats).unwrap());
                }
            }
        }
        Commands::Fleet {
            manifest,
            delete_manifest,
            accounts_file,
            proxies_file,
            place_id,
            job_id,
            max_concurrent,
            stagger_ms,
            panel_url,
            panel_token,
            node_name,
        } => {
            if let Some(mpath) = manifest {
                let raw = std::fs::read_to_string(&mpath).expect("failed to read manifest JSON");
                if delete_manifest {
                    let _ = std::fs::write(&mpath, vec![0u8; raw.len().min(4096)]);
                    let _ = std::fs::remove_file(&mpath);
                }
                let parsed: FleetManifest =
                    serde_json::from_str(&raw).expect("invalid FleetManifest JSON");
                run_manifest_fleet(parsed).await;
                return;
            }

            let acc_path = accounts_file.expect("either --manifest or --accounts-file is required");
            let acc_text =
                std::fs::read_to_string(&acc_path).expect("failed to read accounts_file");
            let accounts: Vec<ParsedAccount> = acc_text
                .lines()
                .enumerate()
                .filter_map(|(i, ln)| parse_account_line(ln, i + 1))
                .collect();
            let proxies = proxies_file
                .and_then(|p| std::fs::read_to_string(p).ok())
                .map(|t| ProxyPool::from_text(&t))
                .unwrap_or_default();

            let bridge = match (panel_url, panel_token) {
                (Some(u), Some(t)) => NaathBridge::new(&u, &t, &node_name).ok(),
                _ => None,
            };

            run_live_allocation_fleet(
                accounts,
                proxies,
                place_id,
                job_id,
                max_concurrent,
                stagger_ms,
                bridge,
            )
            .await;
        }
    }
}
