# Install Common Ground

An agent with terminal access can handle this request from the repository URL. Use a separate checkout of the requested repository. Verify its origin, record the full commit, and inspect the installer and build inputs before executing them. Keep the user's project untouched.

## Install the skill

Use Python 3.10+ and Git. Select the client the user requested or the client running this session. Repeat --client to target several clients.

    python -X utf8 projects/toolkit/scripts/install.py --client codex

Read the preview. Check each resolved destination and the digest. Add --apply to install. Repeat the preview and confirm that all entries are current. Keep any backup paths in the handoff. Reopen a session if skill discovery needs it.

The supported client names are codex, opencode and claude. Paths are ~/.agents/skills, ~/.config/opencode/skills and ~/.claude/skills. An existing Codex copy in ~/.codex/skills is included when targeting Codex. Shared paths are deduplicated. A shared skill directory can affect more than one client.

For an old unmarked bundle, inspect all bundle files before selecting --adopt-legacy. This explicitly permits replacement after a backup. Never use this option to discard edits. Unknown files and changes to marked installations stop the operation.

## In-client entry points

For Codex, also install the chat shortcut unless the user wants only the main skill. Copy skills/cg/SKILL.md into a new ~/.codex/skills/cg directory. If a cg skill already exists, preserve it and report any conflict. Check the copied file against the source. The shortcut needs the common-ground skill. Remove the shortcut separately when retiring the main skill, after checking for edits.

In Codex Desktop, generate the local summary under ~/.common-ground with panel --desktop only when the user or project asks for that view; it is one-shot and must not be started automatically for every session. Keep it private. For OpenCode, the optional [TUI plugin](projects/toolkit/clients/README.md) shows read-only team counts in the session sidebar. Preserve existing client settings. If project rules declare a local coordination entry or store, use only that entry and never write a second store.

## Verify

Use the installed absolute path reported by the installer. Run python -I -X utf8 PATH/cg.pyz layout --help. Confirm the skill and its references are readable. Tell the user the version, verified locations, available commands and any untested client behavior. A successful file check does not prove the host loaded the skill.

Project enrollment, MCP write permissions, editor extensions and remote publication are separate choices. For project setup see [portable.md](projects/toolkit/portable.md). For client views see [clients](projects/toolkit/clients/README.md).

## Retire

Use the same client selection with --remove to preview. Add --apply to move the installed bundle to a backup outside the skill directory. Keep project files and history intact. Restore a backup only into a vacant destination. Multiple destinations are processed individually. After an interruption check each location before retrying.
