# NaathFarm — Automated Roblox Fleet Dashboard & Ultra-Low-RAM Engine

**NaathFarm** adalah dashboard manajemen fleet Roblox multi-game & multi-vault dengan tampilan dark obsidian-emerald, dilengkapi enkripsi **AES-256-GCM**, sistem **Owner-Locked Game Catalog**, **TrackStats RPG Game Windows**, serta workspace Rust **`naath-engine`**.

## Struktur Repository

- **`/` (NaathFarm Dashboard — FastAPI + Vanilla JS + SQLite)**
  - `app.py` — API server, WebSocket live feed, Owner Auth (HMAC cookie), Multi-Game & Multi-Vault endpoints
  - `db.py` — SQLite schema (`accounts`, `vaults`, `games`, `scripts`, `profiles`, `proxies`, `telemetry`, `game_settings`)
  - `vault.py` — Enkripsi AES-256-GCM untuk cookie & proxy
  - `worker.py` — Fleet orchestrator, auto-restart, auto-swap spare pool, Cookie Health Checker, Remote Node bridge
  - `static/` — Dashboard UI (Obsidian + Emerald/Cyan, RPG Game Windows, Multi-Vault, Owner Game Catalog)
- **`naath-engine/` (Pure-Rust Ultra-Low-RAM Multi-Session Engine)**
  - `crates/naath-core` — Async auth, proxy routing, shared QUIC pool, framing
  - `crates/naath-cli` — CLI runner & multi-session benchmark
- **`rove-slim/`** — Skrip patch & build custom worker ultra-hemat RAM (~45 MB/tab, ~0% CPU)

---

## Fitur Utama

- **Multi-Vault Accounts (AES-256-GCM):** Pisahkan akun berdasarkan game, batch farm, atau akun cadangan (Spare Pool), lengkap dengan Cookie Health Checker & pindah vault instan.
- **Owner-Locked Game Catalog:** Hanya Owner (autentikasi via `data/.owner.key` atau env `NAATH_OWNER_KEY`) yang dapat menambah, mengedit, menyembunyikan, atau menghapus game; user biasa hanya dapat memilih game yang dipublikasikan.
- **Live TrackStats & RPG Game Windows:** Pantau Gems, Story, Best Wave, Mythic+, Heroes, Bag/Gear, Pets, Progress, serta tabel Accounts/Items secara real-time via WebSocket.
- **Game Settings Injection:** Toggle fitur auto-farm/summon langsung dari web dan otomatis disuntikkan sebagai tabel global `NAATH_SETTINGS`.
- **Proxy Pool & Remote Worker Node:** Dukungan round-robin proxy terenkripsi dan koneksi worker cloud/VPS via Cloudflare Tunnel.

---

## Cara Menjalankan (Dashboard)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8080
```

Buka browser ke **http://127.0.0.1:8080**.

### Owner Mode (Kelola Katalog Game)
Saat server dijalankan pertama kali, NaathFarm otomatis membuat kunci rahasia lokal di `data/.owner.key` (atau atur via environment variable `NAATH_OWNER_KEY`).
Klik kartu **`Member · User View · Locked`** di pojok kiri bawah sidebar lalu masukkan kunci tersebut untuk membuka menu **`Game Catalog (OWNER)`**.

---

## Cara Build `naath-engine` (Rust)

```bash
cd naath-engine
cargo test --workspace
cargo build --release
```

GitHub Actions di `.github/workflows/build-naath-engine.yml` juga otomatis mem-build binary Linux (`musl`) dan Windows saat push ke `main`.
