# API implementation contract

All routes below start `/api`. JSON bodies unless multipart noted. Cookies included; CSRF header `x-csrftoken` from `GET /api/auth/csrf`. Errors use FastAPI `detail` string. IDs are strings. All routes are authenticated and scoped; caregiver routes require caregiver capability. No client-selected household.

The generated [OpenAPI schema](openapi.json) is authoritative for paths and input fields. Run `uv run python -m scripts.export_openapi` then `npm run generate:api` after route changes. The TypeScript wrapper validates route names and selected request schemas against that export; most response payloads currently use explicit frontend types rather than generated response models. The summary below describes the main contracts.

## Child dashboard and rewards

- `GET /dashboard` → `{child:{id,display_name}, brand, demo, points:{balance,reserved,available}|null, routines:Item[], pending_confirmations:number, recent_activity:Item[], provider_status:{transcription:string,generation:string,retrieval:string}}`.
- `GET /wallet` → `{balance,reserved,available,ledger:[{id,amount,reason,created_at}]}`.
- `GET /rewards` → `{items:[{id,title,points}],requests:[{id,title,points,status}]}`.
- `POST /rewards/{id}/request` body `{request_key:string}` → request. `POST /caregiver/rewards/{id}/decision` body `{action:'approve'|'reject'|'cancel'|'fulfill'}`.
- `GET /routines` → `{items:[{id,title,points,completed}]}`; `POST /routines/{id}/complete` body `{}` → updated wallet.

## Soccer

- `GET /soccer/options` → `{skills:string[],equipment:string[],locations:string[]}`.
- `POST /soccer/select` body `{target_skill:string,minutes:number,participants:number,equipment:string[],location:string,space_m2:number,age:number,difficulty:number}` → `{eligible:Drill[],excluded:[{id,reasons:string[]}],demo:boolean}`.
- Drill fields: `id,version,title,description,duration_minutes,min_participants,max_participants,required_equipment,required_space_m2,allowed_locations,setup,steps:string[],coaching_cues:string[],skills:string[]`; The external `version` is the immutable version ID; original catalog revision numbers are separate.
- `POST /soccer/practices` body `{drill_id,drill_version,duration_minutes,request_key}` → `{id,status:'pending',message}`. No child award.
- `GET /caregiver/practices` → `{items:[{id,child_name,drill_title,duration_minutes,status,created_at}]}`.
- `POST /caregiver/practices/{id}/confirm` body `{}` → `{status,awarded_points}`.
- `GET /progress` → `{soccer:{confirmed_practices,by_skill},reading:{completed_sessions,answers,independent_answers,assisted_answers,repeat_answers}}`.

## Reading

- `GET /reading/passages` → `{items:[{id,version,title,text,word_count,topics,estimated_level,age_min,age_max,review_status}],demo}` (never keys/rubrics).
- `POST /reading/sessions` body `{passage_id,mode:'learning'|'independent'}` → `{id,passage,questions:[{id,version,prompt,type,options?:string[]}],status,prior_exposure:boolean}`.
- `GET /reading/sessions/{id}` → same with `responses`, `skipped`, `assistance`.
- `POST /reading/sessions/{id}/answer` body `{question_id,response:string|string[],skip?:boolean}` → `{status,feedback,score:number|null,assistance_classification}`.
- `POST /reading/sessions/{id}/hint` body `{question_id}` → `{hint,stage}`; record assistance before return.
- `POST /reading/sessions/{id}/finish` body `{}` → `{status,awarded_points,message}`; unanswered items must be explicitly skipped; all-skipped yields skipped/no award.

## Journals and media

- `GET /journal` → `{prompts:[{id,text}],entries:[{id,prompt_id,text,created_at}],caregiver_visibility:string,transcription:{enabled,available,provider,reason}}`.
- `POST /journal/drafts` body `{prompt_id,text}` → `{id,revision,text,status}`.
- `PATCH /journal/drafts/{id}` body `{revision,text}` → draft.
- `POST /journal/drafts/{id}/recordings` multipart `file`, `revision` → `{job_id,recording_id,draft_id,revision,status}`. API validates consent & backend availability.
- `GET /jobs/{id}` → `{id,status:'queued'|'processing'|'review_ready'|'failed'|'canceled'|'complete',text?:string,error?:string,draft_revision?:number}`.
- `POST /jobs/{id}/cancel` body `{}` → `{status}`.
- `POST /journal/drafts/{id}/save` body `{revision,text}` → `{id,text,created_at}`. Only this endpoint creates journal entry. Recognition preview never overwrites draft automatically.
- `POST /journal/drafts/{id}/discard` body `{}` → `{status}`.
- `GET /media/{id}` protected streaming/range delivery.

## Lesson transcripts and reviews

- `GET /lessons` → `{items:[{id,title,instructions:string[],media_url:string|null,provider:'local'|'youtube'|null,provider_id:string|null,transcript_status,transcript_version_id:string|null,cues:[{id,start_ms,end_ms,text}],demo}]}`. Untimed transcript has `text` and zero cues; unavailable has none.
- `POST /caregiver/lessons/import` multipart `title`, `rights_basis`, `format:srt|vtt|txt`, `duration_ms`, `file`, optional `media_id`, `provider_id` → `{id,status,transcript_version_id,cues}`. No fabricated media URL.
- `GET /caregiver/review` → `{items:[{id,kind,title,version,status,payload_hash,payload}]}`.
- `POST /caregiver/review/{id}/approve` body `{payload_hash}` → `{status}` (actual human action).
- `POST /caregiver/review/{id}/reject` body `{payload_hash}` → `{status}`.

## Supporting areas

- `GET /explore?kind=...` → `{items:[{id,kind,title,description,url?:string,steps?:string[],status,source_date?:string}],demo}`; kinds `project`, `discovery`, `game`, `sports`, `money_lesson`.
- `GET /help` → `{phrases:[{id,title,text}],trusted_adults:string[]}`. Optional phrase selection remains child-owned, no scoring.
- `GET /goals` → `{items:[{id,title,target,current,unit,kind}]}`.
- `POST /goals` body `{title,target,unit,kind}` → goal (caregiver only).
- `POST /projects` body `{title,notes}` → saved project; `GET /projects` → `{items:[...]}`.
- `GET /caregiver/items?kind=...` → `{items:[...]}`; `POST /caregiver/items` body `{kind,title,payload:{...}}` → item; `PATCH /caregiver/items/{id}` body `{title?,payload?}`.
- `GET /caregiver/journals?child_id=...` → `{items:[...]}` respecting journal permission.
- `POST /caregiver/finance/preview` multipart `file` → preview rows/status/hash. `POST /caregiver/finance/import` body `{preview_id,preview_hash}`.
- `POST /caregiver/finance/projection` body `{starting_balance:string,monthly_contribution:string,years:number,annual_growth:string,annual_inflation:string,currency:string}` → `{nominal_balance,real_balance,total_contributions,assumptions}`; all money strings.

Real-child content visibility requires exact approval; explicit isolated demo may display unreviewed authored sample content with a persistent label. None of these routes may use a browser-selected household.


## Identity, explicit memory and evidence

- `POST /auth/login` and `/auth/reauth` accept email/password. `POST /auth/child` selects an authorized child and revokes caregiver privileges; `POST /auth/logout` revokes the current token.
- `GET /me`, `/children`, `/settings`; privileged profile/settings mutations use dedicated permissions and recent authentication. `/caregivers` direct-password creation is retired (410). Browser first-run and hosted email workflows are described below.
- `/caregiver/memories` provides scoped explicit facts; `PATCH /caregiver/memories/{id}` requires expected revision, retains correction provenance; `DELETE` removes values/history. `GET /memories` exposes only the selected child's explicitly shared facts. No journal extraction.
- `GET /caregiver/evidence?child_id=...`, `POST /caregiver/evidence/observations` and `/reading-corrections` append observations/corrections with actor, time, context and exact resource versions. They do not change points or erase original responses.
- `POST /caregiver/wallet/corrections` uses an idempotent request key and an append-only ledger entry, and cannot spend reserved points.
- Reading passage listing accepts independent optional `skill`, `topic`, `challenge` ceiling and `age` suitability filters. Learning organizers require deliberate `POST /visuals/{id}/exposure?session_id=...`; revealing aids are withheld from independent checks and their use is recorded.

## Reminders, money and derived services

- `GET /caregiver/routine-templates`, exact-hash template preview/apply endpoints, and `GET /reminders` support editable schedules and worker-delivered in-app reminders. Reminder times are household-local; weekday values are 0=Monday through 6=Sunday.
- `/caregiver/money/accounts`, `/goals`, `/allocations`, `/education-plans` and `/education-projection` use exact decimal strings. Dated balance statements and their history are separate from transaction imports. `GET /money/summary` exposes only deliberate child sharing.
- `POST /coaches/{domain}/evidence` explicitly selects demo or live mode. Demo mode cannot be selected by real-household principals. Live mode fails unavailable unless configured; canonical approval/grant checks remain mandatory.
- `/caregiver/integrations/catalog/{id}/enable` and `/disable` attach/revoke exact-version public-catalog processing grants. Private child data cannot be enabled through these controls.
- Developer evaluation routes require `evaluation:run`; ordinary child/caregiver presentation does not expose internal traversal diagnostics.

`GET /caregiver/export` returns scoped canonical records without credentials or session tokens; protected media bytes remain separately downloadable. It is an export, not a complete database/media backup.


## Family accounts and bounded assistance (30 November 2026)

- `GET /auth/options` advertises configured actions. Local `POST /auth/setup` requires loopback transport. Explicit `local_first_run` mode requires an empty installation; opt-in `local_signup` mode permits additional independent families only in synthetic/demo data. Both return a normal scoped session and leave email unverified. Local signup is throttled and returns 409 for an existing email without changing its password or records. New families are empty, never copies of existing/sample records.
- Hosted `POST /auth/register`, `/auth/verification/request`, `/auth/verification/confirm`, `/auth/password/forgot`, `/auth/password/reset` use one-use, purpose-bound challenges. Verification confirmation requires a password chosen by the email owner. Validation errors omit passwords and token inputs. Mail links put tokens in fragments; the browser removes them from the address bar.
- Multiple family memberships yield `family_selection_required` with authorized families. Login repeats with `household_id`; no unrestricted household session is issued. Setup, login and child selection rotate/bind sessions. `/me`, child selection and logout carry the active-session binding.
- `/caregiver-invitations` supports create/list/revoke; `/auth/invitations/accept` checks email and existing credentials or creates new credentials. Reissue supersedes earlier pending links for the same family/address. Accepted invitations cannot be revoked as pending invitations. Permissions are explicit family capabilities; platform-operator authority is separately provisioned.
- `GET/PATCH /onboarding` saves setup state and its explicit child ID. `GET /parent/overview?child_id=...` aggregates only permitted review tasks/counts and performs no approvals.
- `/agents/proposals` prepares bounded planner, curator, reading or soccer suggestions. Read, apply and cancel endpoints authorize the family/child and current source. Apply accepts an edited title and routine weekdays; canonical services apply once. Catalog suggestions remain drafts. Local reasoning is optional; deterministic fallback is identified in the response.
- PostgreSQL policies, composite tenant/child references and distinct runtime/identity/worker logins enforce hosted boundaries. Worker dispatch uses narrow identifier functions; payload work supplies transaction-local household context. See [role installation](implementation/family-accounts-progress.md).

Exact schemas and response variants are in regenerated [OpenAPI](openapi.json).
