"use client";
import { useFeature } from "@/lib/features";

import { useId, useState, type FormEvent } from "react";
import { api, type components } from "@curious-relay/api-client";
import YouTubePlayer from "./YouTubePlayer";
import {
  Empty,
  ErrorBox,
  humanize,
  Loading,
  Status,
  useAction,
  useResource,
} from "./ui";

type VideoPreview = components["schemas"]["VideoPreview"];
type VideoCard = components["schemas"]["VideoCard"];

type Segment = {
  id: string;
  start_ms: number;
  end_ms: number;
  description: string;
  reviewed: boolean;
  match_type: "exact" | "related" | "general";
  evidence_basis: "visually_reviewed" | "curator_notes" | "transcript";
  activity_ids: string[];
  activity_version_ids: string[];
  skills: string[];
  source_version_ids?: string[];
  transcript_status?: string;
  cue_ids?: string[];
};

type VideoPayload = {
  domain: string;
  provider: string;
  provider_id?: string;
  url?: string;
  creator: string;
  language: string;
  duration_ms?: number | null;
  availability: "available" | "unavailable" | "unchecked";
  metadata_status?: VideoPreview["metadata_status"];
  embed_permission: boolean;
  contains_child_data?: boolean;
  age_review: string;
  skills: string[];
  instructions?: string[];
  segments: Segment[];
};

type VideoVersion = {
  id: string;
  canonical_id: string;
  version: string;
  title: string;
  status: string;
  payload_hash: string;
  payload: VideoPayload;
};

type DrillVersion = Pick<
  VideoVersion,
  "canonical_id" | "version" | "title" | "status"
>;
type Skill = string;

function providerReference(payload?: VideoPayload): VideoPreview | null {
  if (!payload?.provider_id || !payload.url) return null;
  return {
    canonical_url: payload.url,
    provider_id: payload.provider_id,
    metadata_status: payload.metadata_status ?? "unavailable",
    metadata: null,
  };
}

function ParentPreview({
  reference,
  title,
  range,
}: {
  reference: VideoPreview;
  title: string;
  range?: { start: number; end: number };
}) {
  return (
    <YouTubePlayer
      descriptor={{
        resource_id: reference.provider_id,
        version_id: reference.provider_id,
        provider: "youtube",
        provider_id: reference.provider_id,
        playback_allowed: true,
      }}
      path={`/caregiver/videos/preview/${encodeURIComponent(reference.provider_id)}`}
      title={title}
      previewRange={range}
    />
  );
}

function VideoEditor({
  base,
  drills,
  skills,
  onSave,
  onClose,
}: {
  base?: VideoVersion;
  drills: DrillVersion[];
  skills: Skill[];
  onSave: () => void;
  onClose: () => void;
}) {
  const fieldId = useId();
  const action = useAction();
  const [url, setUrl] = useState(base?.payload.url ?? "");
  const [preview, setPreview] = useState<VideoPreview | null>(() =>
    providerReference(base?.payload),
  );
  const [segments, setSegments] = useState<Segment[]>(
    base?.payload.segments ?? [],
  );
  const [checkedSkills, setCheckedSkills] = useState<string[]>(
    base?.payload.skills ?? [],
  );
  const [manual, setManual] = useState(!preview);
  const editSegment = (id: string, patch: Partial<Segment>) => {
    setSegments((current) =>
      current.map((segment) =>
        segment.id === id ? { ...segment, reviewed: false, ...patch } : segment,
      ),
    );
  };

  const previewUrl = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const value = await action.run(() =>
      api<VideoPreview>("/caregiver/videos/preview", {
        method: "POST",
        body: JSON.stringify({ url }),
      }),
    );
    if (value) {
      setPreview(value);
      setUrl(value.canonical_url);
      setManual(false);
    }
  };

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!preview) return;
    const form = new FormData(event.currentTarget);
    const seconds = String(form.get("duration") || "");
    const duration = seconds ? Math.round(Number(seconds) * 1000) : null;
    if (
      segments.some(
        (segment) =>
          !segment.reviewed ||
          !duration ||
          segment.start_ms >= segment.end_ms ||
          segment.end_ms > duration,
      )
    ) {
      action.setError(
        "Check the video duration and segment bounds. Visually review each segment before saving.",
      );
      return;
    }
    const title = String(form.get("title") || "").trim();
    const creator = String(form.get("creator") || "").trim();
    const ageReview = String(form.get("age_review") || "").trim();
    if (!title || !creator || !ageReview) {
      action.setError(
        "Enter a title, creator, and age and suitability review.",
      );
      return;
    }
    const embed = form.get("embed") === "on";
    const result = await action.run(() =>
      api<VideoVersion>("/caregiver/catalog", {
        method: "POST",
        body: JSON.stringify({
          kind: "video",
          title,
          ...(base
            ? { canonical_id: base.canonical_id, base_version_id: base.id }
            : {}),
          payload: {
            domain: "soccer",
            creator,
            language: String(form.get("language") ?? "en").trim(),
            provider: "youtube",
            provider_id: preview.provider_id,
            url: preview.canonical_url,
            duration_ms: duration,
            age_review: ageReview,
            metadata_status: preview.metadata_status,
            availability: embed ? "available" : "unchecked",
            embed_permission: embed,
            contains_child_data: base?.payload.contains_child_data ?? true,
            instructions: String(form.get("instructions") ?? "")
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean),
            skills: checkedSkills,
            segments,
          },
        }),
      }),
    );
    if (result) onSave();
  };

  return (
    <div className="subtle-card stack">
      <div className="row spread">
        <h3>{base ? "Revise video" : "Add a soccer video"}</h3>
        <button
          type="button"
          className="btn ghost"
          onClick={onClose}
          disabled={action.busy}
        >
          Close video editor
        </button>
      </div>
      <ErrorBox message={action.error} />
      {manual ? (
        <form className="stack" onSubmit={previewUrl}>
          <div className="field">
            <label htmlFor={`${fieldId}-url`}>YouTube video URL</label>
            <input
              id={`${fieldId}-url`}
              type="url"
              placeholder="https://www.youtube.com/watch?v=…"
              maxLength={2048}
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={action.busy}
            />
          </div>
          <button className="btn secondary" disabled={action.busy}>
            Preview video
          </button>
        </form>
      ) : (
        preview && (
          <form className="stack" onSubmit={save}>
            <div className="row spread">
              <small>{preview.canonical_url}</small>
              <button
                type="button"
                className="btn ghost"
                onClick={() => setManual(true)}
                disabled={action.busy}
              >
                Change video URL
              </button>
            </div>
            {preview.metadata_status === "unavailable" ? (
              <p>
                Enter the video details manually. YouTube metadata was
                unavailable.
              </p>
            ) : (
              <p>
                Confirm the supplied title and creator
                {preview.metadata?.creator_url
                  ? ` (${preview.metadata.creator_url})`
                  : ""}
                .
              </p>
            )}
            <ParentPreview
              reference={preview}
              title={base?.title ?? preview.metadata?.title ?? "Video preview"}
            />
            <div className="grid-two">
              <div className="field">
                <label htmlFor={`${fieldId}-title`}>Video title</label>
                <input
                  id={`${fieldId}-title`}
                  name="title"
                  maxLength={200}
                  required
                  defaultValue={base?.title ?? preview.metadata?.title}
                />
              </div>
              <div className="field">
                <label htmlFor={`${fieldId}-creator`}>Creator or channel</label>
                <input
                  id={`${fieldId}-creator`}
                  name="creator"
                  maxLength={200}
                  required
                  defaultValue={
                    base?.payload.creator ?? preview.metadata?.creator
                  }
                />
              </div>
              <div className="field">
                <label htmlFor={`${fieldId}-language`}>Video language</label>
                <input
                  id={`${fieldId}-language`}
                  name="language"
                  minLength={2}
                  maxLength={16}
                  required
                  defaultValue={base?.payload.language ?? "en"}
                />
              </div>
              <div className="field">
                <label htmlFor={`${fieldId}-duration`}>
                  Duration in seconds (optional)
                </label>
                <input
                  id={`${fieldId}-duration`}
                  name="duration"
                  type="number"
                  min="0.001"
                  max="3600"
                  step="0.001"
                  defaultValue={
                    base?.payload.duration_ms
                      ? base.payload.duration_ms / 1000
                      : undefined
                  }
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor={`${fieldId}-age`}>
                Age and suitability review
              </label>
              <textarea
                id={`${fieldId}-age`}
                name="age_review"
                maxLength={1000}
                required
                defaultValue={base?.payload.age_review}
              />
            </div>
            <div className="field">
              <label htmlFor={`${fieldId}-instructions`}>
                Written practice instructions
              </label>
              <textarea
                id={`${fieldId}-instructions`}
                name="instructions"
                rows={3}
                defaultValue={base?.payload.instructions?.join("\n")}
                placeholder="One step per line"
              />
            </div>
            <fieldset>
              <legend>Skills covered</legend>
              <div className="row">
                {[...new Set([...skills, ...checkedSkills])].map((skill) => (
                  <label className="checkbox" key={skill}>
                    <input
                      type="checkbox"
                      checked={checkedSkills.includes(skill)}
                      onChange={(e) => {
                        const selected = e.target.checked;
                        setCheckedSkills((current) =>
                          selected
                            ? [...current, skill]
                            : current.filter((item) => item !== skill),
                        );
                      }}
                    />
                    {humanize(skill)}
                  </label>
                ))}
              </div>
            </fieldset>
            {segments.map((segment) => {
              const label = `${fieldId}-${segment.id}`;
              return (
                <fieldset className="subtle-card stack" key={segment.id}>
                  <legend>Reviewed segment</legend>
                  <div className="grid-two">
                    <div className="field">
                      <label htmlFor={`${label}-start`}>Start in seconds</label>
                      <input
                        id={`${label}-start`}
                        type="number"
                        min="0"
                        step="0.001"
                        required
                        value={segment.start_ms / 1000}
                        onChange={(e) =>
                          editSegment(segment.id, {
                            start_ms: Math.round(Number(e.target.value) * 1000),
                          })
                        }
                      />
                    </div>
                    <div className="field">
                      <label htmlFor={`${label}-end`}>End in seconds</label>
                      <input
                        id={`${label}-end`}
                        type="number"
                        min="0.001"
                        step="0.001"
                        required
                        value={segment.end_ms / 1000 || ""}
                        onChange={(e) =>
                          editSegment(segment.id, {
                            end_ms: Math.round(Number(e.target.value) * 1000),
                          })
                        }
                      />
                    </div>
                  </div>
                  <div className="field">
                    <label htmlFor={`${label}-description`}>
                      What does this segment show?
                    </label>
                    <textarea
                      id={`${label}-description`}
                      maxLength={4000}
                      required
                      value={segment.description}
                      onChange={(e) =>
                        editSegment(segment.id, { description: e.target.value })
                      }
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`${label}-drill`}>
                      Link an exact drill version (optional)
                    </label>
                    <select
                      id={`${label}-drill`}
                      value={segment.activity_version_ids[0] ?? ""}
                      onChange={(e) => {
                        const drill = drills.find(
                          (item) => item.version === e.target.value,
                        );
                        editSegment(segment.id, {
                          activity_ids: drill ? [drill.canonical_id] : [],
                          activity_version_ids: drill ? [drill.version] : [],
                          match_type: drill ? "exact" : "general",
                        });
                      }}
                    >
                      <option value="">No linked drill</option>
                      {segment.activity_version_ids[0] &&
                        !drills.some(
                          (item) =>
                            item.version === segment.activity_version_ids[0],
                        ) && (
                          <option value={segment.activity_version_ids[0]}>
                            Previous drill version, choose a current version
                          </option>
                        )}
                      {drills.map((drill) => (
                        <option key={drill.version} value={drill.version}>
                          {drill.title}
                        </option>
                      ))}
                    </select>
                  </div>
                  {segment.start_ms < segment.end_ms && (
                    <ParentPreview
                      reference={preview}
                      title="Segment preview"
                      range={{ start: segment.start_ms, end: segment.end_ms }}
                    />
                  )}
                  <label className="checkbox">
                    <input
                      type="checkbox"
                      checked={segment.reviewed}
                      onChange={(e) =>
                        editSegment(segment.id, {
                          reviewed: e.target.checked,
                          evidence_basis: "visually_reviewed",
                        })
                      }
                      required
                    />
                    I visually reviewed this segment and any linked drill.
                  </label>
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() =>
                      setSegments((current) =>
                        current.filter((item) => item.id !== segment.id),
                      )
                    }
                  >
                    Remove segment
                  </button>
                </fieldset>
              );
            })}
            {segments.length < 100 && (
              <button
                type="button"
                className="btn ghost"
                onClick={() =>
                  setSegments((current) => [
                    ...current,
                    {
                      id: crypto.randomUUID(),
                      start_ms: 0,
                      end_ms: 0,
                      description: "",
                      reviewed: false,
                      match_type: "general",
                      evidence_basis: "visually_reviewed",
                      activity_ids: [],
                      activity_version_ids: [],
                      skills: [],
                    },
                  ])
                }
              >
                Add a reviewed segment
              </button>
            )}
            <label className="checkbox">
              <input type="checkbox" name="confirm" required />I confirmed the
              video and creator.
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                name="embed"
                defaultChecked={
                  base?.payload.embed_permission &&
                  base.payload.availability === "available"
                }
              />
              Allow this video to be embedded after approval.
            </label>
            <button className="btn" disabled={action.busy}>
              Save video draft
            </button>
          </form>
        )
      )}
    </div>
  );
}

function VersionCard({
  row,
  onEdit,
  onChange,
}: {
  row: VideoVersion;
  onEdit?: () => void;
  onChange: () => void;
}) {
  const action = useAction();
  const [reviewed, setReviewed] = useState(false);
  const preview = providerReference(row.payload);
  const review = async (decision: "approved" | "rejected") => {
    const result = await action.run(() =>
      api(`/caregiver/catalog/${row.id}/publish`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason:
            decision === "approved"
              ? "Caregiver reviewed this exact video, attribution, and suitability."
              : "Caregiver withdrew this video version.",
          payload_hash: row.payload_hash,
        }),
      }),
    );
    if (result) {
      setReviewed(false);
      onChange();
    }
  };
  return (
    <article className="subtle-card stack">
      <div className="row spread">
        <h3>{row.title}</h3>
        <span className="pill">
          {onEdit ? humanize(row.status) : "Prior version still approved"}
        </span>
      </div>
      <p>
        {row.payload.creator} · {row.payload.language}
        {row.payload.duration_ms ? ` · ${row.payload.duration_ms / 1000}s` : ""}
      </p>
      <p>{row.payload.age_review}</p>
      {row.payload.instructions?.map((line, index) => (
        <p key={index}>{line}</p>
      ))}
      {row.payload.segments.map((segment) => (
        <div key={segment.id}>
          <p>
            {segment.description} · {segment.start_ms / 1000}–
            {segment.end_ms / 1000} seconds
          </p>
          {preview && (
            <ParentPreview
              reference={preview}
              title={`${row.title} segment`}
              range={{ start: segment.start_ms, end: segment.end_ms }}
            />
          )}
        </div>
      ))}
      {preview && !row.payload.segments.length && (
        <ParentPreview reference={preview} title={row.title} />
      )}
      {row.payload.availability !== "available" && (
        <small>
          Playback is unchecked or unavailable. Revise the draft to enable
          embedding after a visual review.
        </small>
      )}
      <ErrorBox message={action.error} />
      {row.status === "pending_review" && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={reviewed}
            onChange={(e) => setReviewed(e.target.checked)}
          />
          I reviewed this exact video version.
        </label>
      )}
      <div className="row">
        {onEdit && (
          <button
            type="button"
            className="btn secondary"
            onClick={onEdit}
            disabled={action.busy}
          >
            Revise video
          </button>
        )}
        {row.status === "pending_review" && (
          <button
            type="button"
            className="btn"
            disabled={action.busy || !reviewed}
            onClick={() => void review("approved")}
          >
            Approve video version
          </button>
        )}
        {["pending_review", "approved"].includes(row.status) && (
          <button
            type="button"
            className="btn ghost"
            disabled={action.busy}
            onClick={() => void review("rejected")}
          >
            {row.status === "approved"
              ? "Withdraw video approval"
              : "Reject video draft"}
          </button>
        )}
      </div>
    </article>
  );
}

export default function VideoLibrary() {
  const enabled = useFeature("video_library");
  return enabled ? <EnabledVideoLibrary /> : null;
}

function EnabledVideoLibrary() {
  const catalog = useResource<{ versions: VideoVersion[] }>(
    "/caregiver/catalog?kind=video",
  );
  const drills = useResource<{ versions: DrillVersion[] }>(
    "/caregiver/catalog?kind=drill",
  );
  const options = useResource<{ skills: string[] }>("/soccer/options");
  const [editing, setEditing] = useState<VideoVersion | "new" | null>(null);
  const [saved, setSaved] = useState(false);
  const videos =
    catalog.data?.versions.filter(
      (row) =>
        row.payload.domain === "soccer" && row.payload.provider === "youtube",
    ) ?? [];
  const latest = new Map(
    [...videos].reverse().map((row) => [row.canonical_id, row.id]),
  );
  const rows = videos.filter(
    (row) =>
      latest.get(row.canonical_id) === row.id || row.status === "approved",
  );

  return (
    <section className="panel stack" aria-label="Soccer video library">
      <div className="row spread">
        <h2>Soccer video library</h2>
        {!editing && (
          <button
            type="button"
            className="btn secondary"
            onClick={() => {
              setSaved(false);
              setEditing("new");
            }}
          >
            Add video
          </button>
        )}
      </div>
      <ErrorBox message={catalog.error || drills.error} />
      {saved && <Status>Video draft saved for review.</Status>}
      {editing && (
        <VideoEditor
          key={editing === "new" ? "new" : editing.id}
          base={editing === "new" ? undefined : editing}
          drills={
            drills.data?.versions.filter((row) => row.status === "approved") ??
            []
          }
          skills={options.data?.skills ?? []}
          onClose={() => setEditing(null)}
          onSave={() => {
            catalog.refresh();
            setEditing(null);
            setSaved(true);
          }}
        />
      )}
      {catalog.loading && !catalog.data && <Loading />}
      {!catalog.loading && !rows.length && !editing && (
        <Empty title="No soccer videos yet">
          Add a YouTube link to create a private family draft.
        </Empty>
      )}
      {rows.map((row) => (
        <VersionCard
          key={row.id}
          row={row}
          onEdit={
            latest.get(row.canonical_id) === row.id
              ? () => {
                  setSaved(false);
                  setEditing(row);
                }
              : undefined
          }
          onChange={catalog.refresh}
        />
      ))}
    </section>
  );
}

export function ReviewedVideoCard({
  video,
  domain,
}: {
  video: VideoCard;
  domain: "soccer" | "reading";
}) {
  const [selected, setSelected] = useState(video.segments?.[0]?.id);
  const segment = video.segments?.find((item) => item.id === selected);
  const params = new URLSearchParams({ version_id: video.playback.version_id });
  if (segment) params.set("segment_id", segment.id);
  return (
    <article className="subtle-card stack">
      <h3>{video.title}</h3>
      <p>
        {video.creator} · {video.language}
      </p>
      {!!video.instructions?.length && (
        <ol className="drill-steps">
          {video.instructions.map((line, index) => (
            <li key={index}>{line}</li>
          ))}
        </ol>
      )}
      {(video.segments?.length ?? 0) > 1 && (
        <label className="field">
          Reviewed segment
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            {video.segments?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.description}
              </option>
            ))}
          </select>
        </label>
      )}
      {segment && (
        <div>
          <p>{segment.description}</p>
          <small>
            {segment.start_ms / 1000}–{segment.end_ms / 1000} seconds ·{" "}
            {segment.match_type} demonstration
          </small>
        </div>
      )}
      {video.provider === "youtube" ? (
        <YouTubePlayer
          descriptor={video.playback}
          path={`/coaches/${domain}/videos/${encodeURIComponent(video.playback.resource_id)}/playback?${params}`}
          title={video.title}
        />
      ) : video.provider === "owned" &&
        video.playback.playback_allowed &&
        video.url?.startsWith("/api/media/") ? (
        <div className="video-stage">
          <video
            controls
            playsInline
            preload="none"
            src={video.url}
            aria-label={video.title}
          />
        </div>
      ) : (
        <small>Playback is unavailable for this video.</small>
      )}
    </article>
  );
}

export function SoccerVideoLibrary({ skill }: { skill?: string }) {
  const enabled = useFeature("video_library");
  return enabled ? <EnabledSoccerVideoLibrary skill={skill} /> : null;
}

function EnabledSoccerVideoLibrary({ skill }: { skill?: string }) {
  const shelf = useResource<components["schemas"]["VideoShelf"]>(
    skill
      ? `/coaches/soccer/videos?skill=${encodeURIComponent(skill)}`
      : "/coaches/soccer/videos",
  );
  if (!shelf.error && !shelf.data?.videos.length) return null;
  return (
    <section className="panel stack">
      <h2>Reviewed soccer videos</h2>
      <ErrorBox message={shelf.error} />
      {shelf.data?.videos.map((video) => (
        <ReviewedVideoCard
          key={video.playback.version_id}
          domain="soccer"
          video={video}
        />
      ))}
    </section>
  );
}
