# afk-skills

> Autonomous, cost-minimal GitHub workflows for AI coding agents. Run batch issue loops or ship single tasks hands-free from specification to merge.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## Skills in this Suite

This repository provides complementary autonomous skills:

| Skill | Path | Description |
|---|---|---|
| **`afk-single-issue`** | [`skills/afk-single-issue/SKILL.md`](skills/afk-single-issue/SKILL.md) | **Single-task end-to-end runner**: Takes an active conversation (e.g. post-`/grill-with-docs`) or single issue, synthesizes `to-spec`, labels `ready-for-agent`, implements via TDD in an isolated worktree, opens PR with `/pr`, watches CI, squash-merges, and cleans up worktree. |
| **`afk-ship`** | [`skills/afk-ship/SKILL.md`](skills/afk-ship/SKILL.md) | **Fast-track PR & merge runner**: For when implementation is already finished in a worktree or branch. Verifies commits/gates, pushes branch, drafts PR via `/pr`, watches CI (auto-fixing up to 3 cycles), squash-merges, syncs `main`, and deletes worktree. |
| **`afk-issue-loop`** | [`skills/afk-issue-loop/SKILL.md`](skills/afk-issue-loop/SKILL.md) | **Backlog batch loop**: Continuously processes issues across your GitHub repository (triages unlabeled issues, implements `ready-for-agent` issues in serial or parallel worktrees, PRs, watches CI, squash-merges, and repeats). |
| **`afk-ui-ux-loop`** | [`skills/afk-ui-ux-loop/SKILL.md`](skills/afk-ui-ux-loop/SKILL.md) | **Visual UI/UX & E2E audit loop**: Audits a single repo or rotates across multi-repo workspaces via LRU state, runs multi-viewport screenshot & interactive click-through checks (Flutter widget goldens / optional emulator or Web DevTools MCP), ships one surgical UI/UX fix via PR, watches CI, squash-merges, and advances Release Please workflows when present. |
| **`afk-email-triage`** | [`skills/afk-email-triage/SKILL.md`](skills/afk-email-triage/SKILL.md) | **Tech alert email triage & remediation**: Scans Gmail inbox for unaddressed tech alerts (GitGuardian, Sentry, CI/security), maps each to its local repo, implements fixes in isolated worktrees (optionally via `--code-cmd` or `--ssh-host`), opens PRs, watches CI, squash-merges, and archives resolved emails. |
| **`afk-security-scan`** | [`skills/afk-security-scan/SKILL.md`](skills/afk-security-scan/SKILL.md) | **Security, privacy & legal compliance scan**: Queries GitHub security alerts (Code Scanning, Dependabot, Secret Scanning) and audits active repos for privacy-through-security leaks and CA state / US federal law compliance (CCPA/CPRA, CalOPPA, CIPA, COPPA, FTC § 5, VPPA, HIPAA/GLBA/FERPA, CAN-SPAM); opens PRs/issues, watches CI, and squash-merges passing PRs. |
| **`afk-retro`** | [`skills/afk-retro/SKILL.md`](skills/afk-retro/SKILL.md) | **Monthly agent retrospective**: Collects session telemetry across Antigravity, OpenCode, and Claude Code, audits steering files, writes a prioritized markdown report, and optionally opens a review PR for safe steering updates (supports `--ssh-host`). |

---

## 1. `afk-single-issue` (Post-Grill & Single Issue Runner)

Use this immediately after a planning session, interactive `/grill-with-docs`, or when targeting a specific feature task.

### Workflow

```
Active Chat / /grill-with-docs (Clarification complete)
  │
  ▼
Phase 0: Synthesize to-spec
  • Formulate Problem Statement, Solution, User Stories, Decisions, Seams
  • Create or update GitHub issue with label `ready-for-agent`
  │
  ▼
Phase 1: Isolated Worktree
  • Create .worktrees/issue-<N> on agent/issue-<N> from origin/main
  │
  ▼
Phase 2: Implement (TDD + Review)
  • TDD at pre-agreed seams (/tdd)
  • Full local test gate & /code-review
  │
  ▼
Phase 3: Pull Request & CI Watch
  • Create PR using /pr template (Summary sketch, Evidence, Merge Danger)
  • Watch CI (gh pr checks --watch), auto-fix up to 3 cycles if red
  │
  ▼
Phase 4: Squash-Merge & Teardown
  • gh pr merge --squash --admin
  • Sync main checkout (git pull --ff-only)
  • Remove .worktrees/issue-<N> and delete agent/issue-<N> branch
```

### Usage

```bash
# Run on current chat context (e.g. right after /grill-with-docs)
cook this
run afk-single-issue

# Or run on a specific issue
run afk-single-issue for #42
```

---

## 2. `afk-ship` (Implementation Done Runner)

Use this when implementation is already finished in a worktree or feature branch, and you just want to ship it hands-free through PR, CI, squash-merge, and worktree cleanup.

### Workflow

```
Completed Implementation in Worktree / Branch
  │
  ▼
Phase 0: Target Context Discovery
  • Detect active worktree & branch (from inside worktree or via issue #/branch arg)
  • Resolve linked issue # (from branch, commits, or args)
  │
  ▼
Phase 1: Pre-Push Integrity
  • Stage & commit any remaining uncommitted changes
  • Run local quality gates (typecheck, lint, test)
  • Push branch to remote (git push -u origin <branch>)
  │
  ▼
Phase 2: Pull Request & CI Watch
  • Create PR using /pr template (Summary sketch, Evidence, Merge Danger)
  • Watch CI (gh pr checks --watch), auto-fix up to 3 cycles if red
  │
  ▼
Phase 3: Squash-Merge & Clean Teardown
  • gh pr merge --squash --admin
  • Navigate to primary repo root & sync main (git pull --ff-only)
  • Remove worktree, delete local branch, and prune metadata
```

### Usage

```bash
# Run from inside the worktree when implementation is done:
run afk-ship
ship this

# Or run from the primary repo targeting an issue or branch:
run afk-ship for #42
run afk-ship agent/issue-42
```

---

## 3. `afk-issue-loop` (Autonomous Backlog Processor)

Use this to autonomously drain an entire repository queue.

- **Triage** — labels unlabeled issues (`needs-triage → needs-info / ready-for-agent / wontfix`), closes exact duplicates inline.
- **Implement** — branches off `main`, writes code TDD-style, opens a PR, watches CI, fixes failures, and merges.
- **Orchestrate** — runs serially (1 subagent at a time) or in parallel ($N$ concurrent workers partitioned across disjoint subsystems).
- **Interruption Resilience** — resumes in-flight subagents by inspecting session history and worktree diffs.
- **Scoped Cleanup** — cleans up only worktrees registered to the active session.

### Usage

```bash
run the issue loop
process open issues AFK
run the issue loop in parallel
```

---

## 4. `afk-ui-ux-loop` (Visual UI/UX & E2E Audit Loop)

Use this to inspect rendered screens across viewports and interactive states, fix one high-impact usability or visual defect, and ship it through CI and merge.

- **Single-Repo or Fleet Rotation** — defaults to the current repository; pass `--root <dir>` to discover Flutter/Web repos and rotate through the oldest `--limit <N>` repos using `--state-file`.
- **Visual + Click-Through Verification** — captures Light, Dark, and Small + `1.6x` text-scale views (`390x844`, `320x568`) plus navigation tap/click flows for Flutter (`flutter test --update-goldens`) and Mobile/Desktop (`375x667`, `1280x800`) via `chrome-devtools-mcp` for Web.
- **Optional External Code Delegation** — works standalone or delegates heavy code/test edits via `--code-cmd` while keeping screenshot inspection in the multimodal subagent.
- **Clean Teardown & Release** — deletes temporary screenshots, shuts down any temporary emulator/dev server, opens a PR, watches CI, squash-merges, and optionally advances `release-please.yml` if configured.

### Usage

```bash
# Audit the current repository
run afk-ui-ux-loop

# Rotate through the 5 oldest UI repos under ~/projects
run afk-ui-ux-loop --root ~/projects --limit 5

# Audit a single repo and delegate code edits to an external CLI
run afk-ui-ux-loop --repo my-app --code-cmd "opencode run -m <model>"

# Discover and audit repos on a remote SSH host
run afk-ui-ux-loop --ssh-host <ssh-host> --remote-root ~/repos --limit 5 --code-cmd "opencode run -m <model>"
```

---

## 5. `afk-email-triage` (Tech Alert Email Triage & Remediation)

Use this to scan your Gmail inbox for unaddressed technical alerts (GitGuardian, Sentry, GitHub CI/security, cloud alerts), fix them in isolated worktrees, ship PRs through CI to squash-merge, and archive resolved emails.

- **Deduplication & Already-Addressed Check** — groups duplicate alert emails per `(repo, issue)` and verifies on `main`/open PRs before writing code.
- **Secret-Safe Handling** — never copies raw secrets from GitGuardian alerts into coding CLI prompts, commits, or PRs, and flags exposed credentials for manual rotation.
- **Optional External Code Delegation** — supports `--code-cmd "opencode run -m <model>"` or native editing tools, with lightweight local gates and GitHub CI verification.
- **Archive on Resolution** — archives emails via `gmail mutate archive` only after the PR merges or the issue is verified already resolved.

### Usage

```bash
# Triage inbox tech alerts across repos under ~
run afk-email-triage --root ~ --code-cmd "opencode run -m <provider/model>" --admin-merge

# Offload coding CLI execution to a remote SSH host
run afk-email-triage --root ~ --ssh-host <ssh-host> --remote-root ~/repos --code-cmd "opencode run -m <provider/model>" --admin-merge

# Preview matches without editing or archiving
run afk-email-triage --root ~ --dry-run
```

---

## 6. `afk-retro` (Autonomous Agent Retrospective)

Use this on a schedule or manually to audit recent coding sessions across Antigravity, OpenCode, and Claude Code, save a prioritized retrospective report, and optionally propose safe global steering updates via PR.

### Usage

```bash
# Run retrospective across the last 10 sessions
run afk-retro --limit 10

# Offload analysis and steering PR drafting to a remote SSH host
run afk-retro --limit 10 --ssh-host <ssh-host> --code-cmd "opencode run -m <provider/model>" --pr-steering
```

---

## Dependencies

These workflows integrate with companion skill files from [Matt Pocock's engineering skill suite](https://github.com/mattpocock/skills):

| Skill | Used by | Purpose |
|---|---|---|
| [`to-spec`](https://github.com/mattpocock/skills/tree/main/to-spec) | `afk-single-issue` | Synthesizes conversation context into structured spec |
| [`triage`](https://github.com/mattpocock/skills/tree/main/triage) | `afk-issue-loop` | Labels unlabeled/needs-triage issues, closes duplicates |
| [`implement`](https://github.com/mattpocock/skills/tree/main/implement) | `afk-single-issue`, `afk-issue-loop` | Branches, writes code, prepares PR |
| [`tdd`](https://github.com/mattpocock/skills/tree/main/tdd) | `afk-single-issue`, `afk-issue-loop` | Red-green-refactor cycle |
| [`code-review`](https://github.com/mattpocock/skills/tree/main/code-review) | `afk-single-issue`, `afk-issue-loop` | Pre-push self-review against standards & spec |
| [`pr`](https://github.com/mattpocock/skills/tree/main/skills/engineering/pr) | All | Standards-compliant PR description |

---

## Installation

> All downloads are pinned to immutable release tags and verified by SHA-256. Mutable branch URLs (`/main/`) are never used.

### 1. Install companion skills

```bash
POCOCK_SKILLS_TAG=v1.3.2
POCOCK_BASE="https://raw.githubusercontent.com/mattpocock/skills/${POCOCK_SKILLS_TAG}/skills/engineering"

for skill in to-spec triage implement tdd code-review pr; do
  mkdir -p ".agents/skills/$skill"
  curl -fsSL "$POCOCK_BASE/$skill/SKILL.md" -o ".agents/skills/$skill/SKILL.md"
done

# Verify the pinned companion skills by SHA-256
cat <<'EOF' | sha256sum -c -
43ad9cf318e5e7d3d1fa360253a37021796dc87a0c2e595ad262661a10f85088  .agents/skills/to-spec/SKILL.md
917b0baf74be583e74f110857ed45df2766617f75c00baf61fd136d7af515edf  .agents/skills/triage/SKILL.md
483bdc4ccf4ac31d86ac7beeaa0d0db80313e71e120bb8c59b3196ae5decd53d  .agents/skills/implement/SKILL.md
5505d25bbaa8fc14a79e4d20163936958992a2995b7f1dd1d6197edc9ed722e0  .agents/skills/tdd/SKILL.md
9c921a8d88138a41401d8897ca1bb852088ab1b7b605cdd04edc13e3e8aab6dd  .agents/skills/code-review/SKILL.md
ab63f1cf78647389edcd386c9427c5dfca27ed2836930c24773ffee834c19bcd  .agents/skills/pr/SKILL.md
EOF
```

### 2. Install AFK Skills

```bash
AFK_VERSION=v1.0.0
AFK_BASE="https://raw.githubusercontent.com/Shir0o/afk-skills/${AFK_VERSION}"
AFK_SKILLS="afk-ship afk-single-issue afk-issue-loop afk-ui-ux-loop afk-email-triage afk-security-scan afk-retro repo-standards"

for skill in $AFK_SKILLS; do
  mkdir -p ".agents/skills/$skill"
  curl -fsSL "$AFK_BASE/skills/$skill/SKILL.md" -o ".agents/skills/$skill/SKILL.md"
done

# afk-retro also ships an executable telemetry helper
mkdir -p .agents/skills/afk-retro/scripts
curl -fsSL "$AFK_BASE/skills/afk-retro/scripts/collect_telemetry.py" \
  -o .agents/skills/afk-retro/scripts/collect_telemetry.py
chmod +x .agents/skills/afk-retro/scripts/collect_telemetry.py

# Verify every downloaded AFK file against the pinned SHA-256 manifest
curl -fsSL "$AFK_BASE/SHA256SUMS" -o .agents/skills/afk-skills.SHA256SUMS
sha256sum -c .agents/skills/afk-skills.SHA256SUMS
```

> On macOS, use `shasum -a 256 -c` in place of `sha256sum -c`.

---

## Optional repo docs respected across skills

| File | Purpose |
|---|---|
| `docs/agents/issue-tracker.md` | Custom label vocabulary, PR-as-request-surface flag |
| `docs/agents/triage-labels.md` | Label definitions |
| `AGENTS.md` | Coding standards, full-gate commands (`typecheck && lint && test && build`) |
| `CONTEXT.md` | Domain model / codebase orientation |
| `docs/adr/` | Architecture decisions |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
