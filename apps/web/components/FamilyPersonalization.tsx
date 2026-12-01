"use client";
import { avatars, configurableModules, defaultLabels, en } from "@/lib/strings";
export default function FamilyPersonalization({
  preferences,
  onChange,
  name,
  enabled,
}: {
  preferences: Record<string, unknown>;
  onChange: (value: Record<string, unknown>) => void;
  name: string;
  enabled: Record<string, boolean>;
}) {
  const areaModules: Record<string, string[]> = {
    today: [],
    coaches: ["reading", "soccer"],
    explore: ["projects", "discoveries", "games", "soccer", "money"],
    space: ["journal", "help"],
    goals: ["rewards"],
  };
  const labels = (preferences.module_labels || {}) as Record<string, string>;
  const savedOrder = Array.isArray(preferences.module_order)
    ? preferences.module_order.filter(
        (x): x is string =>
          typeof x === "string" && configurableModules.includes(x),
      )
    : [];
  const order = [...new Set([...savedOrder, ...configurableModules])];
  const update = (key: string, value: unknown) =>
    onChange({ ...preferences, [key]: value });
  const move = (index: number, offset: number) => {
    const next = [...order];
    [next[index], next[index + offset]] = [next[index + offset], next[index]];
    update("module_order", next);
  };
  return (
    <section className="stack">
      <h3>{en.personalization.title}</h3>
      <div className="field">
        <label htmlFor="profile-avatar">{en.personalization.avatar}</label>
        <select
          id="profile-avatar"
          value={String(preferences.avatar || "initial")}
          onChange={(e) => update("avatar", e.target.value)}
        >
          {Object.entries(avatars).map(([id, symbol]) => (
            <option key={id} value={id}>
              {symbol} {id === "initial" ? "Name initial" : id}
            </option>
          ))}
        </select>
      </div>
      <details>
        <summary>{en.personalization.labels}</summary>
        <p>{en.personalization.hint}</p>
        <div className="stack">
          {order.map((id, index) => (
            <div className="row" key={id}>
              <div className="field" style={{ flex: 1 }}>
                <label htmlFor={`label-${id}`}>{defaultLabels[id]}</label>
                <input
                  id={`label-${id}`}
                  value={labels[id] ?? defaultLabels[id]}
                  maxLength={50}
                  onChange={(e) =>
                    update("module_labels", { ...labels, [id]: e.target.value })
                  }
                />
              </div>
              <button
                className="btn secondary"
                type="button"
                aria-label={`${en.personalization.up}: ${defaultLabels[id]}`}
                disabled={index === 0}
                onClick={() => move(index, -1)}
              >
                ↑
              </button>
              <button
                className="btn secondary"
                type="button"
                aria-label={`${en.personalization.down}: ${defaultLabels[id]}`}
                disabled={index === order.length - 1}
                onClick={() => move(index, 1)}
              >
                ↓
              </button>
            </div>
          ))}
        </div>
      </details>
      <div className="subtle-card" aria-label={en.personalization.preview}>
        <strong>
          {avatars[String(preferences.avatar)] || name.slice(0, 1)} {name}
        </strong>
        <p>{en.personalization.preview}</p>
        <div className="row">
          {order
            .filter(
              (x) =>
                areaModules[x] &&
                (!areaModules[x].length ||
                  areaModules[x].some(
                    (module) => enabled[module] ?? module !== "money",
                  )),
            )
            .map((x) => (
              <span className="pill" key={x}>
                {labels[x] || defaultLabels[x]}
              </span>
            ))}
        </div>
      </div>
      <label className="checkbox">
        <input type="checkbox" checked={preferences.external_video_enabled === true}
          onChange={(e) => update("external_video_enabled", e.target.checked)} />
        Allow approved external videos for this child
      </label>
      <p className="muted">YouTube loads only when your child chooses to load an approved video.</p>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={preferences.journal_photos_enabled === true}
          onChange={(e) => update("journal_photos_enabled", e.target.checked)}
        />
        {en.personalization.photos}
      </label>
      {preferences.journal_photos_enabled === true && (
        <div className="field">
          <label htmlFor="photo-retention">
            {en.personalization.retention}
          </label>
          <input
            id="photo-retention"
            type="number"
            min={1}
            max={365}
            value={Number(preferences.journal_photo_retention_days || 30)}
            onChange={(e) =>
              update("journal_photo_retention_days", Number(e.target.value))
            }
          />
        </div>
      )}
      <label className="checkbox">
        <input
          type="checkbox"
          checked={preferences.practice_uploads_enabled === true}
          onChange={(e) => update("practice_uploads_enabled", e.target.checked)}
        />
        {en.personalization.practice}
      </label>
      {preferences.practice_uploads_enabled === true && (
        <div className="field">
          <label htmlFor="practice-retention">
            {en.personalization.practiceRetention}
          </label>
          <input
            id="practice-retention"
            type="number"
            min={1}
            max={30}
            value={Number(preferences.practice_media_retention_days || 7)}
            onChange={(e) =>
              update("practice_media_retention_days", Number(e.target.value))
            }
          />
        </div>
      )}
      <p className="muted">
        Photos and videos stay in private household storage. Location metadata
        is removed. Videos have no audio and do not prove a skill or confirm
        participation. Permission is required for each upload. Retained backups
        follow the backup policy.
      </p>
    </section>
  );
}
