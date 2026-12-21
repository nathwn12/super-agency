"""Bind explicit checks to file content. No execution of candidate code."""
import hashlib
import json
from pathlib import Path
import sys


def snapshot(root, requirements):
    if not requirements:
        raise ValueError("empty contract")
    files = {}
    for key, item in requirements.items():
        if not key.strip() or not item["check"].strip() or not item["files"]:
            raise ValueError("missing requirement, check or files")
        for name in item["files"]:
            p = root / name
            if Path(name).anchor or '..' in Path(name).parts or p.resolve() != p or not p.is_file():
                raise ValueError("expected a regular project file")
            with p.open("rb") as f:
                files[name] = hashlib.file_digest(f, "sha256").hexdigest()
    return hashlib.sha256(json.dumps([requirements, files], sort_keys=True).encode()).hexdigest()


def verify(root, contract, digest, receipts):
    if snapshot(root, contract) != digest or set(receipts) != set(contract):
        raise ValueError("changed inputs or missing evidence")
    for key in contract:
        item = receipts[key]
        if item["passed"] is not True or item["digest"] != digest or not item["evidence"].strip():
            raise ValueError("failed or stale check: "+key)
    return "Receipts consistent. Independently replay checks before acceptance."


if __name__ == "__main__":
    data = json.load(sys.stdin)
    if "receipts" in data:
        print(verify(Path.cwd(), **data))
    else:
        print(snapshot(Path.cwd(), data["contract"]))
