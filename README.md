# NaathFarm — Automated Roblox Fleet Dashboard & Ultra-Low-RAM Engine

**NaathFarm** adalah dashboard manajemen fleet Roblox multi-game & multi-folder dengan tampilan dark obsidian-emerald, dilengkapi enkripsi **AES-256-GCM**, sistem **Multi-User & Owner RBAC**, **TrackStats RPG & Universal Multi-Game Dashboard**, **Live Hot-Reload**, **Auto-Trade Hub**, serta workspace Rust **`naath-engine`**.

---

## Struktur Repository

```text
NaathFarm/
├── app.py                     # Lightweight FastAPI ASGI entrypoint (uvicorn app:app)
├── db.py                      # Backward-compatible SQLite façade (re-exports 66 DB functions)
├── config.py                  # Paths, platform detection, binary discovery, file permission locking
├── vault.py                   # AES-256-GCM encryption for cookies, passwords, and proxy secrets
├── runtime_guards.py          # Shared failure classifier, fatal-auth guard, OOM backoff & RAM/CPU thresholds
├── worker.py                  # Local FleetManager orchestrator, auto-reconnect watchdog, hot-reload helpers
├── vps_worker.py              # Remote Linux/Windows VPS Worker Node agent (outbound HTTPS heartbeat)
├── colab_worker.py            # Remote Colab worker helper
├── proxy_bridge.py            # Async SmartProxyBridge (SOCKS5h, HTTPS, HTTP, sticky gateway templates)
├── urnetwork.py               # URnetwork (ur.io) SmartProxy API client
├── trade_hub.py               # Multi-game Auto-Trade Hub & multi-banker sweep coordinator
├── backend/                   # Modular FastAPI backend package
│   ├── app_factory.py         # FastAPI factory, lifespan, static no-cache middleware
│   ├── runtime.py             # AppRuntime singleton (vault, fleet, trade_hub, secrets)
│   ├── dependencies.py        # Auth, RBAC, ownership checks, X-Ingest-Token guards
│   ├── exceptions.py          # Centralized exception handlers
│   ├── logging_config.py      # Standardized `naathfarm.*` logger configuration
│   ├── websocket.py           # Live `/ws` state broadcaster
│   ├── schemas/               # Domain-scoped Pydantic v2 request models (9 modules)
│   ├── services/              # Business logic services (8 modules)
│   └── routers/               # Domain-scoped APIRouters (14 modules, 82 HTTP routes)
├── database/                  # Modular SQLite storage package
│   ├── connection.py          # WAL + FK connection/transaction context manager
│   ├── defaults.py            # Starter Luau script & DEFAULT_GAME_SETTINGS
│   ├── schema.py              # Canonical idempotent DDL for all 13 tables
│   ├── migrations.py          # Non-destructive column upgrades & initial seeding
│   ├── serializers.py         # Row-to-dict normalizers
│   └── repositories/          # Domain repositories (9 modules)
├── static/
│   ├── index.html             # Single-page dashboard markup (loads ES module entrypoint)
│   ├── styles.css             # Cascade-preserving CSS manifest
│   ├── css/                   # 10 domain CSS modules
│   └── js/                    # 21 strictly acyclic native ES modules (incl. games/apl.js, games/choptree.js)
├── tests/                     # Zero-dependency isolated regression & parity test suite
├── naath-engine/              # Pure-Rust Ultra-Low-RAM multi-session engine workspace
└── rove-slim/                 # Custom ultra-low-RAM worker patch & build scripts
```

Lihat [ARCHITECTURE.md](ARCHITECTURE.md) untuk detail arsitektur, alur data, dan peta dependensi antar modul.

---

## Fitur Utama

- **Multi-Folder Accounts (AES-256-GCM):** Pisahkan akun berdasarkan game/folder, bulk import `.txt` (`cookie`, `usn:cookie`, `usn:pw:cookie`), export/copy cookies, Cookie Health Checker, dan Spare Pool.
- **Multi-User Auth & Owner RBAC:** Registrasi member dengan Gmail, manajemen kuota tab & License Key, serta fitur khusus Owner (Game Catalog, Scripts IDE, Launch Profiles, VPS Cluster, Smart/Premium Proxy Gateway).
- **Live TrackStats (APL RPG & Universal / Chop a Tree):** Pantau Gems, Story, Best Wave, Mythic+, Heroes/Gear/Pets untuk Anime Pixel Legends, serta Playtime Coins, Eggs, dan Items untuk game Universal seperti *Chop a Tree and Grow an Egg*.
- **Per-Folder Game Settings & Live Hot-Reload:** Ubah preset (`Auto Balanced`, `Kaitun v2`, `No Preset / Script (AFK Only)`, dll.) atau override script per folder dan terapkan otomatis ke tab aktif tanpa restart manual.
- **SmartProxy, Premium Sticky Gateway & VPS Cluster:** Sticky residential proxy per folder/country, auto-reconnect dengan exponential backoff + RAM/CPU Guard Watchdog, dan failover otomatis antar node VPS.
- **Multi-Game Auto-Trade Hub:** Multi-banker lanes (Panel Accounts atau External Bankers) dengan auto-detect server sepi.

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

### Menjalankan Test Suite Terisolasi

Seluruh test berjalan pada direktori & SQLite temporary (tidak pernah menyentuh `data/panel.db`, kredensial asli, atau sesi Roblox):

```bash
python -m unittest discover -s tests -v
```

---

## Cara Build `naath-engine` (Rust)

```bash
cd naath-engine
cargo test --workspace
cargo build --release
```
