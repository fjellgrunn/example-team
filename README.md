# Update related Items and preserve historical queries

Compare the same conditional write and graph query in TypeScript, Rust and Python. The application checks a revision, closes one registration and creates another. The original registration remains available to a query for an earlier match.

Each team has a registration numbered `0`. A complete key includes the season and team. The sample keeps a separate player key so a change of team does not change the identity of the player.

[Run in a browser](https://getfjell.com/team.html) · [Item keys](https://getfjell.com/items.html) · [Fixture](fixtures/demo.json) · [Verification](docs/playbooks.md) · [Agent instructions](AGENTS.md)

## Run one program

Use a POSIX shell at the root of this repository. Choose one column of the
[language guide](https://getfjell.com/languages.html) or run all three.
Dependencies come from npm, crates.io and public Git repositories. No accounts,
service credentials or database servers are needed for these commands.

### TypeScript

Node.js 22.12+ or 24 and npm.

```sh
npm ci
npm run --silent example -- key
npm run --silent example -- team
npm run --silent example -- files
```

### Rust

Rust 1.89 or later, Cargo, a system linker and Git.

```sh
cargo run --locked -- key
cargo run --locked -- team
cargo run --locked -- files
```

### Python

Python 3.11+, pip and Git.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python python/cli.py key
python python/cli.py team
python python/cli.py files
```

## Read the results

`key` prints Harbor registration zero. Its nearest parent is season `"2026"`.
The same local number at Summit has a different key.

```json
{"kt":"registration","pk":0,"loc":[{"kt":"season","lk":"2026"},{"kt":"team","lk":"harbor"}]}
```

`team` runs [four edits](fixtures/demo.json). The first part of the JSON shows
the decisions. The rest includes every Item and the resulting match graph.

| Edit | Result | Season revision |
| --- | --- | --- |
| Give Mina Summit's occupied shirt 7 | `taken` | 0 |
| Transfer her with shirt 12 | `transferred` | 1 |
| Repeat the original request | `stale` | 1 |
| Change Summit shirt 12 to 11 | `renumbered` | 2 |

Look at appearance zero under match `m42`. It still credits Mina with one goal
in Harbor shirt 7. Her new registration is number 4 on Summit. Her player key
remains `p7`. The match graph is identical before and after all four edits.

Use `--json` in place of `team` to read one JSON request from stdin. To try a
different transfer, edit a copy of [demo.json](fixtures/demo.json). Use a player
ID, a destination of `harbor` or `summit`, a whole shirt number from 1 to 99
and the revision you read. The browser replays up to 32 requests starting
with revision zero. Rejected edits leave every Item untouched. A same-team
change updates the shirt on that registration. A return to a former club
receives a fresh registration number.

Other commands are `entry`, `address`, `edit`, `copy` and `ledger`. They run the
shorter examples on the documentation site. The `files` exercise uses a fresh
private directory, rejects duplicate creation, checks a read, changes the
shirt, then explicitly removes that test record. The deletion exercise is
isolated from the game history. The TypeScript filesystem layout differs from
the shared Python and Rust layout.

<a id="carry-a-roster-across-storage-boundaries"></a>

## Copy the Items through SQLite and a nested document

With the Python environment active, run the built-in season or use **Download Items**
on [the site](https://getfjell.com/team.html) and supply that file's path.

```sh
python python/bridge.py
python python/bridge.py /path/to/team-items.json
```

The bridge fills six normalized SQLite tables, exports a nested document,
rebuilds a second database, and compares the full Items and the public match
query. It prints the nested document on success. The input is the complete
synthetic Item array, including events. The browser projection omits fields
and cannot restore the dataset. The mapper rejects unknown fields, missing
parents, duplicate keys, invalid intervals and a team absent from the match.
Read the [SQL](fixtures/schema.sql) and [mapper](python/bridge.py).

<a id="what-fjell-provides"></a>

## Library operations and application rules

| Responsibility | Implementation |
| --- | --- |
| Identity | Fjell types express primary and contained keys. Resolve the complete key of each reference. |
| Graph | Expand match → appearances → registration → player, and registration → season → team. Each evaluator checks visibility on the player edge. |
| State | Native previews stage changes in `MemoryStore`. TypeScript uses an application-owned map indexed with the Graph API's `identity`. |
| Storage | Native `copy_verified` and a TypeScript checked map copy illustrate readback. Each language separately exercises its real Fjell filesystem library. |
| Business rules | The sample owns transfer dates, shirt uniqueness, revision checks and historical fields. SQL transactions guard both writes in the database tests. |

The fixture, code and static browser assets are public. The directory switch
demonstrates filtering inside the graph. It cannot make local fixture data
secret. A deployed service must authenticate the caller and authorize each read and write. The in-memory example stages one snapshot at a time. It provides
no shared lock across processes. A production writer must allocate local
numbers and commit a new signing, closure and revision in a single transaction.
The sample uses one integer revision for the entire dataset. Its clock is deterministic.

## Source and status

- [TypeScript](typescript/team.ts) uses `@fjell/types` and `@fjell/lib-fs` 5.0.0.
  [Graph API](https://github.com/fjellgrunn/graph-api) TypeScript sources are
  included unchanged under [vendor](typescript/vendor/graph-api) at the recorded
  [commit](typescript/vendor/graph-api/COMMIT). This lets `npm ci` compile the
  preview from source with the application.
- [Rust](src/lib.rs) and [Python](python/team.py) use the separate Fjell source
  previews pinned in [Cargo.toml](Cargo.toml) and [requirements.txt](requirements.txt).
  The browser runs the same handlers through compiled TypeScript, Rust and
  Pyodide. Only the Python bridge runs SQLite in the browser.
- This is an educational application for the supplied fixtures. It supplies no
  production service, package release or automated migration. Check the
  [playbooks](docs/playbooks.md) before changing the model.

### Running Rust in a browser

The browser normally loads the WebAssembly build on the first Rust request.
If WebAssembly is unavailable, traps or fails a fixture check, the browser can
load a second build of the same Rust handler translated to JavaScript by
Binaryen. Browsers reporting WebKit with Safari or iOS 16 or 17 start with
this second build. In repeated tests some of those engines returned partial
graphs or rejected a valid query after warm-up. The worker identifies the build in
each successful Rust reply as `wasm` or `rust-js`. Both execute locally.

To reproduce the graph explorer selection with native Rust, save the query
from the [explorer](https://getfjell.com/graph.html?language=rust#run) and
move `ledger-query.json` to this directory. Its `query`, `owner` and `directory`
fields preserve the selection and both simulated access settings.

```sh
cargo run --locked -- --json < ledger-query.json
```

[Apache License 2.0](LICENSE). The browser build includes a third-party notice
for redistributed code and the runtimes.
