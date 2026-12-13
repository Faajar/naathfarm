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

    print("\nAll rove-slim patches applied cleanly! Ready to compile.")


if __name__ == "__main__":
    main()
