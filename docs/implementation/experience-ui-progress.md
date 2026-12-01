# Streamlined family experience UI

Parent routes use the signed-in household and its authorized child list. A child selection travels in the URL so the choice survives refresh and browser history. Child IDs in a URL select records; FastAPI still authorizes every request. A child URL outside the authorized list shows an unavailable state. The parent preview reads profile settings and enabled activities from the parent session. Opening the real child space uses the existing token-rotating endpoint. A restored browser-history document rechecks the active session.

## Feature mapping

| Existing parent tool | Destination |
| --- | --- |
| Family space and child launcher | Overview, with setup, permission-filtered review inbox, scoped routine summary and separate preview |
| Profiles, coach progress, practice notes, chosen preferences, coach defaults, communication starters, journals | Children, scoped to the selected child |
| Daily routines, reminders and templates, goals and rewards | Family plan → Routines & goals |
| Practice confirmations, reward decisions, wishlist links and points corrections | Family plan → Practice & rewards |
| Finance, accounts, snapshots, future scenarios | Family plan → Money & Future |
| Version, transcript and media review | Library → Content review |
| Catalog authoring, imports and revision history | Library → Catalog studio |
| Projects, discoveries, sports, games, help phrases, money lessons | Library → Family activities |
| Household branding and module configuration | Settings → Household preferences |
| Caregiver invitations and revocation | Settings → Adults & invitations |
| Export, erasure and management | Settings → Data controls |
| Developer tools | Settings → Advanced operations for independently authorized platform operators |

Child destinations are Today, Coaches, Explore, My Space and My Goals. Existing module-specific labels and ordering still apply. Today prioritizes an active reading session, equally weighted enabled coach cards, three routine items with access to the rest, an interest prompt, journal access and reminders. Reading continuation uses the authorized session and its recorded responses. Soccer lessons link back to practice, and reported practice still awaits a parent decision. The diary retains explicit saves and the caregiver access notice. Wishlist, reservations and settlement reuse the existing family services.

The Sky & Mint palette uses the design specification's solid color pairs. Existing illustrated profiles map to Vivid and Quiet stays Quiet. Reading and soccer retain their labeled icons. The preview respects the selected child's actual theme, text size and combined household/profile module settings. No private text enters navigation history or browser storage.

## Verification

The first Chromium navigation run failed at the expected old landing path, receiving `/caregiver` instead of `/parent`. The test now covers read-only preview, refresh and a foreign child URL. Separate cases cover staying in a draft on Back, deliberately abandoning it when switching siblings, and restricted parent navigation. Existing cross-tab invalidation, journal conflict, evidence and reward tests remain in place.

Playwright owns isolated synthetic households. Chromium and WebKit runs and remaining physical tablet/hosted gates are recorded in the integrated verification report. An emulated device is distinct from a physical iPad or an observed parent/child usability session.

Local validation on 30 November 2026 included the following runs.

- `npm run typecheck`, `npm run lint`, and `npm run test:client` passed. The client suite exercised seven session-binding cases.
- Chromium and WebKit passed preview, draft Back, restricted navigation, sign-in/diary, auth screen and communication/wishlist cases. The browser regressions found a navigation-helper timing assumption and a prompt after a completed communication form. Both were fixed and rechecked.
- The proposal browser case failed before edit controls existed. Both engines then applied one reviewed, retitled routine on the two chosen weekdays, under the selected child, for zero points. Planning cancellation is available before the worker completes. Reading and soccer suggestions live under parent coach preferences. The family plan and Library expose planner and curator suggestions.
- `npx playwright test --grep 'reflow at phone|parent edits a proposal|resuming setup keeps'` passed all six cases across both engines. The 26 screenshots in `.local/design-review/` cover 390×844, 810×1080, 1080×810, quiet + large text, and double root text size on a phone. Checks verified document width and visible primary button heights. Account creation layout used a first-run options fixture. Family and child screens used the real test API, with response-only preference overrides for Quiet and large text.
- Original raster illustrations live in `apps/web/public/illustrations`. The open book and soccer pitch use local assets. Quiet uses a smaller labeled activity icon in place of the illustrated card background.
