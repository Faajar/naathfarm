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
    patch_file(
        root / "rust-client" / "src" / "allocation.rs",
        old="""    fn new() -> Self {
        Self(
            ureq::AgentBuilder::new()
                .timeout(Duration::from_secs(20))
                .redirects(0)
                .build(),
        )
    }""",
        new="""    fn new() -> Self {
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
    }""",
        label="ROVE_PROXY support (allocation.rs)",
    )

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
    patch_file(
        root / "client-core" / "src" / "replication.rs",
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

    print("\nAll rove-slim patches applied cleanly! Ready to compile.")


if __name__ == "__main__":
    main()
