Final prompt

​​# Build Curious Relay: independent coaches with priority diary dictation and soccer transcripts

Build a secure, accessible, iPad-first application in a new repository under the working brand “Curious Relay.” Its central experiences are an independent Reading Comprehension Coach and Soccer Coach, supported by routines, discovery, making, reflection, communication tools, and caregiver-approved goals. The intended audience spans elementary and middle school, broadly K–8; age, content suitability, reading accessibility, and skill difficulty must be configured separately. Do not claim full curriculum coverage or validated educational outcomes from a small demonstration catalog.

Use “Curious Relay” as a configurable working name, with the tagline “Practice. Explore. Make it yours.” The name is a proposal, not a claim of domain or trademark availability. Keep AJ’s Academy or another family-selected display name when imported. The child-facing promise is “Build skills. Follow your curiosity.” The caregiver-facing description is “Guided reading practice, real-world interests, and everyday independence.”

Create a welcoming practice space with an age-respectful visual identity. Younger users may choose more illustrations; older users may choose a quieter theme. Avoid baby talk, compulsory competition, public rankings, or a diagnostic identity. “Relay” must not imply that children race one another. Show specific encouragement based on what happened.

Families must be able to personalize child profiles, modules, routines, interests, content, rewards, and goals without editing code. Children are the primary users; caregivers choose settings, review content, and support progress. Do not add billing or a subscription system merely because this is intended to become a viable product.

Two priority capabilities are required in the first working release: child diary voice-to-text with review before saving, and authorized timestamped transcripts synchronized with recorded soccer lessons and video embeds. The owner explicitly selected recorded lessons and embeds, not genuinely live broadcasts. Implement these alongside the independent coaches, before secondary family modules. Caregivers may disable voice processing, but implementation of this capability is required scope. Source-dependent transcript availability must remain honest.

Implement a working application, not only a plan or mockup. Inspect supplied files and any reference repository first. Explain unavailable credentials or integrations and keep independent features functional. Never invent successful provider calls, current news, account records, or completed verification.

## 1. Scope and existing AJ configuration

- Support one household with multiple child profiles by default. Model household ownership from the beginning so shared hosting can be added deliberately.
- Implement shared registration and multiple live households only if explicitly requested or already required by the supplied specification. Do not add school or clinical portals.
- Treat AJ’s Academy and AJ’s Coaches as one product configuration, not separate apps with duplicate accounts, sessions, histories, or reward systems. Keep the two coach experiences independent. Use AJ’s Academy as a reference for personalization. If existing configuration is supplied, prepare an import that preserves its names, routines, diary prompts, interests, approved links, access choices, points, rewards, and financial assumptions.
- Keep the existing installation and original files unchanged. Do not migrate saved family data without explicit approval of a concrete mapping, preview, backup, and recovery approach. Creating schemas and migrations for the new empty development database is allowed.
- Personal family configuration is private data. Reusable starter templates and public demonstrations must contain synthetic information.
- Existing consent to password-free access does not authorize exposure in a new deployment or transfer to other families. Preserve the old installation’s behavior while separately documenting and configuring the new installation’s access model.

## 2. Required stack and responsibilities

Use these technical choices:

- Frontend: Next.js App Router, TypeScript, and Tailwind CSS.
- Backend: Python and FastAPI.
- Primary application database: PostgreSQL, with SQLAlchemy and Alembic for models and schema migrations.
- AI workflow orchestration: LangGraph in Python.
- Relationship graph: Neo4j.
- Semantic retrieval: Pinecone with application-managed embedding adapters.
- Embeddings: configurable server-side adapter.
- Text generation: independent configurable server-side adapter.
- Image generation: optional configurable server-side adapter, disabled until configured and enabled.
- Transcription: required configurable server-side `TranscriptionProvider`, supporting recorded diary speech and timestamp-capable transcription of authorized lesson media. Implement at least one real backend; keep simulated responses confined to labeled demos/tests. Evaluate self-hosted speech recognition and eligible cloud providers separately. Child-data processing eligibility and effective retention controls must be verified before enabling a cloud route for diary speech.
- Media: protected local filesystem storage in development and an object-storage adapter for deployment, with an S3-compatible implementation.
- Background execution: a durable job queue and separate Python worker. Select and document a maintained implementation that supports retries, atomic claiming, recovery after worker failure, and idempotent jobs. Prefer PostgreSQL-backed infrastructure for the initial deployment unless another broker has a concrete benefit.
- Scheduling: a separate scheduling responsibility that enqueues work using household time zones. LangGraph does not replace this responsibility.

Use compatible supported versions, record them in dependency manifests and lockfiles, and consult current official documentation. Do not use Streamlit for this new application.

Organize the repository with clear boundaries, for example `apps/web`, `services/api`, `services/worker`, `packages/api-client`, `infra`, and `docs`. Share Python domain and integration code between API and worker without duplicating it.

FastAPI owns application rules, permissions, persistence, financial calculations, and rewards. Next.js owns presentation and may provide a thin authenticated proxy, but must not implement a second set of business rules. Generate or validate the TypeScript API client against FastAPI’s OpenAPI schema. Do not expose database or AI credentials to the browser.

## 3. Data authority and database boundaries

Use PostgreSQL as the authoritative source for households, caregivers, memberships, child profiles, settings, journals, routines, completions, points, reward requests, goals, financial imports, content versions, approvals, consent, media metadata, and job status. Include private diary transcription jobs, draft revisions, and separate lesson transcript/cue/version records.

Implement useful explicit memory now: editable interests, accessibility preferences, chosen goals, factual practice history, and authorized resumable sessions. Store provenance, time, visibility, and correction/deletion controls for remembered facts. Keep machine-generated suggestions separate from confirmed profile settings. Assemble only the relevant authorized context for each coach. Do not automatically extract memory from journals, recordings, or every conversation; mem0 and fine-tuning are not required for these first-release capabilities. Bound LangGraph checkpoint retention rather than assuming that short-term state expires automatically.

Use Neo4j for explicit relationships between topics, activities, interests, prerequisites, and approved resources. A practical use case is suggesting an approved robot-building activity connected to a child’s stated space interests. Separate shared learning relationships from private household preferences. Do not infer sensitive traits or diagnoses. Keep private graph records scoped to their household and child.

Use Pinecone to find relevant approved learning resources, distinguishing shared catalog items from household-owned curriculum uploads. Household uploads are private by default and require explicit enablement before external embedding. The first release must not embed journals, diary speech or its transcripts, learner responses, financial records, personal conversations, or private practice-attempt recordings. Approved instructional-lesson transcripts may be indexed in the authorized household/coach scope with explicit external-processing enablement; raw audio/video does not enter the text index. Apply the same child-data processing controls whenever instructional source media contains children. Retrieval over those sensitive personal records is a separate future opt-in capability requiring explicit scope, consent, retention, and deletion controls.

Neo4j and Pinecone are rebuildable derived stores in this architecture. Neither determines permissions, point balances, financial balances, or whether a resource is currently approved or deleted. Store stable canonical IDs and content versions with derived records.

Commit authoritative changes and an indexing event together using a transactional outbox. Workers update derived stores with retries, duplicate protection, version checks, and reconciliation. Do not assume one transaction can atomically commit across all databases and object storage. Core routines, journaling, and rewards must remain usable when optional graph, vector, or generation services fail.

## 4. Product organization, household setup, and accessible design

Organize the child experience into five configurable areas:

- **Today:** a calm home and daily routines/reminders. Place large, equally prominent Reading Coach and Soccer Coach cards on the home page, each with its own next step and progress. Include one small points balance and clear caregiver access. Daily suggestions must not force either coach or gate one behind another.
- **Coaches:** independent Reading Coach and Soccer Coach entry points, goals, sessions, and progress. Preserve each coach’s own constraints and assessment logic. Soccer extends the existing sports practice feature rather than creating a parallel practice history.
- **Explore:** Create & Build, Discover & Learn, approved games, sports-following content, and optional money-learning activities. Use one reviewed content/media library with clear type and domain labels. Game access retains its separate permission rules.
- **My Space:** My Journal and Help & Talk. Co-locate navigation while keeping their data, consent, and purposes separate. Provide an easy Help shortcut throughout the app. Never mine journals automatically for coaching or treat communication practice as an assessment.
- **Goals & Rewards:** child-friendly goals, the single points wallet, wishlists, and reward requests. Merge wishlist redemption with this existing reward service. Keep education and general savings data distinct even when displayed in one area.

The caregiver console has household/profile settings, content and media review, coach progress, approvals/rewards, and optional Money & Future planning for imports and detailed financial reports. Financial planning is supporting functionality, not the child’s main onboarding task. Keep developer/evaluation tools separate from both ordinary child and caregiver flows and protect them with explicit permission.

These groupings consolidate navigation and shared services; they must not erase module permissions, record boundaries, or functional requirements. A project, journal entry, video view, or discovery article is not automatically a reading assessment. An optional combined mission can reuse a topic while recording each coach’s outcomes separately; implement it only after both independent journeys work.

Provide caregiver setup for academy branding, region, currency, language preferences, time zone, child display names, avatars, interests, enabled modules, approved links, routines, rewards, and goals. Deliver an English interface initially unless other translations are requested; keep user-facing strings localizable and do not claim untranslated languages are supported.

Configure reading level separately from chronological age. Give an older learner using simpler text age-respectful topics and presentation; keep subject matter suitable for a younger fluent reader. The eight-year-old, second-grade profile is one starter configuration, not a global product limit. Support picture-led instructions, text-size preferences, predictable navigation, reduced motion, optional sound, and manageable visual density. Do not require a diagnosis or infer ability from one. Avoid requiring a full birth date when an age range or explicit target date is sufficient.

Use large touch targets, high contrast, accessible names and form labels, keyboard support, and understandable loading, empty, error, and offline states. Check iPad portrait and landscape layouts. Let children skip or pause optional activities.

Let caregivers enable, rename, and reorder modules and preview the child experience. Show only enabled modules to the child. Disabling a module must not delete records or leave its protected API operations accessible to that child.

Offer editable templates and preview their effects before applying them. Never overwrite existing configuration silently.

## 5. Authentication, authorization, and privacy

- Use individual caregiver accounts and a maintained authentication/session implementation. Document one coherent identity and session design across Next.js and FastAPI; avoid custom cryptography and duplicated identity systems.
- Prefer a same-origin deployment for frontend and API. Use secure HTTP-only session cookies with appropriate SameSite behavior and CSRF protection for cookie-authenticated mutations. Configure HTTPS, trusted proxy behavior, allowed origins, session expiry, logout, and recovery deliberately.
- Provide a secure first-caregiver bootstrap process that works locally without an external identity-provider account; retain real authentication in local and demo modes. Use maintained local account/session support or an intentionally configured local identity service, with owner-supplied credentials and no authentication bypass. Never include a checked-in, shared, or default production password. A legacy `PARENT_PASSWORD` setting is not the new shared-service account model.
- Enforce rate limits, failed-login controls, and caregiver idle expiry.
- Establish a child-scoped session from an authorized household session. Entering child mode must remove caregiver privileges. Require caregiver reauthentication for privileged actions and protected profile changes.
- Enforce permissions in FastAPI for every protected operation. Hiding a Next.js route, button, or module is not authorization. Protect any Next.js server routes or actions as well.
- Resolve household and child access from authenticated membership and resource ownership. Treat client-supplied IDs and workflow thread IDs only as selectors, never proof of authorization.
- Apply equivalent scoping to SQL queries, graph traversals, vector searches, media, exports, caches, jobs, workflow history, approvals, and checkpoints. Use PostgreSQL row-level policies as additional protection if shared hosting is implemented, with tests using the actual application database role.
- Separate siblings’ journals, points, permissions, and interests. A caregiver’s membership does not automatically grant every possible permission; define who can invite adults, view journals, approve content, export data, and delete records.
- Tell children which caregivers can read their journals. Do not imply confidentiality from authorized caregivers.
- Keep private responses out of shared caches and static page output. Clear account-specific client state on logout and profile changes. Do not cache sensitive family media for offline use by default.
- Minimize sensitive logs and traces. Do not export journal text, recordings, financial records, prompts containing private data, or secrets to observability services by default.

## 6. Functional modules and their shared services

Implement Reading Coach and Soccer Coach as the flagship experiences, detailed in sections 13–18. Both may be disabled by a caregiver, but each must be independently usable when enabled. The remaining modules are configurable supporting areas. Preserve the specific rules below when grouping navigation.

### Flagship Reading Comprehension Coach

Add a distinct reading profile, reviewed passage/question catalog, learning mode, independent-check mode, progressive support, exact-version evidence, and reading-specific progress. Do not collapse it into general Discover & Learn or require soccer-themed passages. See section 13 for its complete required workflow.

### A. Money & Investing

- Teach saving, spending, ownership, diversification, and risk at the configured reading level; learning must work without a real account.
- Allow caregivers to preview and import supported investment-account CSVs. Report invalid, duplicate, unsupported, and incomplete rows explicitly.
- Preserve original imports separately from normalized records and fictional examples.
- Calculate holdings, balances, performance, and percentages only when supported by adequate records. Transactions alone do not establish current holdings or returns.
- Keep sensitive balances and detailed reports in caregiver views; children see only authorized summaries.
- Use deterministic Python calculations with exact decimal or minor-unit monetary arithmetic and explicit currency. AI may explain verified results but must not invent or calculate authoritative balances.
- Do not give personalized investment advice or label particular stocks as good investments. Date and attribute sources and label assumptions and missing information.

### B. Education & Future Planning

- Configure education paths, institutions, region, duration, and expected start dates. Include university, community college, vocational, or other caregiver-selected paths.
- Treat 529 accounts as an optional US-specific integration. Validate all supported holdings and transactions; identify unsupported rows.
- Show balances only when supported by records or clearly labeled caregiver-verified statements.
- Use dated official sources where available for education costs. Estimate full program costs and monthly/yearly contributions under explicit inflation, contribution-timing, and growth assumptions.
- Show investment scenarios without guarantees. Avoid double-counting assets across goals. Keep education accounts and general savings separate and respect restrictions on their use.
- Do not imply education or participation in college sports guarantees a professional career.

### C. My Journal

- Provide editable prompts, including the starter questions “What is the best part of the day?”, “What made you sad or unhappy?”, and “What are you looking forward to tomorrow?”
- Let the child skip questions and save entries with optional photos.
- Implement required diary dictation using the full record, transcribe, review/correct, and explicit-save workflow in section 19. Enable the chosen route only with caregiver settings, provider eligibility where applicable, and understandable consent explaining any external processing. Keep typing available and preserve the child’s meaning. Do not autosave recognition output as a finished diary entry. Avoid unnecessary audio retention.
- Explain authorized caregiver visibility and preserve the original parent’s access when importing AJ’s configuration.
- Show weekly participation. Optional recurring-word/theme summaries must be labeled descriptive, potentially incomplete, and non-diagnostic.
- Never infer emotional scores. Mood labels, if provided, are optional and selected by the child.
- Do not silently send entries to AI providers or index them for retrieval.

### D. My Routines

- Provide editable morning, school, after-school, evening, and chore templates, with illustrated instructions and simple completion controls.
- Configure schedules, reminders, and optional point values. Show available points before completion.
- Preserve completion history, use household time zones, and prevent duplicate awards for a task occurrence.
- Keep point balances separate per child and carry them over indefinitely. Future rule changes must not alter historical awards.
- Clarify whether a reminder is displayed in-app or delivered by an external notification channel. Implement only configured channels and do not claim delivery without evidence.

### E. Soccer Coach and Sports & Activities

- Integrate Soccer Coach into the existing sports functionality, sharing one catalog, practice record, and completion event. Keep Learn, Practice, and Follow areas; Follow may also be surfaced in Explore. Fully implement soccer; other sports may use configured approved activities but must not be presented as equally implemented coaches.
- Offer a manageable set of picture-based activities and optional caregiver-reviewed videos. No autoplay or unrestricted recommendation feeds; disclose external advertising where relevant.
- Support a simple participation record and optional short uploads. Soccer completion requires caregiver confirmation; the upload itself is not confirmation or proof of skill. Record optional observed measures separately. Make reward amount and daily limits configurable; do not grade technique from recordings.
- Configure favorite teams, athletes, and competitions. Attribute and date news and show honest unavailable states.
- Preserve AJ’s soccer preferences and 50-point once-per-day participation rule when supplied.

### F. Create & Build

- Support construction toys, crafts, art, robotics, science projects, and other configured interests.
- Provide approved ideas, materials lists, and understandable instructions.
- Let children save projects and wishlists. Caregivers approve reward eligibility and redemption requirements.
- Offer approved retailer links. Do not claim live prices, availability, or best deals without a reliable authorized source. Do not purchase items.

### G. Discover & Learn

- Offer configurable topics such as AI, science, nature, space, history, and technology.
- Each published item has a short explanation, a dated source link, and an optional hands-on challenge.
- Let caregivers configure sources and review new or AI-generated content before publication to children.
- Use authorized sources only. Do not claim access to private social content or scrape restricted pages.
- Distinguish sourced facts, generated explanations, and fictional examples. Keep reviewed cached content available when live sources fail.
- Reuse the common source, media, and review pipeline for discoveries. A draft explainer must have validated source links and caregiver approval before publication. Implement the two coach GraphRAG workflows first; the discovery-draft workflow is a subsequent use of the same infrastructure.

### H. Games & Play

- Configure approved games, links, schedules, and per-child permissions.
- Keep game access independent of points by default and preserve AJ’s existing arcade link and approval rules when supplied.
- Do not deduct or reset points simply because arcade access is granted.
- Do not embed unchecked content or request third-party game credentials. Indicate when the child leaves the application.
- Explain that the app’s permissions do not necessarily block access to an external game outside the app.

### I. Communication & Connection

- “Help me”: provide a calm visual way to describe a situation, request help, and use editable supportive phrases and trusted-adult references.
- “What might they mean?”: offer optional help exploring ambiguous language, jokes, and sarcasm. Present interpretations as possibilities, not facts.
- Text is the default input. Photos and audio require explicit enablement and understandable consent; remind children to obtain permission before recording another person. Prefer temporary processing and minimal retention.
- “Conversation practice”: use child-selected interests and gentle, editable starters. Let the child and caregiver remove saved interests and phrases.
- Allow pausing or skipping. Do not diagnose, score, rank, or judge conversations or require a particular communication style or eye contact.

## 7. Goals, points, and rewards

- Support caregiver-defined financial and nonfinancial goals with clearly identified actual progress and projections.
- Configure financial amounts, currencies, dates, linked accounts, and assumptions. Keep education savings distinct. Preserve AJ’s age-21 savings target and assumptions only within that household’s imported configuration.
- Identify sources/dates or caregiver-supplied estimates for examples such as a home, car, or vacation.
- Implement an append-only points ledger with integer values, unique completion/award keys, and explicit correcting entries. Protect concurrent awards and redemptions transactionally.
- Define requested, approved, rejected, canceled, and fulfilled reward states, including when points are reserved or deducted. Prevent duplicate deductions and accidental overspending.
- Caregivers configure and approve rewards. A money reward records an approval or fulfillment status; it does not authorize the app to transfer money.
- Keep financial arithmetic, access decisions, point awards, and redemptions deterministic. AI must not directly write balances or grant privileges.
- For new households, use five participation points per qualifying coach activity as an editable starter rule; apply configurable frequency limits and preserve indefinite carryover. Existing AJ configurations retain their 50-point once-per-day soccer rule unless explicitly changed.
- Select one applicable versioned rule for a completion. Never automatically award both five and fifty points or create duplicate events when the same practice is viewed from Today, Coaches, or Explore. Imported historical awards must not be recalculated.
- Reading participation completion does not require correct answers. Define in-progress, completed, skipped, and abandoned states clearly; a deliberate finish/submit after the defined activity is eligible, while partial abandonment does not silently become completion. Record skipped questions and assistance without shame or penalties.
- Soccer points require caregiver-confirmed physical practice. A knowledge quiz, video view, upload, or self-reported session cannot substitute for confirmation.
- Share the points service across modules for each child, while keeping skill evidence and sibling balances separate. A combined mission records its constituent outcomes without duplicate participation awards by default. Do not tie rewards to a comprehension score or convert points into skill mastery.

## 8. LangGraph and background work

Use LangGraph for bounded workflows that benefit from multiple steps and caregiver review. Do not route ordinary saving, task completion, points, or every API request through an agent.

Implement two types of workflow:

- **Coach session:** authorize -> validate constraints -> real graph retrieval -> scoped semantic evidence -> canonical checks -> bounded explanation/feedback -> validate -> present. Detailed GraphRAG requirements appear in section 17. Run deterministic checks and learning-record writes in application services.
- **Content publication:** ingest or draft -> validate -> caregiver review -> reauthorize and revalidate -> publish the exact approved version. Use this for new sources, passage/question packs, drill variants, media, and discovery content.

Caregiver approval attaches to reusable content and enabled capabilities; do not require a new publication approval for every on-demand explanation from an already approved catalog. Keep those responses within reviewed constraints and rubrics. If feedback needs processing a child’s answer through an external provider, require the applicable caregiver enablement and understandable consent. An uncertain answer may remain unscored or request clarification. No new runtime-generated passage may bypass the publication workflow.

- Use a durable PostgreSQL-backed checkpointer in a separate schema or clearly separated tables. Keep workflow state distinct from authoritative application records.
- Store only necessary references and draft data. Define checkpoint retention, deletion, and trace redaction.
- Persist approval against the exact content/version shown to the caregiver. An edit or regeneration invalidates approval when its approved payload changes.
- Authenticate and authorize workflow creation, streaming, history, approval, rejection, and resume. Recheck current permissions and resource versions at publication.
- Design replay and retry behavior explicitly. Side effects need stable idempotency keys and transactional duplicate protection; checkpoints are not an exactly-once guarantee for external actions.
- Reject arbitrary model-generated tool calls, SQL, Cypher, URLs, or permission changes. Expose only narrowly scoped, validated tools.
- Treat retrieved documents as untrusted content, not instructions. Do not permit a retrieved page to alter system rules or authorize actions.
- Run long imports, indexing, transcription, and generation in recoverable background workers. Treat audio/video conversion as bounded work on authorized files only; if FFmpeg is used, configure safe input handling, resource limits, and temporary-file cleanup. Do not use conversion tools to extract unauthorized audio from embeds. Return job IDs and useful status to the UI. Do not depend on an in-process request background task for work that must survive a process restart.
- Configure timeouts, bounded retries, cancellation, concurrency limits, and per-household AI usage limits. Identify external cost only when usage/pricing data supports it.

## 9. Provider adapters and retrieval

Define independent typed interfaces for `GenerationProvider`, `EmbeddingProvider`, required `TranscriptionProvider`, optional `ImageProvider`, and `MediaStore`. Use the same transcription interface with different purpose/ownership/retention policies for diary drafts and lesson content; never merge those data pipelines.

- Configure provider and model selections through validated server-side settings. Keep credentials in environment/secret storage; never expose them as frontend public variables.
- Implement concrete integrations against documented APIs. Do not present interface stubs as working integrations.
- Represent capabilities explicitly: structured output, streaming, tool use, input/output modalities, limits, usage reporting, timeouts, and normalized errors. Handle unsupported capabilities honestly.
- Validate generated output against application schemas and retain provider/model provenance for generated content. Provide an optional separate text-to-speech/read-aloud interface; label reading versus listening support and its effect on evidence. Keep hidden answer keys, rubrics, future hints, and answer-revealing assets out of initial child payloads and public content indexes.
- Never silently switch a child's sensitive data to another external provider. Fallback processing must satisfy the same explicit consent and data-handling settings.
- Image generation is optional. Use approved static illustrations when unavailable. Label generated assets and require caregiver review before adding them to the child’s content library.
- Changing text-generation providers does not require rebuilding stored embeddings. Changing an embedding space does: record model/version, dimensions, similarity metric, preprocessing, and chunking version; re-embed into a versioned destination and support evaluation, cutover, and rollback.
- Use compatible query and document embeddings. Equal vector dimensions alone do not establish model compatibility.
- Separate shared approved content from private household content. Derive Pinecone namespaces and visibility filters server-side; use child-level scoping where applicable.
- Before using any retrieved result in a response or model context, load its canonical record and verify current permissions, approval status, version, and deletion state. Search results are candidates, not authority.
- Keep deletion markers authoritative immediately, then remove derived embeddings, graph records, media, and permitted caches asynchronously with tracked completion.

## 10. Media and data lifecycle

- Store media bytes through the storage adapter and ownership, consent, type, and retention metadata in PostgreSQL. Store opaque object keys rather than permanent public URLs.
- In development, keep uploaded files outside the frontend public directory and serve them only through authorized routes. Prevent path traversal and validate file types, content, and size.
- In deployment, keep object storage private. Authorize uploads, downloads, and transformations separately; validate uploaded content before making it available.
- For sensitive reads that must stop after logout, timeout, or a role change, use an authenticated delivery path that checks current authorization. Do not claim that an already issued presigned URL is automatically revoked by application logout.
- If time-limited signed URLs are used for an approved case, document their residual validity and scope. Avoid exposing them in logs. Already downloaded bytes cannot be recalled.
- Handle interrupted uploads and database/storage failures with reconciliation and cleanup so private orphaned objects do not accumulate.
- Provide authorized export and deletion controls. Cover original files, normalized records, derived stores, checkpoints, and cache invalidation, and explain backup retention limitations accurately.

## 11. Local development, demonstrations, and delivery order

Provide documented local startup, container configuration for PostgreSQL and optional Neo4j, environment examples with placeholders, health checks, and synthetic seed data. Do not commit secrets or real family exports.

Core family workflows must run without cloud AI or Pinecone credentials. Authorized SRT/WebVTT import, transcript review/display, and local demonstration playback must work without cloud transcription. Where a configured self-hosted recognition engine is available, perform real local transcription; label missing models/resources and do not promise all devices can run it at interactive speed. Otherwise show transcription as unavailable and retain typing. Use deterministic fixtures only in explicitly labeled demos/tests; do not silently switch a real request to mock recognition or claim fixtures validate speech accuracy. Offer approved static content and keyword/category browsing independently.

Keep a full synthetic demonstration separate from real household storage. If migrating an existing financial-only demo toggle, preserve its reversibility and label that it does not anonymize other modules.

Implement in working increments:

1. Authentication, household/child profiles, the age-respectful shell, canonical learning/journal/transcript models, protected storage, a single points service, and original seed data. Prepare both coach interfaces and the journal recorder immediately.
2. Complete the priority diary workflow through real capture, a real configured transcription backend, editable review, explicit save, recovery, and audio cleanup. Implement authorized caption import and owned/licensed lesson-media transcription through review and synchronized recorded-video playback. Report provider eligibility, missing credentials, and unverified live behavior separately; do not count fixture transcription as a completed live capability.
3. Complete independent soccer and reading journeys with reviewed materials, constraints, server-side answers, participation records, caregiver confirmation, protected media, and precise diagrams. Integrate the priority soccer transcript panel without requiring every external video to offer an accessible transcript. Verify useful deterministic offline operation explicitly.
4. Implement actual Neo4j traversal, Pinecone retrieval of approved content including permitted timed transcript chunks, at least one real embedding-provider integration and one real generation-provider integration, and both coach LangGraph workflows. Add ingestion/version controls, redacted diagnostics, the evaluation runner, and full journey tests. Missing credentials may leave implemented integrations disabled and unverified; never substitute undisclosed fixtures.
5. Complete supporting daily routines, expanded journal views, communication tools, projects/wishlists, reviewed discoveries, sports following, approved games, and optional Money & Future modules, reusing shared services. Include migration previews and the caregiver review console throughout rather than postponing permissions.
6. Add explicitly optional extensions only after core verification: runtime-generated passage proposals, combined missions, additional AI providers, image generation, and more complete sports/language catalogs. Record remaining scope and limitations honestly.

These are delivery increments, not permission to stop at scaffolding or to omit requested modules silently. Report unavailable external integrations separately from implemented local functionality. Both coach workflows and the evaluation runner are required scope; combined missions and runtime passage generation remain later extensions. The first viable pilot centers on both complete coach journeys, diary dictation, synchronized recorded-lesson transcripts where authorized, caregiver control, and shared progress/rewards. Automatic inferred memory, fine-tuning, and genuinely live-broadcast transcription remain separately scoped future work. Do not advertise comprehensive K–8 coverage or all listed integrations before verifying them.

## 12. Verification and completion

Use synthetic data and provider test doubles for normal tests; make no paid API calls. Live integration checks require available credentials and explicit authorization and must be reported separately.

Use appropriate backend tests, frontend type/lint checks, and Playwright browser tests. Cover:

- Authentication, lockout, session expiry, CSRF, child/caregiver transitions, and sibling isolation.
- Cross-household direct API, media, cache, graph, vector, and workflow access attempts when shared hosting is implemented.
- Configurable modules and settings without deleting historical data.
- Journal saving, caregiver visibility, and consent restrictions.
- Concurrent task completion, point carryover, duplicate requests, correction entries, and reward reservation/redemption states.
- Daily activity limits and scheduling across household time zones and daylight-saving changes.
- Supported CSV validation, duplicate imports, incomplete records, deterministic financial calculations, and separate savings purposes.
- Workflow pause/resume after restart, expired permissions, changed approval payloads, retry safety, and provider failures.
- Indexing lag, stale/deleted search results, embedding-version compatibility, and derived-store recovery.
- Protected uploads/downloads, media access after session changes, retention, and deletion.
- Clear behavior with optional providers disabled and separation of synthetic demonstrations.
- Real iPad/Safari microphone capture and supported audio formats, permission denial, interrupted capture, silent/noisy input, upload recovery, cancellation, duplicate callbacks, late-result protection, explicit journal save, temporary-audio deletion, and isolation between children.
- Authorized caption import, timestamp-capable STT, cue/media version alignment, review, playback seeking/rate/buffering behavior, transcript-unavailable fallbacks, and no accidental publication or indexing of private diary speech.
- Required privacy controls rejected or unavailable at the provider, provider-call timeout/deletion handling, and sensitive-content exclusion from logs/traces. Do not make production data processing depend on an unverified privacy flag.

Start the application, inspect logs for errors and sensitive output, and visually check important child and caregiver flows on iPad-sized portrait and landscape viewports. Never add an authentication bypass for tests or screenshots.

Document architecture, entity ownership, deployment topology, selected authentication and job infrastructure, setup, secrets, provider configuration, media security, backup/recovery, supported imports, migration procedure, known limitations, and operating dependencies.

## 13. Independent coach experiences

Provide Soccer Coach and Reading Coach as independent, prominent experiences. Each has its own profile, goals, activity catalog, evidence, and progress summary. Soccer practice must not require reading activity completion. Reading topics must not be limited to soccer. Interests may personalize either coach without merging their learning records. Apply the application's shared participation-reward policy separately from assessment. An optional combined mission may connect a topic across coaches only after both independent workflows work; record each outcome separately.

Keep the child interface predictable: one main instruction or question at a time, short explanations, generous spacing, optional examples, and clear pause and finish controls. Explain practical selection reasons in plain language. Keep database, retrieval, and model terminology in authorized developer views. Offer separate progress summaries that describe recorded evidence without ranking siblings or treating participation as proof of skill.

### Soccer Coach

Support close control, turning, passing, receiving, shooting, shielding, defending, and spatial awareness. Allow the child or caregiver to select a target skill, available time, solo or partner practice, available equipment, and indoor/outdoor setting. Include available space and participant count when needed. Persist caregiver-defined defaults while allowing an appropriate session-specific choice.

Enforce hard constraints before recommendation or generation. Verify that all required equipment is available, participant limits match, the location is allowed, space is sufficient, and duration fits. Unknown requirements are unresolved constraints, not satisfied ones. Never recommend a six-player drill for solo practice or silently rewrite a source drill's player count. If nothing qualifies, explain which requirements prevent a match and let the user choose what to change. Do not silently relax constraints.

Treat a caregiver-reviewed parent-and-child adaptation as a distinct drill variant with its own stable ID, requirements, provenance, and approval state. Do not invent adaptation relationships. Exclude heading drills from the initial child-facing catalog. Use reviewed instructions or verified reference media for technical movement; do not infer technique quality from an uploaded recording.

Return an eligible drill with a practical explanation of why it fits, setup, ordered steps, coaching cues, supporting citations, and optional reviewed video and setup diagram. Prefer three to five clear steps where practical, without omitting necessary instructions to meet that count. Keep written instructions usable when media or providers are unavailable. Distinguish an exact drill demonstration from a related skill example.

Store each drill's stable ID, title, description, duration, minimum and maximum participants, required equipment, required space, permitted locations, age-suitability range, difficulty, setup, ordered steps, coaching cues, source/version references, origin, and review status. Preserve the reviewed version used for each practice so later edits do not rewrite its history.

Record physical practice as confirmed only after an authenticated, authorized caregiver confirms it. A child may request confirmation; pressing a child-facing completion button alone must not create confirmed practice. Record learner, drill/version, timestamp, duration, confirmation status and actor, stable completion-event ID, and a synthetic-data flag where applicable. Support correction without silently replacing the original record.

Offer optional measurable observations separately from participation: metric, value, unit, observer, context, timestamp, and associated skill/practice. Show descriptions such as “Practiced passing three times,” with observations displayed in context. Do not infer soccer mastery from completed drills, quiz answers, points, or one observation. Recording an observation is optional and must not block otherwise valid practice completion.

### Reading Coach

Support recall, sequencing, main idea, inference, cause and effect, and summarizing. Allow skill selection, topic preference, and adjustable passage challenge. Begin with reviewed short passages around 80–150 words in the initial second-grade-style starter pack; make length configurable for later packs. Provide retelling and sequencing tasks alongside questions. A passage about a topic does not itself assess a reading skill: identify the question or task that supplies the evidence.

Keep content suitability, reading accessibility, target skill, and challenge level separate. Chronological age must not force a reading level, and simpler wording must not force childish topics or presentation. Explain grade/reading-level labels as reviewed estimates rather than guarantees. Use reviewed seed passages for the first release. Runtime generation of passages is a later capability with its own review and publication requirements.

Give every passage a stable ID, title, text, word count, estimated level, suitable audience/interests, origin, review status, and immutable version. Give every question a stable ID, target skill, prompt, type, acceptable answers, grading rubric, evidence locations, progressive hints, and exact passage version. Version question wording and rubrics too. Pin an attempt to the exact passage and questions shown; later content edits must not silently change grading or evidence.

Keep hidden answer keys, acceptable-answer lists, rubrics, and answer-revealing metadata server-side. Exclude them from initial frontend responses, page source, serialized server data, and ordinary child-accessible endpoints. Return only the question, permitted materials, and feedback appropriate to the current stage. Do not rely on visually hiding answers already delivered to the browser.

Support multiple valid phrasings for open-ended responses. Ground feedback in the displayed passage and a reviewed rubric; distinguish exact-answer checks from interpretive judgments. If a response is ambiguous, ask a short follow-up or mark it unresolved rather than forcing a confident score. Preserve the original response and any clarification. Provide evidence-based feedback without diagnosing ability or presenting a low-stakes exercise as a standardized assessment.

Provide two explicit session modes:

- Learning mode may offer worked examples, illustrations, read-aloud support, strategy videos, and progressive hints before questions.
- Independent check initially shows the passage and question without hints, worked examples, or answer-revealing visuals. Help remains available afterward; using it changes the affected result's assistance classification rather than preventing participation.

Record assistance at question level, including hint stage, examples, relevant media, read-aloud use, and when help was introduced. Track reading and listening-supported work distinctly. A session's initial mode must not cause assisted answers to be reported as independent. Watching a strategy video is participation or preparation, not demonstrated comprehension. Where visual interpretation is the stated assessment target, identify permitted visuals explicitly rather than applying a blanket image ban.

Record prior exposure to the same passage, question, worked answer, or answer-revealing aid. A later unaided retry must not be described as fresh independent evidence. Keep first-exposure and repeat-attempt summaries distinguishable. Use deterministic checks for constrained answer formats and reviewed rubrics for open responses; label model-assisted grading and permit caregiver review or correction without overwriting the original attempt.

Record learner, question/version, passage/version, response, timestamps, assistance, reading/listening mode, scoring method, score where justified, explanation, and synthetic status. Define completion without requiring every answer to be correct. Distinguish completed, skipped, paused, and abandoned attempts. Show understandable evidence such as “Answered four of five sequencing questions independently”; do not claim mastery from one attempt or completion alone.

The default qualifying reading activity requires at least one submitted answer or retelling/sequencing action and deliberate final submission; remaining items must be answered or explicitly skipped. An entirely skipped activity is recorded as skipped rather than silently awarded completion points. Correctness does not determine participation eligibility.

## 14. Coach media and instructional visuals

Use a caregiver-curated video catalog. Do not expose unrestricted video search or automatically substitute unreviewed recommendations. Store stable IDs, title, provider, provider ID or URL, creator, language, duration, age-suitability review, embed permission/support, availability, last-check time, and review state. Store segment boundaries, description, transcript status/source, and review state separately.

For each candidate video, provide an authorized workflow to verify identity, availability, and supported embedding; associate relevant skills or drills; review a segment and description; attach permitted transcripts or original curator notes; and approve publication. Label associations as exact demonstration, related skill example, or general explanation. A related video must not override the selected drill's requirements. Create provenance relationships only when supported.

Use relevant start/end timestamps only when verified. A title or URL alone does not establish what a video teaches. If no permitted transcript is available, offer authorized caption import or transcription of an owned/licensed original through section 20. If neither route is available, mark the transcript unavailable and retrieve only reviewed curator notes. Never invent transcripts, timestamps, or transcript-derived evidence. Preserve timestamp and source information when indexing permitted transcripts.

Use provider-supported embeds. Do not download or rehost third-party media without permission or promise ad-free playback or control over provider recommendations. Preserve written instructions when a video disappears; show an honest fallback and retain availability history. Include a short “what to watch for” explanation and pause-and-practice instructions where useful.

Use SVG, HTML, or a diagram renderer for precise instructional visuals: field layouts, cones, players, balls, movement arrows, numbered setup, story maps, sequence cards, and cause/effect organizers. Render validated structured data. Check labels, player counts, equipment, positions, and arrows against the reviewed activity. Use reviewed diagrams or verified reference media for technical movement.

Use optional image generation for illustrative story scenes, friendly concept images, or motivational artwork. Do not rely on it for precise body mechanics, foot placement, measurements, labels, instructional arrows, or answer keys. Generate in the caregiver workflow, cache results, record status and provenance, and require review before child-facing publication. Provide static or text/SVG fallbacks.

For visual assets, record stable ID, type, protected storage reference, alt text, authored/generated/licensed origin, generation prompt/model where applicable, source/version references, review status, answer-revelation flag, and associated question IDs. Record cost only when supported by provider data. Generated artwork is a learning aid, not factual evidence; cite underlying reviewed text when explaining factual concepts.

Ensure passage illustrations match the text without introducing misleading characters, events, or facts. Hide answer-revealing visuals during independent checks unless visual interpretation is the explicit task; record any later exposure as assistance. Apply these rules to diagrams and video examples as well as generated images.

Provide “Read instructions,” “Watch an example,” and “See the setup” controls as applicable. Use no autoplay, large playback controls, reduced-motion support, captions or text alternatives where available, and meaningful alt text. No required media step may block an otherwise usable lesson. Label unavailable accessibility alternatives honestly rather than claiming they exist.

## 15. Coach seed content and progression

Create original, explicitly labeled demonstration content in storage separated from real family data. Include one fictional learner with two profiles, the eight initial soccer skills, the six reading skills, equipment entities, and six interests: soccer, building/construction toys, space, animals, friendship, and science. Mark synthetic practices and attempts visibly and structurally. Do not present them as the user's history.

Provide 10–15 original soccer drill cards and 10–15 original second-grade-style passages, with three questions per passage. Add a modest supplemental pack of three upper-elementary-interest passages and three middle-school-interest passages, each with three questions and explicit reading-accessibility estimates. These packs demonstrate adaptable topics and challenge; they do not constitute a validated kindergarten-through-eighth-grade curriculum. Retain age-respectful presentation for older learners using simpler text.

Represent authorship and review honestly. Original sample instructions, passage levels, questions, rubrics, and media associations require caregiver/educator review; generation or software validation must not be labeled professional review. Support draft, pending-review, approved, rejected, and retired content states. Make unapproved samples available in the clearly labeled demonstration context; require actual approval before publishing them into a real child's catalog.

Include four soccer setup diagrams and four reading organizers or illustrations with associated activities and accessibility text. Prepare catalog slots for three soccer videos and three reading-strategy videos, with one reviewed segment per verified video. If identity, availability, segment content, or review cannot be established, leave the item pending or unavailable. Do not invent links, segment evidence, or completed review to satisfy counts.

Support expansion to 25 soccer resources and 25 reading resources without manufacturing external documents or forcing an arbitrary graph size. Keep stable IDs, versioned sources, usage status, provenance, and review states as the catalog grows. Preserve short passages intact and maintain exact question-to-passage links.

Offer caregiver-adjustable goals and next-step suggestions based on recorded activity and skill evidence. Describe the evidence supporting each suggestion. Keep repeated practice available even when excluding previously completed material is an optional recommendation filter. Do not automatically advance difficulty from points or completion counts, and allow the learner to revisit easier material. Any future mastery rule must be explicit, based on multiple relevant observations, and presented with its limitations rather than as a diagnosis or professionally validated judgment.

## 16. Coach graph and evidence model

Implement both coach domains in Neo4j while keeping PostgreSQL authoritative for application records, content versions, permissions, approvals, attempts, observations, and completion events. Neo4j contains rebuildable content relationships and minimal household-scoped learner projections. Never derive access rights, authoritative progress, or point balances from a potentially stale projection.

Use these node classes:

- Shared content and learner references: `Learner`, `Topic`, `SourceDocument`, `Chunk`, `Video`, `VideoSegment`, `VisualAsset`.
- Soccer: `SoccerProfile`, `SoccerSkill`, `Drill`, `Equipment`, `SoccerPractice`, `SkillObservation`.
- Reading: `ReadingProfile`, `ReadingSkill`, `Passage`, `Question`, `ReadingAttempt`.

Keep soccer and reading skills, profiles, activities, and progress distinct. Shared topics can connect interests across domains without making either coach a prerequisite for the other.

Implement these supported relationships:

```text
Learner -HAS_PROFILE-> SoccerProfile
Learner -HAS_PROFILE-> ReadingProfile
Learner -INTERESTED_IN-> Topic
SoccerProfile -TARGETS-> SoccerSkill
Drill -DEVELOPS-> SoccerSkill
Drill -REQUIRES-> Equipment
Drill -SUPPORTED_BY-> Chunk
Learner -PERFORMED-> SoccerPractice
SoccerPractice -USED-> Drill
SoccerPractice -HAS_OBSERVATION-> SkillObservation
SkillObservation -EVALUATES-> SoccerSkill
ReadingProfile -TARGETS-> ReadingSkill
Passage -HAS_QUESTION-> Question
Question -ASSESSES-> ReadingSkill
Question -ANSWER_SUPPORTED_BY-> Passage
Passage -ABOUT-> Topic
Learner -MADE-> ReadingAttempt
ReadingAttempt -ANSWERS-> Question
Chunk -PART_OF-> SourceDocument
Passage -DERIVED_FROM-> Chunk
Drill -ADAPTED_FROM-> Drill
Video -HAS_SEGMENT-> VideoSegment
VideoSegment -DEMONSTRATES-> Drill
VideoSegment -TEACHES-> SoccerSkill
VideoSegment -TEACHES-> ReadingSkill
VideoSegment -SUPPORTED_BY-> Chunk
VisualAsset -ILLUSTRATES-> Drill
VisualAsset -ILLUSTRATES-> Passage
VisualAsset -EXPLAINS-> SoccerSkill
VisualAsset -EXPLAINS-> ReadingSkill
VisualAsset -BASED_ON-> Chunk
```

Create provenance relationships only when supported; original passages need not have external source ancestry. Record exact versus related demonstrations using `match_type`. A reviewed drill adaptation is a separate versioned entity with its own constraints. Record relationship provenance and review status where interpretation is involved.

Give every entity a stable canonical ID. Distinguish entity identity from immutable version identity. Add uniqueness constraints and idempotent upserts using appropriate scope and version keys. Scope private nodes and traversals by household and child; shared content relationships must not expose private learner paths.

Preserve these canonical fields and project only fields needed for graph queries:

- `Drill`: title, description, duration, minimum/maximum players, equipment requirements, space, allowed locations, age range, difficulty, setup, ordered steps, coaching cues, origin, version, review status.
- `SoccerPractice`: learner/drill IDs and version, timestamp, duration, parent confirmation, completion-event ID, synthetic flag.
- `SkillObservation`: skill, metric, value, unit, observer, context, timestamp; distinguish observations from mastery claims.
- `Passage`: title, text, word count, estimated grade, origin, version, review status. Reading-level estimates are reviewed estimates, not guarantees.
- `Question`: prompt, type, acceptable answers, grading rubric, evidence locations, progressive hints, exact passage version. Keep answer keys and rubrics server-side.
- `ReadingAttempt`: learner/question IDs and versions, timestamp, response, assistance used, reading/listening mode, score, grading explanation, synthetic flag. Keep raw responses and sensitive assessment detail in PostgreSQL unless a specific authorized graph query requires a minimal projection.
- `SourceDocument`: title, publisher, URL or local reference, domain, owner/household, visibility, usage status, content hash, version, publication state, ingestion state, and `graphrag_ready` state.
- `Chunk`: stable chunk/version ID, source ID/version, text, section/page, embedding configuration/version.
- `Video`: title, provider, provider ID or URL, creator, language, duration, age-suitability review, embed permission, availability, last check, review status.
- `VideoSegment`: start/end seconds, description, transcript status/source, review status.
- `VisualAsset`: type, protected object reference, alt text, origin, generation prompt/model where applicable, source/version references, review status, answer-revealing flag, associated question IDs.

Keep private learner responses out of shared content indexes. Diagrams and generated illustrations are learning aids; they are not substitutes for supporting textual evidence.

## 17. GraphRAG retrieval and ingestion

Implement a bounded LangGraph coach workflow:

1. Authorize the learner, selected coach, and requested operation.
2. Validate intent and constraints into a typed schema.
3. Execute parameterized Neo4j query templates that traverse relevant skill, activity, equipment, question, and evidence relationships.
4. Retrieve Pinecone evidence restricted to eligible source/chunk IDs and the selected coach domain.
5. Load canonical records and verify current ownership, permissions, readiness, approval, version, and deletion state.
6. Assemble supported chunks and actual graph paths; generate a structured response through the configured generation adapter.
7. Validate activity constraints, response structure, citation IDs, and evidence support before returning results.

A Neo4j existence check followed by metadata-only vector search does not satisfy GraphRAG. Record actual graph paths and use their results in selection or evidence assembly. For reading, select assessed skills through questions and their passage versions; a passage topic alone does not establish skill coverage. Never execute unrestricted model-generated Cypher.

Enforce hard constraints deterministically before generation and again before display. All required equipment must be available; unknown requirements remain unsatisfied. Respect players, time, location, space, and reviewed age/difficulty suitability. Never silently relax constraints or change a documented drill. When no activity qualifies, explain the missing requirements and let the user choose a change.

For open factual questions, semantic retrieval may precede bounded graph expansion. Apply the same authorization, domain, approval, and version checks. Missing evidence must produce an honest knowledge gap, not invented citations. Treat retrieved text as untrusted data.

Use separate soccer and reading namespaces for explicitly shared approved content. Support household-owned curated learning resources in household-and-coach namespaces when their external indexing is enabled; enforce child visibility server-side. This does not authorize indexing private journals, diary audio or transcripts, learner responses, financial records, personal conversations, or practice-attempt recordings. The permitted exception is reviewed instructional-lesson transcript text with appropriate authorization and purpose-specific scope; raw audio/video remains outside the text index. Derive namespace names and filters from authenticated context, never arbitrary client input. Separate incompatible embedding spaces through versioned destinations and the existing migration controls.

Return source title, authorized URL/internal source view, supporting excerpt or section, and stable source/chunk/version IDs. Explain activity suitability in plain language. Restrict technical traces to authorized developer/evaluation views: actual graph paths, chunk IDs, filters, available scores, timings, versions, and provider mode. Do not fabricate paths or expose hidden answers through traces accessible to children.

Use permitted transcript chunks or reviewed curator notes for video evidence. A title or URL is not evidence of unseen contents. Preserve supported timestamps, distinguish exact from related demonstrations, and never let video requirements override the selected drill. Missing transcripts and unavailable videos must retain honest statuses and written fallbacks.

Support approved local Markdown, plain text, text-based PDFs, and structured manifests. Require manifest fields `source_id`, `title`, `domain`, `location`, `publisher`, `usage_status`, `version`, `owner`, and `visibility`. Caregiver uploads are household-private by default; ordinary caregiver approval does not authorize global sharing. Publishing shared library material requires explicit owner/admin authorization and appropriate usage status. Explain external embedding processing and obtain the configured enablement before indexing household uploads. A manifest URL is a reference, not proof that evidence was ingested. Do not automatically scrape or republish third-party resources.

Implement extraction, boilerplate cleanup, section-aware chunking with configurable size/overlap, embeddings, Pinecone upserts, graph entities/relationships, and version tracking. Keep short passages intact, questions linked to exact passage versions, and drill steps associated with their constraints.

Use a retryable, versioned ingestion job driven by the transactional outbox. Track pending, processing, failed, and ready indexing states independently of caregiver publication approval. Approved local content may be published for deterministic browsing and practice while cloud indexing is pending or unavailable; do not make core publication depend on Pinecone credentials. Track `graphrag_ready` separately for each exact source version. Verify required graph records, relationships, chunk IDs, embedding compatibility, and vector search freshness before declaring that version ready for live GraphRAG; successful write acknowledgments alone are insufficient. Support bounded verification retries and report incomplete readiness honestly.

Activate a version for live retrieval only after its required indexing writes and checks succeed and canonical checks confirm it is still current, approved, and accessible. Approval must cover the exact published payload/version. If a newly published version is not yet indexed, make its live GraphRAG path unavailable rather than silently using the retired version; approved deterministic practice can continue. Preserve historical version snapshots needed for pinned attempts separately from new-recommendation eligibility. Exclude retired or deleted versions from new retrieval immediately through canonical checks, then remove obsolete projections asynchronously with tracked completion. Protect against delayed jobs restoring stale content through version checks, tombstones, and reconciliation.

Provide an explicitly selected offline demonstration using seeded entities and actual deterministic traversal of seeded relationships through the same service contracts. Use local materials, diagrams, and labeled deterministic provider fixtures. Never silently switch live requests to offline mode. Offline traversal verifies local logic, not live Neo4j connectivity, Pinecone semantic retrieval, or external model quality. Keep synthetic learner records separate from real household storage.

## 18. Evaluation and coach acceptance

Build an evaluation runner comparing vector-only RAG, graph-plus-vector RAG, and a filtered-vector baseline. Use the same versioned corpus, questions, generation model/settings, and comparable candidate/context budgets. Document graph expansion, filtering, extra calls, and budget differences. Keep user-facing safety checks in all production paths; isolate experimental ablations from child access. Attribute improvements cautiously rather than assuming graph traversal caused them.

Include at least ten labeled cases across both coaches: definition lookup; solo versus partner; equipment; time; target soccer skill; target reading skill and grade; topic preference; completed-material exclusion; missing evidence; and no eligible activity. Add four multimedia cases: exact versus related demonstration, missing transcript, unreviewed media exclusion, and answer-revealing visuals during an independent check. Specify acceptable evidence IDs/sets and expected outcomes before running evaluations.

Measure constraint satisfaction, retrieval against expected evidence, citation validity, evidence support using a transparent rubric, correct no-result handling, and latency. Distinguish automated checks, model judgments, and human review. Mark evaluations not run until executed. Record corpus/model versions, retrieval configuration, execution mode, timestamps, and failures. Export actual results to JSON and CSV; never invent percentages or represent deterministic fixture scores as live retrieval quality.

Provide a script reporting actual nodes and relationships by type, with content, learner projections, and media counted separately. Do not force graph size or fabricate external resources to reach a count.

Test wrong-coach leakage, hard constraints, passage/question version mismatches, hidden-answer exposure, unsupported citations, stale chunks, partial ingestion, unavailable providers, unreviewed media, invalid associations/timestamps, premature answer-revealing visuals, and missing-media fallbacks. Reuse the application’s privacy, authorization, and reward-idempotency tests.

Verify complete independent soccer and reading workflows. Soccer includes constraint-based selection, grounded instructions, optional media, parent-confirmed completion, and one canonical reward event. Reading includes reviewed passage selection, one question at a time, evidence-based feedback, recorded assistance, and completion independent of perfect scores. Report offline and live verification separately, preserve unverified statuses, and provide a five-minute demonstration script with actual graph counts and remaining limitations.

## 19. Required diary dictation

### Child workflow

Make child diary dictation a required first-release workflow, not an optional extension deferred behind secondary modules. Implement it alongside the first complete coach journeys after authentication, child profiles, protected storage, and journal permissions exist. Build the real transcription integration and recovery behavior even when unavailable credentials or provider eligibility prevent live activation; report those restrictions honestly. Keep the two coaches independently usable and preserve typed journaling throughout.

For each diary prompt, offer “Speak my answer” and typing. Use a predictable flow: start recording, speak, stop, transcribe, review or correct, then explicitly save. Let children skip prompts, discard a recording, rerecord, or deliberately append another recording. Preserve existing typed text. Never automatically replace a diary entry, submit recognized text, rewrite the child's meaning, or infer emotions, diagnoses, personality, or ability from their voice. Show which authorized caregivers can read the saved diary.

Require caregiver enablement for the selected processing route and explain external processing understandably before the first recording. Browser microphone permission is a separate technical permission. Request microphone access only after an explicit action, with `getUserMedia({audio: true})` over HTTPS or an appropriate local secure context. Show recording status and elapsed time, with large Stop and Cancel controls. Handle denied permission, an ignored permission prompt, absent/busy hardware, and capture interruption without losing the text draft. [Microphone API requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

Detect available capture APIs and supported MIME/container/codec combinations at runtime using `MediaRecorder.isTypeSupported()` where supported. Record the actual `MediaRecorder.mimeType`; handle constructor and recording failures even after a positive support check. Do not hard-code Safari as MP4-only: WebKit added WebM/Opus recording support in Safari 18.4. Select a format the chosen adapter accepts or that the backend can safely convert. Keep a visible typing fallback; do not promise universal browser `SpeechRecognition`, offline recognition, or background capture. [MIME checks](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/isTypeSupported_static), [WebKit formats](https://webkit.org/blog/16574/webkit-features-in-safari-18-4/), [SpeechRecognition limitations](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition)

Use configurable recording-duration and upload-size limits. For the initial implementation, finish capture and submit the completed recording for transcription. Await final recording data before finalizing the upload. If using chunked uploads, attach sequence numbers and checksums, deduplicate retries, and reassemble a complete recording in order. Individual `MediaRecorder` blobs are not guaranteed independently playable, and chunk arrival intervals are not a reliable duration clock. Handle unexpectedly large or delayed chunks. [Recording specification](https://www.w3.org/TR/mediastream-recording/), [Recording events](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/dataavailable_event)

Distinguish recording, uploading, queued, transcribing, review-ready, failed, canceled, and saved states. Stop microphone tracks and release temporary playback URLs when capture ends, is canceled, or the profile/session changes. Preserve recoverable draft state while clearly reporting incomplete audio. Do not promise that an interrupted browser session can recover audio that never reached durable storage.

Treat machine transcription as a draft. Allow correction, deletion, rerecording, and optional local audio replay before saving. Show an honest empty-speech result when appropriate; silence or background noise must not produce invented diary text. Do not display a numerical confidence score unless the provider actually supplies a documented measure, and do not present language-detection probability or token log-probability as the probability that a sentence is correct.

Assign a recording ID, transcription-job ID, draft revision, household, child, and prompt reference. A new recording, cancellation, manual edit, logout, or profile change must prevent late results from overwriting the current draft. Store accepted text as the journal record through the existing authorized save flow. Keep recognition output and child corrections distinguishable where needed for recovery without accumulating unnecessary private histories.

### Shared transcription service, privacy, and verification

Implement a server-side `TranscriptionProvider` interface reused by authorized transcription workflows, with separate purpose, ownership, retention, and publication policies. Sharing an adapter must not put private diaries into the learning-resource index. Require:

- A capability contract for supported formats, languages, duration/size limits, prerecorded versus realtime operation, optional timestamps, confidence measures, cancellation, deletion, and retention controls.
- A normalized result containing text, source/job identity, language, optional timed segments, provider/model/version, processing status, and supported usage/error details. Preserve missing values explicitly rather than fabricating them.
- Authenticated uploads, content/type validation, bounded media conversion where needed, recoverable worker jobs, timeouts, bounded retries, duplicate protection, and authenticated callbacks or polling.
- Server-side credentials and minimum necessary provider payloads. Do not send household names, diary history, or unrelated profiles as recognition context. Do not expose permanent API keys in browser bundles, public environment variables, logs, or URLs.
- Cancellation/version checks before applying every result, including duplicate or out-of-order callbacks. Cancel remote work when supported; otherwise discard late results and schedule cleanup without claiming the provider stopped processing.

Implement at least one real deployable transcription backend. A local/self-hosted Whisper-compatible implementation is a practical default candidate for diary speech while cloud child-data eligibility is unresolved; evaluate its actual resource needs and accuracy, and distinguish real local inference from fixtures. If a cloud route is selected, implement its documented API without copying credentials from source documents. Evaluate ElevenLabs as a candidate using its current official API documentation and suitable nonprivate test material. Current documentation lists Scribe v3 for prerecorded transcription and Scribe v3 Live for realtime work, with older variants still available. Pin an explicitly selected supported model rather than relying on a changing default. Batch transcription accepts common recorded formats, including AAC, M4A, WebM, WAV, and MP4 media, and can return word timing. Realtime uses its documented PCM or mu-law encodings; browser recording blobs must not be relabeled as raw PCM. Do not infer child-speech accuracy from general vendor benchmarks. [STT capabilities](https://elevenlabs.io/docs/overview/capabilities/speech-to-text), [Realtime API](https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime)

Before processing real child speech, verify the applicable account agreement, age/use eligibility, processing region, training controls, retention, and deletion behavior. An existing subscription or caregiver consent alone does not establish these. ElevenLabs' public terms restrict under-18 use; its public privacy policy distinguishes business-customer processing under separate contracts. Keep child-data transmission disabled until the applicable arrangement permits the intended use. Do not assume that an API integration bypasses these restrictions. [ElevenLabs terms](https://elevenlabs.io/terms-of-use), [Privacy policy](https://elevenlabs.io/privacy-policy)

Treat retention, training opt-out, and deletion as distinct controls. ElevenLabs documents default STT retention and selective enterprise Zero Retention Mode through `enable_logging=false`; its realtime API can warn that this request was not honored while continuing to log. Verify account eligibility and effective settings before sensitive capture, and stop a session if a required privacy control is rejected. Do not silently downgrade to retained processing. Record the account's training choice without promising that every plan defaults to no training. [Zero Retention Mode](https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode), [Training controls](https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models)

If OpenAI is considered instead, its under-18 guidance requires Zero Data Retention before processing personal data of children under 13 or the applicable digital-consent age. Verify API organization/project approval and endpoint behavior; do not treat a ChatGPT subscription label as evidence these controls are active. [OpenAI under-18 guidance](https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance), [API data controls](https://developers.openai.com/api/docs/guides/your-data)

Delete application-held raw audio after acceptance or discard by default, with a short documented expiry for failed/abandoned jobs. Retaining recordings requires a separate explicit setting. Cover uploaded chunks, converted copies, temporary files, playback URLs, provider artifacts, and backups accurately. Track deletion completion and failures. ElevenLabs exposes transcript deletion, but do not infer from that endpoint alone that all audio, logs, or backups were removed. Exclude diary content from traces, analytics, graph/vector indexes, and external memory services by default. [Transcript deletion](https://elevenlabs.io/docs/api-reference/speech-to-text/delete)

Keep realtime dictation optional after the reliable recorded flow works. Normalize provisional and committed segments, replace provisional text rather than duplicating it, and keep provider updates separate from child edits. Validate encoding, reconnect behavior, final flush, cancellation, and session limits. If direct browser streaming is later justified, issue only scoped short-lived credentials through an authorized backend; preserve the same privacy checks.

Verify actual iPad/Safari capture as well as automated service behavior: permission denial, microphone interruption, incompatible formats, network loss, retries, empty speech, duplicate callbacks, cancellation, profile changes, stale revisions, cleanup, and prohibited cross-child access. Evaluate transcription against known reference text using authorized recordings, including background noise and varied speaking pace. Report observed errors and correction effort; never invent accuracy or confidence percentages. Use synthetic fixtures for ordinary tests and identify them clearly. Keep live provider checks separately authorized and report any unavailable or unverified capability.

## 20. Required recorded-video transcripts

Make synchronized video transcripts a required Soccer Coach capability. For prerecorded videos delivered through streaming playback, prepare an authorized transcript once, review it, and synchronize it with subsequent playback. Do not repeatedly transcribe a video whenever a child watches it. Availability remains source-dependent: never promise automatic transcription of every publicly viewable or embeddable video.

Implement two core acquisition routes: import an authorized caption/transcript file, and transcribe an owned or appropriately licensed uploaded audio/video original. Keep transcription provider-neutral through the shared typed adapter. Include a concrete provider implementation and an explicitly labeled deterministic demonstration; missing credentials must not prevent local caption import, transcript review, synchronized demonstration playback, or ordinary lessons.

### Separate captions, transcripts, and explanations

Represent three distinct capabilities:

- Platform captions are text displayed by the external player's own caption feature. Their availability does not establish that the application can retrieve, store, search, or index their text.
- An application transcript contains authorized source text and real timing cues, with acquisition provenance, source version, and review status.
- A summary, simplified instruction, or coaching explanation is a separate derived artifact linked to supporting transcript spans. Label it as a paraphrase; never silently replace the speaker's words or present it as a verbatim transcript.

Keep received caption text, machine transcription, reviewed corrections, and derived explanations distinguishable. Retain change provenance under the applicable retention policy. Do not fabricate missing words, timestamps, speaker identities, or a transcript inferred from a video's title and description.

### Authorized source acquisition

Support SRT and WebVTT caption import, plus permitted plain-text transcripts. Plain text without timing can support reviewed reading/search but must remain unsynchronized until real alignment has been established and reviewed. Do not invent evenly spaced timestamps to simulate alignment.

For YouTube, use the supported embedded player. Its caption display is separate from the Data API: caption listing returns track metadata, and caption download requires authorization and permission to edit the video. Implement an authorized connection only where these requirements are satisfied. A public URL, available closed captions, or caregiver approval does not automatically supply those permissions.

Accept creator-provided caption files or original media through a documented authorized route. Record source ownership, permission basis, permitted processing/display/indexing scope, language, media identity/version, and acquisition method. Keep household uploads private by default. A caregiver approving material for their child does not publish it to a shared catalog.

Do not use unofficial transcript scraping, embedded-player audio extraction, screen/tab capture, background microphone recording, DRM circumvention, or hidden browser automation as substitutes for authorized source access. Do not download or rehost third-party media merely because it is embeddable. Preserve provider controls and required attribution; do not promise ad-free playback or control over external recommendations.

### Durable transcription and review pipeline

Use the existing protected media storage, durable worker, authorization, and job-status services. Validate file content, supported containers/codecs, duration, size, and source authorization before processing. Extract or normalize audio only from authorized media through a bounded worker process. Handle unsupported codecs explicitly. For permitted remote media acquisition, validate destinations and redirects and prevent access to internal services; a video watch-page URL is not a direct audio source.

Expose meaningful processing states such as queued, processing, failed, canceled, and complete. Track authorization, transcript review, and retrieval readiness separately. A completed STT request produces a draft, not caregiver approval. Provide actionable failures without exposing provider secrets or private source URLs.

Record stable media/transcript IDs, source version or hash, acquisition method, provider/model, language, job identity, timing precision, and uncertainty information when supplied. Define adapter capabilities for batch processing, cue/word timestamps, supported formats, cancellation, and normalized errors. Choose a timestamp-capable integration for synchronized video transcription. Do not manufacture confidence values or speaker labels when absent.

Normalize cues to a documented media-relative time base. Preserve start/end times, source offsets, text, optional word timings, and stable cue IDs. Validate ordering, bounds, duration, and any intentional overlaps. Preserve legitimate silence and mark unresolved speech instead of generating filler. Test soccer terminology, counts, direction words, background music, and multiple speakers; recognition output is not automatically accurate.

Provide caregiver review with synchronized playback, cue correction, uncertain-span flags, and approval of the exact transcript/media version. Require review before an application-generated transcript enters the real child's approved catalog. Machine checks must not be labeled human review. Transcript or media changes create a new version and invalidate affected approval until reviewed.

Approved transcript display must work independently of optional embedding availability. Track GraphRAG indexing readiness separately. Use idempotent jobs, bounded retries, duplicate protection, and reconciliation; retrying must not create duplicate cues or publications. Deletion or cancellation must prevent a late worker result from restoring removed content.

### Playback and learning interface

Display a readable transcript beside or below the existing video player. Highlight the current cue, allow the child to pause automatic scrolling, and offer “Jump to this instruction” and “Replay this part.” Synchronize through the player's documented current-time and seeking APIs, accounting for pause, buffering, seek, playback-rate changes, and source replacement. Do not claim frame-perfect seeking when a provider seeks to nearby keyframes.

Keep timestamps anchored to the matching media version. Use a clear unsynchronized state when alignment or player APIs are unavailable. Do not inspect cross-origin player internals or overlay controls that obscure the provider's interface. Preserve keyboard access, readable text, reduced-motion behavior, and text-only lesson use.

Where an authorized transcript is unavailable, retain the reviewed video, available platform captions, written drill instructions, and an honest “Transcript unavailable” state. Do not substitute an unreviewed video or quietly change acquisition methods. Keep the lesson usable when media, transcription, or external playback fails.

### Evidence, GraphRAG, and privacy

Store canonical transcript versions, cue records, permissions, and approvals in PostgreSQL. Project supported video/segment/source relationships into Neo4j and index only authorized, approved transcript versions in the appropriate Pinecone content scope. Preserve cue IDs, timestamps, language, source version, and provenance with chunks. Revalidate current approval, permissions, deletion, and version before retrieval results enter a response.

Distinguish what was said from what was visibly demonstrated. Speech alone does not prove foot placement, body mechanics, equipment layout, or an exact drill demonstration. Record visually observed claims only when a reviewer actually checked the relevant video segment; label the evidence basis. Summaries must not silently change player counts, equipment, safety instructions, or other reviewed drill constraints.

Apply explicit retention to uploaded originals, extracted audio, provider results, corrected transcripts, and derivatives. Originals may be retained when authorized and useful for review; temporary processing copies must have bounded cleanup. Use protected delivery and redact source URLs, text, audio, and credentials from routine logs/traces. Keep the video catalog pipeline separate from private diary dictation: never reuse diary recordings or text as coaching content or embed them in the learning index.

### Future live-stream extension and acceptance

Genuine real-time transcription is a later extension for owned or otherwise authorized live audio feeds. Distinguish provisional and finalized speech results, recover from reconnects, and preserve timeline continuity. Live output remains explicitly unreviewed and must not automatically enter the approved catalog or GraphRAG index.

Verify authorized caption import and owned-media transcription through review, publication, playback synchronization, and versioned retrieval. Test malformed cues, missing permissions, unavailable captions, unsupported codecs, silent/noisy media, incorrect timing, playback changes, provider failure, retries, cancellation, deletion during processing, stale indexing, and accidental diary/public-catalog crossover. Verify that paraphrases cannot masquerade as source transcripts or visual evidence. Report deterministic, local, and live-provider checks separately; never claim an unexecuted integration succeeded.

## 21. Final handoff

Provide the working frontend/backend and worker setup; canonical schema and migrations; Neo4j schema, seed, and graph-count scripts; Pinecone setup and ingestion scripts; concrete provider adapters including speech recognition; iPad diary dictation and recovery; authorized timed-transcript ingestion, review, and synchronized video playback; original demonstration content/manifests; media review statuses; diagram rendering; evaluation cases and runner with actual JSON/CSV exports when executed; tests; environment placeholders; architecture/setup documentation; and a demonstration script covering both independent coaches, child diary dictation, and synchronized soccer-video transcripts. Identify recorded-online playback as the required scope; do not claim live-broadcast transcription is implemented.

Summarize actual content coverage by age-suitability range, reading accessibility, skill, and review status. Do not equate catalog size or software test passes with learning effectiveness. Provide an optional privacy-respecting pilot measurement plan for activity completion, unplanned caregiver help with the interface, repeat use, and unsupported feedback; do not activate tracking of private content by default.

At completion, distinguish implemented and verified features from mocked, disabled, unavailable, pending review, or unverified integrations. Separate the full product scope from the first verified milestone and identify what remains. Report outstanding owner choices and any migration awaiting approval. Do not publish, deploy publicly, or push to GitHub without the owner’s separate approval.
