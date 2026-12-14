---
name: common-ground
description: Organize a long-lived Git project, classify incoming materials, or coordinate task ownership, handoffs, reviews and dashboards across agents. Use when Common Ground is requested or a project has .cg/project.json.
---

# Common Ground

Use the installed cg.pyz beside this file. Run it with Python 3.10+ and Git. Below, cg means python -I -X utf8 /absolute/path/to/cg.pyz. Pass --repo with the project root to each project command.

## Start

Read AGENTS.md, the project index and relevant module guidance. Inspect Git status. Run cg layout start --by NAME in a Git project. Treat local snapshots as dated. With MCP, read rules from offset 0 through nextOffset=null, then read the relevant module rules. Use a separate session per actor.

## Organize

For a new project preview layout create. For existing work preview layout adopt with explicit module paths. Preserve the user's files and local rules. Apply only the requested changes. Run layout audit afterwards. Use [portable.md](portable.md) for commands, including intake for buffer files.

Keep experiments, caches, session logs and independent worktrees outside the project. Register shared inputs once. Keep sources, evidence and reproducible steps with their module. A file in output still needs acceptance. Check references and active users before retiring a path.

## Coordinate

Read [README.md](README.md) for lifecycle commands and [mcp.md](mcp.md) for client setup. Initialize coordination only for a project without a shared branch. Get authorization before publishing or sharing across devices.

Refresh board and inbox. Follow all pages when checking duplicate work. Compare object, input and deliverable. Preserve independent reviews. Claim before editing. Record evidence, remaining work and next check.

Check team --group MODULE for dependency updates. Verify the source before acknowledging impact. Use layout brief --impact TASK to identify consumers and contact anyone outside the declared dependency graph. After interruptions check receipts before retrying.

Submit an attachment or exact commit. A separate reviewer checks the same round and evidence.

## Show progress

Summarize decisions, usable results and risks with the checkpoint. For a live local view use desk --open as described in [portable.md](portable.md). Keep its temporary link private. For offline or editor views export board --html board.html to an appropriate local path. Share only selected authorized results. Consult [authority.md](authority.md) for signed decisions.
