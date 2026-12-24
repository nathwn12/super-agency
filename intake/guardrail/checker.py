"""Section (h) guardrail checker.

Usage: python checker.py <repo_path>

Reads <repo>/guardrail-evidence.json and emits one
``ITEM <id> <PASS|FAIL|UNKNOWN> <evidence>`` line per item,
then ``READY`` or ``NOT READY``.

Exit 0 only when every core item PASS and ``harness_muse`` PASS
when harness items emit. ``harness_codex`` UNKNOWN and dormant
``harness_opencode`` UNKNOWN never block. Any FAIL, any core
UNKNOWN, or ``harness_muse`` UNKNOWN exits 1 with ``NOT READY``.
Restricted path or bad usage exits 2 with ``REFUSED`` and
``NOT READY``.
"""
import json
import sys
from pathlib import Path

ITEM_IDS = [
    "test_gate",
    "tear_pass1",
    "release_fixed_tag",
    "release_counter",
    "secret_scan",
    "checkpoint_rollback",
    "branch_protection",
    "docs_stranger_first",
]
LOCAL_ITEMS = [
    "test_gate",
    "tear_pass1",
    "secret_scan",
    "checkpoint_rollback",
    "branch_protection",
    "docs_stranger_first",
]
MANIFEST_NAME = "guardrail-evidence.json"


def is_restricted(raw):
    # Lexical check only, before any filesystem read.
    norm = raw.replace("/", "\\").strip().rstrip("\\")
    upper = norm.upper()
    for drive in ("D:", "E:"):
        if upper == drive or upper.startswith(drive + "\\"):
            return True
    work = "Q:\\PROJECTS\\WORK"
    if upper == work or upper.startswith(work + "\\"):
        return True
    return False


HARNESS_ITEM_IDS = ["harness_muse", "harness_codex", "harness_opencode"]


def emit(results):
    # results: dict id -> (verdict, evidence_pointer)
    for item in ITEM_IDS:
        verdict, pointer = results[item]
        print(f"ITEM {item} {verdict} {pointer}")
    for item in HARNESS_ITEM_IDS:
        if item in results:
            verdict, pointer = results[item]
            print(f"ITEM {item} {verdict} {pointer}")
    core_ok = all(results[item][0] == "PASS" for item in ITEM_IDS)
    # Muse is primary-required and blocks readiness when not PASS.
    # Codex (secondary) and OpenCode (dormant) UNKNOWN never block.
    muse_ok = results.get("harness_muse", ("PASS", ""))[0] == "PASS"
    if core_ok and muse_ok:
        print("READY")
        return 0
    print("NOT READY")
    return 1


def _inside_file(repo, evidence):
    if not isinstance(evidence, str) or not evidence.strip():
        return False
    candidate = Path(evidence)
    if candidate.is_absolute():
        return False
    target = repo / candidate
    try:
        target_resolved = target.resolve()
        repo_resolved = repo.resolve()
        inside = target_resolved == repo_resolved or repo_resolved in target_resolved.parents
    except Exception:
        inside = False
    return inside and target.is_file()


def _file_proven(repo, evidence):
    # Return the JSON "proven" flag of the evidence file, or None.
    if not _inside_file(repo, evidence):
        return None
    try:
        with open(repo / evidence, encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict) and "proven" in loaded:
            return loaded.get("proven")
    except Exception:
        return None
    return None


def main(argv):
    if len(argv) != 2:
        print("REFUSED: usage: python checker.py <repo_path> (restricted arguments are refused)")
        print("NOT READY")
        return 2

    raw = argv[1]
    if is_restricted(raw):
        print(f"REFUSED: restricted path refused: {raw}")
        print("NOT READY")
        return 2

    repo = Path(raw)
    manifest_path = repo / MANIFEST_NAME

    data = {}
    manifest_ok = False
    try:
        if manifest_path.is_file():
            with open(manifest_path, encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                data = loaded
                manifest_ok = True
    except Exception:
        data = {}
        manifest_ok = False

    items = data.get("items") if isinstance(data.get("items"), dict) else {}
    results = {}

    # Local evidence items (branch_protection handled specially below).
    for item in LOCAL_ITEMS:
        if item == "branch_protection":
            continue
        entry = items.get(item)
        evidence = entry.get("evidence") if isinstance(entry, dict) else None
        if not manifest_ok or not isinstance(evidence, str) or not evidence.strip():
            pointer = MANIFEST_NAME if not manifest_ok else (evidence if isinstance(evidence, str) and evidence else "missing")
            results[item] = ("FAIL", pointer)
            continue
        candidate = Path(evidence)
        if candidate.is_absolute():
            results[item] = ("FAIL", evidence)
            continue
        target = (repo / candidate)
        # Evidence must stay inside the repo and exist as a file.
        try:
            target_resolved = target.resolve()
            repo_resolved = repo.resolve()
            inside = target_resolved == repo_resolved or repo_resolved in target_resolved.parents
        except Exception:
            inside = False
        if not inside or not target.is_file():
            results[item] = ("FAIL", evidence)
        else:
            results[item] = ("PASS", evidence)

    # branch_protection: live setting, missing -> UNKNOWN (not FAIL).
    bp_entry = items.get("branch_protection")
    bp_evidence = bp_entry.get("evidence") if isinstance(bp_entry, dict) else None
    if not manifest_ok or not isinstance(bp_evidence, str) or not bp_evidence.strip():
        pointer = bp_evidence if isinstance(bp_evidence, str) and bp_evidence else MANIFEST_NAME
        results["branch_protection"] = ("UNKNOWN", pointer)
    else:
        candidate = Path(bp_evidence)
        if candidate.is_absolute():
            results["branch_protection"] = ("UNKNOWN", bp_evidence)
        else:
            target = repo / candidate
            try:
                target_resolved = target.resolve()
                repo_resolved = repo.resolve()
                inside = target_resolved == repo_resolved or repo_resolved in target_resolved.parents
            except Exception:
                inside = False
            if inside and target.is_file():
                results["branch_protection"] = ("PASS", bp_evidence)
            else:
                results["branch_protection"] = ("UNKNOWN", bp_evidence)

    # Fixed-tag items derive from the top-level fixed_tags list.
    fixed_tags = data.get("fixed_tags") if manifest_ok else None
    reported = data.get("reported_fixed_tag_count") if manifest_ok else None

    tags_ok = (
        isinstance(fixed_tags, list)
        and len(fixed_tags) == 1
        and isinstance(fixed_tags[0], str)
        and bool(fixed_tags[0].strip())
        and len(set(fixed_tags)) == 1
    )
    results["release_fixed_tag"] = ("PASS" if tags_ok else "FAIL", MANIFEST_NAME)

    counter_ok = tags_ok
    if counter_ok and reported is not None:
        counter_ok = isinstance(reported, int) and not isinstance(reported, bool) and reported == len(fixed_tags) == 1
    results["release_counter"] = ("PASS" if counter_ok else "FAIL", MANIFEST_NAME)

    # Harness order (addendum): emit only when a top-level "harness" key is
    # present, so prior fixtures without it keep their meaning.
    if manifest_ok and "harness" in data:
        harness = data.get("harness") if isinstance(data.get("harness"), dict) else {}

        muse_entry = harness.get("muse") if isinstance(harness.get("muse"), dict) else None
        muse_evidence = muse_entry.get("evidence") if muse_entry else None
        muse_pointer = muse_evidence if isinstance(muse_evidence, str) and muse_evidence else "missing"
        muse_file_proven = _file_proven(repo, muse_evidence)
        muse_present = muse_entry is not None and _inside_file(repo, muse_evidence)
        muse_ok = (
            muse_present
            and muse_entry.get("proven") is not False
            and muse_file_proven is not False
            and (muse_entry.get("proven") is True or muse_file_proven is True)
        )
        # Missing entry or file is FAIL. Present but unproven is UNKNOWN.
        # UNKNOWN for the primary harness blocks readiness in emit().
        if muse_ok:
            muse_verdict = "PASS"
        elif muse_present:
            muse_verdict = "UNKNOWN"
        else:
            muse_verdict = "FAIL"
        results["harness_muse"] = (muse_verdict, muse_pointer)

        codex_entry = harness.get("codex") if isinstance(harness.get("codex"), dict) else None
        codex_evidence = codex_entry.get("evidence") if codex_entry else None
        codex_pointer = codex_evidence if isinstance(codex_evidence, str) and codex_evidence else "missing"
        codex_file_proven = _file_proven(repo, codex_evidence)
        codex_ok = (
            codex_entry is not None
            and _inside_file(repo, codex_evidence)
            and codex_entry.get("proven") is not False
            and codex_file_proven is not False
            and (codex_entry.get("proven") is True or codex_file_proven is True)
        )
        results["harness_codex"] = ("PASS" if codex_ok else "UNKNOWN", codex_pointer)

        oc_entry = harness.get("opencode") if isinstance(harness.get("opencode"), dict) else None
        oc_reason = oc_entry.get("reason") if oc_entry else None
        oc_pointer = oc_reason if isinstance(oc_reason, str) and oc_reason.strip() else "subscription-ended"
        # Dormant, never PASS; pointer carries the subscription-ended reason.
        results["harness_opencode"] = ("UNKNOWN", oc_pointer)

    return emit(results)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
