---
name: afk-security-scan
description: "Autonomous security, privacy-through-security, and CA state & US federal law compliance scanner and remediator across active GitHub repositories: queries GitHub Code Scanning, Dependabot, and Secret Scanning alerts, audits codebases for privacy leaks and legal compliance gaps (CCPA/CPRA, CalOPPA, CIPA, CA SB 327, COPPA, FTC Act § 5, VPPA, HIPAA, GLBA, FERPA, CAN-SPAM), sideloads surgical fixes (locally or over SSH via --code-cmd), opens PRs/issues, watches CI (auto-fixing up to 3 cycles), and squash-merges passing PRs including Dependabot."
argument: "[optional: --root <dir> (default: $HOME), --owner <user|org|any>, --code-cmd <cmd>, --ssh-host <host>, --remote-root <dir> (default: ~/repos), --admin-merge, --dry-run]"
---

# AFK Security & Privacy Compliance Scan

Autonomous security, privacy-through-security, and regulatory compliance loop across active GitHub repositories.

`afk-security-scan` combines GitHub security alert remediation (Code Scanning, Dependabot, Secret Scanning) with a codebase privacy & legal compliance audit covering **privacy-through-security leaks**, **California state laws**, and **US federal laws**. Technical fixes are implemented in isolated branches/worktrees (optionally via `--code-cmd` and `--ssh-host`), verified with lightweight static checks, opened as PRs, monitored in CI with up to 3 auto-fix cycles, and squash-merged when green (alongside open Dependabot PRs). Legal, policy, and product-level gaps that should not be fabricated in code are filed as deduplicated GitHub Issues.

---

## Configuration & Caller Overrides

**Any options passed via CLI arguments or a calling automation prompt override these defaults.**

- **Repository Root & Owner (`--root`, `--owner`)**:
  - `--root <dir>`: Local directory to scan for git repositories (default: `$HOME`).
  - `--owner <user|org|any>`: GitHub owner filter on `origin` remote. When omitted, auto-detect the authenticated GitHub login via `gh api user --jq .login`. Pass `--owner any` to disable remote owner filtering.
  - Always exclude archived and third-party repositories using `gh repo list "$OWNER" --no-archived --limit 200 --json nameWithOwner --jq '.[].nameWithOwner'`.
- **External Coding CLI & Remote SSH Offload (`--code-cmd`, `--ssh-host`, `--remote-root`)**:
  - `--code-cmd <cmd>`: Optional command prefix for delegating codebase audits, fix implementation, and static-gate remediation (e.g. `~/.opencode/bin/opencode run -m opencode-go/deepseek-v4.1-flash --auto --archived`). When omitted, use native file-reading/editing tools directly.
  - `--ssh-host <host>` & `--remote-root <dir>`: Optional SSH host and remote repository directory (default: `~/repos` when `--ssh-host` is set). When provided, run repo discovery, `--code-cmd`, lightweight static checks, commit, and push on `ssh -n <host> '... </dev/null'` inside `<remote-root>/<repo>` (never invoke local `opencode`). Never use `cd ... && nohup ... &` over SSH (use `;` + `setsid` + `</dev/null >/log 2>&1 &`), and set `NotificationTimeoutSeconds` (`60`s for quick SSH/startup commands, `600`s for `--code-cmd` and CI watches) so hung commands trigger wakeup instead of sleeping indefinitely.
- **Merge Mode (`--admin-merge`)**:
  - Squash-merge with `gh pr merge <PR> --repo {owner}/{repo} --squash --delete-branch`, adding `--admin` when `--admin-merge` is set or branch protection requires admin bypass and the user holds admin rights.
- **Dry Run (`--dry-run`)**:
  - Scan, audit, and classify findings without creating branches, PRs, or issues.

---

## Operating Principles (Hard Rules)

1. **Network & Auth Pre-Flight.**
   - Verify GitHub API reachability (`gh api user --jq .login`) and, if `--ssh-host` is set, SSH reachability (`ssh -o BatchMode=yes -o ConnectTimeout=5 <host> true`). If offline or unreachable, exit cleanly with a brief offline/blocked note without retrying.

2. **Never Expose Secrets.**
   - For secret-scanning or hardcoded-credential findings, **never** copy raw secret values, tokens, API keys, or private keys into coding CLI prompts, commit messages, PR descriptions, issues, or final reports.
   - Reference only the file path, line number, and secret type, and flag exposed credentials for manual rotation.

3. **Do Not Fabricate Legal Text or Major Product Flows.**
   - Code-fixable technical issues (redacting PII from logs/errors/telemetry, tightening CORS/headers/cookie flags, honoring `Sec-GPC: 1`, gating non-essential trackers behind consent, fixing insecure storage/transport) belong in PRs.
   - Policy, legal, or product-level gaps (drafting a Privacy Policy, building an account-deletion UX, BAA/vendor legal reviews, COPPA parental consent flows) must be logged as deduplicated GitHub Issues (`gh issue list` -> `gh issue create`), never guessed in a PR.

4. **Lightweight Local Gates Only.**
   - Run fast static checks only (`tsc --noEmit`, `eslint`, `flutter analyze`, `dart analyze`, `dart format`, `npm run lint`).
   - **Do not run full test suites or heavy builds locally**; offload full test execution to GitHub CI.

5. **Reactive CI Waiting.**
   - Watch CI via `gh pr checks <pr> --repo {owner}/{repo} --watch` and await completion rather than polling in a loop.

---

## Workflow

### Phase 0: Pre-Flight & Repository Discovery
1. Run Network & Auth Pre-Flight.
2. Fetch active non-archived repositories via `gh repo list "$OWNER" --no-archived --limit 200 --json nameWithOwner --jq '.[].nameWithOwner'`.
3. Discover local (or `<remote-root>/*/` on `ssh <host>`) git repositories, match `origin` to `{owner}/{repo}`, and skip archived or third-party repos.

### Phase 1: GitHub Security Alerts
For each active repository, query open alerts (quote endpoints containing `?`):
- Code Scanning: `gh api "/repos/{owner}/{repo}/code-scanning/alerts?state=open"`
- Dependabot: `gh api "/repos/{owner}/{repo}/dependabot/alerts?state=open"`
- Secret Scanning: `gh api "/repos/{owner}/{repo}/secret-scanning/alerts?state=open"`

If open alerts exist:
1. Ensure working tree is clean (`git status`), sync `origin/$DEFAULT_BRANCH`, and checkout `fix/security-alert-{number}`.
2. Apply minimal surgical fix (via `--code-cmd` on `--ssh-host` if configured), run lightweight static checks, commit (`fix(scope): description (alert #)`), push, and open a PR with `gh pr create`.

### Phase 2: Privacy-through-Security & CA / US Federal Law Audit
For each active repository (clean working tree synced to `origin/$DEFAULT_BRANCH`), run a structured audit (via `--code-cmd` when configured) across three dimensions:

1. **Privacy-through-Security Leaks**:
   - PII/PHI/financial/location/device-ID leakage in logs, stack traces, error responses, URLs/query strings, or crash/analytics payloads (e.g., console, Sentry, Crashlytics).
   - Unencrypted sensitive data at rest or in transit (HTTP vs HTTPS, plaintext PII/tokens in local storage/SharedPreferences/AsyncStorage, cookies missing `HttpOnly`/`Secure`/`SameSite`).
   - Over-permissive access controls or data exposure (wildcard CORS with credentials, permissive Firestore/Storage/API rules, unauthenticated user-data endpoints, enabled debug endpoints, hardcoded credentials).
2. **California State Law Compliance**:
   - **CCPA / CPRA & CalOPPA**: Privacy Policy / Notice at Collection presence & accuracy; user rights mechanisms (Know/Access, Delete, Correct); Opt-Out of Sale/Sharing ("Do Not Sell or Share My Personal Information") and honoring Global Privacy Control (`Sec-GPC: 1` / `navigator.globalPrivacyControl`); data minimization/retention limits; reasonable security procedures (Cal. Civ. Code § 1798.150).
   - **CIPA (CA Invasion of Privacy Act)**: Third-party analytics, tracking pixels, chat widgets, or session replay SDKs must not intercept/transmit user data before obtaining prior consent.
   - **CA SB 327** (where applicable): No default or hardcoded device passwords.
3. **US Federal Law Compliance**:
   - **FTC Act § 5**: Actual data collection/sharing/security matches privacy disclosures; no dark patterns in consent/opt-out UX.
   - **COPPA**: If applicable to under-13 users, age-gating, verifiable parental consent, and no behavioral tracking/ad targeting of minors.
   - **VPPA**: If serving video content, no video viewing history shared with third-party pixels/SDKs without separate informed consent.
   - **HIPAA / GLBA / FERPA** (if handling health, financial, or student data): Encryption at rest/in transit, strict access controls, audit logging, and no regulated PII in logs/URLs/third-party analytics.
   - **CAN-SPAM**: Marketing emails include working unsubscribe mechanisms.

Route findings by type:
- **Code-fixable technical issues**: Checkout `fix/privacy-compliance-YYYYMMDD`, apply minimal surgical fix, run lightweight static checks, commit (`fix(privacy): ...`), push, and open a PR via `gh pr create`.
- **Legal/policy/product-level gaps**: Check `gh issue list --repo {owner}/{repo} --state open`; if not already tracked, open a concise GitHub Issue (`gh issue create`) citing the specific law, affected file/component, and recommended action.

### Phase 3: Watch CI, Auto-Fix, & Squash-Merge
For every newly created PR and any open Dependabot PR (`gh search prs --author "app/dependabot" --state open --owner "@me"`):
1. Watch CI: `gh pr checks <pr-number> --repo {owner}/{repo} --watch`.
2. If red, inspect `gh run view <run-id> --log-failed`, checkout the PR branch, apply targeted fix (up to 3 cycles), commit, push, and re-watch.
3. When green, squash-merge (`gh pr merge <pr-number> --repo {owner}/{repo} --squash --delete-branch` + `--admin` if `--admin-merge`), sync the default branch, and clean up temporary branches. Leave failing PRs open after 3 cycles with details in the summary.

### Phase 4: Summary Report
Output a structured markdown summary covering:
- Scanned repositories
- GitHub security alerts found & remediated
- Privacy-through-security & CA/federal compliance findings (PRs vs. Issues opened)
- CI outcomes & merged PRs (including Dependabot)
