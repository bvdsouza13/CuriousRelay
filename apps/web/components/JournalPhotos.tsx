"use client";
/* eslint-disable @next/next/no-img-element -- authenticated private images must bypass public optimization. */
import { useRef, useState } from "react";
import { api, type ApiPath } from "@curious-relay/api-client";
import { en } from "@/lib/strings";
import { ErrorBox, Status, useAction, useResource } from "./ui";
export type Attachment = {
  id: string;
  media_id: string;
  url: string;
  content_type: string;
  expires_at: string;
  title: string;
};
export function PrivateAttachments({
  path,
  practice = false,
  readOnly = false,
}: {
  path: ApiPath;
  practice?: boolean;
  readOnly?: boolean;
}) {
  const content = useResource<{ enabled: boolean; items: Attachment[] }>(path);
  const action = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [message, setMessage] = useState("");
  const input = useRef<HTMLInputElement>(null);
  return (
    <section className="stack">
      <h4>{practice ? "Optional practice media" : "Journal photos"}</h4>
      <ErrorBox message={content.error || action.error} />
      {message && <Status>{message}</Status>}
      <div className="grid-two">
        {content.data?.items.map((item) => (
          <figure key={item.id}>
            {item.content_type.startsWith("image/") ? (
              <img
                src={item.url}
                alt={item.title}
                style={{
                  width: "100%",
                  maxHeight: 260,
                  objectFit: "contain",
                  borderRadius: 12,
                }}
              />
            ) : (
              <video
                controls
                preload="none"
                src={item.url}
                aria-label="Private practice video"
                style={{ width: "100%", maxHeight: 260 }}
              />
            )}
            <figcaption>
              Available until{" "}
              {new Date(item.expires_at).toLocaleDateString("en")}
            </figcaption>
            {!readOnly && (
              <button
                type="button"
                className="btn ghost"
                disabled={action.busy}
                onClick={async () => {
                  const value = await action.run(() =>
                    api(`/supporting/media/${item.id}`, { method: "DELETE" }),
                  );
                  if (value) content.refresh();
                }}
              >
                {en.form.remove}
              </button>
            )}
          </figure>
        ))}
      </div>
      {!readOnly && content.data?.enabled && (
        <div className="subtle-card stack">
          <p>
            {practice
              ? "Share a photo (8 MB) or a video up to one minute (30 MB). Video sound and metadata are removed. Uploads never confirm practice or assess technique."
              : "Choose a JPEG, PNG or WebP photo up to 8 MB. Authorized caregivers can see this photo with your saved entry. Location metadata is removed."}
          </p>
          <label className="field">
            {practice ? "Choose practice media" : en.form.choosePhoto}
            <input
              ref={input}
              type="file"
              accept={
                practice
                  ? "image/jpeg,image/png,image/webp,video/mp4,video/webm"
                  : "image/jpeg,image/png,image/webp"
              }
              onChange={(e) => {
                setFile(e.target.files?.[0] || null);
                setConsent(false);
              }}
            />
          </label>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            {en.form.consent}
          </label>
          <button
            type="button"
            className="btn secondary"
            disabled={!file || !consent || action.busy}
            onClick={async () => {
              if (!file) return;
              const form = new FormData();
              form.append("file", file);
              form.append("consent", "true");
              const value = await action.run(() =>
                api(path, { method: "POST", body: form }),
              );
              if (value) {
                setFile(null);
                setConsent(false);
                if (input.current) input.current.value = "";
                setMessage("Private attachment saved.");
                content.refresh();
              }
            }}
          >
            {action.busy ? en.form.working : en.form.upload}
          </button>
        </div>
      )}
      {!content.data?.enabled && !content.data?.items.length && (
        <p className="muted">
          Optional uploads are off. Your caregiver can enable them in your
          profile.
        </p>
      )}
    </section>
  );
}
export default function JournalPhotos({
  entryId,
  readOnly = false,
}: {
  entryId: string;
  readOnly?: boolean;
}) {
  return (
    <PrivateAttachments
      path={`/journal/entries/${entryId}/photos`}
      readOnly={readOnly}
    />
  );
}
