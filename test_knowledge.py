"""Isolated tests for knowledge.py. Uses temp fixtures only."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent / "knowledge.py"
SHELF = {
    "principle": "principles",
    "decision": "decisions",
    "lesson": "lessons",
    "pattern": "patterns",
}


def rec(
    idv,
    typ="lesson",
    status="verified",
    scope="universal",
    evidence="projects/demo/evidence.md",
    last_verified=None,
    supersedes="null",
    description=None,
    source="projects/demo/source.md",
    provenance="captured from projects/demo/source.md",
    body="Body text.\n",
):
    if last_verified is None:
        last_verified = "pending" if status == "candidate" else "2026-01-15"
    if description is None:
        description = "Description for " + idv
    fields = [
        ("id", idv),
        ("type", typ),
        ("scope", scope),
        ("status", status),
        ("evidence", evidence),
        ("last_verified", last_verified),
        ("supersedes", supersedes),
        ("description", description),
        ("source", source),
        ("provenance", provenance),
    ]
    return "---\n" + "\n".join(k + ": " + v for k, v in fields) + "\n---\n" + body


def snapshot(root):
    rows = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            rows.append((rel, "LINK"))
        elif path.is_file():
            rows.append((rel, path.read_bytes()))
        else:
            rows.append((rel, "DIR"))
    return rows


class KnowledgeCase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="brain-test-")
        self.base = Path(self._td.name)
        self.root = self.base / "brain"
        self.root.mkdir()
        shutil.copy2(SRC, self.root / "knowledge.py")
        self.knowledge = self.root / "knowledge.py"
        self.counter = 0

    def tearDown(self):
        self._td.cleanup()

    def fresh(self, name):
        root = self.base / name
        root.mkdir(parents=True)
        shutil.copy2(SRC, root / "knowledge.py")
        return root

    def write(self, rel, data, root=None):
        target = (root or self.root) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode("utf-8")
        target.write_bytes(data)
        return target

    def put(self, rel_folder, idv, root=None, **kwargs):
        rel = rel_folder + "/" + idv + ".md"
        return self.write(rel, rec(idv, **kwargs), root=root)

    def run_knowledge(self, args, stdin=None, cwd=None, script=None, timeout=30):
        script = Path(script or self.knowledge)
        data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(script), *args],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd or script.parent),
            env=env,
            timeout=timeout,
        )
        return (
            proc.returncode,
            proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"),
        )

    def check(self, root=None):
        script = (root or self.root) / "knowledge.py"
        return self.run_knowledge(["check"], script=script, cwd=self.base)

    def route(self, query, root=None, cwd=None):
        script = (root or self.root) / "knowledge.py"
        return self.run_knowledge(["route", query], script=script, cwd=cwd or self.base)

    def capture(self, slug, text, root=None):
        script = (root or self.root) / "knowledge.py"
        if isinstance(text, str):
            text = text.encode("utf-8")
        return self.run_knowledge(["capture", slug], stdin=text, script=script, cwd=self.base)

    def promote(self, record_id, root=None):
        script = (root or self.root) / "knowledge.py"
        return self.run_knowledge(["promote", record_id], script=script, cwd=self.base)


class RouteTests(KnowledgeCase):
    def test_route_verified_only_shelf_and_archive_excluded(self):
        self.put("knowledge/lessons", "cache-busting", body="Use content hashes for cache busting assets.\n")
        self.put(
            "knowledge/lessons",
            "draft-idea",
            status="candidate",
            last_verified="pending",
            body="Cache busting draft.\n",
        )
        self.put(
            "intake/01-capture",
            "pending-item",
            status="candidate",
            last_verified="pending",
            description="Cache pending item",
            body="Cache busting pending.\n",
        )
        self.write(
            "knowledge/lessons/archive/old.md",
            rec("old", description="Cache busting old", body="Cache busting archive.\n"),
        )
        before = snapshot(self.root)
        rc, out, err = self.route("lesson cache busting")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["shelf"], "knowledge/lessons")
        ids = [row["id"] for row in payload["records"]]
        self.assertEqual(ids, ["cache-busting"])
        self.assertEqual(payload["records"][0]["path"], "knowledge/lessons/cache-busting.md")
        self.assertEqual(payload["records"][0]["status"], "verified")
        self.assertNotIn(str(self.root), out)
        self.assertEqual(payload["playbooks"], [])
        self.assertIn("not activation", payload["note"])
        self.assertEqual(before, snapshot(self.root))

    def test_route_shelf_intents_and_empty(self):
        cases = [
            ("principle rule invariant", "knowledge/principles"),
            ("decision choose tradeoff", "knowledge/decisions"),
            ("lesson learned mistake", "knowledge/lessons"),
            ("pattern approach template", "knowledge/patterns"),
            ("unclassified zebra", None),
        ]
        for query, expected in cases:
            rc, out, err = self.route(query)
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out)["shelf"], expected, query)
            self.assertEqual(json.loads(out)["records"], [])

    def test_route_capture_save_verbs_route_to_intake_without_unrelated_playbooks(self):
        self.write(
            "catalog.py",
            "import json\nprint(json.dumps(["
            "['anomalyco/hex','Manage calendar and task notes from a command line','manual','skills/anomalyco/hex/SKILL.md'],"
            "['hkuds/cli-hub-meta-skill','Discover agent-native tools for creative workflows and make a plan','manual','skills/hkuds/cli-hub-meta-skill/SKILL.md'],"
            "['sorrycc/ambition','Make a task far more ambitious and rewrite a prompt','manual','skills/sorrycc/ambition/SKILL.md']"
            "]))\n",
        )
        self.put(
            "knowledge/lessons",
            "other-record",
            body="A unrelated sentence with many letter a occurrences.\n",
        )
        for query in ("save a lesson", "capture a decision", "remember a principle", "record a lesson"):
            with self.subTest(query=query):
                rc, out, err = self.route(query)
                self.assertEqual(rc, 0, err)
                payload = json.loads(out)
                self.assertEqual(payload["shelf"], "intake/01-capture")
                self.assertEqual(payload["playbooks"], [])
                self.assertEqual(payload["records"], [])

    def test_route_exact_hex_only_exact_playbook_and_null_shelf(self):
        self.write(
            "catalog.py",
            "import json\nprint(json.dumps(["
            "['anomalyco/hex','Read Hex local dictation history and meeting transcripts','manual','skills/anomalyco/hex/SKILL.md'],"
            "['other/hex-notes','Notes with hex color codes','manual','skills/other/hex-notes/SKILL.md'],"
            "['other/hexagon','Hexagon geometry helper','manual','skills/other/hexagon/SKILL.md']"
            "]))\n",
        )
        rc, out, err = self.route("hex")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertIsNone(payload["shelf"])
        self.assertEqual(payload["records"], [])
        self.assertEqual([row["id"] for row in payload["playbooks"]], ["anomalyco/hex"])
        rc, out, err = self.route("zzzzzz")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertIsNone(payload["shelf"])
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["playbooks"], [])
        rc, out, err = self.route("a")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertIsNone(payload["shelf"])
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["playbooks"], [])

    def test_route_genuine_discovery_and_direct_playbook_ids(self):
        self.write(
            "catalog.py",
            "import json\nprint(json.dumps(["
            "['local/demo-playbook','Demo playbook for testing','manual','playbooks/local/demo.md'],"
            "['sorrycc/create-skill','Scaffold a new skill directory and SKILL.md','manual','skills/sorrycc/create-skill/SKILL.md'],"
            "['local/calendar','Unrelated calendar helper','manual','playbooks/local/calendar.md']"
            "]))\n",
        )
        cases = [
            ("demo playbook", ["local/demo-playbook"]),
            ("create skill", ["sorrycc/create-skill"]),
            ("a playbook", ["local/demo-playbook"]),
            ("local/demo-playbook", ["local/demo-playbook"]),
            ("sorrycc/create-skill", ["sorrycc/create-skill"]),
            ("demo", ["local/demo-playbook"]),
            ("calendar", ["local/calendar"]),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                rc, out, err = self.route(query)
                self.assertEqual(rc, 0, err)
                payload = json.loads(out)
                self.assertIsNone(payload["shelf"])
                self.assertEqual([row["id"] for row in payload["playbooks"]], expected)

    def test_route_records_verified_only_direct_ids_and_no_stopword_matches(self):
        self.write(
            "catalog.py",
            "import json\nprint(json.dumps(["
            "['local/demo-playbook','A playbook with a and the stopwords','manual','playbooks/local/demo.md']"
            "]))\n",
        )
        self.put(
            "knowledge/lessons",
            "alpha-rule",
            body="Use stopwords safely in a sentence.\n",
        )
        self.put(
            "knowledge/lessons",
            "beta-rule",
            status="candidate",
            last_verified="pending",
            body="Use stopwords safely in a sentence.\n",
        )
        self.put(
            "knowledge/lessons/archive",
            "archived-rule",
            body="Use stopwords safely in a sentence.\n",
        )
        rc, out, err = self.route("alpha-rule")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertEqual([row["id"] for row in payload["records"]], ["alpha-rule"])
        self.assertEqual(payload["records"][0]["path"], "knowledge/lessons/alpha-rule.md")
        rc, out, err = self.route("beta-rule")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.route("archived-rule")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.route("stopwords safely")
        self.assertEqual(rc, 0, err)
        self.assertEqual([row["id"] for row in json.loads(out)["records"]], ["alpha-rule"])
        for query in ("a", "the a", "save a lesson", "zzzzzz"):
            with self.subTest(query=query):
                rc, out, err = self.route(query)
                self.assertEqual(rc, 0, err)
                payload = json.loads(out)
                self.assertEqual(payload["records"], [])
                self.assertEqual(payload["playbooks"], [])

    def test_route_forwards_catalog_discovery_not_activation(self):
        self.write(
            "catalog.py",
            "import json\nprint(json.dumps([['local/demo-playbook','Demo playbook for testing','manual','playbooks/local/demo.md'],['sorrycc/other','Other tool','manual','skills/sorrycc/other/SKILL.md']]))\n",
        )
        rc, out, err = self.route("demo playbook")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertEqual(
            payload["playbooks"],
            [
                {
                    "id": "local/demo-playbook",
                    "description": "Demo playbook for testing",
                    "mode": "manual",
                    "path": "playbooks/local/demo.md",
                }
            ],
        )
        self.assertNotIn("activated", out.replace("not activation", ""))
        rc, out, err = self.route("sorrycc/other")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["playbooks"][0]["id"], "sorrycc/other")

    def test_route_skips_invalid_and_secret_records(self):
        self.put("knowledge/lessons", "good", body="Reliable good record.\n")
        self.write(
            "knowledge/lessons/bad.md",
            rec("bad", body="has token: abcdefghijklmnop\n"),
        )
        self.write(
            "knowledge/lessons/broken.md",
            rec("broken", body="See [x](missing.md)\n"),
        )
        rc, out, err = self.route("good reliable")
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["good"])
        rc, out, err = self.route("bad token")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.check()
        self.assertEqual(rc, 1)
        self.assertIn("obvious secret detected", out)

    def test_route_usage_and_bounds(self):
        rc, out, err = self.run_knowledge(["route"])
        self.assertEqual(rc, 2)
        rc, out, err = self.run_knowledge(["route", "x" * 513])
        self.assertEqual(rc, 2)
        rc, out, err = self.run_knowledge(["route", "!!! ---"])
        self.assertEqual(rc, 2)
        rc, out, err = self.run_knowledge(["bogus"])
        self.assertEqual(rc, 2)
        rc, out, err = self.run_knowledge(["check", "extra"])
        self.assertEqual(rc, 2)


    def test_route_catalog_failure_warning(self):
        root = self.fresh("catalog_warning")
        for name, source in (
            ("missing", None),
            ("exit_error", "import sys\nprint('catalog stdout noise')\nsys.exit(3)\n"),
            ("bad_json", "print('not json')\n"),
            ("not_list", "import json\nprint(json.dumps({'rows': []}))\n"),
        ):
            with self.subTest(name=name):
                if source is None:
                    catalog = root / "catalog.py"
                    if catalog.exists():
                        catalog.unlink()
                else:
                    self.write("catalog.py", source, root=root)
                rc, out, err = self.route("demo playbook", root=root)
                self.assertEqual(rc, 0, name + "\n" + out + err)
                payload = json.loads(out)
                self.assertEqual(payload["playbooks"], [])
                self.assertTrue(payload.get("warnings"), name)
                self.assertIn("catalog", payload["warnings"][0])
                self.assertIn("WARNING:", err)
                self.assertIn("catalog", err)
        self.write("catalog.py", "print('[]')\n", root=root)
        rc, out, err = self.route("demo playbook", root=root)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("warnings", json.loads(out))
        self.assertNotIn("WARNING", err)

    def test_route_utf8_redirected_json(self):
        root = self.fresh("utf8_redirect")
        self.write(
            "catalog.py",
            "import json, sys\n"
            "sys.stdout.reconfigure(encoding='utf-8')\n"
            "print(json.dumps(["
            "['local/cafe', 'Café résumé 日本語 playbook', 'manual', 'playbooks/local/cafe.md']"
            "], ensure_ascii=False))\n",
            root=root,
        )
        out_path = self.base / "route-output.json"
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        with out_path.open("wb") as stream:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(root / "knowledge.py"), "route", "café"],
                stdout=stream,
                stderr=subprocess.PIPE,
                cwd=str(self.base),
                env=env,
                timeout=30,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        raw = out_path.read_bytes()
        payload = json.loads(raw.decode("utf-8", errors="strict"))
        self.assertEqual(payload["query"], "café")
        self.assertEqual(len(payload["playbooks"]), 1)
        self.assertIn("Café résumé 日本語", payload["playbooks"][0]["description"])
        self.assertNotIn("warnings", payload)


class CheckTests(KnowledgeCase):
    def build_valid(self):
        self.put(
            "knowledge/principles",
            "alpha",
            typ="principle",
            description="Prefer local tools first",
            body="A rule.\n\nSee [beta](../lessons/beta.md) and [web](https://example.com/x).\n\n```\n[ignored](missing.md)\n```\n\n`[inline](missing2.md)`\n",
        )
        self.put(
            "knowledge/lessons",
            "beta",
            typ="lesson",
            supersedes="legacy",
            description="Link related records instead of copying",
            body="Body with [alpha](../principles/alpha.md#rule) and [anchor](#part).\n",
        )
        self.put(
            "knowledge/decisions",
            "gamma",
            typ="decision",
            status="verified",
            last_verified="2026-01-20",
            description="Choose markdown files over a database",
            body="Decision body.\n",
        )
        self.put(
            "knowledge/patterns",
            "delta",
            typ="pattern",
            status="verified",
            last_verified="2026-02-01",
            description="Small shelf layout pattern",
            body="Pattern body.\n",
        )
        self.put(
            "intake/01-capture",
            "epsilon",
            typ="lesson",
            status="candidate",
            last_verified="pending",
            description="Proposed capture candidate",
            body="Candidate body.\n",
        )
        self.write(
            "archive/lesson/legacy.md",
            "not a record and not checked\n",
        )
        self.write(
            "archive/bad.md",
            rec("bad", status="verified", last_verified="pending", body="secret token: abcdefghijklmnop\n"),
        )
        self.write(
            "archive/lesson/bad-two.md",
            rec("bad-two", body="[broken](missing.md)\n"),
        )

    def test_check_valid_fixture_readonly(self):
        self.build_valid()
        before = snapshot(self.root)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 5 record(s) valid", out)
        rc, out, err = self.route("beta")
        self.assertEqual(rc, 0, err)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(before, snapshot(self.root))

    def test_check_context_md_exemption_exact(self):
        self.put("knowledge/lessons", "real-record", body="Real body.\n")
        for folder in (
            "knowledge/principles",
            "knowledge/decisions",
            "knowledge/lessons",
            "knowledge/patterns",
            "intake/01-capture",
        ):
            self.write(folder + "/CONTEXT.md", "# Context map for " + folder + "\nNot a record.\n")
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        for name, rel in (
            ("lowercase", "knowledge/lessons/context.md"),
            ("suffix", "knowledge/lessons/CONTEXT.md.md"),
            ("prefix", "knowledge/lessons/my-CONTEXT.md"),
            ("capture_malformed", "intake/01-capture/CONTEXT-not.md"),
        ):
            with self.subTest(name=name):
                root = self.fresh("context_" + name)
                self.write(rel, "# No frontmatter here\n", root=root)
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                self.assertIn("missing YAML frontmatter", out + err)
                self.assertIn(rel, out)
            if name == "prefix":
                root = self.fresh("context_malformed_still_rejected")
                self.write("knowledge/lessons/broken.md", rec("broken", body="x\n").replace("scope: universal\n", ""), root=root)
                self.write("knowledge/lessons/CONTEXT.md", "# Allowed map\n", root=root)
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1)
                self.assertIn("broken.md", out)
                self.assertIn("missing frontmatter field: scope", out)

    def test_check_empty_project_passes(self):
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 0 record(s) valid", out)

    def test_check_metadata_rejections(self):
        cases = [
            ("quoted", rec("quoted", description='"quoted value"'), "unquoted"),
            ("block", rec("block", description="> folded"), "unquoted"),
            ("missing_evidence", rec("missing_evidence").replace("evidence: projects/demo/evidence.md\n", ""), "missing frontmatter field: evidence"),
            ("scope", rec("scope", scope="local"), "scope must be universal"),
            ("type", rec("type", typ="note"), "invalid type"),
            ("shelf", rec("shelf", typ="decision"), "type does not match knowledge shelf"),
            ("bad_slug", rec("Bad_Id"), "lowercase ascii hyphen slug"),
            ("mismatch", rec("other-id"), "does not match filename stem"),
            ("unknown_field", rec("unknown_field").replace("scope: universal", "scope: universal\nowner: example"), "unknown frontmatter field: owner"),
            ("duplicate_field", rec("duplicate_field").replace("scope: universal", "scope: universal\nscope: universal"), "duplicate frontmatter field: scope"),
            ("no_frontmatter", "# Just markdown\nbody\n", "missing YAML frontmatter"),
            ("unterminated", "---\nid: unterminated\n", "unterminated YAML frontmatter"),
            ("status", rec("status", status="draft"), "invalid status"),
            ("date", rec("date", last_verified="2026-13-40"), "last_verified must be an ISO date"),
            ("verified_pending", rec("verified_pending", last_verified="pending"), "verified record needs an ISO date"),
            ("supersedes_bad", rec("supersedes_bad", supersedes="Not Slug"), "supersedes must be a record id or null"),
            ("selfref", rec("selfref", supersedes="selfref"), "supersedes cannot reference itself"),
            ("empty_body", rec("empty_body", body="  \n"), "empty markdown body"),
            ("control", rec("control", body="bad \x07 char\n"), "control characters not allowed"),
            ("blank_fm", rec("blank_fm").replace("scope: universal", "scope: universal\n"), "blank line in frontmatter"),
            ("indented_fm", rec("indented_fm").replace("scope: universal", " scope: universal"), "indented frontmatter line"),
            ("no_colon", rec("no_colon").replace("scope: universal", "scope universal"), "malformed frontmatter line"),
        ]
        for name, text, expected in cases:
            with self.subTest(name=name):
                root = self.fresh("meta_" + name)
                self.write("knowledge/lessons/" + name + ".md", text, root=root)
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                self.assertIn(expected, out + err, name)
                self.assertIn("ERROR knowledge/lessons/" + name + ".md:", out)

    def test_check_missing_any_required_field_fails(self):
        # Spec: knowledge-field-spec.md (phase2/fable). Required set is the
        # existing 8 fields plus source and provenance; field is "supersedes".
        lines = {
            "id": "id: missing-field",
            "type": "type: lesson",
            "scope": "scope: universal",
            "status": "status: verified",
            "evidence": "evidence: projects/demo/evidence.md",
            "last_verified": "last_verified: 2026-01-15",
            "supersedes": "supersedes: null",
            "description": "description: Description for missing-field",
            "source": "source: projects/demo/source.md",
            "provenance": "provenance: captured from projects/demo/source.md",
        }
        for field, line in lines.items():
            with self.subTest(field=field):
                root = self.fresh("missing_" + field)
                text = rec("missing-field")
                self.assertIn(line + "\n", text)
                self.write(
                    "knowledge/lessons/missing-field.md",
                    text.replace(line + "\n", ""),
                    root=root,
                )
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1, field + "\n" + out + err)
                self.assertIn("missing frontmatter field: " + field, out, field)

    def test_check_folder_rules_candidates_and_sizes(self):
        root = self.fresh("rules")
        self.put(
            "intake/01-capture",
            "promoted",
            status="verified",
            last_verified="2026-01-01",
            root=root,
        )
        self.write("knowledge/lessons/big.md", rec("big", body="x" * (70 * 1024)), root=root)
        self.write("knowledge/lessons/binary.md", b"---\nid: binary\n\xff\xfe\n", root=root)
        self.write("knowledge/lessons/ignored.txt", "not markdown", root=root)
        rc, out, err = self.check(root)
        self.assertEqual(rc, 1)
        self.assertIn("verified records are only allowed in knowledge", out)
        self.assertIn("record exceeds size bound", out)
        self.assertIn("record is not valid UTF-8", out)
        self.assertNotIn("ignored.txt", out)

    def test_check_candidate_rules_and_dates(self):
        root = self.fresh("candidate_rules")
        self.put(
            "intake/01-capture",
            "good-candidate",
            status="candidate",
            last_verified="pending",
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        cases = [
            (
                "knowledge_candidate",
                "knowledge/lessons/draft.md",
                rec("draft", status="candidate", last_verified="pending"),
                ("candidates are only allowed in intake/01-capture",),
            ),
            (
                "knowledge_candidate_date",
                "knowledge/lessons/dated.md",
                rec("dated", status="candidate", last_verified="2026-02-01"),
                (
                    "candidates are only allowed in intake/01-capture",
                    "candidate records need last_verified: pending",
                ),
            ),
            (
                "intake_candidate_date",
                "intake/01-capture/dated.md",
                rec("dated", status="candidate", last_verified="2026-02-01"),
                ("candidate records need last_verified: pending",),
            ),
            (
                "intake_verified",
                "intake/01-capture/approved.md",
                rec("approved", status="verified", last_verified="2026-02-01"),
                ("verified records are only allowed in knowledge",),
            ),
        ]
        for name, rel, text, expected in cases:
            with self.subTest(name=name):
                case_root = self.fresh("candidate_" + name)
                self.write(rel, text, root=case_root)
                rc, out, err = self.check(case_root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                for message in expected:
                    self.assertIn(message, out, name)
                self.assertIn("ERROR " + rel + ":", out)

    def test_check_archived_supersedes_by_safe_filename_only(self):
        root = self.fresh("archive_supersedes")
        self.put(
            "knowledge/lessons",
            "new-root",
            supersedes="old-root",
            description="Replacement using flat archive",
            root=root,
        )
        self.put(
            "knowledge/decisions",
            "new-typed",
            typ="decision",
            supersedes="old-typed",
            description="Replacement using typed archive",
            root=root,
        )
        self.write("archive/old-root.md", "not a record and not checked\n", root=root)
        self.write(
            "archive/lesson/old-typed.md",
            "secret token: abcdefghijklmnop\n[broken](missing.md)\n",
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 2 record(s) valid", out)
        rc, out, err = self.route("old-root", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.route("new-root", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["new-root"])

        rejections = [
            ("missing", {}, "old-missing"),
            ("plural_archive_dir", {"archive/lessons/old-plural.md": "x\n"}, "old-plural"),
            ("wrong_slug", {"archive/lesson/other.md": "x\n"}, "old-wrong"),
            (
                "nested_shelf_archive",
                {"knowledge/lessons/archive/old-nested.md": "x\n"},
                "old-nested",
            ),
        ]
        for name, archived, target in rejections:
            with self.subTest(name=name):
                case_root = self.fresh("archive_reject_" + name)
                for rel, content in archived.items():
                    self.write(rel, content, root=case_root)
                self.put(
                    "knowledge/lessons",
                    "replacement",
                    supersedes=target,
                    description="Replacement for " + target,
                    root=case_root,
                )
                rc, out, err = self.check(case_root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                self.assertIn("supersedes target not found: " + target, out)

    def test_check_rejects_verified_supersedes_still_active(self):
        root = self.fresh("active_supersedes")
        self.put(
            "knowledge/lessons",
            "old-active",
            description="Shared cache rules old",
            body="Old cache rule body.\n",
            root=root,
        )
        self.put(
            "knowledge/lessons",
            "new-active",
            supersedes="old-active",
            description="Shared cache rules new",
            body="New cache rule body.\n",
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(
            "ERROR knowledge/lessons/new-active.md: supersedes target still active: old-active",
            out,
        )
        rc, out, err = self.route("shared cache rules", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["old-active"])
        rc, out, err = self.route("new-active", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])

        candidate_old = self.fresh("active_candidate_supersedes")
        self.put(
            "intake/01-capture",
            "old-candidate",
            status="candidate",
            last_verified="pending",
            description="Old candidate description",
            body="Old candidate body.\n",
            root=candidate_old,
        )
        self.put(
            "knowledge/lessons",
            "new-over-candidate",
            supersedes="old-candidate",
            description="Verified over live candidate",
            body="Verified body.\n",
            root=candidate_old,
        )
        rc, out, err = self.check(candidate_old)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(
            "ERROR knowledge/lessons/new-over-candidate.md: supersedes target still active: old-candidate",
            out,
        )

    def test_check_candidate_supersedes_live_and_archived_verified_forms(self):
        root = self.fresh("live_candidate_predecessor")
        self.put(
            "knowledge/lessons",
            "old-live",
            description="Live predecessor rule",
            body="Live old body.\n",
            root=root,
        )
        self.put(
            "intake/01-capture",
            "pending-next",
            status="candidate",
            last_verified="pending",
            supersedes="old-live",
            description="Candidate replacing live",
            body="Candidate body.\n",
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 2 record(s) valid", out)
        rc, out, err = self.route("old-live", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["old-live"])
        rc, out, err = self.route("pending-next", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])

        for name, archived_path, target in (
            ("flat", "archive/old-flat.md", "old-flat"),
            ("typed", "archive/lesson/old-typed.md", "old-typed"),
        ):
            with self.subTest(name=name):
                archive_root = self.fresh("verified_archive_" + name)
                replacement = "new-" + name
                self.put(
                    "knowledge/lessons",
                    replacement,
                    supersedes=target,
                    description="Replacement from " + name + " archive",
                    root=archive_root,
                )
                self.write(archived_path, "old archived\n", root=archive_root)
                rc, out, err = self.check(archive_root)
                self.assertEqual(rc, 0, out + err)
                self.assertIn("OK: 1 record(s) valid", out)
                rc, out, err = self.route(target, root=archive_root)
                self.assertEqual(rc, 0, err)
                self.assertEqual(json.loads(out)["records"], [])
                rc, out, err = self.route(replacement, root=archive_root)
                self.assertEqual(rc, 0, err)
                self.assertEqual(
                    [r["id"] for r in json.loads(out)["records"]], [replacement]
                )

    def test_check_archived_supersedes_rejects_linked_archive(self):
        if os.name != "nt":
            self.skipTest("junction test is Windows only")
        outside = self.base / "archive_outside"
        outside.mkdir()
        self.write("old-link.md", rec("old-link", body="outside archive\n"), root=outside)
        root = self.fresh("archive_link")
        (root / "archive").mkdir()
        link = root / "archive" / "lesson"
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if proc.returncode != 0:
            self.skipTest("cannot create junction")
        try:
            self.put(
                "knowledge/lessons",
                "replacement",
                supersedes="old-link",
                description="Replacement for linked archive",
                root=root,
            )
            rc, out, err = self.check(root)
            self.assertEqual(rc, 1, out + err)
            self.assertIn("supersedes target not found: old-link", out)
            self.assertNotIn("archive_outside", out)
        finally:
            os.rmdir(link)

    def test_check_rejects_nested_active_folders(self):
        root = self.fresh("nested_folders")
        self.put("knowledge/lessons", "direct", description="Direct record", root=root)
        self.write(
            "knowledge/lessons/sub/nested.md",
            rec("nested", body="Nested verified body.\n"),
            root=root,
        )
        self.write(
            "intake/01-capture/deep/more/candidate.md",
            rec("candidate", status="candidate", last_verified="pending"),
            root=root,
        )
        self.write("archive/lesson/bad.md", "not a record\n", root=root)
        rc, out, err = self.check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ERROR knowledge/lessons/sub: nested folder not allowed in record tree", out)
        self.assertIn("ERROR intake/01-capture/deep: nested folder not allowed in record tree", out)
        self.assertNotIn("archive/lesson/bad.md", out)
        rc, out, err = self.route("nested", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.route("direct", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["direct"])

    def test_check_links_are_case_sensitive(self):
        root = self.fresh("case_links")
        self.put("knowledge/lessons", "beta", description="Beta", root=root)
        self.put(
            "knowledge/lessons",
            "good",
            description="Good link",
            body="See [beta](../lessons/beta.md).\n",
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 0, out + err)
        for name, target in (
            ("folder_case", "../Lessons/beta.md"),
            ("file_case", "../lessons/Beta.md"),
        ):
            with self.subTest(name=name):
                self.put(
                    "knowledge/lessons",
                    "good",
                    description="Good link",
                    body="See [beta](" + target + ").\n",
                    root=root,
                )
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                self.assertIn("broken link: path case mismatch", out)
                self.assertIn("knowledge/lessons/good.md", out)
        self.put(
            "knowledge/lessons",
            "good",
            description="Good link",
            body="See [beta](../lessons/beta.md).\n",
            root=root,
        )
        data = rec(
            "new-case",
            status="candidate",
            last_verified="pending",
            description="Wrong case link candidate",
            body="See [beta](../../knowledge/Lessons/beta.md).\n",
        )
        rc, out, err = self.capture("new-case", data, root=root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("broken link: path case mismatch", err)
        self.assertFalse((root / "intake" / "01-capture" / "new-case.md").exists())

    def test_check_duplicates_supersedes_and_links(self):
        root = self.fresh("links")
        self.put("knowledge/lessons", "dup", root=root)
        self.put("knowledge/principles", "dup", typ="principle", description="Different", root=root)
        self.put("knowledge/lessons", "d1", description="Same words here", root=root)
        self.put("knowledge/lessons", "d2", description="Same words here", root=root)
        self.put("knowledge/lessons", "gap", supersedes="missing-id", root=root)
        self.write(
            "knowledge/lessons/broken.md",
            rec(
                "broken",
                body=(
                    "Missing [a](missing.md).\n"
                    "Escape [b](../../../outside.md).\n"
                    "Absolute [c](/etc/passwd).\n"
                    "Drive [d](C:/Windows/win.ini).\n"
                    "Backslash [e](..\\outside.md).\n"
                    "Script [f](javascript:alert(1)).\n"
                ),
            ),
            root=root,
        )
        rc, out, err = self.check(root)
        self.assertEqual(rc, 1)
        for expected in (
            "duplicate id: dup",
            "duplicate description in lesson",
            "supersedes target not found: missing-id",
            "broken link",
            "link escapes project root",
            "absolute link path not allowed",
            "disallowed link scheme",
            "link must use forward slashes",
        ):
            self.assertIn(expected, out, expected)

    def test_check_secret_rejections(self):
        secrets = [
            "-----BEGIN RSA PRIVATE KEY-----",
            "AKIAABCDEFGHIJKLMNOP",
            "ghp_" + "A" * 30,
            "sk-" + "a" * 24,
            "xoxb-" + "1234567890abc",
            "password = supersecretvalue123",
            "Authorization: Bearer abcdefghijklmnop1234",
        ]
        for index, secret in enumerate(secrets):
            with self.subTest(index=index):
                root = self.fresh("secret_" + str(index))
                self.write(
                    "knowledge/lessons/leak.md",
                    rec("leak", body="value: " + secret + "\n"),
                    root=root,
                )
                rc, out, err = self.check(root)
                self.assertEqual(rc, 1)
                self.assertIn("obvious secret detected", out)
                self.assertNotIn(secret, out + err)

    def test_check_junction_rejected(self):
        if os.name != "nt":
            self.skipTest("junction test is Windows only")
        outside = self.base / "outside"
        outside.mkdir()
        self.write("leak.md", rec("leak", body="linked outside record\n"), root=outside)
        (self.root / "knowledge" / "lessons").mkdir(parents=True)
        link = self.root / "knowledge" / "lessons" / "linked"
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if proc.returncode != 0:
            self.skipTest("cannot create junction")
        try:
            rc, out, err = self.check()
            self.assertEqual(rc, 1)
            self.assertIn("link or junction not allowed", out)
            rc, out, err = self.route("linked outside record")
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out)["records"], [])
            root2 = self.fresh("junction_intake")
            outside2 = self.base / "outside2"
            outside2.mkdir()
            (root2 / "intake").mkdir()
            link2 = root2 / "intake" / "01-capture"
            proc2 = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link2), str(outside2)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.assertEqual(proc2.returncode, 0)
            try:
                data = rec("new-lesson", status="candidate", last_verified="pending")
                rc, out, err = self.capture("new-lesson", data, root=root2)
                self.assertEqual(rc, 1)
                self.assertIn("unsafe capture directory", err)
                self.assertFalse((outside2 / "new-lesson.md").exists())
            finally:
                os.rmdir(link2)
        finally:
            os.rmdir(link)


class CaptureTests(KnowledgeCase):
    def test_capture_positive_normalizes_and_checks(self):
        self.put("knowledge/lessons", "existing")
        text = rec(
            "new-lesson",
            typ="lesson",
            status="candidate",
            last_verified="pending",
            description="Captured candidate lesson",
            body="See [existing](../../knowledge/lessons/existing.md).\n",
        )
        crlf = text.replace("\n", "\r\n")
        rc, out, err = self.capture("new-lesson", crlf.encode("utf-8"))
        self.assertEqual(rc, 0, err)
        self.assertIn("captured: intake/01-capture/new-lesson.md", out)
        target = self.root / "intake" / "01-capture" / "new-lesson.md"
        self.assertEqual(target.read_bytes(), text.encode("utf-8"))
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 2 record(s) valid", out)

    def test_capture_exclusive_no_overwrite(self):
        text = rec("taken", status="candidate", last_verified="pending")
        target = self.write("intake/01-capture/taken.md", "KEEP THIS\n")
        rc, out, err = self.capture("taken", text)
        self.assertEqual(rc, 1)
        self.assertIn("already exists", err)
        self.assertEqual(target.read_text(encoding="utf-8"), "KEEP THIS\n")
        rc, out, err = self.capture("fresh-one", text.replace("id: taken", "id: fresh-one"))
        self.assertEqual(rc, 0, err)
        original = (self.root / "intake" / "01-capture" / "fresh-one.md").read_bytes()
        rc, out, err = self.capture("fresh-one", text.replace("id: taken", "id: fresh-one").replace("Description", "Changed"))
        self.assertEqual(rc, 1)
        self.assertIn("already exists", err)
        self.assertEqual((self.root / "intake" / "01-capture" / "fresh-one.md").read_bytes(), original)

    def test_capture_rejections_leave_no_file(self):
        base_text = rec("new-lesson", status="candidate", last_verified="pending")
        cases = [
            ("bad_slug", "Bad_Slug", base_text, None),
            ("traversal", "../evil", base_text, None),
            ("empty", "new-lesson", b"", "empty input"),
            ("oversize", "new-lesson", ("x" * (65 * 1024 + 10)).encode(), "size bound"),
            ("bad_utf8", "new-lesson", b"---\nid: new-lesson\n\xff\n", "valid UTF-8"),
            (
                "verified",
                "new-lesson",
                rec("new-lesson", status="verified", last_verified="2026-01-01"),
                "verified records are only allowed in knowledge",
            ),
            ("id_mismatch", "new-lesson", rec("other-lesson", status="candidate", last_verified="pending"), "does not match"),
            ("quoted", "new-lesson", base_text.replace("description: Description for new-lesson", 'description: "quoted"'), "unquoted"),
            ("control", "new-lesson", base_text + "bad \x07\n", "control characters"),
            ("broken_link", "new-lesson", base_text + "[x](missing.md)\n", "broken link"),
            ("escape_link", "new-lesson", base_text + "[x](../../../outside.md)\n", "escapes project root"),
            ("absolute_link", "new-lesson", base_text + "[x](/etc/passwd)\n", "absolute link"),
            ("secret_aws", "new-lesson", base_text + "AKIAABCDEFGHIJKLMNOP\n", "secret"),
            ("secret_key", "new-lesson", base_text + "-----BEGIN RSA PRIVATE KEY-----\n", "secret"),
            ("secret_password", "new-lesson", base_text + "password = supersecretvalue123\n", "secret"),
            ("secret_github", "new-lesson", base_text + "ghp_" + "A" * 30 + "\n", "secret"),
        ]
        for name, slug, data, expected in cases:
            with self.subTest(name=name):
                root = self.fresh("cap_" + name)
                rc, out, err = self.capture(slug, data, root=root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                if expected:
                    self.assertIn(expected, out + err, name)
                self.assertNotIn("supersecretvalue123", out + err)
                self.assertNotIn("AKIAABCDEFGHIJKLMNOP", out + err)
                capdir = root / "intake" / "01-capture"
                files = list(capdir.glob("*")) if capdir.exists() else []
                self.assertEqual(files, [], name)

    def test_capture_rejects_duplicates_and_bad_supersedes(self):
        self.put("knowledge/lessons", "existing", description="Existing words", body="Existing body.\n")
        root = self.fresh("cap_dup")
        self.put("knowledge/lessons", "existing", description="Existing words", body="Existing body.\n", root=root)
        rc, out, err = self.capture(
            "existing",
            rec("existing", status="candidate", last_verified="pending", description="Other words"),
            root=root,
        )
        self.assertEqual(rc, 1)
        self.assertIn("duplicate id: existing", err)
        rc, out, err = self.capture(
            "fresh-one",
            rec("fresh-one", status="candidate", last_verified="pending", description="Existing words"),
            root=root,
        )
        self.assertEqual(rc, 1)
        self.assertIn("duplicate description in lesson", err)
        rc, out, err = self.capture(
            "fresh-one",
            rec("fresh-one", status="candidate", last_verified="pending", supersedes="missing-id"),
            root=root,
        )
        self.assertEqual(rc, 1)
        self.assertIn("supersedes target not found: missing-id", err)
        self.assertFalse((root / "intake" / "01-capture" / "fresh-one.md").exists())

    def test_capture_concurrency_single_winner(self):
        data = rec(
            "race-lesson",
            status="candidate",
            last_verified="pending",
            description="Concurrent capture test",
            body="Race body.\n",
        ).encode("utf-8")
        script = self.root / "knowledge.py"

        def worker(_):
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(script), "capture", "race-lesson"],
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(self.base),
                timeout=30,
            )
            return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(worker, range(6)))
        codes = [r[0] for r in results]
        self.assertEqual(codes.count(0), 1, results)
        self.assertEqual(codes.count(1), 5, results)
        target = self.root / "intake" / "01-capture" / "race-lesson.md"
        self.assertEqual(target.read_bytes(), data)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)


    def test_capture_archived_supersedes_safe_only(self):
        root = self.fresh("cap_archive")
        self.write("archive/old-top.md", "not a record\n", root=root)
        self.write("archive/lesson/old-typed.md", "not a record\n", root=root)
        for slug, target in (("new-top", "old-top"), ("new-typed", "old-typed")):
            data = rec(
                slug,
                status="candidate",
                last_verified="pending",
                description="Candidate replacing " + target,
                supersedes=target,
            )
            rc, out, err = self.capture(slug, data, root=root)
            self.assertEqual(rc, 0, slug + "\n" + out + err)
            self.assertIn("captured: intake/01-capture/" + slug + ".md", out)
        rc, out, err = self.check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 2 record(s) valid", out)
        rc, out, err = self.route("old-top", root=root)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rejections = [
            ("missing", {}, "old-missing"),
            ("plural_dir", {"archive/lessons/old-plural.md": "x\n"}, "old-plural"),
            (
                "nested_shelf",
                {"knowledge/lessons/archive/old-nested.md": "x\n"},
                "old-nested",
            ),
        ]
        for name, archived, target in rejections:
            with self.subTest(name=name):
                case_root = self.fresh("cap_archive_" + name)
                for rel, content in archived.items():
                    self.write(rel, content, root=case_root)
                data = rec(
                    "new-candidate",
                    status="candidate",
                    last_verified="pending",
                    description="Candidate replacing " + target,
                    supersedes=target,
                )
                rc, out, err = self.capture("new-candidate", data, root=case_root)
                self.assertEqual(rc, 1, name + "\n" + out + err)
                self.assertIn("supersedes target not found: " + target, err)
                capdir = case_root / "intake" / "01-capture"
                files = list(capdir.glob("*")) if capdir.exists() else []
                self.assertEqual(files, [], name)

    def test_capture_archived_supersedes_rejects_linked_archive(self):
        if os.name != "nt":
            self.skipTest("junction test is Windows only")
        outside = self.base / "cap_archive_outside"
        outside.mkdir()
        self.write("old-link.md", "not a record\n", root=outside)
        root = self.fresh("cap_archive_link")
        (root / "archive").mkdir()
        link = root / "archive" / "lesson"
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if proc.returncode != 0:
            self.skipTest("cannot create junction")
        try:
            data = rec(
                "new-candidate",
                status="candidate",
                last_verified="pending",
                description="Candidate replacing linked archive",
                supersedes="old-link",
            )
            rc, out, err = self.capture("new-candidate", data, root=root)
            self.assertEqual(rc, 1, out + err)
            self.assertIn("supersedes target not found: old-link", err)
            self.assertFalse((root / "intake" / "01-capture" / "new-candidate.md").exists())
            self.assertNotIn("cap_archive_outside", err)
        finally:
            os.rmdir(link)

    def test_capture_cross_slug_duplicate_race_single_winner(self):
        slug_names = ["cross-" + str(i) for i in range(6)]
        script = self.root / "knowledge.py"
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}

        def worker(slug):
            data = rec(
                slug,
                status="candidate",
                last_verified="pending",
                description="Concurrent duplicate description",
                body="Race body for " + slug + ".\n",
            ).encode("utf-8")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(script), "capture", slug],
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(self.base),
                env=env,
                timeout=30,
            )
            return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(worker, slug_names))
        codes = [r[0] for r in results]
        self.assertEqual(codes.count(0), 1, results)
        self.assertEqual(codes.count(1), 5, results)
        for code, out, err in results:
            if code == 1:
                self.assertTrue(
                    "duplicate description" in err or "already exists" in err,
                    err,
                )
        capdir = self.root / "intake" / "01-capture"
        files = sorted(p.name for p in capdir.iterdir())
        self.assertEqual(len(files), 1, files)
        self.assertTrue(files[0].endswith(".md"), files)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)

    def test_capture_preserves_unrelated_stale_temp_and_ignores_partial(self):
        stale = self.write(
            "intake/01-capture/.agency-capture-999-dead.tmp",
            "---\npartial invalid candidate",
        )
        sentinel = self.write(
            "intake/01-capture/.agency-capture-other.tmp",
            "SENTINEL PRE-EXISTING DATA",
        )
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 0 record(s) valid", out)
        data = rec(
            "fresh-after-crash",
            status="candidate",
            last_verified="pending",
            description="Fresh after stale temp",
        )
        rc, out, err = self.capture("fresh-after-crash", data)
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(stale.exists())
        self.assertEqual(stale.read_bytes(), b"---\npartial invalid candidate")
        self.assertTrue(sentinel.exists())
        self.assertEqual(sentinel.read_bytes(), b"SENTINEL PRE-EXISTING DATA")
        rc, out, err = self.capture("fresh-after-crash", data)
        self.assertEqual(rc, 1)
        self.assertTrue(stale.exists())
        self.assertEqual(stale.read_bytes(), b"---\npartial invalid candidate")
        self.assertEqual(sentinel.read_bytes(), b"SENTINEL PRE-EXISTING DATA")
        remaining = sorted(p.name for p in stale.parent.iterdir())
        self.assertEqual(
            remaining,
            [".agency-capture-999-dead.tmp", ".agency-capture-other.tmp", "fresh-after-crash.md"],
        )

    def test_capture_normal_run_leaves_only_destination(self):
        data = rec(
            "clean-run",
            status="candidate",
            last_verified="pending",
            description="Normal cleanup run",
        )
        rc, out, err = self.capture("clean-run", data)
        self.assertEqual(rc, 0, out + err)
        capdir = self.root / "intake" / "01-capture"
        self.assertEqual(sorted(p.name for p in capdir.iterdir()), ["clean-run.md"])

    def test_capture_temp_creation_collision_preserves_existing_file(self):
        import contextlib
        import importlib.util
        import io
        from unittest import mock

        data = rec(
            "collision-case",
            status="candidate",
            last_verified="pending",
            description="Collision case capture",
        )
        capdir = self.root / "intake" / "01-capture"
        capdir.mkdir(parents=True, exist_ok=True)
        colliding = capdir / (".agency-capture-" + str(os.getpid()) + "-" + "0" * 12 + ".tmp")
        colliding.write_bytes(b"COLLISION SENTINEL")
        spec = importlib.util.spec_from_file_location("knowledge_collision_test", self.knowledge)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fake_stdin = type("FakeStdin", (), {"buffer": io.BytesIO(data.encode("utf-8"))})()
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with mock.patch.object(module.os, "urandom", return_value=b"\x00" * 6), \
                mock.patch.object(sys, "stdin", fake_stdin), \
                contextlib.redirect_stdout(out_buf), \
                contextlib.redirect_stderr(err_buf):
            rc = module.cmd_capture("collision-case")
        self.assertEqual(rc, 1)
        self.assertIn("cannot create capture file safely", err_buf.getvalue())
        self.assertTrue(colliding.exists())
        self.assertEqual(colliding.read_bytes(), b"COLLISION SENTINEL")
        self.assertFalse((capdir / "collision-case.md").exists())


class PromoteTests(KnowledgeCase):
    def capture_candidate(self, idv, **kwargs):
        kwargs.setdefault("status", "candidate")
        kwargs.setdefault("last_verified", "pending")
        text = rec(idv, **kwargs)
        rc, out, err = self.capture(idv, text)
        self.assertEqual(rc, 0, err)
        self.assertIn("captured: intake/01-capture/" + idv + ".md", out)
        return text

    def test_promote_candidate_verified_recall_and_double_promote(self):
        self.capture_candidate(
            "promote-me",
            description="Promote me cache rule",
            body="Promote me body.\n",
        )
        rc, out, err = self.route("promote-me")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        rc, out, err = self.run_knowledge(["promote"])
        self.assertEqual(rc, 2, out + err)
        rc, out, err = self.promote("promote-me")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("promoted: knowledge/lessons/promote-me.md", out)
        self.assertFalse((self.root / "intake" / "01-capture" / "promote-me.md").exists())
        dest = self.root / "knowledge" / "lessons" / "promote-me.md"
        self.assertTrue(dest.is_file())
        promoted = dest.read_text(encoding="utf-8")
        self.assertIn("status: verified\n", promoted)
        self.assertNotIn("last_verified: pending", promoted)
        self.assertIn("source: projects/demo/source.md\n", promoted)
        self.assertIn("provenance: captured from projects/demo/source.md\n", promoted)
        rc, out, err = self.route("promote-me")
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertEqual([r["id"] for r in payload["records"]], ["promote-me"])
        self.assertEqual(payload["records"][0]["status"], "verified")
        self.assertEqual(payload["records"][0]["path"], "knowledge/lessons/promote-me.md")
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        before = dest.read_bytes()
        rc, out, err = self.promote("promote-me")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("not found", err)
        self.assertEqual(dest.read_bytes(), before)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)

    def test_promote_missing_id_clean(self):
        rc, out, err = self.promote("no-such-record")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("not found", err)
        self.assertIn("no-such-record", err)
        rc, out, err = self.promote("Bad_Id")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)

    def test_promote_incomplete_envelope_names_missing_field(self):
        text = rec("incomplete-one", status="candidate", last_verified="pending")
        text = text.replace("source: projects/demo/source.md\n", "")
        self.write("intake/01-capture/incomplete-one.md", text)
        rc, out, err = self.promote("incomplete-one")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("missing frontmatter field: source", err)
        self.assertTrue((self.root / "intake" / "01-capture" / "incomplete-one.md").is_file())
        self.assertFalse((self.root / "knowledge" / "lessons" / "incomplete-one.md").exists())

    def test_promote_supersedes_missing_target_clean(self):
        text = rec(
            "orphan-next",
            status="candidate",
            last_verified="pending",
            supersedes="no-such-record",
            description="Candidate with missing target",
        )
        self.write("intake/01-capture/orphan-next.md", text)
        rc, out, err = self.promote("orphan-next")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("supersedes target not found: no-such-record", err)
        self.assertTrue((self.root / "intake" / "01-capture" / "orphan-next.md").is_file())
        self.assertFalse((self.root / "knowledge" / "lessons" / "orphan-next.md").exists())

    def test_promote_superseding_archives_target_and_recall_successor_only(self):
        self.capture_candidate(
            "promote-rec1",
            description="Shared cache rule version one",
            body="Version one body.\n",
        )
        rc, out, err = self.promote("promote-rec1")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.route("promote-rec1")
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["promote-rec1"])
        self.capture_candidate(
            "promote-rec2",
            supersedes="promote-rec1",
            description="Shared cache rule version two",
            body="Version two body.\n",
        )
        rc, out, err = self.route("shared cache rule")
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["promote-rec1"])
        rc, out, err = self.promote("promote-rec2")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("promoted: knowledge/lessons/promote-rec2.md", out)
        self.assertFalse((self.root / "knowledge" / "lessons" / "promote-rec1.md").exists())
        archived = self.root / "archive" / "lesson" / "promote-rec1.md"
        self.assertTrue(archived.is_file())
        self.assertIn("status: verified\n", archived.read_text(encoding="utf-8"))
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        rc, out, err = self.route("promote-rec1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["records"], [])
        rc, out, err = self.route("promote-rec2")
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["promote-rec2"])
        rc, out, err = self.route("shared cache rule")
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["promote-rec2"])
        self.capture_candidate(
            "promote-rec3",
            supersedes="promote-rec1",
            description="Shared cache rule version three",
            body="Version three body.\n",
        )
        rc, out, err = self.promote("promote-rec3")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("already superseded", err)
        self.assertTrue((self.root / "intake" / "01-capture" / "promote-rec3.md").is_file())
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 2 record(s) valid", out)

    def test_promote_supersedes_archived_target(self):
        self.write("archive/lesson/old-arch.md", "not a record\n")
        self.capture_candidate(
            "new-over-archived",
            supersedes="old-arch",
            description="Replacement over archived target",
            body="Replacement body.\n",
        )
        rc, out, err = self.promote("new-over-archived")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.check()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 1 record(s) valid", out)
        rc, out, err = self.route("new-over-archived")
        self.assertEqual([r["id"] for r in json.loads(out)["records"]], ["new-over-archived"])


class RelocationTests(KnowledgeCase):
    def test_relocation_and_spaces(self):
        self.put("knowledge/lessons", "relocated", body="Relocated verified body.\n")
        other = self.base / "relocated root with spaces"
        shutil.copytree(self.root, other)
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        before = snapshot(self.root)
        rc, out, err = self.route("relocated", root=other, cwd=elsewhere)
        self.assertEqual(rc, 0, err)
        payload = json.loads(out)
        self.assertEqual([r["id"] for r in payload["records"]], ["relocated"])
        self.assertEqual(payload["records"][0]["path"], "knowledge/lessons/relocated.md")
        self.assertNotIn(str(other), out)
        self.assertNotIn(str(self.root), out)
        rc, out, err = self.check(other)
        self.assertEqual(rc, 0, out + err)
        data = rec("moved-capture", status="candidate", last_verified="pending")
        rc, out, err = self.capture("moved-capture", data, root=other)
        self.assertEqual(rc, 0, err)
        self.assertTrue((other / "intake" / "01-capture" / "moved-capture.md").is_file())
        self.assertFalse((self.root / "intake").exists())
        self.assertEqual(before, snapshot(self.root))


if __name__ == "__main__":
    unittest.main(verbosity=2)
