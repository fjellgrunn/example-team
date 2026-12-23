"""A lossless, domain-specific mapper. Tables and a nested document share typed keys."""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from fjell_types import Item, Key, check, loads
from team import HERE, fixture, match_view, team

TABLES = {
    "team": "teams",
    "player": "players",
    "season": "seasons",
    "registration": "registrations",
    "match": "matches",
    "appearance": "appearances",
}


def setup(db, *, temporary: bool = False) -> None:
    ddl = (HERE / "schema.sql").read_text()
    if temporary:
        # All PostgreSQL operations stay in the session's private temporary namespace.
        db.execute("SET LOCAL search_path = pg_temp")
        ddl = ddl.replace("CREATE TABLE ", "CREATE TEMP TABLE ")
    else:
        db.execute("PRAGMA foreign_keys = ON")
    for statement in ddl.split(";"):
        if statement.strip():
            db.execute(statement)


def marker(db) -> str:
    return "?" if isinstance(db, sqlite3.Connection) else "%s"


def stamp(text: str) -> str:
    dt = datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ")
    check(dt.isoformat(timespec="milliseconds") + "Z" == text, "expected UTC milliseconds")
    return text


def row(item: Item) -> tuple[Any, ...]:
    """Map a complete Item into normalized columns. No partial graph nodes."""
    key, data = item.key, item.to_dict()
    local = key.kt in {"registration", "appearance"}
    check(
        (type(key.pk) is int and 0 <= key.pk <= 2_147_483_647)
        if local
        else isinstance(key.pk, str),
        "invalid domain id",
    )
    check(all(isinstance(part.lk, str) for part in key.loc), "invalid parent id")
    for name in ("shirt", "goals"):
        if name in data:
            check(type(data[name]) is int and data[name] <= 2_147_483_647, "expected integer")
    if key.kt in {"player", "team"}:
        return key.pk, data["name"]
    if key.kt == "season":
        return key.loc[0].lk, key.pk, data["division"]
    if key.kt == "match":
        return (
            key.pk,
            stamp(data["kickoff"]),
            data["refs"]["home"]["key"]["pk"],
            data["refs"]["away"]["key"]["pk"],
        )
    if key.kt == "registration":
        return (
            key.loc[1].lk,
            key.loc[0].lk,
            key.pk,
            data["refs"]["player"]["key"]["pk"],
            data["shirt"],
            data["position"],
            stamp(data["start"]),
            stamp(data["end"]) if data["end"] is not None else None,
        )
    if key.kt == "appearance":
        signed = item.reference("registration")
        if signed is not None:
            return (
                key.loc[0].lk,
                key.pk,
                signed.loc[1].lk,
                signed.loc[0].lk,
                signed.pk,
                data["shirt"],
                data["goals"],
            )
    raise ValueError("unexpected Item")


def unpack(kind: str, values: tuple[Any, ...]) -> Item:
    fields = {"events": json.loads(values[-1])}
    if kind in {"player", "team"}:
        key = Key(kind, values[0])
        fields.update(name=values[1])
    elif kind == "season":
        key = Key("team", values[0]).child(kind, values[1])
        fields.update(division=values[2])
    elif kind == "registration":
        team_id, season, number, player, shirt, position, start, end, _ = values
        key = Key("team", team_id).child("season", season).child(kind, number)
        fields.update(
            shirt=shirt,
            position=position,
            start=start,
            end=end,
            refs={"player": {"key": Key("player", player).to_dict()}},
        )
    elif kind == "match":
        game, kickoff, home, away, _ = values
        key = Key(kind, game)
        fields.update(
            kickoff=kickoff,
            refs={
                "home": {"key": Key("team", home).to_dict()},
                "away": {"key": Key("team", away).to_dict()},
            },
        )
    elif kind == "appearance":
        game, number, club, season, local, shirt, goals, _ = values
        key = Key("match", game).child(kind, number)
        reg = Key("team", club).child("season", season).child("registration", local)
        fields.update(shirt=shirt, goals=goals, refs={"registration": {"key": reg.to_dict()}})
    else:
        raise ValueError("unknown table")
    return Item({"key": key.to_dict(), **fields})


def insert(db, item: Item) -> None:
    table = TABLES[item.key.kt]
    values = (*row(item), json.dumps(item.to_dict()["events"]))
    check(unpack(item.key.kt, values) == item, "unmapped field or invalid coordinates")
    params = ", ".join([marker(db)] * len(values))
    db.execute(f"INSERT INTO {table} VALUES ({params})", values)


def read_all(db) -> list[Item]:
    # One query per kind, including inactive registrations and retained matches.
    rows = []
    for kind, table in TABLES.items():
        rows += [unpack(kind, record) for record in db.execute(f"SELECT * FROM {table}")]
    return sorted(rows, key=lambda i: i.key.token())


def validate_history(db) -> None:
    overlap = db.execute("""SELECT 1 FROM registrations a JOIN registrations b
       ON a.player_id = b.player_id AND a.season_id = b.season_id
       AND (a.team_id <> b.team_id OR a.reg_no <> b.reg_no)
       AND (a.ends_at IS NULL OR b.starts_at < a.ends_at)
       AND (b.ends_at IS NULL OR a.starts_at < b.ends_at) LIMIT 1""").fetchone()
    check(not overlap, "overlapping registrations")
    invalid = db.execute("""SELECT 1 FROM appearances a
       JOIN matches m ON m.id = a.match_id
       JOIN registrations r USING (team_id, season_id, reg_no)
       WHERE r.team_id NOT IN (m.home_id, m.away_id)
          OR m.kickoff < r.starts_at
          OR (r.ends_at IS NOT NULL AND m.kickoff >= r.ends_at) LIMIT 1""").fetchone()
    check(not invalid, "ineligible at kickoff")


def populate(db, items: list[Item]) -> list[Item]:
    groups = defaultdict(list)
    for item in items:
        groups[item.key.kt].append(item)
    check(set(groups) == set(TABLES), "incomplete cup or unknown record kind")
    for kind in TABLES:
        for item in groups[kind]:
            insert(db, item)
    validate_history(db)
    actual = read_all(db)
    check(actual == sorted(items, key=lambda i: i.key.token()), "lossy SQL conversion")
    return actual


def document(rows: list[Item]) -> dict[str, Any]:
    by_parent: dict[Key | None, list[Item]] = defaultdict(list)
    for item in rows:
        by_parent[item.key.parent()].append(item)

    def group(item: Item) -> dict[str, Any]:
        return {
            "item": item.to_dict(),
            "children": [group(child) for child in by_parent[item.key]],
        }

    return {"format": "fjell-cup-1", "roots": [group(item) for item in by_parent[None]]}


def restore(doc: dict[str, Any]) -> list[Item]:
    check(set(doc) == {"format", "roots"} and doc["format"] == "fjell-cup-1", "bad envelope")
    rows = []
    seen = set()

    def visit(node: dict[str, Any], owner: Key | None) -> None:
        check(
            set(node) == {"item", "children"} and isinstance(node["children"], list), "bad node"
        )
        item = Item(node["item"])
        check(item.key.parent() == owner, "document owner mismatch")
        check(item.key not in seen, "duplicate key")
        seen.add(item.key)
        rows.append(item)
        for child in node["children"]:
            visit(child, item.key)

    for root in doc["roots"]:
        visit(root, None)
    return rows


def inspect_roundtrip(items: list[Item]) -> dict[str, Any]:
    source = sqlite3.connect(":memory:")
    target = sqlite3.connect(":memory:")
    try:
        with source, target:
            setup(source)
            rows = populate(source, items)
            doc = json.loads(json.dumps(document(rows)))
            setup(target)
            actual = populate(target, restore(doc))
            check(actual == rows, "lossy document conversion")
            check(match_view(rows, True) == match_view(actual, True), "match changed")
            target.row_factory = sqlite3.Row
            registrations = [
                dict(r)
                for r in target.execute("""SELECT team_id, season_id, reg_no, player_id,
                 shirt, starts_at, ends_at FROM registrations ORDER BY team_id, season_id, reg_no""")
            ]
            by_key = {row.key: row for row in actual}
            return {
                "document": doc,
                "registrations": registrations,
                "sqlite": sqlite3.sqlite_version,
                "items": [by_key[original.key].to_dict() for original in items],
                "match": match_view(actual, True),
            }
    finally:
        source.close()
        target.close()


def roundtrip(items: list[Item]) -> dict[str, Any]:
    return inspect_roundtrip(items)["document"]


def transfer(db, expected: int, old: Item, closed: Item, new: Item) -> None:
    """Call inside a transaction. Every writer must guard on the same revision."""
    check(closed.key == old.key and new.key.parent() != old.key.parent(), "bad transfer")
    check(
        old.reference("player") == closed.reference("player") == new.reference("player"),
        "wrong player",
    )
    check(
        old.to_dict()["end"] is None
        and closed.to_dict()["end"] == new.to_dict()["start"]
        and new.to_dict()["end"] is None,
        "invalid boundary",
    )
    m = marker(db)
    changed = db.execute(
        f"UPDATE cup_revision SET revision=revision+1 WHERE singleton=1 AND revision={m}",
        (expected,),
    )
    check(changed.rowcount == 1, "stale revision")
    previous = db.execute(
        f"""SELECT * FROM registrations WHERE team_id={m}
            AND season_id={m} AND reg_no={m}""",
        (old.key.loc[1].lk, old.key.loc[0].lk, old.key.pk),
    ).fetchone()
    check(
        previous is not None and unpack("registration", previous) == old, "stale registration"
    )
    check(
        old.with_fields(end=closed.to_dict()["end"], events=closed.to_dict()["events"])
        == closed,
        "unexpected edit",
    )
    result = db.execute(
        f"""UPDATE registrations SET ends_at={m}, events={m}
       WHERE team_id={m} AND season_id={m} AND reg_no={m} AND ends_at IS NULL""",
        (
            stamp(closed.to_dict()["end"]),
            json.dumps(closed.to_dict()["events"]),
            old.key.loc[1].lk,
            old.key.loc[0].lk,
            old.key.pk,
        ),
    )
    check(result.rowcount == 1, "missing registration")
    insert(db, new)
    validate_history(db)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        items = loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        items = [Item(data) for data in team(fixture("demo"))["items"]]
    print(json.dumps(roundtrip(items), indent=2))
