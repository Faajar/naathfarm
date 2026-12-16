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


if __name__ == "__main__":
    unittest.main()
