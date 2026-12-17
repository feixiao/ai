#!/usr/bin/env python3
"""Sync shared Skills & Agents across Claude Code, Codex, and omp.

Single Source of Truth:
  - Skills: ~/.config/magpie/library/skills (Magpie unified hub; links to ~/.agents/skills & ~/.codebuddy/skills)
      -> ~/.claude/skills/* (managed symlinks)
      -> ~/.codex/skills/*  (managed symlinks)
      -> omp loads directly via skills.customDirectories in ~/.omp/agent/config.yml
  - Agents: ~/.agents/agents/*.md
      -> ~/.claude/agents    (symlink)
      -> ~/.omp/agent/agents (symlink)
      -> ~/.codex/agents/*.toml (generated from *.md)
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tomllib
from pathlib import Path

HOME = Path.home()
SKILLS_SOURCE = HOME / ".config/magpie/library/skills"
AGENTS_SOURCE = HOME / ".agents/agents"

AGENT_SYMLINK_TARGETS = [
    HOME / ".claude/agents",
    HOME / ".omp/agent/agents",
]
CODEX_AGENTS_DIR = HOME / ".codex/agents"


def parse_agent_md(path: Path) -> tuple[str, str, str]:
    """Parse minimal YAML frontmatter (name, description) + markdown body."""
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        raise ValueError(f"{path}: missing YAML frontmatter")
    parts = raw.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"{path}: unterminated YAML frontmatter")

    fm_text, body = parts[1], parts[2].lstrip("\r\n")
    fields: dict[str, str] = {}
    for line in fm_text.splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        fields[key] = val

    name = fields.get("name", "").strip()
    description = fields.get("description", "").strip()
    if not name or not description:
        raise ValueError(f"{path}: frontmatter must define non-empty name and description")
    return name, description, body


def toml_basic_string(s: str) -> str:
    escaped = (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def toml_multiline_string(body: str) -> str:
    escaped = body.replace("\\", "\\\\").replace('"""', '""\\"')
    if not escaped.endswith("\n"):
        escaped += "\n"
    return f'"""\n{escaped}"""'


def render_codex_toml(name: str, description: str, body: str) -> str:
    content = (
        f"name = {toml_basic_string(name)}\n"
        f"description = {toml_basic_string(description)}\n"
        f"developer_instructions = {toml_multiline_string(body)}\n"
    )
    parsed = tomllib.loads(content)
    if parsed.get("name") != name or parsed.get("description") != description:
        raise ValueError(f"TOML verification mismatch for agent {name!r}")
    if parsed.get("developer_instructions", "").strip() != body.strip():
        raise ValueError(f"TOML body mismatch for agent {name!r}")
    return content


def ensure_symlink(target: Path, source: Path, dry_run: bool) -> str:
    if target.is_symlink():
        current = Path(os.readlink(target))
        if current == source:
            return f"ok       {target} -> {source}"
        if not dry_run:
            target.unlink()
            target.symlink_to(source)
        return f"relink   {target} -> {source} (was {current})"
    if target.exists():
        return f"SKIP     {target} exists as a real path; migrate manually before symlinking"
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(source)
    return f"link     {target} -> {source}"


def sync_codex_agents(dry_run: bool, prune: bool) -> list[str]:
    logs: list[str] = []
    if not AGENTS_SOURCE.is_dir():
        raise SystemExit(f"Agents source directory not found: {AGENTS_SOURCE}")

    if not dry_run:
        CODEX_AGENTS_DIR.mkdir(parents=True, exist_ok=True)

    md_files = sorted(AGENTS_SOURCE.glob("*.md"))
    expected_stems: set[str] = set()

    for md_path in md_files:
        expected_stems.add(md_path.stem)
        name, description, body = parse_agent_md(md_path)
        rendered = render_codex_toml(name, description, body)
        out_path = CODEX_AGENTS_DIR / f"{md_path.stem}.toml"

        if out_path.exists() and out_path.read_text(encoding="utf-8") == rendered:
            logs.append(f"ok       {out_path.name}")
            continue
        if not dry_run:
            out_path.write_text(rendered, encoding="utf-8")
        logs.append(f"updated  {out_path.name}")

    if prune and CODEX_AGENTS_DIR.is_dir():
        for toml_path in sorted(CODEX_AGENTS_DIR.glob("*.toml")):
            if toml_path.stem not in expected_stems:
                if not dry_run:
                    toml_path.unlink()
                logs.append(f"pruned   {toml_path.name}")

    return logs


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync shared Skills & Agents across Claude/Codex/omp")
    parser.add_argument("--dry-run", action="store_true", help="Show planned changes without modifying files")
    parser.add_argument("--prune", action="store_true", help="Remove Codex .toml agents whose .md source was deleted")
    args = parser.parse_args()

    print(f"[skills] hub:    {SKILLS_SOURCE}")
    if SKILLS_SOURCE.is_dir():
        valid, broken = 0, []
        for entry in sorted(SKILLS_SOURCE.iterdir()):
            if entry.name.startswith("."):
                continue
            if (entry / "SKILL.md").is_file():
                valid += 1
            else:
                broken.append(entry.name)
        print(f"  ok       {valid} skills with valid SKILL.md")
        if broken:
            print(f"  WARN     missing/broken SKILL.md: {', '.join(broken)}")
    else:
        print(f"  WARN   skills hub not found: {SKILLS_SOURCE}")


    print(f"[agents] source: {AGENTS_SOURCE}")
    for target in AGENT_SYMLINK_TARGETS:
        print(" ", ensure_symlink(target, AGENTS_SOURCE, args.dry_run))

    print(f"[codex]  target: {CODEX_AGENTS_DIR}")
    for line in sync_codex_agents(args.dry_run, args.prune):
        print(" ", line)

    return 0


if __name__ == "__main__":
    sys.exit(main())
