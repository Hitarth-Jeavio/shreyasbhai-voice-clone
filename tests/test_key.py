import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from app.mini import KEY_VAR, check_env_file, load_key

KEY = "sk-test-abc123"


class KeyFromEnvironment(unittest.TestCase):
    def test_reads_key_without_echoing_it(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(load_key(env={KEY_VAR: f"  {KEY}\n"}), KEY)
        self.assertNotIn(KEY, out.getvalue())
        self.assertIn(KEY_VAR, out.getvalue())

    def test_removed_from_process_environment(self):
        with patch.dict(os.environ, {KEY_VAR: KEY}), redirect_stdout(io.StringIO()):
            self.assertEqual(load_key(), KEY)
            self.assertNotIn(KEY_VAR, os.environ)

    def test_missing_or_bad_key_stops_with_a_hint(self):
        for env in ({}, {KEY_VAR: ""}, {KEY_VAR: "   "}):
            with self.assertRaises(SystemExit) as ctx:
                load_key(env=env)
            self.assertIn(".env", str(ctx.exception))
        for bad in ("sk or key", "sk-or-v1-routed", "sk-ключ", "sk-\x07x"):
            with self.assertRaises(SystemExit) as ctx:
                load_key(env={KEY_VAR: bad})
            self.assertNotIn(bad, str(ctx.exception))

    def test_env_file_permission_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, ".env")
            with open(path, "w") as f:
                f.write(f"{KEY_VAR}={KEY}\n")
            for mode, warns in ((0o600, False), (0o644, True)):
                os.chmod(path, mode)
                out = io.StringIO()
                with redirect_stdout(out):
                    check_env_file(path)
                self.assertEqual("chmod 600" in out.getvalue(), warns)
                self.assertNotIn(KEY, out.getvalue())
            check_env_file(os.path.join(folder, "missing"))


if __name__ == "__main__":
    unittest.main()
