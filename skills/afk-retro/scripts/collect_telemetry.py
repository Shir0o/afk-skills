#!/usr/bin/env python3
"""Collect compact retrospective telemetry from Antigravity, OpenCode, and Claude Code."""

import argparse
import glob
import hashlib
import hmac
import json
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta


HOME = os.path.expanduser("~")
_FINGERPRINT_KEY = os.urandom(32)

_SENSITIVE_PATTERNS = (
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED]",
    ),
    (
        re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
        "[REDACTED]",
    ),
    (
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]+|ghp_[A-Za-z0-9_-]+|gho_[A-Za-z0-9_-]+|AIza[0-9A-Za-z_-]+|AKIA[0-9A-Za-z_-]+)"),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\b[A-Za-z0-9_-]*(?:token|secret|password|api[_-]?key)[A-Za-z0-9_-]*[\"']?\s*[:=]\s*[\"']?\S+",
            re.IGNORECASE,
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(r"\b(?:github_pat_[A-Za-z0-9_]+|ghs_[A-Za-z0-9_-]+)"),
        "[REDACTED]",
    ),
    (
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"(?<![\w.-])"
            r"(?:\+\d{1,3}[\s.-]?)?"
            r"(?:\(\d{2,4}\)[\s.-]?|\d{2,3}[\s.-])"
            r"\d{3,4}[\s.-]\d{3,4}"
            r"(?![\w.-])"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(r"(?<![\w.-])(?:\d[ -]?){12,18}\d(?![\w.-])"),
        "[REDACTED]",
    ),
)


def fingerprint(value: str) -> str:
    """Return a 16-hex-char salted HMAC fingerprint, stable within a process."""
    digest = hmac.new(
        _FINGERPRINT_KEY, str(value).encode("utf-8", "replace"), hashlib.sha256
    ).hexdigest()
    return digest[:16]


_FOREIGN_HOME_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(?:[A-Za-z]:\\Users\\[^\\\s]+|/(?:home|Users)/[^/\s]+|/root)(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)


def sanitize_text(value: str, max_len: int = 140) -> str:
    """Collapse whitespace, strip home-directory prefixes, redact secrets, and truncate."""
    text = " ".join(str(value).split())
    prefixes = set()
    for base in (HOME, os.path.expanduser("~")):
        if not base:
            continue
        prefixes.add(base)
        hyphenated = base.replace(os.sep, "-")
        prefixes.add(hyphenated)
        stripped = hyphenated.lstrip("-")
        if stripped:
            prefixes.add(stripped)
    for prefix in sorted((p for p in prefixes if p), key=len, reverse=True):
        text = text.replace(prefix, "~")
    text = _FOREIGN_HOME_RE.sub("~", text)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:max_len]


def sanitize_path(path: str) -> str:
    """Replace the home-directory prefix with ~ without leaking absolute paths."""
    if not path:
        return ""
    expanded = os.path.expanduser(str(path))
    if expanded == HOME:
        return "~"
    if expanded.startswith(HOME + os.sep):
        return "~" + expanded[len(HOME):]
    return _FOREIGN_HOME_RE.sub("~", str(path))


_TEST_RUNNER_RE = re.compile(r"\b(?:flutter\s+test|npm\s+test|pytest|vitest|jest)\b")
_TEST_FILE_EXTS = (".dart", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


def classify_local_test(cmd: str) -> str | None:
    """Classify a shell command as 'targeted' (single file), 'full' (suite), or None."""
    m = _TEST_RUNNER_RE.search(cmd)
    if not m:
        return None
    tail = cmd[m.end():]
    tail = re.split(r"&&|\|\||[;|]", tail, maxsplit=1)[0]
    for tok in tail.split():
        tok = tok.strip("\"'")
        if not tok or tok.startswith("-") or tok == "run":
            continue
        if (
            "/" in tok
            or tok.endswith(_TEST_FILE_EXTS)
            or tok.startswith("test_")
            or any(tag in tok for tag in ("_test.", ".test.", ".spec."))
        ):
            return "targeted"
    return "full"


def categorize_error(text: str) -> str:
    """Map an error string to a safe static category label without exposing raw text."""
    if "stream reading error" in text or "API error" in text:
        return "api_stream"
    if any(k in text for k in ("Connection reset", "port 22", "Permission denied (publickey)", "ssh:")):
        return "ssh_conn"
    if any(k in text for k in ("command not found", "code 127", "exit code 127")):
        return "cmd_not_found"
    if "cc-plugin-privacy" in text:
        return "privacy_block"
    if "Auto merge is not allowed" in text:
        return "auto_merge"
    if "Commit title rejected" in text:
        return "commitlint"
    if "CMD_FAIL:" in text or "Command exited with code" in text:
        return "cmd_fail"
    if "STEP_ERR:" in text or "Encountered error" in text:
        return "step_err"
    return "other"


def format_excerpts(items: list, include_raw: bool) -> list:
    """Default to fingerprints; only emit sanitized excerpts when opted in."""
    if include_raw:
        return [sanitize_text(item) for item in items]
    return [f"sha256:{fingerprint(item)}" for item in items]


def collect_antigravity(
    limit: int, exclude_id: str = "", cutoff_ts: float = 0.0, include_raw: bool = False
) -> None:
    print(f"## Antigravity (last {limit} user-initiated sessions)")
    pattern = os.path.join(HOME, ".gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl")
    files = []
    for p in glob.glob(pattern):
        if exclude_id and exclude_id in p:
            continue
        mt = os.stat(p).st_mtime
        if cutoff_ts and mt < cutoff_ts:
            continue
        files.append((mt, p))
    files.sort(reverse=True)

    found = 0
    for mt, p in files:
        cid = p.split("/brain/")[1].split("/")[0]
        ts = datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")
        user_msgs = []
        tools = Counter()
        errors = []
        in_tok = out_tok = cache_tok = 0
        sub_spawns = 0
        with open(p, errors="ignore") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                t = d.get("type", "")
                in_tok += d.get("input_tokens") or 0
                out_tok += d.get("output_tokens") or 0
                cache_tok += d.get("cache_read_tokens") or 0
                if t == "USER_INPUT":
                    c = str(d.get("content") or "").strip().replace("\n", " ")
                    if c:
                        user_msgs.append(c)
                for tc in d.get("tool_calls") or []:
                    name = tc.get("name") or "?"
                    tools[name] += 1
                    if name == "invoke_subagent":
                        sub_spawns += 1
                if t == "ERROR_MESSAGE":
                    errors.append(f"ERROR_MESSAGE: {str(d.get('content') or d.get('error') or '').replace(chr(10), ' ')}")
                elif t == "GENERIC":
                    c = str(d.get("content") or "")
                    if "Encountered error in step execution" in c:
                        idx = c.find("Encountered error")
                        errors.append(f"STEP_ERR: {c[idx:].replace(chr(10), ' ')}")
                    elif "Command exited with code" in c and "code 0" not in c:
                        idx = c.find("Command exited with code")
                        errors.append(f"CMD_FAIL: {c[idx:].replace(chr(10), ' ')}")
        if not user_msgs:
            continue
        found += 1
        print(f"- [{found}] {ts} | {cid[:12]} | tok={in_tok//1000}k in / {cache_tok//1000}k cache / {out_tok//1000}k out | sub={sub_spawns}")
        print(f"  tools ({sum(tools.values())}): {dict(tools.most_common(6))}")
        if include_raw:
            print(f"  first_prompt: {sanitize_text(user_msgs[0])}")
        else:
            print(f"  prompt_fp: sha256:{fingerprint(user_msgs[0])}")
        if errors:
            err_cats = Counter(categorize_error(e) for e in errors)
            print(f"  errors ({len(errors)}): {format_excerpts(errors[:3], include_raw)}")
            print(f"  error_categories: {dict(err_cats.most_common())}")
        if found >= limit:
            break
    if found == 0:
        print("- No user-initiated Antigravity sessions found.")
    print()


def collect_opencode(limit: int, cutoff_ts: float = 0.0, include_raw: bool = False) -> None:
    print(f"## OpenCode (last {limit} top-level sessions)")
    db_path = os.path.join(HOME, ".local/share/opencode/opencode.db")
    if not os.path.exists(db_path):
        print("- OpenCode database not found.\n")
        return

    conn = None
    for uri in (f"file:{db_path}?mode=ro", f"file:{db_path}?mode=ro&immutable=1"):
        try:
            conn = sqlite3.connect(uri, uri=True)
            conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            break
        except sqlite3.Error:
            if conn is not None:
                conn.close()
                conn = None
    if conn is None:
        print("- OpenCode database could not be opened (locked or unreadable).\n")
        return

    cur = conn.cursor()
    if cutoff_ts:
        rows = cur.execute(
            """
            SELECT id, title, directory, time_updated, tokens_input, tokens_output, tokens_cache_read, model
            FROM session_v2
            WHERE (parent_id IS NULL OR parent_id = '') AND time_updated >= ?
            ORDER BY time_updated DESC
            LIMIT ?
            """,
            (int(cutoff_ts * 1000), limit),
        ).fetchall()
    else:
        rows = cur.execute(
            """
            SELECT id, title, directory, time_updated, tokens_input, tokens_output, tokens_cache_read, model
            FROM session_v2
            WHERE parent_id IS NULL OR parent_id = ''
            ORDER BY time_updated DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    for idx, (sid, title, directory, tu, tin, tout, tcache, model) in enumerate(rows, 1):
        ts = datetime.fromtimestamp(tu / 1000).strftime("%Y-%m-%d %H:%M") if tu and tu > 1e11 else str(tu)
        parts = cur.execute(
            "SELECT data FROM session_part WHERE session_id = ? AND type = 'tool' ORDER BY time_created",
            (sid,),
        ).fetchall()
        tools = Counter()
        sleeps = 0
        local_tests_full = 0
        local_tests_targeted = 0
        shell_cd = 0
        errors = []
        for (pdata,) in parts:
            try:
                d = json.loads(pdata)
            except Exception:
                continue
            tname = d.get("tool") or d.get("name") or "?"
            tools[tname] += 1
            st = d.get("state") or {}
            inp = st.get("input") or {}
            out = str(st.get("output") or "")
            if tname in ("shell", "execute", "bash"):
                cmd = str(inp.get("command") or inp.get("cmd") or inp.get("script") or "").strip()
                if cmd.startswith("cd "):
                    shell_cd += 1
                if "sleep " in cmd:
                    sleeps += 1
                test_kind = classify_local_test(cmd)
                if test_kind == "full":
                    local_tests_full += 1
                elif test_kind == "targeted":
                    local_tests_targeted += 1
            if st.get("status") == "error" or st.get("error"):
                errors.append(f"{tname}: {str(st.get('error') or out).replace(chr(10), ' ')}")

        local_tests = local_tests_full + local_tests_targeted
        rendered_dir = sanitize_path(directory) if include_raw else f"fp:sha256:{fingerprint(directory)}"
        print(f"- [{idx}] {ts} | {sid[:14]} | dir={rendered_dir} | tok={(tin or 0)//1000}k/{(tcache or 0)//1000}k/{(tout or 0)//1000}k")
        if include_raw:
            print(f"  title: {sanitize_text(title)}")
        else:
            print(f"  title_fp: sha256:{fingerprint(title)}")
        print(
            f"  tools ({sum(tools.values())}): {dict(tools.most_common(6))} | sleeps={sleeps} | "
            f"local_tests={local_tests} (full={local_tests_full}, targeted={local_tests_targeted}) | shell_cd={shell_cd}"
        )
        if errors:
            err_cats = Counter(categorize_error(e) for e in errors)
            print(f"  errors ({len(errors)}): {format_excerpts(errors[:3], include_raw)}")
            print(f"  error_categories: {dict(err_cats.most_common())}")
    conn.close()
    print()


def collect_claude_code(limit: int, cutoff_ts: float = 0.0, include_raw: bool = False) -> None:
    print(f"## Claude Code (last {limit} sessions)")
    projects_dir = os.path.join(HOME, ".claude/projects")
    if not os.path.exists(projects_dir):
        print("- Claude Code projects directory not found.\n")
        return

    cc_files = []
    for root, _, files in os.walk(projects_dir):
        if "subagents" in root.split(os.sep):
            continue
        for fn in files:
            if not fn.endswith(".jsonl"):
                continue
            p = os.path.join(root, fn)
            st = os.stat(p)
            if cutoff_ts and st.st_mtime < cutoff_ts:
                continue
            if st.st_size < 5000:
                continue
            last_ts = ""
            try:
                with open(p, "rb") as f:
                    f.seek(max(0, st.st_size - 16384))
                    tail = f.read().decode("utf-8", errors="ignore")
                    for line in reversed(tail.splitlines()):
                        try:
                            d = json.loads(line)
                            if d.get("timestamp"):
                                last_ts = d["timestamp"]
                                break
                        except Exception:
                            pass
            except Exception:
                pass
            cc_files.append((last_ts or datetime.fromtimestamp(st.st_mtime).isoformat(), st.st_size, p))

    cc_files.sort(reverse=True)
    agg_tools = Counter()
    anti = Counter()
    all_errors = []

    for idx, (ts, sz, p) in enumerate(cc_files[:limit], 1):
        proj = os.path.basename(os.path.dirname(p))[-45:]
        tools = Counter()
        sess_anti = Counter()
        in_tok = out_tok = cache_r = 0
        errs = 0
        with open(p, errors="ignore") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                dtype = d.get("type")
                msg = d.get("message") or {}
                if dtype == "assistant":
                    u = msg.get("usage") or {}
                    in_tok += u.get("input_tokens") or 0
                    out_tok += u.get("output_tokens") or 0
                    cache_r += u.get("cache_read_input_tokens") or 0
                    for blk in msg.get("content") or []:
                        if isinstance(blk, dict) and blk.get("type") == "tool_use":
                            name = blk.get("name", "?")
                            tools[name] += 1
                            agg_tools[name] += 1
                            if name == "Bash":
                                cmd = (blk.get("input") or {}).get("command", "")
                                if "sleep " in cmd:
                                    anti["sleep"] += 1
                                    sess_anti["sleep"] += 1
                                if any(k in cmd for k in ["cat ", "head ", "tail ", "sed -n"]):
                                    anti["bash_file_read"] += 1
                                    sess_anti["bash_file_read"] += 1
                                if any(k in cmd for k in ["grep ", "rg ", "find "]):
                                    anti["bash_search"] += 1
                                    sess_anti["bash_search"] += 1
                                test_kind = classify_local_test(cmd)
                                if test_kind:
                                    anti["local_tests"] += 1
                                    sess_anti["local_tests"] += 1
                                    anti[f"local_tests_{test_kind}"] += 1
                                    sess_anti[f"local_tests_{test_kind}"] += 1
                                if "gh pr merge" in cmd and "--auto" in cmd:
                                    anti["gh_auto_merge"] += 1
                                    sess_anti["gh_auto_merge"] += 1
                elif dtype == "user":
                    c = msg.get("content")
                    if isinstance(c, list):
                        for blk in c:
                            if isinstance(blk, dict) and blk.get("type") == "tool_result" and blk.get("is_error"):
                                errs += 1
                                rc = blk.get("content")
                                rstr = rc if isinstance(rc, str) else json.dumps(rc)
                                if "cc-plugin-privacy" in rstr:
                                    anti["privacy_blocks"] += 1
                                    sess_anti["privacy_blocks"] += 1
                                if "Auto merge is not allowed" in rstr:
                                    anti["auto_merge_fails"] += 1
                                    sess_anti["auto_merge_fails"] += 1
                                if "Commit title rejected" in rstr:
                                    anti["commitlint_rejects"] += 1
                                    sess_anti["commitlint_rejects"] += 1
                                all_errors.append(f"[{proj}] {rstr.replace(chr(10), ' ')}")
        rendered_proj = sanitize_text(proj) if include_raw else f"fp:sha256:{fingerprint(proj)}"
        anti_suffix = f" | anti={dict(sess_anti)}" if sess_anti else ""
        print(f"- [{idx}] {ts[:16]} | {sz//1024}KB | {rendered_proj} | tok={in_tok//1000}k/{cache_r//1000}k/{out_tok//1000}k | errs={errs} | tools={dict(tools.most_common(5))}{anti_suffix}")

    print(f"- aggregate_tools: {dict(agg_tools.most_common(8))}")
    print(f"- anti_patterns: {dict(anti)}")
    if all_errors:
        err_cats = Counter(categorize_error(e) for e in all_errors)
        print(f"- sample_errors ({len(all_errors)} total): {format_excerpts(all_errors[:5], include_raw)}")
        print(f"- error_categories: {dict(err_cats.most_common())}")
    print()


def collect_steering_audit(include_raw: bool = False) -> None:
    print("## Steering & Config Health")
    paths = [
        os.path.join(HOME, ".github-repo/templates/base-agents.md"),
        os.path.join(HOME, ".gemini/GEMINI.md"),
        os.path.join(HOME, ".claude/CLAUDE.md"),
        os.path.join(HOME, ".config/opencode/AGENTS.md"),
    ]
    for p in paths:
        if os.path.exists(p):
            with open(p, errors="ignore") as f:
                lines = len(f.readlines())
            link = f" -> {sanitize_path(os.readlink(p))}" if os.path.islink(p) else ""
            print(f"- {sanitize_path(p)}: {lines} lines{link}")
        else:
            print(f"- {sanitize_path(p)}: MISSING")

    oc_cfg = os.path.join(HOME, ".config/opencode/opencode.json")
    if os.path.exists(oc_cfg):
        with open(oc_cfg) as f:
            cfg = json.load(f)
        disabled = [k for k, v in (cfg.get("mcp") or {}).items() if isinstance(v, dict) and v.get("enabled") is False]
        baks = glob.glob(os.path.join(HOME, ".config/opencode/opencode.json.bak*"))
        raw_instructions = cfg.get("instructions", []) or []
        if include_raw:
            instructions = [sanitize_text(sanitize_path(item)) for item in raw_instructions]
        else:
            instructions = [f"sha256:{fingerprint(item)}" for item in raw_instructions]
        print(f"- opencode.json: instructions={instructions} | disabled_mcp={len(disabled)} | backups={len(baks)}")

    sidecars = sorted(glob.glob(os.path.join(HOME, ".gemini/config/sidecars/*/sidecar.json")))
    if include_raw:
        sidecar_names = [sanitize_text(os.path.basename(os.path.dirname(s))) for s in sidecars]
    else:
        sidecar_names = [
            f"sha256:{fingerprint(os.path.basename(os.path.dirname(s)))}" for s in sidecars
        ]
    print(f"- sidecars ({len(sidecars)}): {sidecar_names}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect coding session telemetry for afk-retro.")
    parser.add_argument("--limit", type=int, default=10, help="Number of recent sessions per agent.")
    parser.add_argument(
        "--agents",
        default="antigravity,opencode,claude-code",
        help="Comma-separated agents to inspect.",
    )
    parser.add_argument("--exclude-id", default="", help="Conversation ID substring to exclude from Antigravity.")
    parser.add_argument("--days", type=int, default=0, help="Only include sessions from the last N days (0 = no cutoff).")
    parser.add_argument(
        "--include-raw",
        action="store_true",
        help="Opt in to sanitized prompt/title/error excerpts (home paths still stripped).",
    )
    args = parser.parse_args()

    cutoff_ts = (datetime.now() - timedelta(days=args.days)).timestamp() if args.days > 0 else 0.0
    agents = {a.strip().lower() for a in args.agents.split(",") if a.strip()}
    print(f"# Session Telemetry Report ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n")
    if "antigravity" in agents:
        collect_antigravity(args.limit, args.exclude_id, cutoff_ts, args.include_raw)
    if "opencode" in agents:
        collect_opencode(args.limit, cutoff_ts, args.include_raw)
    if "claude-code" in agents:
        collect_claude_code(args.limit, cutoff_ts, args.include_raw)
    collect_steering_audit(args.include_raw)


if __name__ == "__main__":
    main()
