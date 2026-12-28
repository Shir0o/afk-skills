# Contributing to afk-skills

Thanks for your interest in contributing! Each skill in this repository is a natural-language workflow file (`skills/<skill-name>/SKILL.md`) for AI coding agents — no build step, no dependencies to install for development.

## How to contribute

### Reporting bugs or suggesting improvements

Open a [GitHub Issue](https://github.com/Shir0o/afk-skills/issues). Please include:

- What you asked the agent to do
- What it actually did (paste the agent's output or a transcript excerpt)
- What you expected instead
- Which AI coding agent you used
- The dependency skills installed (`triage`, `implement`, `tdd`, `code-review`)

### Proposing changes to `skills/<skill-name>/SKILL.md`

1. Fork the repo
2. Create a branch: `git checkout -b fix/describe-your-change`
3. Edit `skills/<skill-name>/SKILL.md`
4. Test it: load the skill into your agent, point it at a real repo, and run the skill workflow
5. Open a PR — describe what you changed, why, and what you tested

### What makes a good change

- **Tighter constraints** — the hard rules (isolated worktrees per worker, no direct push to `main`, sequential main merges, ≤3 fix cycles) exist to keep outcomes predictable and avoid conflicts. Changes that weaken them need a very strong justification.
- **Better prompts** — the subagent prompt template is the core of the skill. Improvements that make agent outputs more reliable or predictable are very welcome.
- **Clearer phase boundaries** — the three-phase structure (ground profile → dispatch → wrap-up) should stay legible and easy for future maintainers to reason about.

### What's out of scope

- Uncoordinated or conflicting concurrent writes to the same branch/worktree
- Support for non-GitHub issue trackers (use Matt Pocock's `triage` skill config for that)
- Features unrelated to the issue → PR → merge lifecycle

## Development setup

No build step. Each workflow lives in `skills/<skill-name>/SKILL.md`.

To test your changes, copy the skill file into wherever your agent loads workflow/skill files from:

```bash
cp skills/<skill-name>/SKILL.md /path/to/your/agent/skills/<skill-name>/SKILL.md
```

Then run it in a repo that has the dependency skills installed.

## Releasing a new version

`README.md` install commands pin immutable tags and verify SHA-256 checksums, so each release must publish a tag whose contents match the manifest and the pinned snippets.

1. Update the pinned version in `README.md` (`AFK_VERSION=vX.Y.Z`).
2. Refresh the checksum manifest:
   ```bash
   python3 scripts/update_sha256sums.py
   ```
3. Verify locally:
   ```bash
   python3 scripts/update_sha256sums.py --check
   python3 -m unittest scripts/test_install_docs.py
   ```
4. Commit both files, create the annotated tag, and push them:
   ```bash
   git commit -am "chore(release): vX.Y.Z"
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main vX.Y.Z
   ```
5. The `Release` workflow verifies `SHA256SUMS` and the README pin, then publishes the GitHub release with `SHA256SUMS` attached. Run the README install snippet to confirm it succeeds against the new tag.

Never move or edit a published tag; release a new version instead.

## Dependency skills

This workflow calls into four skills from Matt Pocock's suite. If you find a bug that originates in one of those skills, please open an issue in the appropriate repo rather than here.

| Skill | Repo |
|---|---|
| `triage` | https://github.com/mattpocock/skills |
| `implement` | https://github.com/mattpocock/skills |
| `tdd` | https://github.com/mattpocock/skills |
| `code-review` | https://github.com/mattpocock/skills |

## Code of conduct

Be kind. This is a small open-source project; everyone here is a volunteer.
