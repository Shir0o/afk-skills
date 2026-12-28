#!/usr/bin/env python3
"""Targeted tests for pinned README install commands and SHA256SUMS."""

import hashlib
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
MANIFEST = ROOT / "SHA256SUMS"
COMPANION_SKILLS = ["to-spec", "triage", "implement", "tdd", "code-review", "pr"]


def install_section():
    text = README.read_text()
    section = text.split("## Installation", 1)[1]
    return section.split("## Optional repo docs", 1)[0]


class ReadmePinTests(unittest.TestCase):
    def test_no_mutable_raw_urls_in_install_instructions(self):
        urls = re.findall(r"https://raw\.githubusercontent\.com/[^\s\'\"\\]+", install_section())
        self.assertTrue(urls, "expected pinned raw.githubusercontent.com URLs")
        mutable = [u for u in urls if "/main/" in u or "/master/" in u or "/HEAD/" in u]
        self.assertEqual(mutable, [])

    def test_afk_install_urls_use_one_pinned_tag_and_point_at_repo_files(self):
        section = install_section()
        match = re.search(r"AFK_VERSION=v(\d+\.\d+\.\d+)", section)
        self.assertIsNotNone(match, "README must define an explicit AFK_VERSION tag")
        self.assertIn(
            'AFK_BASE="https://raw.githubusercontent.com/Shir0o/afk-skills/${AFK_VERSION}"',
            section,
        )
        loop = re.search(r'AFK_SKILLS="([^"]+)"', section)
        self.assertIsNotNone(loop, "README must list the AFK skills to install")
        for skill in loop.group(1).split():
            rel = f"skills/{skill}/SKILL.md"
            self.assertTrue((ROOT / rel).is_file(), f"README installs missing repo file: {rel}")
        direct_paths = re.findall(r'"\$AFK_BASE/([^"$]+)"', section)
        self.assertIn("skills/afk-retro/scripts/collect_telemetry.py", direct_paths)
        for rel in direct_paths:
            self.assertTrue((ROOT / rel).is_file(), f"README installs missing repo file: {rel}")

    def test_readme_installs_every_afk_skill(self):
        section = install_section()
        loop = re.search(r'AFK_SKILLS="([^"]+)"', section)
        self.assertIsNotNone(loop)
        repo_skills = {
            path.parent.name for path in ROOT.glob("skills/*/SKILL.md")
        }
        self.assertEqual(set(loop.group(1).split()), repo_skills)

    def test_companion_install_uses_pinned_tag_and_checksums_cover_all_skills(self):
        section = install_section()
        match = re.search(r"POCOCK_SKILLS_TAG=v(\d+\.\d+\.\d+)", section)
        self.assertIsNotNone(match, "README must pin companion skills to a release tag")
        self.assertIn(
            'POCOCK_BASE="https://raw.githubusercontent.com/mattpocock/skills/${POCOCK_SKILLS_TAG}/skills/engineering"',
            section,
        )
        checksum_block = re.search(
            r"for skill in ([^;]+); do.*?cat <<'EOF' \| sha256sum -c -\n(.*?)\nEOF",
            section,
            re.DOTALL,
        )
        self.assertIsNotNone(checksum_block, "README must verify companion skills by SHA-256")
        self.assertEqual(checksum_block.group(1).split(), COMPANION_SKILLS)
        for skill in COMPANION_SKILLS:
            self.assertRegex(
                checksum_block.group(2),
                rf"[0-9a-f]{{64}}  \.agents/skills/{re.escape(skill)}/SKILL\.md",
            )

    def test_install_verifies_afk_skills_against_pinned_manifest(self):
        section = install_section()
        self.assertIn('"$AFK_BASE/SHA256SUMS"', section)
        self.assertRegex(section, r"sha256sum -c .*afk-skills\.SHA256SUMS")


class ManifestTests(unittest.TestCase):
    def test_manifest_matches_checked_in_files(self):
        self.assertTrue(MANIFEST.is_file(), "SHA256SUMS manifest must exist")
        entries = {}
        for line in MANIFEST.read_text().splitlines():
            if not line.strip():
                continue
            digest, path = line.split("  ", 1)
            entries[path] = digest
        self.assertTrue(entries)
        for path, digest in entries.items():
            self.assertTrue(path.startswith(".agents/skills/"), path)
            rel = path[len(".agents/"):]
            target = ROOT / rel
            self.assertTrue(target.is_file(), f"manifest lists missing file: {path}")
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), digest, path)

    def test_manifest_covers_every_distributable_skill_file(self):
        self.assertTrue(MANIFEST.is_file(), "SHA256SUMS manifest must exist")
        manifest_paths = {
            line.split("  ", 1)[1]
            for line in MANIFEST.read_text().splitlines()
            if line.strip()
        }
        expected = set()
        for skill_md in ROOT.glob("skills/*/SKILL.md"):
            expected.add(".agents/" + skill_md.relative_to(ROOT).as_posix())
        for script in ROOT.glob("skills/*/scripts/*.py"):
            if script.name.startswith("test_"):
                continue
            expected.add(".agents/" + script.relative_to(ROOT).as_posix())
        self.assertEqual(manifest_paths, expected)


if __name__ == "__main__":
    unittest.main()
