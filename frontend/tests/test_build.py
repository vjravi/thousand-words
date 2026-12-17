"""build.py: deterministic output, no dev files in dist, privacy lint. Run: python3 -m unittest frontend/tests/test_build.py"""
import sys
import tempfile
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FRONTEND))
import build  # noqa: E402


class BuildTest(unittest.TestCase):
    def test_deterministic_and_clean(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            build.build(Path(a) / "server")
            build.build(Path(b) / "server")
            self.assertEqual(build.tree_digest(Path(a) / "server"), build.tree_digest(Path(b) / "server"))
            files = [p.relative_to(Path(a) / "server").as_posix() for p in (Path(a) / "server").rglob("*") if p.is_file()]
            self.assertIn("index.html", files)
            for f in files:
                self.assertNotIn("mock", f)
                self.assertFalse(f.startswith(("dev/", "tests/", "partials/")), f)
            html = (Path(a) / "server" / "index.html").read_text()
            self.assertNotIn("#include", html)
            self.assertNotIn("googleapis", html)
            # every asset except license texts is content-hashed
            for f in files:
                if f.startswith("assets/") and not f.endswith(".txt"):
                    self.assertRegex(f, r"\.[0-9a-f]{10}\.[a-z0-9]+$")

    def test_lint_rejects_network_outside_api(self):
        with self.assertRaises(build.BuildError):
            build.lint("js/ui/x.js", "fetch('/api/v0/jobs')")
        with self.assertRaises(build.BuildError):
            build.lint("js/ui/x.js", "navigator.sendBeacon('/x')")
        build.lint("js/api.js", "fetch('/api/v0/jobs')")  # allowed there

    def test_lint_rejects_storage_and_third_party(self):
        for code in ("localStorage.setItem('m', v)", "sessionStorage['m']=1", "document.cookie='a'", "indexedDB.open('x')"):
            with self.assertRaises(build.BuildError):
                build.lint("js/api.js", code)
        with self.assertRaises(build.BuildError):
            build.lint("css/x.css", "@import url(https://fonts.googleapis.com/css2?family=Inter);")
        build.lint("js/state.js", "// comment: no localStorage, sessionStorage here")


if __name__ == "__main__":
    unittest.main()
