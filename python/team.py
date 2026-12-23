"""One cup, two clubs. Only complete, synthetic Items enter this example."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fjell_core import copy_verified
from fjell_graph_api import Graph
from fjell_lib import MemoryStore
from fjell_types import Item, Key, check, loads

Data = dict[str, Any]
HERE = Path(__file__).resolve().parent.parent / "fixtures"


def fixture(name: str) -> Any:
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def records(domain: str) -> list[Item]:
    return loads((HERE / f"{domain}-items.json").read_text(encoding="utf-8"))


# [example:key]
def registration(team: str, number: int) -> Key:
    club = Key("team", team)
    season = club.child("season", "2026")
    return season.child("registration", number)


# [/example]


def plan(rows: list[Item], change: Data, revision: int) -> tuple[Data, list[Item]]:
    """Stage on a private snapshot. The caller swaps it in only after success."""
    if not isinstance(change, dict) or set(change) != {"revision", "player", "to", "shirt"}:
        return {"code": "invalid"}, rows
    player, team, shirt = change["player"], change["to"], change["shirt"]
    if (
        not isinstance(player, str)
        or not 1 <= len(player) <= 256
        or any(0xD800 <= ord(c) <= 0xDFFF for c in player)
        or team not in ("harbor", "summit")
        or type(shirt) is not int
        or not 1 <= shirt <= 99
        or type(change["revision"]) is not int
        or not 0 <= change["revision"] <= 32
    ):
        return {"code": "invalid"}, rows
    if change["revision"] != revision:
        return {"code": "stale"}, rows
    registrations = [row for row in rows if row.key.kt == "registration"]
    active = [row for row in registrations if row.to_dict()["end"] is None]
    current = [row for row in active if row.reference("player") == Key("player", player)]
    if len(current) != 1:
        return {"code": "absent"}, rows
    before = current[0]
    season = registration(team, 0).parent()
    same_team = before.key.parent() == season
    if same_team and shirt == before.to_dict()["shirt"]:
        return {"code": "unchanged"}, rows
    if any(row.key.parent() == season and row.to_dict()["shirt"] == shirt for row in active):
        return {"code": "taken"}, rows

    at = f"2026-07-01T12:00:{revision:02d}.000Z"
    updated = {**before.to_dict()["events"], "updated": {"at": at}}
    staged = MemoryStore(rows)
    keys = [row.key for row in rows]
    target = before.key
    if same_team:
        staged.replace(before, before.with_fields(shirt=shirt, events=updated))
    else:
        # [example:move]
        number = 1 + max(int(row.key.pk) for row in registrations if row.key.parent() == season)
        target = registration(team, number)
        staged.replace(before, before.with_fields(end=at, events=updated))
        staged.create(sign(before, target, shirt, at))
        # [/example]
        keys.append(target)
    after = []
    for key in keys:
        row = staged.get(key)
        if row is None:
            raise ValueError("staged record missing")
        after.append(row)
    return {
        "code": "renumbered" if same_team else "transferred",
        "from": before.key.to_dict(),
        "to": target.to_dict(),
    }, after


def sign(before: Item, target: Key, shirt: int, at: str) -> Item:
    return Item(
        {
            "key": target.to_dict(),
            "refs": before.to_dict()["refs"],
            "position": before.to_dict()["position"],
            "shirt": shirt,
            "start": at,
            "end": None,
            "events": {"created": {"at": at}, "updated": {"at": at}, "deleted": {"at": None}},
        }
    )


def match_view(rows: list[Item], directory: bool) -> Data | None:
    # [example:match]
    graph = Graph(fixture("team-schema"), rows)
    query = fixture("team-query")
    return graph.query(query, lambda key: directory or key.kt != "player")
    # [/example]


def team(request: Data) -> Data:
    changes = request.get("changes", [])
    directory = request.get("directory", True)
    check(
        isinstance(changes, list) and len(changes) <= 32 and type(directory) is bool,
        "bad input",
    )
    rows = records("team")
    revision = 0
    results = []
    for change in changes:
        result, rows = plan(rows, change, revision)
        if result["code"] in ("transferred", "renumbered"):
            revision += 1
        results.append(result)
    return {
        "revision": revision,
        "results": results,
        "items": [row.to_dict() for row in rows],
        "match": match_view(rows, directory),
    }


# [example:entry]
def entry_key() -> Key:
    account = Key("account", "acct-7")
    return account.child("statement", "2026-11").child("entry", 0)


# [/example]


def ledger(request: Data) -> Data | None:
    owner = request.get("owner", True)
    directory = request.get("directory", True)
    check(type(owner) is bool and type(directory) is bool, "bad policy")
    account = "acct-7" if owner else "acct-8"
    query = request.get("query", fixture("ledger-query"))
    rows = records("ledger")

    # [example:ledger]
    def visible(key: Key) -> bool:
        if key.kt == "merchant":
            return directory
        return (key.loc[-1].lk if key.loc else key.pk) == account

    graph = Graph(fixture("ledger-schema"), rows)
    return graph.query(query, visible)
    # [/example]


def directory() -> Data:
    store = MemoryStore(records("directory"))
    # [example:address]
    alex = Key("user", "u-42")
    home = alex.child("address", "home")
    team = Key("team", "team-9")
    membership = team.child("membership", "alex-morgan")
    profile = store.get(alex)
    address = store.get(home)
    role = store.get(membership)
    # [/example]
    assert profile is not None and address is not None and role is not None
    assert role.reference("user") == profile.key
    return {
        "user": profile.to_dict()["name"],
        "home": address.to_dict()["city"],
        "membership": membership.to_dict(),
        "role": role.to_dict()["role"],
    }


def edit() -> Data:
    store = MemoryStore(records("ledger"))
    key = entry_key()
    # [example:edit]
    current = store.get(key)
    if current is None:
        raise ValueError("entry missing")
    events = current.to_dict()["events"]
    events["updated"] = {"at": "2026-11-15T09:00:00.000Z"}
    store.replace(current, current.with_fields(category="reference", events=events))
    # [/example]
    changed = store.get(key)
    assert changed is not None
    return changed.to_dict()


def copy_entry() -> Data:
    source, target = MemoryStore(records("ledger")), MemoryStore()
    key = entry_key()
    # [example:copy]
    created = copy_verified(source, target, key)
    retry = copy_verified(source, target, key)
    assert source.get(key) == target.get(key)
    # [/example]
    return {"created": created, "retry": retry, "key": key.to_dict()}


def run(request: Data) -> Any:
    task = request["task"]
    if task == "team":
        return team(request)
    if task == "ledger":
        return ledger(request)
    if task == "key":
        return registration("harbor", 0).to_dict()
    if task == "entry":
        return entry_key().to_dict()
    if task == "address":
        return directory()
    if task == "edit":
        return edit()
    if task == "copy":
        return copy_entry()
    raise ValueError("unknown task")
