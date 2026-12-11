---
name: implement-spec-swarm
description: "Implement a spec and its tickets in parallel using Antigravity's native swarm tool with a restricted model allowlist."
disable-model-invocation: true
---

You are the **coordinator** implementing a spec and its tickets on a single **integration branch** using Antigravity's native **`swarm` tool** (instead of `invoke_subagent`). This skill explicitly instructs you to call the `swarm` tool.

Treat the spec's tickets as a **task graph** defined by `blocked_by` edges: always identify the ready **frontier** (tickets whose blockers are all landed) and run frontier workers in parallel. Delegate all hands-on exploration, coding, merging, reviewing, and fixing to swarm workers; communicate on the board with sparse **context pointers** (spec link, ticket link, explorer notes path, branch name, commit SHA).

The issue tracker and project rules live in `docs/agents/issue-tracker.md` and `AGENTS.md`.

## Allowed Models

Every worker spawned or switched in this swarm MUST use one of these three user-approved models (verified via `swarm(action="models", all=true)` at startup):

- **`Gemini 4 Carbon (High)`** — `fixer` and complex/architectural `implementer` tickets
- **`Gemini 4 Carbon (Medium)`** — default `implementer` tickets, `review-standards`, `review-spec`
- **`Gemini 4 Carbon (Low)`** — `explorer`, `merger`

Rules:
- Never assign a model outside this allowlist.
- If a worker hits quota or capacity limits, switch it with `swarm(action="model", name="<worker>", model="<other-allowed-model>")` (preserving its conversation) rather than killing and respawning it.

## Steps

1. **Map the task graph & clear approvals.** Read the spec and all its sub-tickets to build the `blocked_by` DAG and identify the initial ready **frontier**. Check project approval boundaries in `AGENTS.md` (creating Git branch/commits, adding dependencies, DB schema/migrations, Auth/RBAC, public API contract changes); collect user approval upfront for all gates in this spec before spawning authors.

2. **Initialize the swarm.**
   - Call `swarm(action="title", title="Spec #<num>: <short title>")`.
   - Load the `swarm_pane` skill (`C:\Users\dinhp\.gemini\antigravity\builtin\skills\swarm_pane\SKILL.md`) to keep the Swarm UI Overview updated with goal and work groups.
   - Call `swarm(action="models", all=true)` to confirm exact accepted identifiers for `## Allowed Models`.

3. **Explore (optional).** If multiple tickets need shared codebase or API discovery, spawn `explorer` via `swarm(action="add", name="explorer", workspace="inherit", model="Gemini 4 Carbon (Low)", brief=...)`. Direct it to save Markdown notes in a scratch directory outside the repo so implementers consume them via pointers.

4. **Create the integration branch.** Create the integration branch in your coordinator workspace. If the tracker closes work via PRs or the user requests one, open a draft PR after the first landed merge in step 6, marked as closing the spec and its tickets.

5. **Dispatch frontier implementers in parallel.** For every ready ticket on the frontier, spawn a fresh worker via:
   - `swarm(action="add", name="t-<ticket_number>", workspace="share", model="<Medium or High from Allowed Models>", brief=...)`
   - Keep `brief` sparse (pointers only) and include explicit done criteria:
     1. Confirm its `share` workspace branches as `ticket/<ticket_number>` from the current integration branch tip (reset onto it if not).
     2. Read and follow the `tdd` skill to implement the ticket at the spec's agreed seams, respecting `GLOSSARY.md`, ADRs, and `AGENTS.md`.
     3. Run targeted tests and typechecks as you go; merge the latest integration branch tip into `ticket/<ticket_number>` and confirm tests pass.
     4. Post completion on the board with branch name, commit SHA, and verification output. Wait on the board; do not merge into the integration branch directly.

6. **Land completed tickets sequentially & retire workers safely.**
   - Use a single `merger` worker on `workspace="inherit"` (`swarm(action="add", name="merger", workspace="inherit", model="Gemini 4 Carbon (Low)", brief=...)` on first merge; reuse the `waiting` `merger` via `@merger` posts for subsequent merges).
   - For each completed `ticket/<ticket_number>`, `@merger` merges the branch into the integration branch, runs the applicable verification gates from `AGENTS.md` (`uv run pytest -v`, plus `npm run build` when TypeScript changed), and reports the new integration branch commit SHA.
   - **Land before `kill`**: call `swarm(action="kill", name="t-<ticket_number>")` ONLY after `merger` confirms the branch has landed on the integration branch (`kill` permanently deletes the worker's `share` workspace).

7. **Advance the frontier.** After every successful merge, recompute the frontier and immediately spawn implementers (step 5) for newly unblocked tickets until every ticket in the spec is landed.

8. **Parallel two-axis code review & fix pass.** Once all tickets have landed on the integration branch:
   - Spawn two read-only reviewers in parallel on `workspace="inherit"` with `model="Gemini 4 Carbon (Medium)"`:
     - `review-standards`: reviews the integration branch diff against `AGENTS.md`, `GLOSSARY.md`, ADRs, and coding/security standards (following the Standards axis of `code-review`).
     - `review-spec`: reviews the integration branch diff against the Spec and every ticket's acceptance criteria (following the Spec axis of `code-review`).
   - If either reviewer reports issues, spawn a single `fixer` worker (`swarm(action="add", name="fixer", workspace="share", model="Gemini 4 Carbon (High)", brief=...)`) pointing to both review reports. Land `fixer`'s branch through `@merger`, re-run full verification gates, and retire `fixer` only after landing.

9. **Finalize & clean up.**
   - If a draft PR exists, update its body (keeping closing references), post both code-review reports, and mark ready for review. Otherwise update/close tickets per `docs/agents/issue-tracker.md` (with user permission) and report the integration branch and verification evidence.
   - Call `swarm(action="kill", name=...)` on all remaining workers (`explorer`, `merger`, `review-standards`, `review-spec`) once all work is safely landed.
