# Family personalization and supporting workflows

The English interface uses reusable resources in `apps/web/lib/strings.ts`. Only English is shipped.
Caregivers can rename and reorder areas and modules, choose a built-in avatar, and preview navigation
before saving a profile. Presentation preferences do not grant module permissions. Money stays off unless
explicitly enabled for the household and child.

## Optional private attachments

Journal photos attach only to an explicitly saved entry. Per-child `journal_photos_enabled` defaults off;
each upload separately requires understandable permission confirmation. Photos accept decoded JPEG, PNG
or WebP up to 8 MB and 20 million pixels; the stored result is a maximum 2048-pixel PNG regenerated from
pixels, without EXIF/GPS/comments. The uploaded original is not retained as a second file. Default expiry
is 30 days, configurable from 1 to 365 days. Authorized journal readers can view photos. Caregiver deletion
also needs the data-deletion permission; children may remove their own attachments.

Optional practice uploads default off independently (`practice_uploads_enabled`). Photos use the same
sanitation. MP4/WebM recordings are locally decoded and re-encoded to at most 640 pixels and 24 frames per
second, without sound or metadata. Inputs are limited to 30 MB and one minute; invalid or oversized media
is rejected. Video requires local FFmpeg (or the installed imageio-ffmpeg executable); its absence is an
honest unavailable state. Default practice retention is seven days, configurable from 1 to 30 days.
Practice uploads never confirm participation, assess technique, or award points.

Delivery uses `/api/supporting/media/{attachment_id}` with authenticated ownership, module, purpose,
expiry and caregiver-permission checks. The general media route does not serve these purposes. Raw image
processing stays in memory. Production video temporary files use the private materialization directory:
normal completion removes them, and the worker removes abandoned known-pattern directories after 24 hours.
The existing media cleanup worker enforces expiry and retries failed deletion. Expired or deleted records
are unavailable immediately even before byte cleanup finishes. Storage backups retain their documented
independent policy. No attachment is sent to external AI or indexed for retrieval.

## Wishes and conversation

Children can add, edit and remove wishlist ideas. A caregiver connects an idea to an existing approved,
child-eligible reward and its point cost. Editing an idea clears the reward connection for fresh review.
Requesting a connected wish invokes the existing transactional reward service; it reserves points once per
request key. Removing or changing a wish does not silently cancel an existing reward request or release its
reservation. Caregivers manage those requests through the shared requested/approved/rejected/canceled/
fulfilled state machine. The wallet correction form writes explicit append-only corrections and protects
reserved points.

“What might they mean?” offers local reflection templates, with a few common expression examples. It does
not infer another person's intentions or claim semantic AI analysis. Input and context are not saved.
Conversation starters use chosen interests and remain editable; children and authorized caregivers can
remove interests and saved phrases. Pause and skip controls carry no penalty. Communication input is text
only; no communication photo/audio processing is enabled or implied. There are no diagnoses or scores.

Supporting content can include materials, steps, provenance and source dates. Discoveries and sports
updates require dated HTTPS source links. Exact-payload approval prevents approving a changed sample.
Five original fictional money-learning samples cover saving, spending, ownership, diversification and risk;
they need caregiver review before real-use publication and work without financial accounts.

## Verification boundaries

`tests/test_supporting.py` uses actual PostgreSQL and normal password/session authentication. It covers
ownership and module revocation, consent and enablement, invalid image bytes/checksums, metadata removal,
expiry, caregiver deletion permissions, exact review, wishlist reservations, chosen-interest removal and
local video decode/re-encode using synthetic pixels. `tests/browser/supporting.spec.ts` exercises the
caregiver-to-child personalization/photo/conversation/wishlist journey in Chromium and WebKit. Browser
emulation does not establish physical iPad capture behavior or educational suitability.
