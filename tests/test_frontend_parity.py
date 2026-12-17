"""Phase 0/1 Baseline Regression Tests: Frontend JS syntax, HTML inline-handler parity, and CSS integrity."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import unittest


ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"


class FrontendParityTests(unittest.TestCase):
    def _all_js_files(self) -> list[Path]:
        js_dir = STATIC_DIR / "js"
        if js_dir.is_dir():
            files = sorted(js_dir.rglob("*.js"))
            if files:
                return files
        return [STATIC_DIR / "app.js"]

    def test_js_syntax_valid(self) -> None:
        js_files = self._all_js_files()
        self.assertTrue(js_files, "No frontend JS files found")
        for f in js_files:
            proc = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"JS syntax error in {f}:\n{proc.stderr}")

    def test_inline_html_handlers_all_defined(self) -> None:
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        js_files = self._all_js_files()
        combined_js = "\n".join(f.read_text(encoding="utf-8") for f in js_files)

        ignore = {
            "event",
            "if",
            "this",
            "String",
            "Number",
            "Boolean",
            "encodeURIComponent",
            "confirm",
            "alert",
            "parseInt",
            "getElementById",
            "stopPropagation",
            "preventDefault",
            "click",
            "focus",
        }
        inline_html = set(re.findall(r'on(?:click|change|input|keydown|submit|drop|dragover|dragleave)="[^"]*?(?<![.\w])([A-Za-z_][A-Za-z0-9_]*)\s*\(', html))
        inline_js = set(re.findall(r'on(?:click|change|input|keydown|submit|drop|dragover|dragleave)="[^"]*?(?<![.\w])([A-Za-z_][A-Za-z0-9_]*)\s*\(', combined_js))
        referenced = (inline_html | inline_js) - ignore

        # Functions defined in JS (or explicitly registered on window in ES module mode)
        defined_fns = set(re.findall(r'(?:export\s+)?(?:async\s+)?function\s+([A-Za-z0-9_]+)\s*\(', combined_js))
        defined_consts = set(re.findall(r'(?:export\s+)?const\s+([A-Za-z0-9_]+)\s*=\s*(?:async\s*)?\(', combined_js))
        window_bound = set(re.findall(r'window\.([A-Za-z0-9_]+)\s*=', combined_js))
        available = defined_fns | defined_consts | window_bound

        missing = sorted(referenced - available)
        self.assertEqual(missing, [], f"Inline HTML/template handlers not defined in JS: {missing}")

        # If using ES modules (<script type="module">), verify every inline handler is exported onto window!
        if 'type="module"' in html:
            bindings_file = STATIC_DIR / "js" / "bindings.js"
            self.assertTrue(bindings_file.is_file(), "ES module mode requires static/js/bindings.js")
            b_src = bindings_file.read_text(encoding="utf-8")
            bound_keys = set(re.findall(r'\b([A-Za-z_][A-Za-z0-9_]*)\b', b_src))
            unbound = sorted(referenced - bound_keys)
            self.assertEqual(unbound, [], f"Inline HTML handlers not exposed on window in bindings.js: {unbound}")

    def test_css_imports_and_brace_balance(self) -> None:
        main_css = STATIC_DIR / "styles.css"
        self.assertTrue(main_css.is_file())
        css_text = main_css.read_text(encoding="utf-8")
        imports = re.findall(r'@import\s+url\(["\']?([^"\')]+)["\']?\)', css_text)
        checked_files = [main_css]
        for rel in imports:
            clean = rel.split("?", 1)[0]
            target = (STATIC_DIR / clean).resolve()
            self.assertTrue(target.is_file(), f"Broken CSS @import: {rel} -> {target}")
            checked_files.append(target)

        for f in checked_files:
            txt = f.read_text(encoding="utf-8")
            # Strip comments before checking brace balance
            no_comments = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
            self.assertEqual(
                no_comments.count("{"),
                no_comments.count("}"),
                f"Unbalanced CSS braces in {f}",
            )

    def test_es_module_graph_acyclic_and_complete(self) -> None:
        js_dir = STATIC_DIR / "js"
        self.assertTrue(js_dir.is_dir(), "Expected modular static/js directory")
        js_files = sorted(js_dir.rglob("*.js"))
        self.assertGreaterEqual(len(js_files), 15)

        imp_re = re.compile(r'import\s*\{([^}]+)\}\s*from\s*"([^"]+)"\s*;')
        exp_re = re.compile(r"^export\s+(?:(?:async\s+)?function|const|let|var)\s+([A-Za-z0-9_$]+)\b", re.M)
        reexp_re = re.compile(r"^export\s*\{([^}]+)\}", re.M)

        exports_by_file: dict[str, set[str]] = {}
        graph: dict[str, set[str]] = {}
        for f in js_files:
            rel = f.relative_to(js_dir).as_posix()
            txt = f.read_text(encoding="utf-8")
            exps = set(exp_re.findall(txt))
            for block in reexp_re.findall(txt):
                for s in block.split(","):
                    name = s.strip().split(" as ")[-1].strip()
                    if name:
                        exps.add(name)
            exports_by_file[rel] = exps
            graph[rel] = set()

        for f in js_files:
            rel = f.relative_to(js_dir).as_posix()
            txt = f.read_text(encoding="utf-8")
            for m in imp_re.finditer(txt):
                syms = [s.strip().split(" as ")[0].strip() for s in m.group(1).split(",") if s.strip()]
                target = (f.parent / m.group(2)).resolve().relative_to(js_dir.resolve()).as_posix()
                self.assertIn(target, exports_by_file, f"Unknown import target {target} from {rel}")
                graph[rel].add(target)
                for s in syms:
                    self.assertIn(s, exports_by_file[target], f"Missing export {s} in {target} imported by {rel}")

        # Cycle detection
        state_map = {k: 0 for k in graph}
        cycles: list[list[str]] = []

        def dfs(u: str, stack: list[str]) -> None:
            state_map[u] = 1
            for v in graph[u]:
                if state_map[v] == 1:
                    cycles.append(stack[stack.index(v):] + [v])
                elif state_map[v] == 0:
                    dfs(v, stack + [v])
            state_map[u] = 2

        for node in sorted(graph):
            if state_map[node] == 0:
                dfs(node, [node])
        self.assertEqual(cycles, [], f"Circular ES module imports detected: {cycles}")

        # Verify every hooks.<fn> is registered in main.js
        main_src = (js_dir / "main.js").read_text(encoding="utf-8")
        reg_match = re.search(r"registerHooks\(\{([^}]+)\}\)", main_src, re.S)
        self.assertIsNotNone(reg_match, "main.js must call registerHooks({...})")
        registered_hooks = set(re.findall(r"\b([A-Za-z0-9_$]+)\b", reg_match.group(1)))
        used_hooks: set[str] = set()
        for f in js_files:
            used_hooks.update(re.findall(r"\bhooks\.([A-Za-z0-9_$]+)\b", f.read_text(encoding="utf-8")))
        self.assertEqual(sorted(used_hooks - registered_hooks), [], "Unregistered hooks.* calls")

    def test_es_modules_runtime_load_and_unit_behavior(self) -> None:
        script = r"""
import { pathToFileURL } from "node:url";
import path from "node:path";
import assert from "node:assert/strict";

globalThis.window = { addEventListener() {}, scrollY: 0, scrollX: 0, scrollTo() {}, isSecureContext: false, innerWidth: 1440 };
globalThis.location = { protocol: "http:", host: "127.0.0.1:8080" };
globalThis.localStorage = { _m: new Map(), getItem(k) { return this._m.has(k) ? this._m.get(k) : null; }, setItem(k, v) { this._m.set(k, String(v)); } };
globalThis.document = { readyState: "loading", addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; }, getElementById() { return null; } };
globalThis.fetch = async () => ({ ok: false, status: 500, json: async () => ({}) });

const base = path.resolve("static/js");
const imp = (rel) => import(pathToFileURL(path.join(base, rel)).href);

const mods = [
  "state.js", "format.js", "api.js", "components.js",
  "games/apl.js", "games/choptree.js",
  "navigation.js", "auth.js", "dashboard.js", "trackstats_modals.js", "trackstats.js",
  "accounts.js", "settings_schema.js", "settings.js", "proxies.js", "trade.js",
  "owner_tools.js", "websocket.js", "events.js", "bindings.js", "main.js",
];
for (const m of mods) await imp(m);

const fmt = await imp("format.js");
assert.equal(fmt.escHtml('<a href="x">&</a>'), "&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;");
assert.equal(fmt.fmtCompact(1_500_000), "1.5M");
assert.equal(fmt.fmtUptime(3665), "1j 1m");
assert.equal(fmt.fmtBytes(1536), "1.5 KB");
assert.equal(fmt.parseMetricNumber("12.5K"), 12500);
assert.equal(fmt.parseMetricNumber("5m 30s"), 0);
assert.equal(fmt.parseMetricNumber("05:42"), 0);
assert.equal(fmt.parseMetricNumber("12min"), 0);
assert.equal(fmt.parseMetricNumber("45s"), 0);
assert.equal(fmt.parseLabeledMetric("Playtime Coins: 1.25M").num, 1250000);

const chop = await imp("games/choptree.js");
assert.equal(chop.isChopTreeGame({ place_id: 86473586185495, name: "Chop a Tree and Grow an Egg" }), true);
assert.equal(chop.isChopTreeGame({ place_id: 12345, name: "Anime Pixel Legends" }), false);
assert.equal(chop.getAccountPlaytimeCoins({ extra: { playtime_coins: 54321 } }), 54321);
assert.equal(chop.getAccountPlaytimeCoins({ extra: { playtime_coins: 0, playtime: 3600 } }), 0);
assert.equal(chop.getAccountPlaytimeCoins({ extra: { playtime: 3600 } }), 0);
assert.equal(chop.getAccountPlaytimeCoins({ primary_metric: "Playtime Coins: 4.5K" }), 4500);
const uni = chop.buildUniversalTrackStats([
  { id: 1, username: "BotA", status: "running", extra: { playtime_coins: 1200, eggs: [{ name: "Dragon Egg", rarity: "Secret", count: 2 }] } },
  { id: 2, username: "BotB", status: "idle", extra: { playtime_coins: 300 } },
]);
assert.equal(uni.accounts, 2);
assert.equal(uni.running, 1);
assert.equal(uni.playtimeTotal, 1500);
assert.equal(uni.eggsTotal, 2);

const settings = await imp("settings.js");
assert.ok(settings.GS_PRESETS && typeof settings.GS_PRESETS === "object");
assert.ok("none" in settings.GS_PRESETS, "none (No Preset / Script) preset missing");
assert.ok("kaitun_v2" in settings.GS_PRESETS, "kaitun_v2 preset missing");

const stateMod = await imp("state.js");
const compMod = await imp("components.js");
assert.equal(stateMod.loadVisibleTiers, compMod.loadVisibleTiers, "loadVisibleTiers should have a single canonical implementation");
globalThis.localStorage.setItem("nf_visible_tiers", JSON.stringify(["Mythic", "InvalidTier", "Secret"]));
assert.deepEqual([...stateMod.loadVisibleTiers()], ["Mythic", "Secret"]);

const aplMod = await imp("games/apl.js");
const scoped = aplMod.buildScopedTrackStats([
  {
    id: 7,
    label: "AplBot",
    group_name: "Main",
    status: "running",
    activity: "Farming",
    extra: {
      level: 50,
      power: 12000,
      equipped_heroes: [{ id: "gojo", name: "Gojo", rarity: "Secret", lv: 80, evo: true }],
      equipped_gear: [{ id: "blade", name: "Blade", rarity: "Mythic", lv: 12, hero: "Gojo", grade: "S" }],
      unopened_units: [{ id: "box1", name: "Secret Box", rarity: "Secret", count: 3 }],
    },
  },
]);
assert.equal(scoped.equipped_heroes.length, 1);
assert.equal(scoped.equipped_heroes[0].usages[0].accId, 7);
assert.equal(scoped.equipped_gear[0].usages[0].grade, "S");
assert.equal(scoped.unopened_units[0].total, 3);

const bindings = await imp("bindings.js");
bindings.registerWindowBindings();
assert.equal(typeof globalThis.window.switchMainView, "function");
assert.equal(typeof globalThis.window.applyGsPreset, "function");
assert.equal(typeof globalThis.window.updateGsScriptEditorField, "function");
assert.equal(typeof globalThis.window.startTradeSweep, "function");
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-"],
            input=script,
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"Node ESM runtime check failed:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
