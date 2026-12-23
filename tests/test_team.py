"""Use unittest discovery with PYTHONPATH=python. PostgreSQL is opt-in and temporary."""

import json
import os
import runpy
import sqlite3
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from bridge import document, populate, read_all, restore, roundtrip, setup, transfer
from files import exercise
from fjell_types import Invalid, Item, Key
from team import directory, fixture, match_view, records, registration, run, team

START = records("team")
DEMO = fixture("demo")
MOVE = DEMO["changes"][1]
NEW = registration("summit", 4)
OLD = registration("harbor", 0)


def moved():
    return [Item(r) for r in team({"changes": [MOVE]})["items"]]


def by_key(rows):
    return {r.key: r for r in rows}


def parts():
    start, after = by_key(START), by_key(moved())
    return start[OLD], after[OLD], after[NEW]


class Team(unittest.TestCase):
    def test_number_is_scoped_and_typed(self):
        self.assertNotEqual(OLD, registration("summit", 0))
        self.assertNotEqual(OLD, OLD.parent().child("registration", "0"))
        self.assertEqual(OLD.token(), '["registration",0,["season","2026"],["team","harbor"]]')
        self.assertEqual(by_key(START)[OLD].reference("player"), Key("player", "p7"))

    def test_transfer_and_retry(self):
        result = run(DEMO)
        self.assertEqual(result["revision"], 2)
        self.assertEqual(
            [r["code"] for r in result["results"]],
            ["taken", "transferred", "stale", "renumbered"],
        )
        self.assertEqual(result["match"], match_view(START, True))
        rows = by_key([Item(i) for i in result["items"]])
        self.assertEqual(rows[OLD].to_dict()["end"], rows[NEW].to_dict()["start"])
        self.assertEqual(rows[NEW].to_dict()["shirt"], 11)
        self.assertEqual(rows[NEW].reference("player"), rows[OLD].reference("player"))

    def test_failure_leaves_every_item_in_place(self):
        changes = [
            (dict(MOVE, shirt=7), "taken"),
            (dict(MOVE, revision=1), "stale"),
            (dict(MOVE, player="p99"), "absent"),
            (dict(MOVE, to="harbor", shirt=7), "unchanged"),
        ]
        changes += [
            (bad, "invalid")
            for bad in [
                None,
                True,
                {},
                dict(MOVE, shirt=False),
                dict(MOVE, shirt="7"),
                dict(MOVE, shirt=0),
                dict(MOVE, shirt=100),
                dict(MOVE, to="other"),
                dict(MOVE, player=""),
                dict(MOVE, admin=True),
                dict(MOVE, revision=False),
            ]
        ]
        for change, code in changes:
            out = team({"changes": [change]})
            self.assertEqual(out["results"], [{"code": code}])
            self.assertEqual(out["items"], fixture("team-items"))
            self.assertEqual(out["revision"], 0)
        with self.assertRaises(Invalid):
            team({"changes": [MOVE] * 33})

    def test_return_uses_fresh_registration(self):
        result = team({"changes": [MOVE, dict(MOVE, to="harbor", shirt=7, revision=1)]})
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["results"][-1]["to"], registration("harbor", 4).to_dict())
        self.assertEqual(result["match"], match_view(START, True))
        roundtrip([Item(r) for r in result["items"]])

    def test_selection_checks_visibility_on_references(self):
        self.assertNotIn("Solberg", json.dumps(match_view(START, False)))
        self.assertIsNone(run({"task": "ledger", "owner": False}))
        self.assertNotIn("Books", json.dumps(run({"task": "ledger", "directory": False})))
        self.assertIn("North Pier Books", json.dumps(run({"task": "ledger"})))
        self.assertEqual(directory()["membership"]["loc"], [{"kt": "team", "lk": "team-9"}])

    def test_persistence(self):
        self.assertEqual(
            exercise(),
            {"key": OLD.to_dict(), "duplicate": "rejected", "shirt": 8, "removed": True},
        )
        result = run({"task": "copy"})
        self.assertTrue(result["created"])
        self.assertFalse(result["retry"])
        self.assertEqual(result["key"], run({"task": "entry"}))
        current = run({"task": "edit"})
        self.assertEqual(current["category"], "reference")
        self.assertEqual(current["amountMinor"], -1250)


class Commands(unittest.TestCase):
    def command(self, name, *args, data=""):
        output = StringIO()
        with (
            patch.object(sys, "argv", [name, *args]),
            patch.object(sys, "stdin", StringIO(data)),
            redirect_stdout(output),
        ):
            runpy.run_path(
                str(Path(__file__).resolve().parents[1] / "python" / name), run_name="__main__"
            )
        return json.loads(output.getvalue())

    def test_cli(self):
        self.assertEqual(self.command("cli.py"), run(DEMO))
        self.assertEqual(
            self.command("cli.py", "--json", data='{"task":"address"}')["role"], "manager"
        )
        self.assertEqual(self.command("cli.py", "key"), OLD.to_dict())
        self.assertEqual(self.command("cli.py", "files")["duplicate"], "rejected")
        self.assertTrue(self.command("cli.py", "entry")["pk"] == 0)
        with self.assertRaisesRegex(ValueError, "unknown task"):
            self.command("cli.py", "bogus")
        with self.assertRaises(ValueError):
            self.command("cli.py", "--json", data='{"task":"entry","task":"edit"}')

    def test_bridge_document_export(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "team-items.json"
            source.write_text(json.dumps(run(DEMO)["items"]))
            saved = source.read_bytes()
            self.assertEqual(self.command("bridge.py", str(source)), self.command("bridge.py"))
            self.assertEqual(source.read_bytes(), saved)


class Persistence(unittest.TestCase):
    def test_full_restore_and_wrong_parent(self):
        rows = moved()
        doc = roundtrip(rows)
        self.assertEqual(by_key(restore(doc)), by_key(rows))
        teams = [n for n in doc["roots"] if n["item"]["key"]["kt"] == "team"]
        member = teams[0]["children"][0]["children"].pop()
        teams[1]["children"][0]["children"].append(member)
        with self.assertRaisesRegex(Invalid, "owner mismatch"):
            restore(doc)
        with self.assertRaisesRegex(Invalid, "duplicate"):
            restore(document(rows + [rows[0]]))

    def test_ineligible_and_malformed(self):
        old = by_key(START)[OLD]
        bad = [
            old.with_fields(start="2026-06-14T14:00:00.001Z"),
            old.with_fields(end="2026-06-14T14:00:00.000Z"),
            old.with_fields(extra="must not vanish"),
            old.with_fields(shirt=0),
            old.with_fields(shirt=1),
        ]
        for name in ["owner", "type", "order", "orphan"]:
            record = old.to_dict()
            if name == "owner":
                record["key"]["loc"][1]["lk"] = "ghost"
            if name == "type":
                record["key"]["pk"] = "0"
            if name == "order":
                record["key"]["loc"].reverse()
            if name == "orphan":
                record["refs"]["player"]["key"]["pk"] = "nobody"
            bad.append(Item(record))
        for row in bad:
            with self.assertRaises((Invalid, sqlite3.IntegrityError)):
                roundtrip([row if i == old else i for i in START])
        with self.assertRaisesRegex(Invalid, "overlapping"):
            roundtrip(
                moved()
                + [
                    Item(
                        {
                            **old.to_dict(),
                            "key": registration("summit", 5).to_dict(),
                            "end": "2026-06-19T00:00:00.000Z",
                        }
                    )
                ]
            )
        appearance = next(r for r in START if r.key.kt == "appearance")
        other = Item(
            {
                **by_key(START)[Key("team", "summit")].to_dict(),
                "key": Key("team", "third").to_dict(),
            }
        )
        items = deepcopy(fixture("team-items"))
        next(i for i in items if i["key"]["kt"] == "match")["refs"]["home"]["key"]["pk"] = (
            "third"
        )
        with self.assertRaisesRegex(Invalid, "ineligible"):
            roundtrip([Item(r) for r in items] + [other])
        self.assertEqual(appearance.key.parent(), Key("match", "m42"))

    def test_two_writers_in_sqlite(self):
        barrier = Barrier(2)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "cup.db"
            conn = sqlite3.connect(path)
            try:
                with conn:
                    setup(conn)
                    populate(conn, START)

                def worker():
                    db = sqlite3.connect(path)
                    try:
                        db.execute("PRAGMA foreign_keys = ON")
                        change = parts()
                        barrier.wait(timeout=15)
                        with db:
                            transfer(db, 0, *change)
                        return "committed"
                    except Invalid as e:
                        return str(e)
                    finally:
                        db.close()

                with ThreadPoolExecutor(2) as pool:
                    statuses = [pool.submit(worker) for _ in range(2)]
                    self.assertEqual(
                        sorted(s.result() for s in statuses), ["committed", "stale revision"]
                    )
                self.assertEqual(by_key(read_all(conn)), by_key(moved()))
            finally:
                conn.close()

    @unittest.skipUnless(os.getenv("FJELL_TEAM_TEST_DSN"), "set DSN for isolated PostgreSQL")
    def test_postgres(self):
        import psycopg

        old, closed, new = parts()
        with psycopg.connect(os.environ["FJELL_TEAM_TEST_DSN"]) as db:
            setup(db, temporary=True)
            original = populate(db, START)
            with self.assertRaises(psycopg.errors.UniqueViolation), db.transaction():
                transfer(db, 0, old, closed, new.with_fields(shirt=7))
            self.assertEqual(read_all(db), original)
            self.assertEqual(db.execute("SELECT revision FROM cup_revision").fetchone(), (0,))
            with self.assertRaises(psycopg.errors.ForeignKeyViolation), db.transaction():
                db.execute("DELETE FROM registrations WHERE team_id='harbor' AND reg_no=0")
            with db.transaction():
                transfer(db, 0, old, closed, new)
            with self.assertRaisesRegex(Invalid, "stale revision"), db.transaction():
                transfer(db, 0, old, closed, new)
            after = read_all(db)
            self.assertEqual(by_key(after), by_key(moved()))
            self.assertEqual(match_view(original, True), match_view(after, True))
            self.assertEqual(by_key(restore(roundtrip(after))), by_key(after))
            db.rollback()
