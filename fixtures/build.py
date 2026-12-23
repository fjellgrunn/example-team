"""Rebuild the synthetic three-a-side cup fixtures using only Python."""

import json
from pathlib import Path

HERE = Path(__file__).parent
KICKOFF = "2026-06-14T14:00:00.000Z"
OPEN = "2026-04-01T09:00:00.000Z"
TEAMS = {
    "harbor": (
        "Harbor FC",
        [
            ("p7", "Mina Solberg", 7, "Forward", 1),
            ("p8", "Jon Dahl", 1, "Keeper", 0),
            ("p9", "Liv Fosse", 9, "Midfield", 1),
            ("p10", "Runa Berg", 4, "Defender", None),
        ],
    ),
    "summit": (
        "Summit FC",
        [
            ("p11", "Eli Nord", 7, "Forward", 1),
            ("p12", "Ola Vik", 1, "Keeper", 0),
            ("p13", "Ida Lund", 10, "Midfield", 0),
            ("p14", "Max Foss", 4, "Defender", None),
        ],
    ),
}


def key(kt, pk, *locations):
    out = {"kt": kt, "pk": pk}
    if locations:
        out["loc"] = [{"kt": kind, "lk": number} for kind, number in locations]
    return out


def item(identity, at=OPEN, **fields):
    events = {"created": {"at": at}, "updated": {"at": at}, "deleted": {"at": None}}
    return {"key": identity, "events": events, **fields}


def cup():
    records = []
    appearances = []
    for team, (name, players) in TEAMS.items():
        records.append(item(key("team", team), name=name))
        records.append(item(key("season", "2026", ("team", team)), division="Open"))
        for number, (player, name, shirt, position, goals) in enumerate(players):
            person = key("player", player)
            records.append(item(person, name=name))
            registration = key("registration", number, ("season", "2026"), ("team", team))
            records.append(
                item(
                    registration,
                    refs={"player": {"key": person}},
                    shirt=shirt,
                    position=position,
                    start=OPEN,
                    end=None,
                )
            )
            if goals is not None:
                appearance = key("appearance", len(appearances), ("match", "m42"))
                appearances.append(
                    item(
                        appearance,
                        KICKOFF,
                        shirt=shirt,
                        goals=goals,
                        refs={"registration": {"key": registration}},
                    )
                )
    records.append(
        item(
            key("match", "m42"),
            KICKOFF,
            kickoff=KICKOFF,
            refs={
                "home": {"key": key("team", "harbor")},
                "away": {"key": key("team", "summit")},
            },
        )
    )
    return records + appearances


def directory():
    alex = key("user", "u-42")
    return [
        item(alex, name="Alex Morgan"),
        item(key("address", "home", ("user", "u-42")), city="Bergen"),
        item(key("team", "team-9"), name="Platform"),
        item(
            key("membership", "alex-morgan", ("team", "team-9")),
            refs={"user": {"key": alex}},
            role="manager",
        ),
    ]


if __name__ == "__main__":
    (HERE / "directory-items.json").write_text(
        json.dumps(directory(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (HERE / "team-items.json").write_text(
        json.dumps(cup(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
