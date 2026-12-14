# Common Ground

Common Ground coordinates multiple coding agents and people through Git. It provides task claims, versioned handoffs, independent review, dependency invalidation, and offline dashboards. It runs on demand without a scheduler or a resident service.

## Quick start

Use Python 3.10+ and Git. From this checkout, build the portable application:

    python projects/toolkit/scripts/portable.py cg.pyz

Use a fresh demo to explore the dashboard:

    python projects/toolkit/scripts/demo.py ../common-ground-demo

For an existing project, start with board and inbox. See the [portable guide](projects/toolkit/portable.md) for first-time setup and the [MCP guide](projects/toolkit/mcp.md) for clients such as OpenCode. The [collaboration protocol](projects/protocol/README.md) explains ownership, handoff, and review.

The [Common Ground skill](skills/common-ground/SKILL.md) adds this workflow to skill-enabled clients. Copy its directory into the client's user skill directory. Keep the project repository and temporary workspace separate.

## Verification

Run the core suite from projects/toolkit/scripts:

    python -m unittest discover -v

Browser checks in test_overview.py and test_desk.py use Playwright and a local browser. Signing tests use OpenSSH. The ordinary Git workflow trusts repository participants. For signed decisions and receiver checks, see [authority.md](projects/toolkit/authority.md).

Issues and pull requests are welcome. Include the revision, expected behavior, and a minimal synthetic reproduction when reporting a problem.
