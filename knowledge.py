"""Super Agency CLI: read-only route, metadata check, exclusive candidate capture and promotion."""
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path, PurePosixPath

CODE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("SUPER_AGENCY_PROFILE", CODE)).resolve()
SHELVES = {
    "principle": "principles",
    "decision": "decisions",
    "lesson": "lessons",
    "pattern": "patterns",
}
TYPES = tuple(SHELVES)
STATUSES = ("candidate", "verified")
FIELDS = (
    "id",
    "type",
    "scope",
    "status",
    "evidence",
    "last_verified",
    "supersedes",
    "description",
    "source",
    "provenance",
)
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_SLUG = 80
MAX_RECORD_BYTES = 64 * 1024
MAX_INPUT_BYTES = 64 * 1024
MAX_QUERY_CHARS = 512
URL_SCHEMES = ("http", "https", "mailto", "tel")

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bASIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)\bauthorization\b\s*[:=]\s*['\"]?(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(
        r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret)\b\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{12,}"
    ),
)
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class UnsafePath(Exception):
    pass


def is_link(path):
    try:
        if path.is_symlink():
            return True
        checker = getattr(path, "is_junction", None)
        if checker is not None and checker():
            return True
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & flag)


def is_within(root, path):
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def checked_parts(root, parts, must_exist=False):
    if not root.is_dir() or is_link(root):
        raise UnsafePath("unsafe project root")
    cur = root
    for part in parts:
        if (
            not isinstance(part, str)
            or part in ("", ".", "..")
            or "/" in part
            or "\\" in part
            or ":" in part
        ):
            raise UnsafePath("unsafe path component")
        cur = cur / part
        if os.path.lexists(cur):
            if is_link(cur):
                raise UnsafePath("link or junction not allowed")
    if not is_within(root, cur):
        raise UnsafePath("path escapes project root")
    if must_exist and not os.path.lexists(cur):
        raise FileNotFoundError(str(cur))
    return cur


def ensure_dir_parts(root, parts):
    if not root.is_dir() or is_link(root):
        raise UnsafePath("unsafe project root")
    cur = root
    for part in parts:
        if part in ("", ".", "..") or "/" in part or "\\" in part or ":" in part:
            raise UnsafePath("unsafe path component")
        cur = cur / part
        if os.path.lexists(cur):
            if is_link(cur):
                raise UnsafePath("link or junction not allowed")
            if not cur.is_dir():
                raise UnsafePath("expected directory")
        else:
            try:
                cur.mkdir()
            except FileExistsError:
                pass
            except OSError:
                raise UnsafePath("cannot create directory")
            if is_link(cur) or not cur.is_dir():
                raise UnsafePath("unsafe directory")
        if not is_within(root, cur):
            raise UnsafePath("path escapes project root")
    return cur


def has_secret(text):
    return any(p.search(text) for p in SECRET_PATTERNS)


def valid_slug(value):
    return (
        isinstance(value, str)
        and len(value) <= MAX_SLUG
        and bool(SLUG_RE.match(value))
    )


def valid_iso_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def normalize_text(text):
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def parse_markdown(text):
    errors = []
    text = normalize_text(text)
    if CONTROL_RE.search(text):
        errors.append("control characters not allowed")
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return None, "", errors + ["missing YAML frontmatter at line 1"]
    end = None
    for i in range(1, len(lines)):
        if lines[i] == "---":
            end = i
            break
    if end is None:
        return None, "", errors + ["unterminated YAML frontmatter"]
    meta = {}
    for line in lines[1:end]:
        if line == "":
            errors.append("blank line in frontmatter")
            continue
        if line[:1] in (" ", "\t"):
            errors.append("indented frontmatter line")
            continue
        if ":" not in line:
            errors.append("malformed frontmatter line")
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
            errors.append("invalid frontmatter key")
            continue
        if key in meta:
            errors.append("duplicate frontmatter field: " + key)
            continue
        if key not in FIELDS:
            errors.append("unknown frontmatter field: " + key)
            continue
        if value == "":
            errors.append("empty frontmatter field: " + key)
            continue
        if value[:1] in ("'", '"', "|", ">", "[", "{", "&", "*", "!", "%", "@", "`"):
            errors.append("frontmatter value must be plain unquoted one-line: " + key)
            continue
        if CONTROL_RE.search(value) or "\t" in value:
            errors.append("frontmatter value must be one plain line: " + key)
            continue
        meta[key] = value
    for field in FIELDS:
        if field not in meta and not any(("field: " + field) in e for e in errors):
            errors.append("missing frontmatter field: " + field)
    body = "\n".join(lines[end + 1:])
    return meta, body, errors


def validate_meta(meta, body, rel_path, folder):
    errors = []
    idv = meta.get("id")
    if "id" in meta and not valid_slug(idv):
        errors.append("id must be a lowercase ascii hyphen slug")
    if rel_path is not None and idv:
        stem = PurePosixPath(rel_path).stem
        if idv != stem:
            errors.append("id does not match filename stem")
    typ = meta.get("type")
    if "type" in meta and typ not in TYPES:
        errors.append("invalid type")
    if "scope" in meta and meta.get("scope") != "universal":
        errors.append("scope must be universal")
    status = meta.get("status")
    if "status" in meta and status not in STATUSES:
        errors.append("invalid status")
    if "evidence" in meta and not meta.get("evidence", "").strip():
        errors.append("evidence must be a nonempty reference")
    lv = meta.get("last_verified")
    if "last_verified" in meta:
        if lv == "pending":
            if status == "verified":
                errors.append("verified record needs an ISO date for last_verified")
        elif not valid_iso_date(lv or ""):
            errors.append("last_verified must be an ISO date or pending for candidate")
        elif status == "candidate":
            errors.append("candidate records need last_verified: pending")
    sup = meta.get("supersedes")
    if "supersedes" in meta:
        if sup != "null" and not valid_slug(sup):
            errors.append("supersedes must be a record id or null")
        elif sup == idv:
            errors.append("supersedes cannot reference itself")
    desc = meta.get("description")
    if "description" in meta and (not desc or "\n" in desc or len(desc) > 1000):
        errors.append("description must be one nonempty line")
    if not body.strip():
        errors.append("empty markdown body")
    if folder is not None:
        if folder == ("intake", "01-capture"):
            if status == "verified":
                errors.append("verified records are only allowed in knowledge")
        elif len(folder) == 2 and folder[0] == "knowledge":
            shelf = folder[1]
            if status == "candidate":
                errors.append("candidates are only allowed in intake/01-capture")
            if shelf not in SHELVES.values():
                errors.append("unknown knowledge shelf")
            elif typ in SHELVES and SHELVES[typ] != shelf:
                errors.append("type does not match knowledge shelf")
    return errors


def strip_code(text):
    kept = []
    fence = None
    for line in text.split("\n"):
        m = re.match(r"^\s*(```+|~~~+)", line)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            continue
        if fence is not None:
            continue
        kept.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(kept)


def parse_link_target(raw):
    raw = raw.strip()
    if raw.startswith("<"):
        end = raw.find(">")
        if end != -1:
            return raw[1:end].strip()
    m = re.match(r"^(\S+)\s+[\"'(].*$", raw)
    return m.group(1) if m else raw


def iter_links(body):
    cleaned = strip_code(body)
    for m in re.finditer(r"!?\[[^\]]*\]\(([^)]+)\)", cleaned):
        yield parse_link_target(m.group(1))
    for m in re.finditer(r"(?m)^\s*\[[^\]]+\]:\s*(\S+)", cleaned):
        yield parse_link_target(m.group(1))


def exact_parts_exist(root, parts):
    cur = root
    for part in parts:
        try:
            if part not in os.listdir(cur):
                return False
        except OSError:
            return False
        cur = cur / part
    return True


def case_insensitive_parts_exist(root, parts):
    cur = root
    for part in parts:
        try:
            entries = os.listdir(cur)
        except OSError:
            return False
        folded = part.casefold()
        match = next((entry for entry in entries if entry.casefold() == folded), None)
        if match is None:
            return False
        cur = cur / match
    return True


def archived_supersedes_exists(root, slug):
    if not valid_slug(slug):
        return False
    candidates = [["archive", slug + ".md"]]
    candidates.extend(["archive", singular, slug + ".md"] for singular in TYPES)
    for parts in candidates:
        try:
            path = checked_parts(root, parts, must_exist=False)
        except UnsafePath:
            continue
        if not exact_parts_exist(root, parts):
            continue
        if not os.path.lexists(path) or is_link(path):
            continue
        if path.is_file() and is_within(root, path):
            return True
    return False


def check_links(root, rel_path, body, warnings):
    base_parts = list(PurePosixPath(rel_path).parts[:-1])
    for target in iter_links(body):
        if not target or target.startswith("#"):
            continue
        scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", target)
        if scheme:
            if scheme.group(1).lower() in URL_SCHEMES:
                continue
            warnings.append("disallowed link scheme")
            continue
        if target.startswith("/") or target.startswith("\\"):
            warnings.append("absolute link path not allowed")
            continue
        if "\\" in target:
            warnings.append("link must use forward slashes")
            continue
        path_part = target.split("#", 1)[0].split("?", 1)[0]
        if not path_part:
            continue
        if ":" in path_part:
            warnings.append("link path must be relative")
            continue
        parts = list(base_parts)
        escaped = False
        bad_part = False
        for piece in path_part.split("/"):
            if piece in ("", "."):
                continue
            if piece == "..":
                if not parts:
                    escaped = True
                    break
                parts.pop()
            else:
                if "\\" in piece or ":" in piece:
                    bad_part = True
                    break
                parts.append(piece)
        if escaped:
            warnings.append("link escapes project root")
            continue
        if bad_part:
            warnings.append("invalid link path")
            continue
        try:
            resolved = checked_parts(root, parts, must_exist=False)
        except UnsafePath:
            warnings.append("link uses unsafe path or link")
            continue
        if not is_within(root, resolved):
            warnings.append("link escapes project root")
            continue
        if not exact_parts_exist(root, parts):
            if case_insensitive_parts_exist(root, parts):
                warnings.append("broken link: path case mismatch")
            else:
                warnings.append("broken link")
            continue
        if not os.path.lexists(resolved):
            warnings.append("broken link")
            continue
        if is_link(resolved):
            warnings.append("link target is a link or junction")
            continue
        if not resolved.is_file() and not resolved.is_dir():
            warnings.append("broken link")


def analyze(root):
    errors = []
    records = []
    base_dirs = [("knowledge", shelf) for shelf in SHELVES.values()]
    base_dirs.append(("intake", "01-capture"))
    for folder in base_dirs:
        rel_dir = "/".join(folder)
        cur = root
        bad = False
        for index, part in enumerate(folder):
            cur = cur / part
            if os.path.lexists(cur):
                if is_link(cur):
                    errors.append((rel_dir, "link or junction not allowed in record tree"))
                    bad = True
                    break
                if index < len(folder) - 1 and not cur.is_dir():
                    errors.append((rel_dir, "expected directory"))
                    bad = True
                    break
        if bad:
            continue
        if not os.path.lexists(cur):
            continue
        if not cur.is_dir():
            errors.append((rel_dir, "expected directory"))
            continue
        try:
            entries = sorted(cur.iterdir(), key=lambda p: p.name)
        except OSError:
            errors.append((rel_dir, "cannot list directory"))
            continue
        for entry in entries:
            erel = rel_dir + "/" + entry.name
            if is_link(entry):
                errors.append((erel, "link or junction not allowed"))
                continue
            if entry.is_dir():
                errors.append((erel, "nested folder not allowed in record tree"))
                continue
            if entry.name == "CONTEXT.md":
                continue
            if not entry.is_file() or entry.suffix != ".md":
                continue
            try:
                raw = entry.read_bytes()
            except OSError:
                errors.append((erel, "cannot read record"))
                continue
            if len(raw) > MAX_RECORD_BYTES:
                errors.append((erel, "record exceeds size bound"))
                continue
            try:
                text = raw.decode("utf-8-sig", errors="strict")
            except UnicodeDecodeError:
                if has_secret(raw.decode("utf-8-sig", errors="replace")):
                    errors.append((erel, "obvious secret detected"))
                else:
                    errors.append((erel, "record is not valid UTF-8"))
                continue
            if has_secret(text):
                errors.append((erel, "obvious secret detected"))
                continue
            meta, body, local_errors = parse_markdown(text)
            if meta is not None:
                local_errors.extend(validate_meta(meta, body, erel, folder))
                link_errors = []
                check_links(root, erel, body, link_errors)
                local_errors.extend(link_errors)
            else:
                local_errors.extend(validate_meta({}, body, erel, folder))
            for message in local_errors:
                errors.append((erel, message))
            records.append(
                {
                    "rel": erel,
                    "folder": folder,
                    "meta": meta or {},
                    "body": body,
                    "errors": local_errors,
                }
            )
    by_id = {}
    by_desc = {}
    for rec in records:
        meta = rec["meta"]
        idv = meta.get("id")
        if valid_slug(idv or ""):
            by_id.setdefault(idv, []).append(rec)
        typ = meta.get("type")
        desc = meta.get("description")
        if typ in TYPES and desc:
            key = (typ, " ".join(desc.casefold().split()))
            by_desc.setdefault(key, []).append(rec)
    for idv, group in sorted(by_id.items()):
        if len(group) > 1:
            for rec in group[1:]:
                message = "duplicate id: " + idv
                errors.append((rec["rel"], message))
                rec["errors"].append(message)
    for (typ, desc), group in sorted(by_desc.items()):
        if len(group) > 1:
            for rec in group[1:]:
                message = "duplicate description in " + typ
                errors.append((rec["rel"], message))
                rec["errors"].append(message)
    for rec in records:
        sup = rec["meta"].get("supersedes")
        if sup and sup != "null" and valid_slug(sup):
            idv = rec["meta"].get("id")
            if (
                sup != idv
                and sup not in by_id
                and not archived_supersedes_exists(root, sup)
            ):
                message = "supersedes target not found: " + sup
                errors.append((rec["rel"], message))
                rec["errors"].append(message)
            elif (
                sup != idv
                and sup in by_id
                and rec["meta"].get("status") == "verified"
            ):
                message = "supersedes target still active: " + sup
                errors.append((rec["rel"], message))
                rec["errors"].append(message)
    return records, errors


def query_terms(query):
    return re.findall(r"[a-z0-9]+", query.casefold())


SHELF_HINTS = (
    (
        "principles",
        {
            "principle",
            "principles",
            "rule",
            "rules",
            "invariant",
            "invariants",
            "value",
            "values",
            "belief",
            "axiom",
        },
    ),
    (
        "decisions",
        {
            "decision",
            "decisions",
            "decide",
            "decided",
            "choice",
            "choices",
            "choose",
            "chose",
            "tradeoff",
            "tradeoffs",
            "rationale",
            "adr",
        },
    ),
    (
        "lessons",
        {
            "lesson",
            "lessons",
            "learned",
            "mistake",
            "mistakes",
            "failure",
            "failures",
            "incident",
            "postmortem",
            "retrospective",
            "pitfall",
            "pitfalls",
        },
    ),
    (
        "patterns",
        {
            "pattern",
            "patterns",
            "approach",
            "approaches",
            "practice",
            "practices",
            "template",
            "templates",
            "convention",
            "conventions",
            "architecture",
            "workflow",
        },
    ),
)


CAPTURE_VERBS = {
    "save",
    "saves",
    "saving",
    "capture",
    "captures",
    "capturing",
    "remember",
    "remembering",
    "record",
    "recording",
    "store",
    "storing",
    "persist",
    "persisting",
    "jot",
    "jotting",
}
STOPWORDS = {
    "a",
    "about",
    "also",
    "am",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "being",
    "but",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "down",
    "for",
    "from",
    "he",
    "her",
    "here",
    "him",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "just",
    "may",
    "me",
    "might",
    "must",
    "my",
    "no",
    "not",
    "of",
    "off",
    "on",
    "or",
    "our",
    "out",
    "over",
    "please",
    "she",
    "should",
    "shall",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "up",
    "us",
    "use",
    "used",
    "using",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "whom",
    "why",
    "will",
    "with",
    "would",
    "yes",
    "you",
    "your",
}
INTENT_WORDS = CAPTURE_VERBS | {word for _, words in SHELF_HINTS for word in words}


def token_match(term, hay_tokens):
    for tok in hay_tokens:
        if tok == term:
            return True
        if len(term) >= 4 and tok.startswith(term):
            return True
        if len(tok) >= 4 and term.startswith(tok):
            return True
    return False


def content_terms(query):
    terms = []
    for term in query_terms(query):
        if len(term) < 2 or term in STOPWORDS or term in INTENT_WORDS:
            continue
        if term not in terms:
            terms.append(term)
    return terms


def matches_all(terms, hay_tokens):
    return bool(terms) and all(token_match(term, hay_tokens) for term in terms)


def shelf_for_query(query):
    tokens = set(query_terms(query))
    if tokens & CAPTURE_VERBS:
        return "intake/01-capture"
    best = None
    best_score = 0
    for shelf, words in SHELF_HINTS:
        score = len(tokens & words)
        if score > best_score:
            best = shelf
            best_score = score
    if best is None:
        return None
    return "knowledge/" + best


CATALOG_WARNING = "playbook catalog unavailable; playbook discovery skipped"


def discover_playbooks(root, query, warnings=None):
    catalog = CODE / "catalog.py"
    failure = False
    rows = []
    try:
        if is_link(catalog) or not catalog.is_file() or not is_within(CODE, catalog):
            failure = True
        else:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(catalog)],
                cwd=str(root),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0:
                failure = True
            else:
                rows = json.loads(proc.stdout.decode("utf-8", errors="strict"))
                if not isinstance(rows, list):
                    failure = True
    except Exception:
        failure = True
    if failure:
        if warnings is not None:
            warnings.append(CATALOG_WARNING)
        return []
    q = query.strip().lstrip("/").casefold()
    valid_rows = []
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 4
            or not all(isinstance(x, str) for x in row)
        ):
            continue
        valid_rows.append(row)
    if q:
        exact = []
        seen = set()
        for key, desc, mode, rel in valid_rows:
            k = key.casefold()
            short = k.split("/")[-1]
            if q in (k, short) and key not in seen:
                seen.add(key)
                exact.append({"id": key, "description": desc, "mode": mode, "path": rel})
        if exact:
            exact.sort(key=lambda item: item["id"])
            return exact[:10]
    terms = content_terms(query)
    if not terms:
        return []
    scored = []
    for key, desc, mode, rel in valid_rows:
        hay_tokens = query_terms(key + " " + desc)
        if matches_all(terms, hay_tokens):
            scored.append((key, desc, mode, rel))
    scored.sort(key=lambda item: item[0])
    return [
        {"id": key, "description": desc, "mode": mode, "path": rel}
        for key, desc, mode, rel in scored[:5]
    ]


def cmd_route(query):
    if len(query) > MAX_QUERY_CHARS or CONTROL_RE.search(query):
        print("ERROR: query is empty, too long, or has control characters", file=sys.stderr)
        return 2
    terms = query_terms(query)
    if not terms:
        print("ERROR: query needs at least one word", file=sys.stderr)
        return 2
    records, _ = analyze(ROOT)
    qcf = query.strip().lstrip("/").casefold()
    verified = [
        rec
        for rec in records
        if not rec["errors"] and rec["meta"].get("status") == "verified"
    ]
    exact = [
        rec for rec in verified if rec["meta"].get("id", "").casefold() == qcf
    ]
    if exact:
        chosen = sorted(exact, key=lambda rec: rec["meta"].get("id", ""))
    else:
        chosen = []
        cterms = content_terms(query)
        if cterms:
            scored = []
            for rec in verified:
                meta = rec["meta"]
                idv = meta.get("id", "")
                hay = " ".join(
                    (
                        idv,
                        meta.get("description", ""),
                        meta.get("evidence", ""),
                        rec["body"],
                    )
                )
                if matches_all(cterms, query_terms(hay)):
                    scored.append((idv, rec))
            scored.sort(key=lambda item: item[0])
            chosen = [item[1] for item in scored[:10]]
    out_records = []
    for rec in chosen[:10]:
        meta = rec["meta"]
        out_records.append(
            {
                "id": meta.get("id"),
                "type": meta.get("type"),
                "scope": meta.get("scope"),
                "status": meta.get("status"),
                "evidence": meta.get("evidence"),
                "last_verified": meta.get("last_verified"),
                "supersedes": meta.get("supersedes"),
                "description": meta.get("description"),
                "source": meta.get("source"),
                "provenance": meta.get("provenance"),
                "path": rec["rel"],
            }
        )
    warnings = []
    playbooks = discover_playbooks(ROOT, query, warnings)
    out = {
        "query": query,
        "shelf": shelf_for_query(query),
        "records": out_records,
        "playbooks": playbooks,
        "note": "Read-only. Records are verified only. Playbook rows are discovery, not activation.",
    }
    if warnings:
        out["warnings"] = warnings
        for message in warnings:
            print("WARNING: " + message, file=sys.stderr)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def cmd_check():
    records, errors = analyze(ROOT)
    unique = sorted(set(errors))
    for path, message in unique:
        print("ERROR " + path + ": " + message)
    if unique:
        print("FAILED: " + str(len(unique)) + " error(s)")
        return 1
    print("OK: " + str(len(records)) + " record(s) valid")
    return 0


@contextmanager
def capture_lock(root):
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel32.CreateMutexW
        create.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        create.restype = ctypes.c_void_p
        wait = kernel32.WaitForSingleObject
        wait.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        wait.restype = ctypes.c_uint32
        release = kernel32.ReleaseMutex
        release.argtypes = [ctypes.c_void_p]
        release.restype = ctypes.c_int
        close = kernel32.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        close.restype = ctypes.c_int
        digest = hashlib.sha256(
            str(root.resolve()).casefold().encode("utf-8")
        ).hexdigest()[:32]
        handle = create(None, False, "Local\\agency-capture-" + digest)
        if not handle:
            raise UnsafePath("cannot create capture lock")
        result = wait(handle, 0xFFFFFFFF)
        if result not in (0, 0x80):
            close(handle)
            raise UnsafePath("cannot acquire capture lock")
        try:
            yield
        finally:
            release(handle)
            close(handle)
    else:
        import fcntl

        fd = os.open(str(root), os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)


def cmd_capture(slug):
    if not valid_slug(slug):
        print("ERROR: slug must be a lowercase ascii hyphen slug", file=sys.stderr)
        return 1
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        print("ERROR: input exceeds size bound", file=sys.stderr)
        return 1
    if not raw:
        print("ERROR: empty input; pipe complete Markdown to stdin", file=sys.stderr)
        return 1
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        print("ERROR: input is not valid UTF-8", file=sys.stderr)
        return 1
    text = normalize_text(text)
    if has_secret(text):
        print("ERROR: obvious secret detected; capture refused", file=sys.stderr)
        return 1
    if CONTROL_RE.search(text):
        print("ERROR: control characters not allowed", file=sys.stderr)
        return 1
    rel_dest = "intake/01-capture/" + slug + ".md"
    meta, body, errors = parse_markdown(text)
    if meta is not None:
        errors.extend(validate_meta(meta, body, rel_dest, ("intake", "01-capture")))
        link_errors = []
        check_links(ROOT, rel_dest, body, link_errors)
        errors.extend(link_errors)
    else:
        errors.extend(validate_meta({}, body, rel_dest, ("intake", "01-capture")))
    if not errors:
        if meta.get("id") != slug:
            errors.append("id does not match capture slug")
        if meta.get("status") != "candidate":
            errors.append("capture accepts candidates only; review manually before promotion")
        sup = meta.get("supersedes")
        if sup and sup != "null" and sup == slug:
            errors.append("supersedes cannot reference itself")
    if errors:
        for message in sorted(set(errors)):
            if "secret" in message:
                continue
            print("ERROR: " + message, file=sys.stderr)
        return 1
    data = text.encode("utf-8")
    try:
        with capture_lock(ROOT):
            return capture_locked(slug, meta, data, rel_dest)
    except UnsafePath:
        print("ERROR: unsafe capture directory", file=sys.stderr)
        return 1


def capture_locked(slug, meta, data, rel_dest):
    try:
        parent = ensure_dir_parts(ROOT, ["intake", "01-capture"])
        parent_check = checked_parts(ROOT, ["intake", "01-capture"], must_exist=False)
    except UnsafePath:
        print("ERROR: unsafe capture directory", file=sys.stderr)
        return 1
    if not parent_check.is_dir() or is_link(parent_check):
        print("ERROR: unsafe capture directory", file=sys.stderr)
        return 1
    target = parent / (slug + ".md")
    if os.path.lexists(target):
        print("ERROR: capture destination already exists", file=sys.stderr)
        return 1
    existing, _ = analyze(ROOT)
    existing_ids = set()
    existing_desc = set()
    for rec in existing:
        emeta = rec["meta"]
        eid = emeta.get("id")
        if valid_slug(eid or ""):
            existing_ids.add(eid)
        etyp = emeta.get("type")
        edesc = emeta.get("description")
        if etyp in TYPES and edesc:
            existing_desc.add((etyp, " ".join(edesc.casefold().split())))
    if slug in existing_ids:
        print("ERROR: duplicate id: " + slug, file=sys.stderr)
        return 1
    key = (
        meta.get("type"),
        " ".join(meta.get("description", "").casefold().split()),
    )
    if key in existing_desc:
        print("ERROR: duplicate description in " + str(meta.get("type")), file=sys.stderr)
        return 1
    sup = meta.get("supersedes")
    if (
        sup
        and sup != "null"
        and sup not in existing_ids
        and not archived_supersedes_exists(ROOT, sup)
    ):
        print("ERROR: supersedes target not found: " + sup, file=sys.stderr)
        return 1
    if not is_within(ROOT, target):
        print("ERROR: path escapes project root", file=sys.stderr)
        return 1
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    tmp = parent / (
        ".agency-capture-" + str(os.getpid()) + "-" + os.urandom(6).hex() + ".tmp"
    )
    try:
        fd = os.open(str(tmp), flags, 0o600)
    except OSError:
        print("ERROR: cannot create capture file safely", file=sys.stderr)
        return 1
    try:
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            print("ERROR: cannot write capture file", file=sys.stderr)
            return 1
        try:
            os.link(str(tmp), str(target))
        except FileExistsError:
            print("ERROR: capture destination already exists", file=sys.stderr)
            return 1
        except OSError:
            try:
                fd2 = os.open(str(target), flags, 0o600)
            except FileExistsError:
                print("ERROR: capture destination already exists", file=sys.stderr)
                return 1
            except OSError:
                print("ERROR: cannot create capture file safely", file=sys.stderr)
                return 1
            try:
                with os.fdopen(fd2, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError:
                try:
                    os.unlink(str(target))
                except OSError:
                    pass
                print("ERROR: cannot write capture file", file=sys.stderr)
                return 1
        print("captured: " + rel_dest)
        return 0
    finally:
        try:
            os.unlink(str(tmp))
        except OSError:
            pass


def write_exclusive(parent, target, data):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    tmp = parent / (
        ".agency-promote-" + str(os.getpid()) + "-" + os.urandom(6).hex() + ".tmp"
    )
    try:
        fd = os.open(str(tmp), flags, 0o600)
    except OSError:
        return False
    try:
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            return False
        try:
            os.link(str(tmp), str(target))
        except OSError:
            return False
        return True
    finally:
        try:
            os.unlink(str(tmp))
        except OSError:
            pass


def cmd_promote(record_id):
    if not valid_slug(record_id):
        print("ERROR: record-id must be a lowercase ascii hyphen slug", file=sys.stderr)
        return 1
    try:
        with capture_lock(ROOT):
            return promote_locked(record_id)
    except UnsafePath:
        print("ERROR: unsafe promote directory", file=sys.stderr)
        return 1


def promote_locked(record_id):
    rel_src = "intake/01-capture/" + record_id + ".md"
    try:
        src = checked_parts(ROOT, ["intake", "01-capture", record_id + ".md"])
    except UnsafePath:
        print("ERROR: unsafe promote directory", file=sys.stderr)
        return 1
    if is_link(src) or not src.is_file():
        print("ERROR: record not found: " + record_id, file=sys.stderr)
        return 1
    try:
        raw = src.read_bytes()
    except OSError:
        print("ERROR: cannot read record: " + record_id, file=sys.stderr)
        return 1
    if len(raw) > MAX_RECORD_BYTES:
        print("ERROR: record exceeds size bound: " + record_id, file=sys.stderr)
        return 1
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        print("ERROR: record is not valid UTF-8: " + record_id, file=sys.stderr)
        return 1
    if has_secret(text):
        print("ERROR: obvious secret detected; promotion refused", file=sys.stderr)
        return 1
    text = normalize_text(text)
    meta, body, errors = parse_markdown(text)
    if meta is not None:
        errors.extend(validate_meta(meta, body, rel_src, ("intake", "01-capture")))
    else:
        errors.extend(validate_meta({}, body, rel_src, ("intake", "01-capture")))
    if meta is not None:
        for field in FIELDS:
            if field not in meta and not any(field in e for e in errors):
                errors.append("missing frontmatter field: " + field)
    if errors:
        for message in sorted(set(errors)):
            print("ERROR: " + message, file=sys.stderr)
        return 1
    if meta.get("status") != "candidate":
        print("ERROR: record is not a candidate: " + record_id, file=sys.stderr)
        return 1
    records, _ = analyze(ROOT)
    candidate = None
    by_id = {}
    for rec in records:
        rid = rec["meta"].get("id")
        if valid_slug(rid or ""):
            by_id.setdefault(rid, []).append(rec)
        if rec["folder"] == ("intake", "01-capture") and rid == record_id and candidate is None:
            candidate = rec
    if candidate is None:
        print("ERROR: record not found: " + record_id, file=sys.stderr)
        return 1
    if candidate["errors"]:
        for message in sorted(set(candidate["errors"])):
            print("ERROR: " + message, file=sys.stderr)
        return 1
    if len(by_id.get(record_id, [])) > 1:
        print("ERROR: duplicate id: " + record_id, file=sys.stderr)
        return 1
    sup = meta.get("supersedes")
    target_rec = None
    target_raw = None
    archive_parts = None
    if sup and sup != "null":
        for rec in records:
            if rec is candidate:
                continue
            if rec["meta"].get("status") == "verified" and rec["meta"].get("supersedes") == sup:
                print("ERROR: supersedes target already superseded: " + sup, file=sys.stderr)
                return 1
        group = by_id.get(sup, [])
        if len(group) > 1:
            print("ERROR: duplicate id: " + sup, file=sys.stderr)
            return 1
        if group:
            target_rec = group[0]
            ttype = target_rec["meta"].get("type")
            if ttype in TYPES:
                archive_parts = ["archive", ttype, sup + ".md"]
            else:
                archive_parts = ["archive", sup + ".md"]
            try:
                archive_path = checked_parts(ROOT, archive_parts)
            except UnsafePath:
                print("ERROR: unsafe promote directory", file=sys.stderr)
                return 1
            if os.path.lexists(archive_path):
                print("ERROR: archive destination already exists: " + sup, file=sys.stderr)
                return 1
            try:
                target_path = checked_parts(ROOT, list(PurePosixPath(target_rec["rel"]).parts))
                target_raw = target_path.read_bytes()
            except (UnsafePath, OSError):
                print("ERROR: cannot read supersedes target: " + sup, file=sys.stderr)
                return 1
        elif archived_supersedes_exists(ROOT, sup):
            target_rec = None
        else:
            print("ERROR: supersedes target not found: " + sup, file=sys.stderr)
            return 1
    shelf = SHELVES[meta.get("type")]
    rel_dest = "knowledge/" + shelf + "/" + record_id + ".md"
    try:
        dest = checked_parts(ROOT, ["knowledge", shelf, record_id + ".md"])
    except UnsafePath:
        print("ERROR: unsafe promote directory", file=sys.stderr)
        return 1
    if os.path.lexists(dest):
        print("ERROR: destination already exists: " + record_id, file=sys.stderr)
        return 1
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i] == "---":
            end = i
            break
    if end is None:
        print("ERROR: unterminated YAML frontmatter", file=sys.stderr)
        return 1
    today = date.today().isoformat()
    replaced = set()
    for i in range(1, end):
        if lines[i].startswith("status:"):
            lines[i] = "status: verified"
            replaced.add("status")
        elif lines[i].startswith("last_verified:"):
            lines[i] = "last_verified: " + today
            replaced.add("last_verified")
    if replaced != {"status", "last_verified"}:
        print("ERROR: cannot promote record without status and last_verified fields", file=sys.stderr)
        return 1
    new_text = "\n".join(lines)
    new_meta, new_body, new_errors = parse_markdown(new_text)
    if new_meta is not None:
        new_errors.extend(validate_meta(new_meta, new_body, rel_dest, ("knowledge", shelf)))
        link_errors = []
        check_links(ROOT, rel_dest, new_body, link_errors)
        new_errors.extend(link_errors)
    else:
        new_errors.extend(validate_meta({}, new_body, rel_dest, ("knowledge", shelf)))
    if new_errors:
        for message in sorted(set(new_errors)):
            print("ERROR: " + message, file=sys.stderr)
        return 1
    try:
        dest_parent = ensure_dir_parts(ROOT, ["knowledge", shelf])
        archive_parent = None
        archive_path = None
        if target_rec is not None:
            archive_parent = ensure_dir_parts(ROOT, archive_parts[:-1])
            archive_path = archive_parent / archive_parts[-1]
    except UnsafePath:
        print("ERROR: unsafe promote directory", file=sys.stderr)
        return 1
    if target_rec is not None:
        if not write_exclusive(archive_parent, archive_path, target_raw):
            print("ERROR: cannot archive supersedes target: " + sup, file=sys.stderr)
            return 1
    if not write_exclusive(dest_parent, dest, new_text.encode("utf-8")):
        if target_rec is not None:
            try:
                os.unlink(str(archive_path))
            except OSError:
                pass
        print("ERROR: cannot create promoted record safely", file=sys.stderr)
        return 1
    try:
        if target_rec is not None:
            target_path = checked_parts(ROOT, list(PurePosixPath(target_rec["rel"]).parts))
            os.unlink(str(target_path))
        os.unlink(str(src))
    except (UnsafePath, OSError):
        print("ERROR: promoted record written but source cleanup failed: " + record_id, file=sys.stderr)
        return 1
    print("promoted: " + rel_dest)
    return 0


def configure_streams():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="strict")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv):
    configure_streams()
    if len(argv) < 2:
        print("Usage: knowledge.py route \"query\" | check | capture <slug> | promote <record-id>", file=sys.stderr)
        return 2
    command = argv[1]
    if command == "route" and len(argv) == 3:
        return cmd_route(argv[2])
    if command == "check" and len(argv) == 2:
        return cmd_check()
    if command == "capture" and len(argv) == 3:
        return cmd_capture(argv[2])
    if command == "promote" and len(argv) == 3:
        return cmd_promote(argv[2])
    print("Usage: knowledge.py route \"query\" | check | capture <slug> | promote <record-id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
