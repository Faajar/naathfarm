# naath-engine (Pure-Rust Single-Process Multi-Session Engine)

Arsitektur **clean-room 100% Pure Rust** (tanpa C++, tanpa CMake, tanpa Luau VM, tanpa fisika/render 3D) yang dirancang khusus untuk menjalankan **ratusan hingga 1.200+ sesi serentak di dalam 1 proses OS (Tokio)**.

## Perbedaan Utama dengan Rove
- **1 Proses = 1.200+ Sesi (Tokio Async)** — bukan 1 proses OS per tab.
- **Zero-World Selective Replication (`filter.rs`)** — membuang semua `Part`, `MeshPart`, `ImageLabel`, `Sound`, `LocalScript`, dan hanya menyimpan handle `RemoteEvent`/`RemoteFunction`, `Attributes`, dan payload data game (`~1–5 KB` state per sesi).
- **Native Proxy Pool (`proxy.rs`)** — mendukung `http://`, `https://`, `socks5://`, dan format `ip:port:user:pass` secara bawaan per akun.
- **Batched Telemetry Bridge (`bridge.rs`)** — menggabungkan status 1.200 sesi menjadi 1 request JSON ke dashboard **NaathFarm**.

## Roadmap Milestone
- [x] **Milestone 1:** Multi-session Tokio supervisor, AES-256-GCM vault, flexible account & proxy parsers, Roblox Web Auth + CSRF + Join Allocation (`gamejoin.roblox.com`), Zero-World Selective Filter, Pure-Rust Zstd/UDP transport layer, NaathFarm Bridge, & 1,200-session scale benchmark.
- [ ] **Milestone 2:** QUIC / RakNet handshake & framed packet reader/writer (`app 0` control, `app 4` replication/remotes, time-sync).
- [ ] **Milestone 3:** Roblox binary schema & `RemoteEvent` / `RemoteFunction` encoder-decoder + native Rust automation plugins (e.g., Anime Pixel Legends bot tanpa Luau VM).

## Perintah Cepat
```bash
# Build release
cargo build --release

# Benchmark 1.200 sesi async serentak dalam 1 proses!
./target/release/naath-engine bench --sessions 1200 --seconds 6

# Cek auth akun lewat proxy
./target/release/naath-engine auth --cookie-file acc.txt --proxy http://user:pass@ip:port

# Request server allocation (UDMUX / MachineAddress / Ticket)
./target/release/naath-engine join --place-id 127888232241302 --cookie-file acc.txt
```
