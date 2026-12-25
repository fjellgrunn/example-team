# Verify example-team

## Reproduce from source

[Baseline d7742fcebf91](https://github.com/fjellgrunn/example-team/tree/d7742fcebf91f5da50d12950cb12a0a3000081a9) · [Evidence file](https://github.com/fjellgrunn/example-team/blob/d7742fcebf91f5da50d12950cb12a0a3000081a9/tests/contract.py)

Run source checks only from a clean, trusted checkout. An installed package may omit the test suite. Read the test file, fixtures, hooks and service requirements before running any commands. Installation may download dependencies and execute project build steps.

This checks the TypeScript example. Check Rust and Python separately using the project instructions.

```sh
npm ci
npm test
```

## Test the consumer separately

The following is a proposed application exercise. The linked source check covers one part of the problem. It cannot certify the consuming application.

1. Capture an appearance before a transfer. Rebuild both the current roster and the match report after moving the player.
2. **Observe success.** The current roster changes while the past appearance still points at the original registration.
3. **Break one assumption.** Use the current club to compute old credit. The attribution comparison must catch the wrong owner even though total goals agree.
4. **Check the boundary.** A reference to a player is independent of a registration's containment. Authorize both in a service and verify the observation time.

Start with an assertion that fails for the intended reason. A missing tool, permission failure or skipped case cannot serve as that failure. Restore the correct implementation, repeat both checks and keep the failing fixture in the suite.

## Handoff

Return two keys and a before-and-after credit table, then identify the join that would break the assertion.

Record the revision, runtime, command, exit status and skipped services. Separate the observed baseline, the observed application result and what remains unverified. Stop when the version or surface differs from the one reviewed. Request an updated source reference before proceeding.

[Integration](use.md) · [Machine contract](../FJELL_AGENT.json)
