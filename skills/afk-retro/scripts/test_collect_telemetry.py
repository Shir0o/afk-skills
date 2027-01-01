#!/usr/bin/env python3
"""Targeted tests for afk-retro telemetry redaction."""

import contextlib
import importlib.util
import io
import json
import os
import sqlite3
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "collect_telemetry.py")
spec = importlib.util.spec_from_file_location("collect_telemetry", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class HelperTests(unittest.TestCase):
    def test_fingerprint_is_short_stable_hash(self):
        a = mod.fingerprint("secret prompt")
        self.assertEqual(a, mod.fingerprint("secret prompt"))
        self.assertNotEqual(a, mod.fingerprint("other prompt"))
        self.assertNotIn("secret", a)
        self.assertEqual(len(a), 16)

    def test_fingerprint_key_is_random_per_process(self):
        self.assertEqual(len(mod._FINGERPRINT_KEY), 32)
        spec2 = importlib.util.spec_from_file_location("collect_telemetry_other", SCRIPT)
        mod2 = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(mod2)
        self.assertNotEqual(mod._FINGERPRINT_KEY, mod2._FINGERPRINT_KEY)
        self.assertNotEqual(mod.fingerprint("secret prompt"), mod2.fingerprint("secret prompt"))

    def test_sanitize_text_collapses_home(self):
        home = os.path.expanduser("~")
        out = mod.sanitize_text(f"failed at {home}/repos/app\nline2")
        self.assertNotIn(home, out)
        self.assertIn("~/repos/app", out)
        self.assertNotIn("\n", out)

    def test_sanitize_text_strips_hyphen_encoded_home(self):
        old_home = mod.HOME
        mod.HOME = "/home/user"
        try:
            for encoded in ("-home-user-project", "home-user-project"):
                out = mod.sanitize_text(encoded)
                self.assertNotIn("home-user", out)
                self.assertNotIn("user", out)
                self.assertIn("~", out)
        finally:
            mod.HOME = old_home

    def test_sanitize_text_redacts_emails_and_secrets(self):
        cases = [
            ("mail alice@example.com", "alice@example.com"),
            ("auth Bearer abc.def.ghi", "abc.def.ghi"),
            ("key sk-secret123", "sk-secret123"),
            ("gh token ghp_secret123", "ghp_secret123"),
            ("gh token gho_secret123", "gho_secret123"),
            ("google AIzaSecret123", "AIzaSecret123"),
            ("aws AKIA1234567890ABCDEF", "AKIA1234567890ABCDEF"),
            ("password=hunter2", "hunter2"),
            ("token: s3cr3t", "s3cr3t"),
            ("api_key = abc123", "abc123"),
            ("access_token=abc123", "abc123"),
            ("refresh_token=def456", "def456"),
            ("client_secret=ghi789", "ghi789"),
            ("secret=jkl012", "jkl012"),
            ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
        ]
        for text, secret in cases:
            out = mod.sanitize_text(text)
            self.assertNotIn(secret, out, text)
            self.assertIn("[REDACTED]", out, text)

    def test_sanitize_text_redacts_json_quoted_secrets(self):
        cases = [
            ('{"password": "synthetic-pass-1"}', "synthetic-pass-1"),
            ('"access_token": "synthetic-token-1"', "synthetic-token-1"),
            ('password: "synthetic-pass-2"', "synthetic-pass-2"),
        ]
        for text, secret in cases:
            out = mod.sanitize_text(text)
            self.assertNotIn(secret, out, text)
            self.assertIn("[REDACTED]", out, text)

    def test_sanitize_text_redacts_pii_numbers(self):
        cases = [
            ("call +1 (415) 555-2671", "555-2671"),
            ("call 415-555-2671", "415-555-2671"),
            ("call +44 20 7946 0958", "7946 0958"),
            ("ssn 123-45-6789", "123-45-6789"),
            ("card 4111 1111 1111 1111", "4111 1111 1111 1111"),
        ]
        for text, pii in cases:
            out = mod.sanitize_text(text)
            self.assertNotIn(pii, out, text)
            self.assertIn("[REDACTED]", out, text)

    def test_sanitize_text_ignores_timestamps_versions_hashes_short_numbers(self):
        cases = [
            "2027-01-01 12:34:56",
            "version 1.2.3.4",
            "sha 0123456789abcdef0123456789abcdef01234567",
            "order 123456789012",
        ]
        for text in cases:
            self.assertNotIn("[REDACTED]", mod.sanitize_text(text), text)

    def test_sanitize_path_collapses_home(self):
        home = os.path.expanduser("~")
        self.assertEqual(mod.sanitize_path(f"{home}/repos/app"), "~/repos/app")
        self.assertEqual(mod.sanitize_path(home), "~")
        self.assertEqual(mod.sanitize_path("/tmp/x"), "/tmp/x")

    def test_sanitize_scrubs_foreign_home_paths(self):
        cases = [
            ("/home/other/repos/app", "other", "~/repos/app"),
            ("/Users/other/repos/app", "other", "~/repos/app"),
            (r"C:\Users\other\repos\app", "other", r"~\repos\app"),
        ]
        for text, user, expected in cases:
            out_text = mod.sanitize_text(text)
            self.assertNotIn(user, out_text)
            self.assertNotIn(text, out_text)
            self.assertIn("~", out_text)
            out_path = mod.sanitize_path(text)
            self.assertEqual(out_path, expected)


    def test_classify_local_test(self):
        self.assertEqual(mod.classify_local_test("flutter test"), "full")
        self.assertEqual(mod.classify_local_test("flutter test --reporter expanded"), "full")
        self.assertEqual(mod.classify_local_test("flutter test test/foo_test.dart"), "targeted")
        self.assertEqual(mod.classify_local_test("pytest tests/test_auth.py -q"), "targeted")
        self.assertEqual(mod.classify_local_test("pytest -k auth"), "full")
        self.assertEqual(mod.classify_local_test("vitest run src/app.spec.ts"), "targeted")
        self.assertEqual(mod.classify_local_test("npm test -- foo.test.js"), "targeted")
        self.assertIsNone(mod.classify_local_test("dart analyze"))

    def test_categorize_error(self):
        self.assertEqual(mod.categorize_error("ERROR_MESSAGE: API error (attempt 1): stream reading error"), "api_stream")
        self.assertEqual(mod.categorize_error("CMD_FAIL: Connection reset by host port 22"), "ssh_conn")
        self.assertEqual(mod.categorize_error("CMD_FAIL: Command exited with code 127 zsh: command not found: gh"), "cmd_not_found")
        self.assertEqual(mod.categorize_error("blocked by cc-plugin-privacy"), "privacy_block")
        self.assertEqual(mod.categorize_error("CMD_FAIL: Command exited with code 1"), "cmd_fail")
        self.assertEqual(mod.categorize_error("STEP_ERR: Encountered error in step execution"), "step_err")
        self.assertEqual(mod.categorize_error("unexpected failure"), "other")


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self._old_home = mod.HOME
        mod.HOME = self.home

    def tearDown(self):
        mod.HOME = self._old_home
        self.tmp.cleanup()

    def _capture(self, fn):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn()
        return buf.getvalue()

    def test_antigravity_redacts_by_default(self):
        logs = os.path.join(self.home, ".gemini/antigravity/brain/abc123/.system_generated/logs")
        os.makedirs(logs)
        with open(os.path.join(logs, "transcript.jsonl"), "w") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": "SECRET_PROMPT"}) + "\n")
            f.write(json.dumps({"type": "ERROR_MESSAGE", "content": "SECRET_ERROR"}) + "\n")

        out = self._capture(lambda: mod.collect_antigravity(limit=1))
        self.assertNotIn("SECRET_PROMPT", out)
        self.assertNotIn("SECRET_ERROR", out)
        self.assertIn("prompt_fp: sha256:", out)
        self.assertIn("errors (1): [", out)
        self.assertIn("'sha256:", out)
        self.assertIn("error_categories: {'other': 1}", out)

    def test_antigravity_include_raw_still_scrubs_home(self):
        logs = os.path.join(self.home, ".gemini/antigravity/brain/abc123/.system_generated/logs")
        os.makedirs(logs)
        with open(os.path.join(logs, "transcript.jsonl"), "w") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": f"read {self.home}/secret.txt"}) + "\n")

        out = self._capture(lambda: mod.collect_antigravity(limit=1, include_raw=True))
        self.assertIn("first_prompt:", out)
        self.assertNotIn(self.home, out)
        self.assertIn("~/secret.txt", out)

    def test_antigravity_include_raw_redacts_long_pem_before_truncation(self):
        logs = os.path.join(self.home, ".gemini/antigravity/brain/abc123/.system_generated/logs")
        os.makedirs(logs)
        pem = "-----BEGIN TEST PRIVATE KEY-----\n" + "Q" * 180 + "\n-----END TEST PRIVATE KEY-----"
        with open(os.path.join(logs, "transcript.jsonl"), "w") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": "prompt"}) + "\n")
            f.write(json.dumps({"type": "ERROR_MESSAGE", "content": "error: " + pem}) + "\n")

        out = self._capture(lambda: mod.collect_antigravity(limit=1, include_raw=True))
        self.assertIn("[REDACTED]", out)
        self.assertNotIn("QQQQQQQQQQ", out)
        self.assertNotIn("BEGIN TEST PRIVATE KEY", out)

    def test_opencode_redacts_title_directory_and_errors_by_default(self):
        db_dir = os.path.join(self.home, ".local/share/opencode")
        os.makedirs(db_dir)
        conn = sqlite3.connect(os.path.join(db_dir, "opencode.db"))
        conn.execute(
            "CREATE TABLE session_v2 (id TEXT, title TEXT, directory TEXT, time_updated INTEGER,"
            " tokens_input INTEGER, tokens_output INTEGER, tokens_cache_read INTEGER, model TEXT,"
            " parent_id TEXT)"
        )
        conn.execute(
            "CREATE TABLE session_part (session_id TEXT, type TEXT, time_created INTEGER, data TEXT)"
        )
        conn.execute(
            "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("sess1234567890", "SECRET_TITLE", f"{self.home}/SECRET_PROJECT", 1700000000000, 1, 2, 3, "m", None),
        )
        part = {"tool": "bash", "state": {"status": "error", "error": "SECRET_ERROR " + self.home}}
        conn.execute(
            "INSERT INTO session_part VALUES (?, ?, ?, ?)",
            ("sess1234567890", "tool", 1, json.dumps(part)),
        )
        t_full = {"tool": "shell", "state": {"input": {"command": "flutter test"}}}
        t_one = {"tool": "shell", "state": {"input": {"command": "flutter test test/widget_test.dart"}}}
        conn.execute("INSERT INTO session_part VALUES (?, ?, ?, ?)", ("sess1234567890", "tool", 2, json.dumps(t_full)))
        conn.execute("INSERT INTO session_part VALUES (?, ?, ?, ?)", ("sess1234567890", "tool", 3, json.dumps(t_one)))
        conn.commit()
        conn.close()

        out = self._capture(lambda: mod.collect_opencode(limit=1))
        self.assertIn("sess1234567890"[:14], out)
        self.assertNotIn("SECRET_TITLE", out)
        self.assertNotIn("SECRET_PROJECT", out)
        self.assertNotIn("SECRET_ERROR", out)
        self.assertNotIn(self.home, out)
        self.assertIn("title_fp: sha256:", out)
        self.assertIn("dir=fp:sha256:", out)
        self.assertIn("local_tests=2 (full=1, targeted=1)", out)
        self.assertIn("errors (1): [", out)
        self.assertIn("'sha256:", out)
        self.assertIn("error_categories: {'other': 1}", out)

    def test_claude_code_redacts_errors_and_project_by_default(self):
        proj_dir = os.path.join(self.home, ".claude/projects/-home-user-SECRET_PROJECT")
        os.makedirs(proj_dir)
        path = os.path.join(proj_dir, "sess.jsonl")
        lines = [
            json.dumps(
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "is_error": True,
                                "content": "SECRET_CLAUDE_ERROR " + self.home,
                            }
                        ]
                    },
                }
            )
        ]
        lines.append(
            json.dumps(
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {"type": "tool_use", "name": "Bash", "input": {"command": "flutter test test/a_test.dart"}},
                            {"type": "text", "text": "x" * 6000},
                        ]
                    },
                }
            )
        )
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")

        out = self._capture(lambda: mod.collect_claude_code(limit=1))
        self.assertNotIn("SECRET_CLAUDE_ERROR", out)
        self.assertNotIn("SECRET_PROJECT", out)
        self.assertNotIn(self.home, out)
        self.assertIn("anti={'local_tests': 1, 'local_tests_targeted': 1}", out)
        self.assertIn("sample_errors (1 total): [", out)
        self.assertIn("'sha256:", out)
        self.assertIn("- error_categories: {'other': 1}", out)

    def test_steering_audit_redacts_instructions_by_default(self):
        cfg_dir = os.path.join(self.home, ".config/opencode")
        os.makedirs(cfg_dir)
        with open(os.path.join(cfg_dir, "opencode.json"), "w") as f:
            json.dump({"instructions": [f"{self.home}/SECRET_INSTRUCTIONS.md"]}, f)

        out = self._capture(lambda: mod.collect_steering_audit())
        self.assertNotIn("SECRET_INSTRUCTIONS", out)
        self.assertNotIn(self.home, out)
        self.assertIn("instructions=['sha256:", out)

    def test_steering_audit_include_raw_scrubs_home(self):
        cfg_dir = os.path.join(self.home, ".config/opencode")
        os.makedirs(cfg_dir)
        with open(os.path.join(cfg_dir, "opencode.json"), "w") as f:
            json.dump({"instructions": [f"{self.home}/repos/instructions.md"]}, f)

        out = self._capture(lambda: mod.collect_steering_audit(include_raw=True))
        self.assertNotIn(self.home, out)
        self.assertIn("~/repos/instructions.md", out)


if __name__ == "__main__":
    unittest.main()
