# Plan with Relay

Parents can prepare one plan across reading, soccer, routines, discoveries and social stories. Open **Parent → Family plan → Routines & goals → Plan with Relay** and choose a child. Describe what you want to prepare, add any time, equipment or space limits, then select **Ask Relay to plan**.

Relay coordinates the permitted specialists and may ask a follow-up question. Planning runs in the background. Return to the same child to resume after a page reload. The preview identifies the sources, durations, missing results and proposed changes. Use the structured fields for hard limits. An unknown duration stays unknown until you supply an explicitly labelled estimate.

Before approval, you can remove or reorder activities, enter time estimates, choose which changes to save and optionally add a zero-point routine. Save edits to create a new review revision. **Approve these changes** applies that exact preview. A source edit, permission change or changed profile can invalidate it. Rejection and cancellation remain available without applying a stale proposal.

A saved daily plan guides the child's existing Today screen. Story and discovery outputs are private library drafts; they need separate publication review before the child can open them. The supervisor does not publish, award points, send messages, make purchases or process private data in the cloud. Direct child requests are outside this release.

## Reasoning and storage

The architecture adds one coordinating supervisor above the existing reading, soccer, routine-planner and curator roles. Approved-story selection is another restricted workflow tool. LangGraph manages the bounded decision/delegation loop and parent interrupts. PostgreSQL owns runs, revisions, tool receipts and apply receipts. Checkpoints contain identifiers and counters rather than the private conversation. Vector search and a graph database are not required for supervision.

The screen identifies **local reasoning model** or **local rules** mode. Rules mode remains available when an evaluated local model is not configured. It is a guided planner and does not imply model reasoning occurred. Local model artifacts, runtime binaries and credentials must remain outside Git.

## Rollout

`RELAY_SUPERVISOR_ENABLED` defaults to `false`. Enable it only after the functional tests and actual local-model evaluation pass. Existing specialist features continue to work independently. Disabling supervision stops new planning and approval while retaining approved child plans and saved drafts. Scoped inspection, rejection and cancellation remain available through the API.

Runs expire after 24 hours. Plans are for the household's local today; after midnight create a fresh preview. Parent access requires current `settings:manage` and `content:approve` permissions and recent authentication. Household exports retain the parent-visible proposal/result without internal prompts or session identifiers. Existing erasure controls include supervisor runs, receipts and checkpoint state.
