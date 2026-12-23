# Verification playbooks

## Test one change

Use Node.js 24, Git, Python 3.12 and a current stable Rust toolchain on Linux.
Read the workflow and lockfiles first. Run from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
ruff check python tests fixtures browser
ruff format --check python tests fixtures browser
mypy python
python fixtures/build.py
git diff --exit-code -- fixtures
PYTHONPATH=python coverage run --branch --source=python -m unittest discover -s tests -v
coverage report -m
npm ci
npm test
npm audit
cargo build --locked
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
python tests/contract.py
```

The contract check invokes all three CLIs and compares parsed JSON. It includes
a full rehearsal of the 32-command limit, failed and repeated edits, policy
denials, changing shirts, transfers in both directions, paging and the file
exercise. Inspect the first differing task if it fails. Avoid comparing serialized
property order or discarding event or reference data to obtain a match.

## Check transactional transfers

Use a disposable PostgreSQL 17 database. Set `FJELL_TEAM_TEST_DSN` in the test
environment, as in the isolated CI service. The PostgreSQL test skips when this
variable is missing. It sets the search path to `pg_temp`, uses temporary tables
and rolls back the test. No existing table is required.

```sh
PYTHONPATH=python python -m unittest discover -s tests -v
```

The SQL test forces a duplicate shirt **after** closing Harbor's registration.
The transaction must roll back the closure and revision. A subsequent transfer
must commit exactly one new registration and preserve the match. A foreign key
must prevent removing a registration cited by an appearance. The separate
SQLite race starts two connections and requires one commit and one stale result.
The SQL mapper treats registration intervals as half-open. Every writer must
participate in the revision protocol.

## Build and verify the static worker

Use the same environment and Node build. Install the matching bindgen CLI.
Playwright's browser dependencies may need system packages on a fresh Linux host.

```sh
rustup target add wasm32-unknown-unknown
cargo install --locked --version 0.2.130 wasm-bindgen-cli
python -m pip install playwright==1.66.1
python -m playwright install chromium firefox webkit
python browser/build.py
python tests/web.py
```

The build writes `out/` with an engine worker, the compiled Rust and TypeScript,
a small archive of Python source and fixtures, the local Pyodide runtime and
notices. Check the source revisions and SHA-256 manifest before copying to the
site. Browser tests use a loopback HTTP server, try every handler, check the
round trip with SQLite and compare all three results with the native program.
The CI worker job uses Chromium. Run all three browsers for a release.
Never execute arbitrary text supplied by the page. Requests contain structured
data only, and the worker has no application service to contact.

### Diagnose a Rust query

1. Save the request as JSON. Replay it with `cargo run --locked -- --json`
   on stdin. Verify both charges or all six appearances and the exact keys.
   Turn off directory access and verify that every player edge is empty.
2. Check `out/manifest.json` against the served files and the JavaScript and
   WebAssembly media types. The loader verifies the binary and passes bytes to
   bindgen. A browser with no streaming compiler can still use WebAssembly.
3. Check the worker reply's `engine`. `wasm` and `rust-js` both come from
   `src/lib.rs`. The second build uses the locked Binaryen tools at build time.
   It uses an 8 MiB fixed memory for these bounded fixtures. Keep both builds
   in the same hashed directory. The Rust modules accept JSON data only.
4. Repeat a mix of contract cases on one worker and on fresh workers. A single
   successful request missed intermittent failures on WebKit 16.4 and 17.x.
   Check both Safari and iOS version formats before removing the compatibility
   guard. Both Rust builds check each ledger result against the visible fixture
   rows, selected fields, edges and page boundaries. Both builds check the
   historical appearances before returning a match. Recovery stays local.
5. `tests/web.py` requires the normal Wasm path on the current test browsers.
   It exercises the translated build, a truncated match, a trap and three
   ledger faults after startup. Check missing entries, a dropped continuation
   and a merchant appearing without permission. Invalid fields and exceeded
   budgets must remain rejections.
   Keep the test-only fault routes out of the published worker. Update the
   match and ledger checks in `browser/rust-runtime.mjs` when changing fixtures.

## Refresh the graph reader

Use the commit in `typescript/vendor/graph-api/COMMIT`. With a clean matching
checkout in `../graph-api`, compare each source file and license.

```sh
test "$(git -C ../graph-api rev-parse HEAD)" = "$(cat typescript/vendor/graph-api/COMMIT)"
for file in ../graph-api/src/*.ts ../graph-api/LICENSE
do
  cmp "$file" "typescript/vendor/graph-api/$(basename "$file")"
done
```

For a new revision, inspect its API, test the upstream checkout, refresh the
source files, license and commit together, and check all fixture comparisons.
Use a reviewed GitHub revision for each native component. Record a successful
push check before syncing the site. If a regression appears, restore the
previous site version and reproduce with the failed command list and build
manifest. Never upload participant data to reproduce a failure.
