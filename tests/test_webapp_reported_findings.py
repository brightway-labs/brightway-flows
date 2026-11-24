"""`/reported/`: a consumer's own register of findings, shown when one is given.

What is pinned:

- **Nothing without a register.**  This repository ships none, so an
  application started without one has no such pages and no link to them.
- **A register that contradicts itself raises** -- a misspelled key, evidence
  that is neither a link nor a snapshot, a snapshot nobody listed, an
  identifier two registers share.  A half-read register would show a finding
  without the evidence it rests on.
- **A snapshot is shown only while it has the digest it was cited with.**
- **What this list says about a finding is read from `expectations/`**, by the
  file the register names; a register cannot state the status itself.
"""

import hashlib
import tempfile
import unittest
from pathlib import Path

import orjson
from pydantic import ValidationError

from brightway_flows.webapps.app import create_app
from brightway_flows.webapps.app.queries import reported_findings as reported_queries

SNAPSHOT = b'{\n  "list_a_name": "Examplium ion",\n  "list_b_name": "Examplium(2+)"\n}\n'


def _register(**overrides):
    finding = {
        "id": "examplium-ion",
        "title": "List A's Examplium ion is published beside List B's Examplium(2+)",
        "summary": "Three List A rows named Examplium ion reach a minted flow.",
        "detail": "Measured on a test release: 3 rows, in air and water.",
        "sources": ["List A", "List B"],
        "reported_by": "a consumer",
        "reported_on": "2026-11-05",
        "disposition": "Ours to fix; one more example for #9999.",
        "issues": [9999],
        "expectations": ["0001-example-names"],
        "evidence": [
            {"label": "The three rows", "snapshot": "examplium-ion"},
            {"label": "Upstream issue", "url": "https://example.org/issues/9999"},
        ],
    } | overrides.pop("finding", {})
    return {
        "schema_version": 1,
        "title": "A consumer's findings",
        "findings": [finding],
        "snapshots": [{
            "id": "examplium-ion",
            "title": "List A Examplium ion rows",
            "filename": "examplium-ion.json",
            "sha256": hashlib.sha256(SNAPSHOT).hexdigest(),
            "measured_on": "release 1.1.0",
        }],
    } | overrides


class RegisterTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.directory = Path(self._tmp.name)
        (self.directory / "sources").mkdir()
        (self.directory / "sources" / "examplium-ion.json").write_bytes(SNAPSHOT)
        (self.directory / "expectations").mkdir()
        (self.directory / "expectations" / "0001-example-names.json").write_bytes(
            orjson.dumps({"schema_version": 1, "description": "Example.", "expectations": [{
                "id": "example", "issue": 9999, "title": "The Examplium ion rows land",
                "subject": {"kind": "source_row", "list": "list-a", "name": "Examplium ion"},
                "expect": {"outcome": "matched"},
            }]})
        )
        self.path = self.write(_register())

    def write(self, register, name="register.json"):
        path = self.directory / name
        path.write_bytes(orjson.dumps(register))
        return path

    def client(self, *registers):
        app = create_app(self.directory / "missing.sqlite3",
                         expectations_path=self.directory / "expectations",
                         register_paths=registers)
        app.config["TESTING"] = True
        return app.test_client()


class LoadingTestCase(RegisterTestCase):
    def test_a_register_loads_as_records(self):
        registers = reported_queries.load_registers((self.path,))
        _, finding = registers.finding("examplium-ion")
        self.assertEqual(finding.issues, (9999,))
        self.assertTrue(finding.raised)
        self.assertEqual(registers.citing("0001-example-names"), [finding])

    def test_the_example_register_loads_and_its_finding_renders(self):
        # The register `docs/operating/review-app.md` points to, as a reader
        # would start the application with it.
        example = Path(__file__).parent / "fixtures" / "reported-findings" / "register.json"
        registers = reported_queries.load_registers((example,))
        self.assertEqual([f.id for _, f in registers.findings], ["examplium-ion"])
        body = self.client(example).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("Examplium ion", body)
        self.assertEqual(self.client(example).get("/reported/evidence/examplium-ion").status_code, 200)

    def test_a_register_lists_its_findings_under_findings_only(self):
        # The format is new; no earlier name of the key is read.
        for old in ("entries", "cases"):
            register = _register()
            register[old] = register.pop("findings")
            with self.subTest(key=old), self.assertRaises(ValidationError):
                reported_queries.load_registers((self.write(register),))

    def test_a_misspelled_key_is_an_error(self):
        with self.assertRaises(ValidationError):
            reported_queries.load_registers((self.write(_register(finding={"sumary": "x"})),))

    def test_another_schema_version_is_refused(self):
        with self.assertRaises(reported_queries.RegisterError):
            reported_queries.load_registers((self.write(_register(schema_version=2)),))

    def test_an_entry_needs_evidence(self):
        with self.assertRaises(reported_queries.RegisterError):
            reported_queries.load_registers((self.write(_register(finding={"evidence": []})),))

    def test_evidence_is_a_link_or_a_snapshot_and_not_both(self):
        for evidence in ({"label": "neither"},
                         {"label": "both", "url": "https://example.org/", "snapshot": "examplium-ion"}):
            with self.subTest(evidence=evidence), self.assertRaises(reported_queries.RegisterError):
                reported_queries.load_registers(
                    (self.write(_register(finding={"evidence": [evidence]})),))

    def test_a_cited_snapshot_has_to_be_listed(self):
        with self.assertRaises(reported_queries.RegisterError):
            reported_queries.load_registers((self.write(_register(
                finding={"evidence": [{"label": "gone", "snapshot": "not-listed"}]})),))

    def test_a_link_is_https(self):
        with self.assertRaises(ValidationError):
            reported_queries.load_registers((self.write(_register(
                finding={"evidence": [{"label": "x", "url": "javascript:alert(1)"}]})),))

    def test_a_snapshot_cannot_name_a_file_outside_its_directory(self):
        register = _register()
        register["snapshots"][0]["filename"] = "../register.json"
        with self.assertRaises(ValidationError):
            reported_queries.load_registers((self.write(register),))

    def test_two_registers_cannot_share_an_identifier(self):
        second = self.write(_register(), "second.json")
        with self.assertRaises(reported_queries.RegisterError):
            reported_queries.load_registers((self.path, second))


class PagesTestCase(RegisterTestCase):
    def test_without_a_register_there_are_no_such_pages(self):
        client = self.client()
        self.assertEqual(client.get("/reported/").status_code, 404)
        self.assertEqual(client.get("/reported/examplium-ion").status_code, 404)
        self.assertNotIn("/reported/", client.get("/expectations/").get_data(as_text=True))

    def test_with_one_the_index_links_to_them(self):
        client = self.client(self.path)
        self.assertIn('href="/reported/"', client.get("/expectations/").get_data(as_text=True))
        body = client.get("/reported/").get_data(as_text=True)
        self.assertIn("A consumer&#39;s findings", body)
        self.assertIn('href="/reported/examplium-ion"', body)
        self.assertIn("Ours to fix", body)

    def test_search_narrows_the_register(self):
        body = self.client(self.path).get("/reported/?q=zinc").get_data(as_text=True)
        self.assertNotIn('href="/reported/examplium-ion"', body)

    def test_an_entry_reads_its_expectation_from_the_expectations_file(self):
        body = self.client(self.path).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn('href="/expectations/0001-example-names"', body)
        self.assertIn(">unrecorded<", body)
        self.assertIn("/issues/9999", body)
        self.assertIn('href="/reported/evidence/examplium-ion"', body)

    def test_a_file_the_checkout_lacks_is_named_and_not_linked(self):
        path = self.write(_register(finding={"expectations": ["0999-not-here"]}))
        body = self.client(path).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("expectations/0999-not-here.json", body)
        self.assertNotIn('href="/expectations/0999-not-here"', body)

    def test_an_expectations_file_links_back_to_its_finding(self):
        body = self.client(self.path).get("/expectations/0001-example-names").get_data(as_text=True)
        self.assertIn('href="/reported/examplium-ion"', body)

    def test_a_snapshot_is_shown_with_its_line_numbers(self):
        body = self.client(self.path).get("/reported/evidence/examplium-ion").get_data(as_text=True)
        self.assertIn("Examplium ion", body)
        self.assertIn('id="L2"', body)

    def test_a_snapshot_downloads_as_text(self):
        response = self.client(self.path).get("/reported/evidence/examplium-ion?download=1")
        self.assertEqual(response.data, SNAPSHOT)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_a_changed_snapshot_is_refused(self):
        (self.directory / "sources" / "examplium-ion.json").write_bytes(SNAPSHOT + b" ")
        client = self.client(self.path)
        for address in ("/reported/evidence/examplium-ion",
                        "/reported/evidence/examplium-ion?download=1"):
            with self.subTest(address=address):
                response = client.get(address)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn(b"Examplium ion", response.data)

    def test_a_withdrawn_entry_stays_with_its_reason_and_history(self):
        path = self.write(_register(finding={
            "withdrawn": "The rows were ours: the release already has Examplium(2+).",
            "history": [
                {"on": "2026-11-05", "what": "Reported", "by": "a consumer"},
                {"on": "2026-11-08", "what": "Withdrawn after re-measuring"},
            ],
        }))
        client = self.client(path)
        self.assertIn(">withdrawn<", client.get("/reported/").get_data(as_text=True))
        body = client.get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("The rows were ours", body)
        # Newest first: what a reader needs is where the finding stands now.
        self.assertLess(body.index("2026-11-08</dt>"), body.index("2026-11-05</dt>"))

    def test_an_unrecorded_reporter_is_said_to_be_unrecorded(self):
        path = self.write(_register(finding={"reported_by": None}))
        body = self.client(path).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("by whom was not recorded", body)

    def test_evidence_needed_is_listed_and_filters_the_register(self):
        path = self.write(_register(finding={"evidence_needed": ["attribution", "review"]}))
        client = self.client(path)
        body = client.get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("Who made the mapping, and who checked it?", body)
        self.assertIn('href="/reported/examplium-ion"',
                      client.get("/reported/?needs=review").get_data(as_text=True))
        self.assertNotIn('href="/reported/examplium-ion"',
                         client.get("/reported/?needs=scope").get_data(as_text=True))

    def test_no_gap_listed_is_not_called_complete(self):
        body = self.client(self.path).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn("nobody has", body)

    def test_an_invented_gap_is_an_error(self):
        with self.assertRaises(ValidationError):
            reported_queries.load_registers(
                (self.write(_register(finding={"evidence_needed": ["vibes"]})),))

    def test_a_findings_page_lists_the_entries_that_name_it(self):
        docs = self.directory / "docs"
        (docs / "findings").mkdir(parents=True)
        (docs / "index.md").write_text("# Docs\n")
        (docs / "findings" / "units.md").write_text("# Units\n\nA kilogram of ore.\n")
        path = self.write(_register(finding={"kinds": ["findings/units"]}))
        for registers, expected in (((path,), True), ((), False)):
            app = create_app(self.directory / "missing.sqlite3", docs_path=docs,
                             expectations_path=self.directory / "expectations",
                             register_paths=registers)
            body = app.test_client().get("/docs/findings/units").get_data(as_text=True)
            with self.subTest(registers=bool(registers)):
                self.assertEqual('href="/reported/examplium-ion"' in body, expected)
        body = self.client(path).get("/reported/examplium-ion").get_data(as_text=True)
        self.assertIn('href="/docs/findings/units"', body)

    def test_an_unknown_snapshot_is_not_found(self):
        self.assertEqual(
            self.client(self.path).get("/reported/evidence/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()
