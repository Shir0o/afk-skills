---
name: afk-retro
description: "Autonomous retrospective across the last N coding sessions of Antigravity, OpenCode, and Claude Code: extracts session telemetry, audits steering files against retro and writing-for-agents best practices, saves a prioritized markdown report, and optionally opens a review PR for safe global steering updates (supporting optional --ssh-host remote coding offload)."
argument: "[optional: --limit <N> (default: 10), --agents <csv> (default: antigravity,opencode,claude-code), --include-raw, --report-dir <path>, --state-file <path>, --code-cmd <cmd>, --ssh-host <host>, --remote-telemetry-dir <dir> (default: ~/retro-telemetry), --pr-steering, --steering-repo <path>, --steering-file <relpath>]"
---

# AFK Agent Retrospective

Conducts an unattended retrospective across recent Antigravity, OpenCode, and Claude Code sessions, saves a prioritized markdown report, and optionally proposes safe global steering updates via PR.

---

## Configuration & Caller Overrides

**Any options passed via CLI arguments or a calling automation prompt override these defaults.**

- **Telemetry Scope (`--limit`, `--agents`)**:
  - `--limit <N>`: Number of recent sessions per agent to inspect (default: `10`).
  - `--agents <csv>`: Comma-separated agent logs to collect (default: `antigravity,opencode,claude-code`).
  - `--include-raw`: Opt-in flag to include sanitized prompt, title, and error excerpts (home-directory prefixes are still replaced with `~`). **Never enable** when telemetry will be staged on a remote host or shared; default output contains only counts, short SHA-256 fingerprints, and `~`-relative paths.
- **Report & State Paths (`--report-dir`, `--state-file`)**:
  - `--report-dir <path>`: Output directory for dated reports (default: `${XDG_CONFIG_HOME:-~/.config}/afk-retro/reports`).
  - `--state-file <path>`: JSON state file (default: `${XDG_CONFIG_HOME:-~/.config}/afk-retro/state.json`).
- **Optional Code Delegation & Remote SSH Offload (`--code-cmd`, `--ssh-host`, `--remote-telemetry-dir`)**:
  - `--code-cmd <cmd>`: Optional command prefix (e.g. `opencode run -m <provider/model>`) to offload deep telemetry analysis, report drafting, and surgical steering edits. End the turn to await reactive wakeup rather than polling.
  - `--ssh-host <host>` & `--remote-telemetry-dir <dir>`: Optional SSH host and remote staging directory (default: `~/retro-telemetry`). When set:
    1. Run `collect_telemetry.py` locally with default redaction (no `--include-raw`) and save output to a temporary file created with `0600` permissions (`umask 077; tmp=$(mktemp)`).
    2. Create the remote staging directory with `0700` permissions, `scp` the telemetry file to `<host>:<remote-telemetry-dir>/YYYY-MM-DD-telemetry.txt`, and set the remote file mode to `0600` (`ssh <host> 'mkdir -p -m 700 <dir> && chmod 600 <file>'`).
    3. Execute `--code-cmd` over `ssh -n <host> '... </dev/null'` (with `NotificationTimeoutSeconds: 600` so hung commands wake instead of sleeping indefinitely) to analyze telemetry, create `<remote-report-dir>` with `0700` permissions, write `<remote-report-dir>/YYYY-MM-DD-retro.md` under `umask 077` (mode `0600`), and optionally edit the remote steering repo.
    4. `scp` the generated report back to `--report-dir/YYYY-MM-DD-retro.md`, then **delete both** the temporary local telemetry file and the remote staged telemetry file (`ssh <host> rm -f <remote-telemetry-dir>/YYYY-MM-DD-telemetry.txt`), and delete the remote report (or at minimum `chmod 600` it and the remote report directory) after copying it back. Do not leave staged telemetry or unrestricted reports on the remote host or local disk.
- **Optional Steering PR (`--pr-steering`, `--steering-repo`, `--steering-file`)**:
  - `--pr-steering`: Open a non-auto-merged review PR (`chore/monthly-retro-YYYY-MM`) when actionable `P0`/`P1` improvements apply.
  - `--steering-repo <path>`: Local path to the steering repository (default: `~/.github-repo` if present).
  - `--steering-file <relpath>`: Target file within `--steering-repo` (default: `templates/base-agents.md`).

---

## Phase 0 — Telemetry Collection

1. Locate `scripts/collect_telemetry.py` inside this skill's directory (`<skill-dir>/scripts/collect_telemetry.py`) and run it once (do not write ad-hoc log-parsing loops). Output is redacted by default: prompts, session titles, error excerpts, and project paths are represented by short SHA-256 fingerprints, and home-directory prefixes are collapsed to `~`. Only add `--include-raw` when excerpts are strictly required for local analysis, and never with `--ssh-host`:
   ```bash
   python3 <skill-dir>/scripts/collect_telemetry.py --limit "${LIMIT:-10}" --agents "${AGENTS:-antigravity,opencode,claude-code}"
   ```
2. Read the output in full (or stage it with `0600` permissions via `scp` to `--ssh-host` when remote offloading is enabled, per the remote offload steps above).

---

## Phase 1 — Retrospective Analysis

1. Read `retro` and `writing-for-agents` skills if installed in your environment; otherwise evaluate directly against tool economy, steering clarity, information access, automated checks, navigation, coding standards, and no-op elimination.
2. Rank findings from `P0` (highest token/time waste or repeated failures) to `P3`, citing exact session IDs, counts, and file paths from Phase 0.

---

## Phase 2 — Persist Report & State

1. Create the report directory with `0700` permissions and write (or copy back via `scp` when `--ssh-host` is set) the dated markdown report to `${REPORT_DIR:-${XDG_CONFIG_HOME:-~/.config}/afk-retro/reports}/YYYY-MM-DD-retro.md` with `0600` permissions (`umask 077; install -d -m 700 "$REPORT_DIR"`; `chmod 600` the report after copying).
2. Update `${STATE_FILE:-${XDG_CONFIG_HOME:-~/.config}/afk-retro/state.json}` (directory `0700`, file `0600`, created under `umask 077`) with:
   ```json
   {
     "last_run_at": "<ISO-8601 UTC timestamp>",
     "last_report": "<path to report>"
   }
   ```

---

## Phase 3 — Optional Safe Steering PR (`--pr-steering`)

Only when `--pr-steering` is passed and actionable `P0`/`P1` improvements apply to `--steering-repo` / `--steering-file`:
1. Auto-detect the target GitHub repo slug via `gh repo view --json nameWithOwner --jq .nameWithOwner` inside `--steering-repo`.
2. Verify `git -C "$STEERING_REPO" status --porcelain` is empty and no open `chore/monthly-retro-*` PR exists (`gh pr list --repo "$REPO_SLUG" --search "chore/monthly-retro" --state open`).
3. Create branch `chore/monthly-retro-YYYY-MM` from the default branch, apply surgical edits to `--steering-file`, commit, push, and open a PR with `gh pr create` for human review.
4. Never auto-merge steering PRs, never edit credentials/OAuth/MCP secrets, and leave sidecar/config changes as manual proposals in the report.
