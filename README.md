# Common Ground

Common Ground coordinates multiple coding agents and people through Git. It provides task claims, versioned handoffs, independent review, dependency invalidation, and offline dashboards. It runs on demand without a scheduler or a resident service.

## Install from a link

Give your agent this request.

> Install https://github.com/TOMUIV/common-ground for the client I am using. Follow INSTALL.md and verify the installation. Leave my projects unchanged.

> 请为当前客户端安装 https://github.com/TOMUIV/common-ground ，按 INSTALL.md 验证安装。暂不改动我的项目。

The [installer](INSTALL.md) builds a self-contained skill for Codex, Claude Code and OpenCode. The source SKILL.md needs its packaged commands and references. Keep a separate checkout for installation.

## Try a handoff

Use Python 3.10+ and Git. Run these commands from the checkout with fresh output paths.

    python projects/toolkit/scripts/portable.py cg.pyz

    python projects/toolkit/scripts/demo.py ../common-ground-demo
    python -I -X utf8 cg.pyz desk --repo ../common-ground-demo --open

Open a decision, inspect the evidence and download a reply. Preview the reply with the decide command before applying it. Close the tab when done. The local viewer exits after three idle minutes. The generated board.html also works offline.

## Bring a project

Ask your agent to preview the project layout, preserve existing files and identify one task to hand off. For an example with separate data, analysis and report modules, see the [ALS layout](projects/protocol/layout.md) and [interactive walkthrough](projects/protocol/als.html). Download the HTML to explore the fictional example. The layout guide includes recommended manual checks beyond the shallow audit.

Use the [portable guide](projects/toolkit/portable.md) for enrollment, inboxes, file intake, dependency notices and selected results. The [protocol](projects/protocol/README.md) explains ownership and review. With the [MCP adapter](projects/toolkit/mcp.md), managed writes can require the agent to fetch the current rules. Direct Git writes need separate controls.

## Keep modules ready for handoff

Ask the agent to check the workspace at kickoff, after changing the layout and before handoff. In an enrolled project, preview one new module with a short purpose.

    python -I -X utf8 cg.pyz maintain --repo ../my-project --module report --purpose "Summarize validated results"

Check the proposed files and repeat with `--apply TOKEN` using the returned token. Review and commit the module guide, `.cg/project.json` and `projects/_index.md` together so other checkouts can use them. A preview alone changes nothing.

New layouts check the target module's registration, guide and navigation on submission and acceptance. Existing projects can opt in with `maintain --enable-checks`. In [MCP sessions](projects/toolkit/mcp.md), grant one worker `--maintain-module report` or let a reviewer read the existing guide with `--guide-module report`. Both options are off by default. The checks cannot assess the quality of the writing.

## Choose a view

The [release](https://github.com/TOMUIV/common-ground/releases/latest) includes cg.pyz, a VS Code extension, an OpenCode terminal plugin and terminal counts. See [client setup](projects/toolkit/clients/README.md). Codex can use the skill and terminal. Claude Code can also consume counts through its status line. The status line was tested with JSON input only. Editor views read exported snapshots. Refresh Git and export again before relying on a checkpoint.

Keep full dashboards private. For a second device, export only approved results. An offline copy may become stale.

## Verification

Run the core suite from projects/toolkit/scripts.

    python -m unittest discover -v

Run test_live.py, test_desk.py and test_overview.py separately with Playwright and Edge. Pass the generated demo board.html path to test_overview.py. Signing tests use OpenSSH. The ordinary Git workflow trusts repository participants. For signed decisions and receiver checks, see [authority.md](projects/toolkit/authority.md).

Issues and pull requests are welcome. Include the revision, expected behavior, and a minimal synthetic reproduction when reporting a problem.
