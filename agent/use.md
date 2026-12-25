# Portable team example in Project · example-team

A player, a season registration and a past appearance have different identities. A transfer changes membership without changing historical credit.

## Check the fit

A roster that never needs history can often use a simpler current-membership query.

A reference to a player is independent of a registration's containment. Authorize both in a service and verify the observation time.

## Locate the implementation

Start at the root of the checked-out project. Match its revision to the consuming lockfile or the example's edition. The expected entry in the distributed project is `AGENTS.md`. If an older artifact has no guide, compare the version and revision with the [reference checkout](https://github.com/fjellgrunn/example-team/tree/d7742fcebf91f5da50d12950cb12a0a3000081a9). Use the matching guide as an external reference.

Use the project as a demonstration. Inspect its pinned dependencies before applying any example to an application.

## Start with the public surface

`tests/team.test.mjs`, `tests/team.rs`, `tests/test_team.py`

Keep the same fixture for all three implementations. Exercise the transfer in both directions across language boundaries before extending one representation.

Find the relevant definitions in [the source map](api.md). Inspect [the source example or test](https://github.com/fjellgrunn/example-team/blob/d7742fcebf91f5da50d12950cb12a0a3000081a9/tests/contract.py) for concrete argument shapes. Confirm imports with the package's own exports. Avoid paths inside an implementation just because an example can reach them from its source checkout.

## Ask for a bounded change

Capture an appearance before a transfer. Rebuild both the current roster and the match report after moving the player.

Keep application policy separate from what a library demonstrates. The current roster changes while the past appearance still points at the original registration. Confirm the counterexample in [the verification guide](verify.md) before enabling the change.

## Give the agent a starting point

In a project-aware coding tool such as Claude Code, point to the exact installed directory. In ChatGPT, share the contract file, public declarations or cited test, and a small synthetic input. Omit customer data and credentials. Without a runner, ask for a test and label its result as predicted.

> Read the installed example-team manifest and FJELL_AGENT.json or the attached copies. State the revision and one reason to skip this dependency. Capture an appearance before a transfer. Rebuild both the current roster and the match report after moving the player. First propose a failing check. Use the current club to compute old credit. The attribution comparison must catch the wrong owner even though total goals agree. Use only synthetic data. Ask before any external write or new service. Separate predictions from tests you actually ran. Return two keys and a before-and-after credit table, then identify the join that would break the assertion.

[Read the machine contract](../FJELL_AGENT.json) · [Open the workflow](SKILL.md)
