# Curious Relay web application

Next.js App Router, React, TypeScript, and Tailwind. FastAPI is the sole authority for identity, permissions, content review, coach evidence, points, and financial calculations. Browser requests use the same-origin `/api` rewrite, HTTP-only session cookies, and `x-csrftoken` obtained from `/api/auth/csrf`. No browser API/database/provider credentials or default caregiver password exist.

From the repository root, with the project-local Node toolchain on PATH:

```sh
PATH="$PWD/.tools/node/bin:$PATH" npm ci
PATH="$PWD/.tools/node/bin:$PATH" npm run dev
```

`API_INTERNAL_URL` defaults to `http://127.0.0.1:8000`; configure the API's allowed origin to match the frontend. Follow root setup instructions to migrate PostgreSQL, bootstrap your caregiver using an owner-selected password, and seed explicitly synthetic development data. A missing API displays a truthful sign-in/service error; no fake household is substituted.

The five child areas and separate caregiver console share authenticated API services. Child-mode transition removes caregiver privileges. Session/profile changes unmount and clear private UI state, microphone tracks, and local recording object URLs. Private content is never cached in localStorage, service workers, or static page output. Draft text is persisted only through explicit draft/save actions; recognition remains an editable preview until the child deliberately includes it and saves.

The player uses HTML5 media APIs or the documented YouTube IFrame Player API, loaded only on explicit request. It never autoplays on initialization. Reviewed transcripts remain readable without media. Typed structured diagrams are rendered as SVG primitives, never arbitrary supplied markup.

```sh
PATH="$PWD/.tools/node/bin:$PATH" npm run typecheck
PATH="$PWD/.tools/node/bin:$PATH" npm run lint
PATH="$PWD/.tools/node/bin:$PATH" npm run build
PATH="$PWD/.tools/node/bin:$PATH" npm run test:browser
```

See `tests/browser/README.md` for test data and verification boundaries. Physical iPad microphone behavior, live YouTube delivery, local speech accuracy on child recordings, and production hosting need their own verification. English is the implemented interface language.
