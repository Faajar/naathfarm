"""Phase 6 Architecture Integrity & Pure Unit Regression Suite.

Validates:
- Zero circular imports across all Python modules (`backend/`, `database/`, root modules).
- Zero unused top-level imports across production Python modules.
- Lightweight `app.py` entrypoint and `db.py` façade constraints.
- Pure unit behavior of extracted services (`runtime_guards`, `account_service`,
  `auth_service`, `trackstats_service`, `proxy_service`).
"""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path
import unittest

from fastapi import HTTPException

from backend.dependencies import enforce_member_tab_quota
from backend.services.account_service import parse_account_line
from backend.services.auth_service import GMAIL_RE, USERNAME_RE, hash_password, verify_password
from backend.services.proxy_service import normalize_proxy_line
from backend.services.trackstats_service import aggregate_trackstats, clear_track_history, compute_gain
import db
import runtime_guards

ROOT_DIR = Path(__file__).resolve().parent.parent


class ArchitectureIntegrityTests(unittest.TestCase):
    def _prod_py_files(self) -> list[Path]:
        return [
            p
            for p in sorted(ROOT_DIR.rglob("*.py"))
            if ".venv" not in p.parts and "naath-engine" not in p.parts and "tests" not in p.parts
        ]

    def test_zero_circular_python_imports(self) -> None:
        py_files = self._prod_py_files()

        def _mod_name(p: Path) -> str:
            parts = list(p.relative_to(ROOT_DIR).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            return ".".join(parts)

        known = {_mod_name(p): p for p in py_files}
        graph: dict[str, set[str]] = defaultdict(set)

        for m, p in known.items():
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name in known and alias.name != m:
                            graph[m].add(alias.name)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    added_sub = False
                    for alias in node.names:
                        cand = f"{node.module}.{alias.name}"
                        if cand in known and cand != m:
                            graph[m].add(cand)
                            added_sub = True
                    if not added_sub and node.module in known and node.module != m:
                        graph[m].add(node.module)

        color = {k: 0 for k in known}
        cycles: list[list[str]] = []

        def _dfs(u: str, stack: list[str]) -> None:
            color[u] = 1
            for v in graph.get(u, ()):
                if color.get(v) == 1:
                    cycles.append(stack[stack.index(v):] + [v])
                elif color.get(v) == 0:
                    _dfs(v, stack + [v])
            color[u] = 2

        for mod in sorted(known):
            if color[mod] == 0:
                _dfs(mod, [mod])

        self.assertEqual(cycles, [], f"Circular Python imports detected: {cycles}")

    def test_zero_unused_top_level_imports(self) -> None:
        unused: list[tuple[str, int, str]] = []
        for p in self._prod_py_files():
            if p.name in ("app.py", "db.py", "__init__.py"):
                continue
            tree = ast.parse(p.read_text(encoding="utf-8"))
            imported: dict[str, int] = {}
            for node in tree.body:
                if isinstance(node, ast.Import):
                    for a in node.names:
                        imported[a.asname or a.name.split(".")[0]] = node.lineno
                elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
                    for a in node.names:
                        if a.name != "*":
                            imported[a.asname or a.name] = node.lineno

            used: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    used.add(node.id)
                elif isinstance(node, ast.Attribute):
                    cur = node
                    while isinstance(cur, ast.Attribute):
                        cur = cur.value
                    if isinstance(cur, ast.Name):
                        used.add(cur.id)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for k in imported:
                        if k in node.value:
                            used.add(k)

            for local, ln in imported.items():
                if local not in used:
                    unused.append((p.relative_to(ROOT_DIR).as_posix(), ln, local))

        self.assertEqual(unused, [], f"Unused top-level imports found: {unused}")

    def test_entrypoint_and_facade_are_lightweight(self) -> None:
        app_lines = len((ROOT_DIR / "app.py").read_text(encoding="utf-8").splitlines())
        db_lines = len((ROOT_DIR / "db.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(app_lines, 120, f"app.py should stay lightweight, got {app_lines} lines")
        self.assertLess(db_lines, 220, f"db.py façade should stay concise, got {db_lines} lines")
        self.assertFalse((ROOT_DIR / "static" / "app.js").exists(), "Legacy monolithic static/app.js should be removed")

    def test_runtime_guards_unit_behavior(self) -> None:
        self.assertEqual(runtime_guards.classify_issue_reason("HTTP 401 unauthorized"), ("expired", "Cookie Expired"))
        self.assertEqual(runtime_guards.classify_issue_reason("status 401"), ("expired", "Cookie Expired"))
        # Bare '401' inside an account label like acc_401 must NOT trigger false Cookie Expired
        self.assertEqual(runtime_guards.classify_issue_reason("Connection timeout on acc_401"), ("proxy", "Proxy Error"))
        self.assertFalse(runtime_guards.is_fatal_account_error("Connection timeout on acc_401"))
        # Rove WebTransport/UDP handshake errors happen AFTER proxy+auth succeed -> Game Server UDP (not Proxy Error)
        self.assertEqual(runtime_guards.classify_issue_reason("connection-failed"), ("server", "Game Server UDP"))
        self.assertEqual(runtime_guards.classify_issue_reason("connection-timeout"), ("server", "Game Server UDP"))
        self.assertEqual(
            runtime_guards.classify_issue_reason("Roblox did not authenticate this account session"),
            ("expired", "Cookie Expired"),
        )
        self.assertEqual(runtime_guards.classify_issue_reason("Account_Challenge_Required captcha"), ("captcha", "Captcha"))
        self.assertEqual(runtime_guards.classify_issue_reason("Proxy timed out on socket"), ("proxy", "Proxy Error"))
        self.assertEqual(runtime_guards.classify_issue_reason("Kicked code 273"), ("kicked", "Disconnected"))

        self.assertTrue(runtime_guards.is_fatal_account_error("Invalid cookie / 401"))
        self.assertTrue(runtime_guards.is_fatal_account_error("Roblox did not authenticate this account session"))
        self.assertTrue(runtime_guards.is_fatal_account_error("You have been banned from this experience by its creators."))
        self.assertFalse(runtime_guards.is_fatal_account_error("Could not verify the account session"))
        self.assertFalse(runtime_guards.is_fatal_account_error("Proxy timed out"))
        self.assertLessEqual(runtime_guards.MAX_PREJOIN_VERIFY_RETRIES, 3)
        self.assertLessEqual(runtime_guards.MAX_TRANSIENT_RETRIES, 5)

        normal_wait = runtime_guards.compute_reconnect_backoff(1, exit_code=1)
        oom_wait = runtime_guards.compute_reconnect_backoff(1, exit_code=137)
        self.assertGreaterEqual(normal_wait, 5.5)
        self.assertLessEqual(normal_wait, 8.5)
        self.assertGreaterEqual(oom_wait, 20.5)

    def test_pure_backend_services(self) -> None:
        # Password PBKDF2 round-trip
        pw_hash = hash_password("SecretPass123!")
        self.assertTrue(verify_password("SecretPass123!", pw_hash))
        self.assertFalse(verify_password("WrongPass!", pw_hash))
        self.assertTrue(USERNAME_RE.match("naath_user.1"))
        self.assertTrue(GMAIL_RE.match("tester@gmail.com"))
        self.assertIsNone(GMAIL_RE.match("tester@yahoo.com"))

        # Account line parser
        lbl, pw, ck = parse_account_line("bot1:pass123:_|WARNING:-DO-NOT-SHARE-THIS|--synthetic")
        self.assertEqual(lbl, "bot1")
        self.assertEqual(pw, "pass123")
        self.assertTrue(ck.startswith("_|WARNING:"))

        lbl2, pw2, ck2 = parse_account_line("_|WARNING:-DO-NOT-SHARE-THIS|--onlycookie")
        self.assertIsNone(lbl2)
        self.assertIsNone(pw2)
        self.assertTrue(ck2.startswith("_|WARNING:"))

        # Proxy normalizer
        norm = normalize_proxy_line("127.0.0.1:1080:user1:pass1")
        self.assertIsNotNone(norm)
        display, url, proto = norm
        self.assertIn("127.0.0.1:1080", display)
        self.assertNotIn("pass1", display)
        self.assertTrue(url.startswith("http://"))
        self.assertEqual(proto, "http")

        # TrackStats aggregator
        ts = aggregate_trackstats(
            [
                {
                    "id": 9001,
                    "label": "Bot1",
                    "extra": {
                        "gems": 15000,
                        "power": 500000,
                        "story": 65,
                        "best_wave": 42,
                        "level": 90,
                        "heroes": [{"id": "gojo", "name": "Gojo", "rarity": "Secret", "count": 2}],
                    },
                },
                {
                    "id": 9002,
                    "label": "Bot2",
                    "extra": {"gems": 5000, "power": 250000, "story": 55, "best_wave": 30, "level": 80},
                },
            ],
            running=2,
        )
        self.assertEqual(ts["total_gems"], 20000)
        self.assertEqual(ts["total_power"], 750000)
        self.assertEqual(ts["best_story"], 65)
        self.assertEqual(ts["max_best_wave"], 42)
        self.assertEqual(ts["heroes_held_total"], 2)
        clear_track_history(9001)
        clear_track_history(9002)
        self.assertEqual(compute_gain(9001, 20000, 70, 50, 1, 3600.0), (0, 0, 0, 0, 0.0))

    def test_routers_do_not_bypass_repository_layer(self) -> None:
        violations: list[tuple[str, int, str]] = []
        for p in sorted((ROOT_DIR / "backend" / "routers").glob("*.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in ("get_conn", "execute", "executemany"):
                        violations.append((p.relative_to(ROOT_DIR).as_posix(), node.lineno, node.func.attr))
        self.assertEqual(violations, [], f"Direct SQLite access in routers: {violations}")

    def test_enforce_member_tab_quota(self) -> None:
        # Expired member -> 403
        with self.assertRaises(HTTPException) as ctx:
            enforce_member_tab_quota({"is_expired": True, "max_tabs": 5}, [], set())
        self.assertEqual(ctx.exception.status_code, 403)

        # Zero quota -> 403
        with self.assertRaises(HTTPException) as ctx:
            enforce_member_tab_quota({"is_expired": False, "max_tabs": 0}, [], set())
        self.assertEqual(ctx.exception.status_code, 403)

        # Quota full -> 403
        accounts = [
            {"id": 1, "status": "running"},
            {"id": 2, "status": "joining"},
            {"id": 3, "status": "idle"},
        ]
        with self.assertRaises(HTTPException) as ctx:
            enforce_member_tab_quota({"is_expired": False, "max_tabs": 2}, accounts, {3})
        self.assertEqual(ctx.exception.status_code, 403)

        # Excluding an already-running tab frees its slot for restart
        self.assertEqual(
            enforce_member_tab_quota({"is_expired": False, "max_tabs": 2}, accounts, {1}),
            1,
        )

    def test_update_vaults_proxy_region_isolated(self) -> None:
        import tempfile

        prev_path = db.get_db_path()
        with tempfile.TemporaryDirectory() as tmp:
            db.set_db_path(Path(tmp) / "quality_check.db")
            try:
                db.init_db()
                vid = db.save_vault("Proxy Region Vault", proxy_mode="smart")
                updated = db.update_vaults_proxy_region([vid], "countries", ["SG", "ID"])
                self.assertEqual(updated, 1)
                row = db.get_vault(vid)
                self.assertIsNotNone(row)
                self.assertEqual(row["proxy_mode"], "countries")
                self.assertEqual(row["proxy_countries"], ["SG", "ID"])
            finally:
                db.set_db_path(prev_path)

    def test_connection_scope_indexes_and_batch_providers(self) -> None:
        import sqlite3
        import tempfile

        prev_path = db.get_db_path()
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "perf_guard.db"
            db.set_db_path(db_file)
            try:
                db.init_db()
                # Verify all 5 performance indexes exist idempotently
                with db.get_conn() as conn:
                    idx_names = {
                        r[0]
                        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
                    }
                for expected in (
                    "idx_accounts_user_id",
                    "idx_accounts_vault_status",
                    "idx_accounts_assigned_proxy",
                    "idx_vaults_game_id",
                    "idx_proxies_pool_user",
                ):
                    self.assertIn(expected, idx_names)

                # Verify connection_scope reuses a single sqlite3.Connection object
                with db.connection_scope() as outer:
                    with db.get_conn() as inner_a:
                        with db.get_conn() as inner_b:
                            self.assertIs(outer, inner_a)
                            self.assertIs(outer, inner_b)

                # Verify batch provider fetch matches single-key reads
                db.save_provider_config("smart_gateway", "enc1", {"default_country": "ID"})
                db.save_provider_config("premium_gateway", "enc2", {"default_country": "SG"})
                batch = db.get_provider_configs(("urnetwork", "smart_gateway", "premium_gateway"))
                self.assertNotIn("urnetwork", batch)
                self.assertEqual(batch["smart_gateway"]["meta"]["default_country"], "ID")
                self.assertEqual(batch["premium_gateway"]["meta"]["default_country"], "SG")
            finally:
                db.set_db_path(prev_path)


if __name__ == "__main__":
    unittest.main()
