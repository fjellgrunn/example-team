"""Compare real native processes. Always run from the example repository root."""

import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path(os.getenv("CARGO_TARGET_DIR", ROOT / "target"))
ENGINES = {
    "typescript": ["node", "dist/cli.js"],
    "rust": [str(TARGET / "debug/fjell-example-team")],
    "python": [sys.executable, "python/cli.py"],
}


def output(args, request=None):
    return json.loads(
        subprocess.run(
            args,
            cwd=ROOT,
            check=True,
            capture_output=True,
            input=json.dumps(request) if request else None,
            text=True,
        ).stdout
    )


def cases():
    for task in ["key", "entry", "address", "copy", "edit", "ledger", "team"]:
        yield {"task": task}
    yield json.loads((ROOT / "fixtures/demo.json").read_text())
    for owner in (False, True):
        for directory in (False, True):
            yield {"task": "ledger", "directory": directory, "owner": owner}
    query = json.loads((ROOT / "fixtures/ledger-query.json").read_text())
    for page in [
        {"offset": 0, "limit": 1},
        {"limit": 1, "offset": 1},
        {"where": {"category": "books"}},
    ]:
        q = deepcopy(query)
        q["expand"]["statements"]["expand"]["entries"].update(page)
        yield {"task": "ledger", "query": q}
    move = {"revision": 0, "player": "p7", "to": "summit", "shirt": 12}
    yield {"task": "team", "directory": False, "changes": [move]}
    yield {
        "task": "team",
        "changes": [move, dict(move, player="p9"), dict(move, player="p9", revision=1)],
    }
    yield {"task": "team", "changes": [move, dict(move, to="harbor", shirt=7, revision=1)]}
    yield {
        "task": "team",
        "changes": [dict(move, to="harbor", shirt=14), dict(move, revision=1)],
    }
    yield {
        "task": "team",
        "changes": [dict(move, player=p, to="harbor") for p in ["p11", "p12", "p13"]],
    }
    yield {
        "task": "team",
        "changes": [
            dict(move, **{k: v})
            for k, v in [
                ("shirt", 0),
                ("shirt", 100),
                ("shirt", "0"),
                ("shirt", False),
                ("shirt", 3.5),
                ("player", ""),
                ("player", 42),
                ("player", "p999"),
                ("player", "x" * 257),
                ("to", "unknown"),
                ("revision", False),
                ("revision", 100),
                ("admin", True),
            ]
        ]
        + [None, {}],
    }
    yield {
        "task": "team",
        "changes": [
            dict(move, revision=i, to="harbor" if i % 2 else "summit") for i in range(32)
        ],
    }


def main():
    index = 0
    for index, request in enumerate(cases(), 1):
        results = {name: output([*cli, "--json"], request) for name, cli in ENGINES.items()}
        if not results["typescript"] == results["python"] == results["rust"]:
            raise AssertionError(f"Results differ at case {index} for {request['task']}")
    files = [output([*cli, "files"]) for cli in ENGINES.values()]
    assert files[0] == files[1] == files[2]
    assert files[0]["duplicate"] == "rejected" and files[0]["removed"]
    print(
        f"{index} complete JSON comparisons across TypeScript, Rust and Python, plus filesystem CRUD"
    )


if __name__ == "__main__":
    main()
