# Independent redesign security review

This is the original independent review; the findings below were subsequently corrected and tested. See the resolution record at the end. This source review followed the redesign specification and the implementation plan’s review focus. No hosted systems, credentials, or external providers were accessed. The findings below are from tracing application and PostgreSQL behavior. The coordinating reviewer is running the test suite separately.

| Severity | Location | Failure and required change |
|---|---|---|
| High | scripts/configure_database_roles.py:31, services/worker/main.py:14 | The worker receives unrestricted cross-household CRUD policies for journals, financial imports, children and other family content. The worker entry point substitutes this login for the runtime database URL, including for job execution. Restrict privileged work to explicit claim/maintenance operations and run each payload with enforced household scope. Verify a mismatched tenant gets no private record under actual service credentials. |
| High | packages/domain/curious_relay/jobs.py:116 and 137 | Speech authorization locks token and membership rows with FOR SHARE. The supplied worker role has only SELECT on these tables. PostgreSQL requires UPDATE privilege on at least one column for that lock and rejects the authorized recording job. Implement narrowly authorized transactional checks and run a speech job under the deployed grants. |
| High | packages/domain/curious_relay/api_onboarding.py:173 and 233 | Registration stores a password before verifying the address. Confirming or resending verification activates the originally submitted password, even when a different person registered the address first. Have the mailbox holder set the credential during confirmation or require proof of the original signup as well. |
| High | packages/domain/curious_relay/mail.py:45 and 76 | A permanent recipient failure leaves the same unsent row eligible at the head of the queue on every retry. Later families can stop receiving verification, invitations and recovery. Persist per-message retry time and terminal status and continue with unrelated deliveries. |
| High | packages/domain/curious_relay/api_onboarding.py:269 and 290 | Retried invitations generate independently usable links. Revoking one leaves the duplicate active. Revoking an already accepted invite also rewrites its historical outcome while the membership survives. Serialize and deduplicate issuance per household/address, and reject revocation after acceptance. |
| Medium | packages/api-client/index.ts:141, apps/web/components/RelayApp.tsx:162, packages/domain/curious_relay/api_identity.py:203 | A delayed child-switch or sign-out can act on the replacement cookie. The client clears the expected session before transition, omits binding on these paths and also exempts refresh through /me. Preserve binding on active-session operations, check it on logout, and distinguish initial session discovery from refresh. |
| Medium | apps/web/components/auth/FamilySetup.tsx:30 | Resumed setup ignores the saved child identifier and edits the first child returned by the session. When another profile sorts first, the form can save its voice, module and appearance choices on the wrong sibling. Resolve the persisted child ID and handle a missing/deactivated profile explicitly. |

The proposal and overview routes contain household predicates, permission checks, and transactional decision handling. The agent migration includes a composite household/child reference. Those application safeguards do not compensate for the global worker policy. No conclusion about physical-tablet usability or live SMTP, storage, or model performance follows from this review.


## Resolution record

All seven findings were corrected during this implementation:

1. Removed unconditional worker tenant policies; payload transactions have explicit household scope and limited identifier/boolean dispatch helpers. Real worker credentials read no private rows without context.
2. Added a narrow scoped authorization lock function; actual-role speech and export jobs execute in tests.
3. Email verification now requires the mailbox holder to set the final password and invalidates prior sessions.
4. Mail delivery stores attempts, retry time and terminal rejection, so one bad recipient cannot starve other account links.
5. Invitation issuance serializes per family/address and supersedes prior pending links; accepted invitations reject pending-link revocation.
6. The client preserves active-session binding for child selection/logout/refresh, and logout rejects a stale binding. Client and API regression tests were observed failing before the fix and passing afterward.
7. Resumable setup resolves its persisted child ID, including an explicit unavailable-profile recovery state. Both browser engines verify that a sibling sorting first does not receive the saved child's preferences.

Actual counts and remaining external gates are in [integrated verification](../verification/redesign-2026-11-30.md). This resolution record is based on code and test evidence; it does not claim a separate hosted penetration test.
