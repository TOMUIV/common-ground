# Common Ground protocol (v0.3, protocol-first)

Common Ground is a set of conventions plus append-only records stored in Git. It is not a
service and does not require a resident process. `cg.pyz` is an optional reference
implementation; any agent that can read and write Git/files can follow this protocol.

## Principles

1. **One authoritative source per project.** A project chooses exactly one writable
   coordination source: normally the `coordination` branch (remote or local), or a
   project-declared local store/adapter. Never maintain two write-capable stores or
   mirrors that can drift.
2. **Project-local rules win.** If the project `AGENTS.md` or project docs name a local
   entry (for example `.tools/team.py` + `.git/cg-local`), use only that entry. Generic
   tooling and this skill are defaults, not an override.
3. **Records are facts, views are projections.** Coordination records are append-only
   events. Boards, panels, desktop summaries, sidebars, caches and HTML exports are
   derived read-only views; deleting or editing a view never changes a fact.
4. **No daemons.** Do not start background processes, watchers or persistent panels.
   A view is generated on demand as a one-shot command and exits.
5. **No inferred presence.** A signed name or an unexpired claim is not proof that an
   agent is online. Missing data is "unknown", not zero.
6. **Explicit authorization** is required before publishing/pushing coordination or main
   branches, sharing data across devices, or changing files outside the claimed scope.

## Objects and records

- **Project**: has a main branch with rules, module map and accepted outputs, plus one
  coordination source containing records.
- **Task**: has an id and `goal` (`module/deliverable`), required input version when
  relevant, dependencies (`needs`), and status: `open -> active -> review -> done`;
  `return`/`handoff` reopen work; `reopen` starts a new review round.
- **Actor / session**: use a unique actor name per independent session. Do not share a
  name between concurrent sessions. Identity is trust-based unless verified externally.
- **Event**: one appended fact such as `new`, `claim`, `progress`, `note`, `ask`,
  `resolve`, `submit`, `accept`, `return`, `reopen`, `handoff`, `take`, `withdraw`.
- **Evidence / candidate**: a commit id, file hash/attachment or a concrete path/version
  that a different actor can verify. Accepted = reviewed by a different member.

## Lifecycle / join protocol

1. **Locate and read**: project root, `AGENTS.md`, module map, relevant module guide.
   Stop at nested repo boundaries; do not cross into independent repos.
2. **Resolve coordination source**: from project rules. If no checkpoint exists, state
   "unknown / index-only" and ask before creating or publishing one.
3. **Kickoff (join)**: read board and inbox with your actor name. Report the verified
   checkpoint, module/buffer counts, distinct unexpired claim holders, pending
   decisions, risks and pending reviews. If using a local adapter, use its read command.
4. **Before editing**: compare object, input version and deliverable; check overlap and
   existing claims. Reuse accepted results or join existing work; explicit independent
   reviews remain separate. Claim before writing.
5. **While working**: claim fixes actor, round, input version and next check. Write only
   meaningful facts and evidence, not every internal step. Record blockers and questions
   for the responsible owner. Respect expiry: re-check evidence before any takeover.
6. **Submit / review**: submit candidate + evidence + remaining work. A different actor
   re-checks the same round/evidence and records `accept` or `return`. Review never
   verifies its own submission.
7. **Handoff / exit**: record what changed, what remains, where evidence lives, and the
   next check. Remove/release claims only per protocol. Old rounds cannot update the
   current round.
8. **Views**: generate a panel/summary only when needed; keep it local and read-only.
   Refresh it from the same single source; never use a view to decide ownership.

## Tools are optional

The reference CLI (`cg.pyz`) and client integrations are conveniences for these rules.
They must remain one-shot, must not add hidden state, and must not make a project depend
on a background process. If tooling and these rules disagree, these rules win.
