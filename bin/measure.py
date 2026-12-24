#!/usr/bin/env python3
"""Measure current vs lean loaded words and repo lines. Stdlib only.

Usage: python bin/measure.py [--source-repo DIR] [--worktree DIR]
Prints one JSON object. Current loaded words are live-counted from the
three baseline paths when present, else the scout fallback is used and
marked. Source repo lines are recomputed live (excluding .git) when the
source repo exists, else the scout values are used and marked.
"""
import argparse
import json
from pathlib import Path

SCOUT_LOADED = {
    "current_agents": 1285,
    "current_crew": 570,
    "current_house_rules": 1661,
}
SCOUT_REPO_FILES = 420
SCOUT_REPO_LINES = 103871

CORE_FILES = [
    "AGENTS.md",
    "crew.yaml",
    "RECEIPTS.md",
    "bin/collect.py",
    "bin/measure.py",
    "receipts/sample/sample-pass.json",
    "receipts/sample/sample-fail.jsonl",
]
LEAN_LOADED = ["AGENTS.md", "crew.yaml"]


def word_count(path):
    return len(path.read_text(encoding="utf-8", errors="ignore").split())


def line_count(path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    return len(text.splitlines()) if text else 0


def live_repo(root):
    files = 0
    lines = 0
    for p in sorted(root.rglob("*")):
        if ".git" in p.relative_to(root).parts:
            continue
        if p.is_file():
            files += 1
            lines += line_count(p)
    return files, lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", default=".",
                        help="lean worktree root (default: cwd)")
    parser.add_argument("--source-repo", default="../super-agency",
                        help="source repo root (default: ../super-agency)")
    parser.add_argument("--current-agents",
                        default=r"C:\Users\nathan\.config\muse\AGENTS.md")
    parser.add_argument("--current-crew",
                        default=r"C:\Users\nathan\.config\muse\crew.yaml")
    parser.add_argument("--current-house-rules",
                        default=r"C:\Users\nathan\.config\super-agency\HOUSE-RULES.md")
    args = parser.parse_args()

    worktree = Path(args.worktree)
    current_paths = {
        "current_agents": Path(args.current_agents),
        "current_crew": Path(args.current_crew),
        "current_house_rules": Path(args.current_house_rules),
    }
    current_files = {}
    sources = []
    for key, path in current_paths.items():
        if path.is_file():
            current_files[key] = word_count(path)
            sources.append("live")
        else:
            current_files[key] = SCOUT_LOADED[key]
            sources.append("scout-fallback")
    current_source = sources[0] if len(set(sources)) == 1 else "mixed"

    lean_files = {}
    for rel in LEAN_LOADED:
        p = worktree / rel
        lean_files[rel] = word_count(p) if p.is_file() else 0

    lean_core_files = 0
    lean_core_lines = 0
    for rel in CORE_FILES:
        p = worktree / rel
        if p.is_file():
            lean_core_files += 1
            lean_core_lines += line_count(p)

    source_repo = Path(args.source_repo)
    if not source_repo.is_absolute():
        source_repo = (worktree / source_repo).resolve()
    if source_repo.is_dir():
        repo_files, repo_lines = live_repo(source_repo)
        repo_source = "live"
    else:
        repo_files, repo_lines = SCOUT_REPO_FILES, SCOUT_REPO_LINES
        repo_source = "scout-fallback"

    out = {
        "loaded_words": {
            "current_files": current_files,
            "current_total": sum(current_files.values()),
            "current_source": current_source,
            "lean_files": lean_files,
            "lean_total": sum(lean_files.values()),
        },
        "repo_lines": {
            "source_repo_files": repo_files,
            "source_repo_lines": repo_lines,
            "source_repo_source": repo_source,
            "scout_repo_files": SCOUT_REPO_FILES,
            "scout_repo_lines": SCOUT_REPO_LINES,
            "lean_core_files": lean_core_files,
            "lean_core_lines": lean_core_lines,
        },
    }
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
