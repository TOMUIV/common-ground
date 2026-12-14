---
name: common-ground
description: Organize long-lived Git projects and coordinate human and agent work with Common Ground. Use for project structure, task handoff, independent review, dependency changes, an offline dashboard, or moving durable work out of scratch.
---

# Common Ground

Read the repository's AGENTS.md and working-tree status before changing its structure. Honor existing module boundaries and contributor changes.

## Project layout

- Keep AGENTS.md and a short project index at the root. Use projects/ for durable modules and shared/ for approved common inputs, decisions, and handoff material where useful.
- Put temporary runs, model transcripts, generated caches, and worktrees in a separate workspace. Keep project deliverables, source evidence, and reproducible instructions with the project.
- Open third-party repositories as independent Git checkouts. If nested locally, exclude the nested checkout from the parent unless the project explicitly uses a submodule.
- Existing buffer/, archive/, and trash conventions may remain. Locate an item's destination before moving it. Check the references and active consumers before retiring a directory.
- Use temp-workspace for disposable work. For existing installations, the legacy project-organization scripts may still serve projects that already call them.

## Coordinate work

1. Use the shipped cg.pyz or the checked-out projects/toolkit/scripts/cg.py. Run board and inbox --by YOUR_NAME from the development branch with --repo PROJECT. Initialize coordination only for a new project without an existing coordination branch.
2. Before claiming, compare the object, input version, and deliverable with existing tasks. If MCP board returns nextOffset, follow it. Keep explicitly assigned independent reviews.
3. Record the task, round, evidence version, outstanding work, and next check. If a dependency changes, stop relying on the old result and record affected tasks.
4. Submit an attachment or commit. A separate reviewer retrieves the exact round and evidence before accepting. When a session times out, check its Git receipt before retrying.
5. Publish selected results with results and use board --html for a local snapshot. Sync selected output files when sharing with a lightweight device. Check the snapshot version before relying on it.

Use the project's existing sharing setup. Publishing a coordination branch or moving project data across devices requires the user's authorization. See projects/toolkit/portable.md and projects/toolkit/mcp.md in the Common Ground source repository for command examples.
