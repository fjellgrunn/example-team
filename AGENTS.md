# Maintaining the transfer window

Read [README.md](README.md) and [the playbooks](docs/playbooks.md) before editing.

1. Reproduce the issue with a minimal request in all three native programs. Use
   only the synthetic fixtures and private temporary working directories.
2. Identify the affected boundary. Coordinates are nearest parent first. A game
   belongs to neither club. A shirt can change. A player has a career extending
   beyond any one registration. Preserve complete keys and events in exports.
3. Update all three implementations and cross-language tests for a contract change.
   Distinguish application policy from library guarantees. Document any intentional
   difference. Keep the example marker pairs around runnable source used by the site.
4. Test one rejected write and a second team with the same local key. Check the
   graph before and after a transfer. Test names hidden on the player edge and a
   stale retry. Keep PostgreSQL checks in an isolated test database.
5. Run native suites, browser verification and the document round trip. Compare
   both Rust builds against the native CLI, including failures and restricted
   graphs. If fixtures change, review the startup checks in `browser/rust-runtime.mjs`.
   Review the dependency pins, licenses and packaged files. Never commit generated
   runtimes, package caches, credentials or database output to this repository.
6. Release source first. The site imports a reviewed revision with a successful
   check and rebuilds the browser assets separately. Keep the preceding candidate
   for rollback. No registry publication or service deployment is part of this repo.
