# Experience review — 30 November 2026

Scope: current-run visible review of AJ’s Academy welcome, child Home and parent entry; current Curious Relay sign-in; source review of both repositories. Browser host access was unavailable, so native Chrome was used. No passwords were entered, no account created, and no family record was modified. The reference app's protected parent screens remain a source-only review.

## Captured sequence

### 1. Earlier AJ’s Academy welcome

Local capture: Earlier academy welcome (`01-legacy-welcome.png`; retained locally and excluded from Git).

Strength: recognizable illustrations, colorful subject cards, warm canvas and short purpose labels. Friction: nine equally weighted destinations, finance first, and a separate “Let's Begin” button rather than direct activity entry. Recommendation: carry forward illustration warmth; make Today the primary start, with optional interests in Explore and financial detail in Parent view.

### 2. Earlier child Home

Local capture: Earlier child Home (`02-legacy-home.png`; retained locally and excluded from Git).

The visible page repeats the interest grid in the sidebar, shows multiple summary metrics, and uses repeated “Let's explore” actions. The familiar Home control and encouraging copy are useful. Proposed improvement: give each action a concrete name, reduce competing top-level choices and prioritize continuation, coaches and today's routines.

### 3. Earlier Parent portal entry

Local capture: Earlier parent entry (`03-legacy-parent-entry.png`; retained locally and excluded from Git).

The parent gate is discoverable and clearly distinct from the child Home. It uses a shared parent-password form. No credential was supplied; no finding about the protected live parent interior is claimed. Source review shows parent management categories hidden inside a select menu. Retain role clarity while moving to individual parent accounts and a task-oriented dashboard.

### 4. Current Curious Relay sign-in

Local capture: Current sign-in (`04-current-signin.png`; retained locally and excluded from Git).

The visible page presents only sign-in and explicitly sends first-account creation to a local administrator. There is no Create Account or Forgot Password path. This blocks independent new-family onboarding. The current cream/teal style is orderly but visually restrained compared with the reference. Current browser zoom was 75%; do not infer font-size compliance from this capture.

## Source-grounded findings in the current app

- `apps/web/components/Caregiver.tsx` has 16 parent tabs, Developer tools first, and state-only navigation.
- Selected-child controls are repeated across progress, preferences, journals and practice notes.
- Content review and family review tasks are spread across separate destinations.
- `apps/web/components/RelayApp.tsx` already has five child destinations; preserve their stable role while improving the journeys inside them.
- `packages/domain/curious_relay/cli.py` only creates the first family; `api_identity.py` assumes one active membership on login. A signup button alone cannot satisfy multiple independent families.
- Current LangGraph orchestration and ordinary coach logic are not a multi-agent system. Agent expansion needs its own capability and privacy design.

## Accessibility observations and limits

Color carries much of the legacy subject identity, so retain labels/icons. Its configured cream text on sea-blue button color computes to approximately 3.45:1, below the 4.5:1 normal-text target; final typography/size and rendered states require validation. The proposed revised palette records checked foreground/background pairs in the design document.

Screenshots and source inspection do not prove keyboard order, VoiceOver output, microphone permission behavior, portrait layout, error recovery or full WCAG conformance. Those are explicit implementation acceptance tasks. Browser chrome is present in the exact local screenshots; captures are local review evidence, not assets for publication.

## Reference sources

- [Live earlier app](https://ajsacademy.replit.app/)
- [Earlier app code](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/app.py)
- [Earlier design tokens](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/visuals.py)
- [Earlier model helpers](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/content.py)
- [Earlier historical usability review](https://github.com/bvdsouza13/AJs-Academy/blob/main/docs/ajs-academy-usability-review.md) — historical findings are not automatically current live defects.
- [Proposed design](../../superpowers/specs/2026-11-30-streamlined-family-experience-design.md)
