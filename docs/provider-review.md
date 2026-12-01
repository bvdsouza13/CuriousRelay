# Provider decisions — 29 November 2026

The implemented speech backend is local faster-whisper with CTranslate2 CPU/int8, four CPU threads, one active worker inference, and an explicitly downloaded pinned English model. Raw diary speech is never sent to a cloud API. The model is installed separately, not silently downloaded during capture. Engine/version details are in `uv.lock`; the model commit is pinned in `scripts/install_speech_model.py`.

The measured original synthetic narration contains 26 reference words. The clean run had zero word edits (~2.2 seconds including model load). The deliberately resampled faster variant inserted one extra word; noisy and slower variants had zero word edits. Silence and noise-only cases produced empty text. These tiny computer-speech checks validate actual inference and empty-speech behavior, not child-speech accuracy. Reports: [clean inference](verification/local-speech.json), [variations](verification/speech-variations.json). Always review recognition before saving. Physical iPad capture, natural child voices, accents, multiple speakers and soccer background music remain unverified.

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) provides local timestamped recognition. The installed CTranslate2 runtime reports experimental MPS support; this build deliberately uses the measured CPU route. [whisper.cpp](https://github.com/ggml-org/whisper.cpp) is another self-hosted candidate with Apple acceleration. It is not integrated or benchmarked here. No claim is made that the Mac lacks GPU recognition options.

## ElevenLabs evaluation

The prompt names Scribe v3. The official [speech-to-text capability page](https://elevenlabs.io/docs/overview/capabilities/speech-to-text) retrieved for this implementation described Scribe v2 and v2 Realtime. We therefore did not adopt the prompt's model-name claim or enable a changing default. Recorded and realtime encodings are different; this app uploads complete recorded containers and does not relabel them as PCM.

The [public terms](https://elevenlabs.io/terms-of-use) restrict use by people below the stated adult age. The [privacy policy](https://elevenlabs.io/privacy-policy) also restricts submitting minors' voice data under that policy and distinguishes business-customer processing governed by separate agreements. No applicable business agreement, child-data eligibility, region or effective account controls were supplied or verified here.

[Zero Retention Mode](https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode) is a selective enterprise feature enabled per supported request, distinct from training settings and deletion. Merely requesting a privacy parameter is not proof the account or endpoint honors it. There were no ElevenLabs test calls, credential checks or child recordings transmitted. The cloud candidate remains disabled; an owner decision, contractual verification and actual effective-control tests would precede implementation/enablement.

## Retrieval and generation

Concrete Neo4j, Pinecone, embedding and generation adapters exist. They are disabled by default. Actual local Neo4j schema, traversal, scope, removal and private-projection replacement tests passed; hosted Pinecone/OpenAI/S3 services remain unverified. The local evaluation explicitly selects demo adapters; it is not an automatic production fallback. Outbound catalog indexing requires both a server enablement and an exact-version caregiver grant for eligible nonpersonal instructional content in the approved shared or household scope. Private diary, financial, learner answer and memory data are prohibited. Generation is independent of the embedding choice and requires an explicit model. Household quotas cover queued tasks and ordinary live coach calls; no child text is accepted as a model prompt. See [evaluation](evaluation.md) and [operations](operations.md).

## Infrastructure maintenance

FastAPI Users is in maintenance mode; its maintained database-token and password machinery is used rather than custom credentials. Procrastinate provides PostgreSQL-backed durable claiming/retries. The application adds canonical generation fencing, leases and queue-result reconciliation to address application retries and stale/false-success queue records. Dependency lockfiles capture the tested installation; review maintenance/security releases before hosting. Neither package status nor automated tests establish production readiness.
