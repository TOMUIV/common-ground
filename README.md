# Common Ground

Common Ground coordinates multiple coding agents and people through Git. It provides task claims, versioned handoffs, independent review, dependency invalidation, and in-client team views. It is protocol-first: append-only coordination records in Git are authoritative, while views are derived on demand. It runs without a scheduler or resident service. The concise protocol is in [PROTOCOL.md](projects/toolkit/PROTOCOL.md).

## Install from a link

Give your agent this request.

> Install https://github.com/TOMUIV/common-ground for the client I am using. Follow INSTALL.md and verify the installation. Leave my projects unchanged.

> 请为当前客户端安装 https://github.com/TOMUIV/common-ground ，按 INSTALL.md 验证安装。暂不改动我的项目。

The [installer](INSTALL.md) builds a self-contained skill for Codex, Claude Code and OpenCode. The source SKILL.md needs its packaged commands and references. Keep a separate checkout for installation.

## See your team

In Codex Desktop the skill can generate a project summary in the right file panel on demand, only when the user or project requests it. This requires the host's open_in_codex tool. The `panel --desktop` command is one-shot and must not run as a resident or automatic per-session process. Use `$cg` for read-only detail in chat if the shortcut is installed.

OpenCode's terminal plugin shows the project summary in the session sidebar under Context. It follows the current theme and hides with the sidebar. Click the summary or use `/cg` to browse by status, owner or module. Enter expands a row and Esc goes back. Use `/cgpanel` for the larger view.

To inspect a local checkout from a terminal, use the installed skill's absolute path.

    python -I -X utf8 PATH/cg.pyz panel --repo ../my-project

## Bring a project

Ask your agent to preview the project layout, preserve existing files and identify one task to hand off. For an example with separate data, analysis and report modules, see the [ALS layout](projects/protocol/layout.md). The layout guide includes recommended manual checks beyond the shallow audit.

Use the [portable guide](projects/toolkit/portable.md) for enrollment, inboxes, file intake, dependency notices and selected results. The [protocol](projects/protocol/README.md) explains ownership and review. With the [MCP adapter](projects/toolkit/mcp.md), managed writes can require the agent to fetch the current rules. Direct Git writes need separate controls.

## Keep modules ready for handoff

Ask the agent to check the workspace at kickoff, after changing the layout and before handoff. In an enrolled project, preview one new module with a short purpose.

    python -I -X utf8 cg.pyz maintain --repo ../my-project --module report --purpose "Summarize validated results"

Check the proposed files and repeat with `--apply TOKEN` using the returned token. Review and commit the module guide, `.cg/project.json` and `projects/_index.md` together so other checkouts can use them. A preview alone changes nothing.

New layouts check the target module's registration, guide and navigation on submission and acceptance. Existing projects can opt in with `maintain --enable-checks`. In [MCP sessions](projects/toolkit/mcp.md), grant one worker `--maintain-module report` or let a reviewer read the existing guide with `--guide-module report`. Both options are off by default. The checks cannot assess the quality of the writing.

## How the clients stay current

The chat query reads local Git data on demand. The tracking branch may lag behind the remote. Holder counts use distinct names with at least one unexpired claim. Online presence is unknown. When a checkpoint is missing, the client can still show the local project index.

OpenCode and VS Code can read a local snapshot in a trusted checkout with a private Git directory. Enable it once for a project that already has a coordination branch.

    python -I -X utf8 PATH/cg.pyz mirror --repo ../my-project --enable

Common Ground refreshes `.git/cg-local/status.json` after successful coordination writes in that checkout. After fetching external changes, run the same command without `--enable`. Keep the cache private. No background service is required.

The [release](https://github.com/TOMUIV/common-ground/releases/latest) includes the portable tool, VS Code tree, OpenCode terminal plugin and terminal counts. See [client setup](projects/toolkit/clients/README.md). The Claude Code status line was tested with JSON input only.

Keep full dashboards private. For a second device, export only approved results. An offline copy may become stale.

## Verification

Run the core suite from projects/toolkit/scripts.

    python -m unittest discover -v

Run test_live.py, test_desk.py and test_overview.py separately with Playwright and Edge. Pass the generated demo board.html path to test_overview.py. Signing tests use OpenSSH. The ordinary Git workflow trusts repository participants. For signed decisions and receiver checks, see [authority.md](projects/toolkit/authority.md).

Issues and pull requests are welcome. Include the revision, expected behavior, and a minimal synthetic reproduction when reporting a problem.
