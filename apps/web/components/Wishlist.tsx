"use client";
import Image from "next/image";
import { markSaved } from "@/lib/draft-navigation";
import { useRef, useState } from "react";
import { api, type Child, type components } from "@curious-relay/api-client";
import { en } from "@/lib/strings";
import type { Points } from "@/lib/types";
import {
  buildingCategories,
  type BuildingCategory,
} from "./BuildingCollection";
import { ErrorBox, Status, useAction, useResource } from "./ui";
type Wish = components["schemas"]["WishView"];

function WishImage({ item }: { item: Wish }) {
  if (!item.illustration_url) {
    return item.illustration_asset_id ? (
      <small>Illustration waiting for review</small>
    ) : null;
  }
  return (
    <Image
      src={item.illustration_url + "?revision=" + item.revision}
      alt={`Illustration for ${item.title}`}
      width={320}
      height={200}
      style={{ maxWidth: "100%", height: "auto", borderRadius: 12 }}
      unoptimized
    />
  );
}

function WishImageEditor({
  item,
  onSaved,
}: {
  item: Wish;
  onSaved: () => void;
}) {
  const action = useAction();
  return (
    <details className="stack">
      <summary>Add or change illustration</summary>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const value = await action.run(() =>
            api(`/wishlist/${item.id}/illustration`, {
              method: "POST",
              body: new FormData(form),
            }),
          );
          if (value) {
            form.reset();
            onSaved();
          }
        }}
      >
        <label className="field">
          Wish illustration
          <input
            name="file"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            required
          />
        </label>
        <label className="checkbox">
          <input name="consent" value="true" type="checkbox" required />I can
          use this illustration.
        </label>
        <ErrorBox message={action.error} />
        <button className="btn secondary" disabled={action.busy}>
          Save illustration
        </button>
      </form>
      {item.illustration_asset_id && (
        <button
          className="btn ghost"
          type="button"
          disabled={action.busy}
          onClick={async () => {
            const value = await action.run(() =>
              api(`/wishlist/${item.id}`, {
                method: "PATCH",
                body: JSON.stringify({
                  title: item.title,
                  illustration_asset_id: null,
                }),
              }),
            );
            if (value) onSaved();
          }}
        >
          Remove illustration
        </button>
      )}
    </details>
  );
}

export default function Wishlist({
  onChange,
  points,
}: {
  onChange: () => void;
  points?: Points | null;
}) {
  const content = useResource<{ items: Wish[] }>("/wishlist");
  const action = useAction();
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [category, setCategory] = useState<BuildingCategory | "">("");
  const [productUrl, setProductUrl] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const requestKeys = useRef(new Map<string, string>());
  return (
    <section className="panel stack">
      <h2>{en.wishlist.title}</h2>
      <p>{en.wishlist.hint}</p>
      <ErrorBox message={content.error || action.error} />
      {message && <Status>{message}</Status>}
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const result = await action.run(() =>
            api(editing ? `/wishlist/${editing}` : "/wishlist", {
              method: editing ? "PATCH" : "POST",
              body: JSON.stringify({
                title,
                notes,
                category: category || null,
                product_url: productUrl.trim() || null,
              }),
            }),
          );
          if (result) {
            markSaved(form);
            setTitle("");
            setNotes("");
            setCategory("");
            setProductUrl("");
            setEditing(null);
            setMessage(en.wishlist.saved);
            content.refresh();
          }
        }}
      >
        <div className="field">
          <label htmlFor="wish-name">{en.wishlist.name}</label>
          <input
            id="wish-name"
            value={title}
            maxLength={200}
            required
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="wish-notes">{en.wishlist.notes}</label>
          <textarea
            id="wish-notes"
            value={notes}
            maxLength={2000}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>
        <div className="grid-two">
          <div className="field">
            <label htmlFor="wish-category">Wish category</label>
            <select
              id="wish-category"
              value={category}
              onChange={(e) =>
                setCategory(e.target.value as BuildingCategory | "")
              }
            >
              <option value="">Choose a category</option>
              {Object.entries(buildingCategories).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="wish-product-url">Product URL (optional)</label>
            <input
              id="wish-product-url"
              type="url"
              maxLength={2048}
              value={productUrl}
              onChange={(e) => setProductUrl(e.target.value)}
              placeholder="https://…"
            />
          </div>
        </div>
        {editing && (
          <p>
            Changing the wish name, category, link, or illustration sends the
            details back for review. Points already held stay with the existing
            request.
          </p>
        )}
        <div className="row">
          <button className="btn secondary" disabled={action.busy}>
            {editing ? en.form.saveChanges : en.wishlist.add}
          </button>
          {editing && (
            <button
              className="btn ghost"
              type="button"
              onClick={() => {
                setEditing(null);
                setTitle("");
                setNotes("");
                setCategory("");
                setProductUrl("");
              }}
            >
              {en.form.cancel}
            </button>
          )}
        </div>
      </form>
      {content.data?.items.map((item) => (
        <article key={item.id} className="subtle-card stack">
          <h3>{item.title}</h3>
          {item.category && <small>{buildingCategories[item.category]}</small>}
          {item.notes && <p>{item.notes}</p>}
          {item.product_url && (
            <p style={{ overflowWrap: "anywhere" }}>{item.product_url}</p>
          )}
          <WishImage item={item} />
          <WishImageEditor item={item} onSaved={content.refresh} />
          {item.reward_target && (
            <div className="stack">
              <strong>
                {item.reward_target.title} · {item.reward_target.points} points
              </strong>
              {points && (
                <>
                  <progress
                    aria-label="Available points toward the approved reward"
                    max={item.reward_target.points}
                    value={Math.max(
                      0,
                      Math.min(points.available, item.reward_target.points),
                    )}
                  />
                  <small>
                    {points.available} available · {points.reserved} held for
                    reward requests
                  </small>
                </>
              )}
            </div>
          )}
          <p className="muted">
            {item.reward_id
              ? "Connected to a caregiver-approved reward"
              : en.wishlist.waiting}
          </p>
          <div className="row">
            <button
              className="btn ghost"
              onClick={() => {
                setEditing(item.id);
                setTitle(item.title);
                setNotes(item.notes);
                setCategory(item.category ?? "");
                setProductUrl(item.product_url ?? "");
              }}
            >
              {en.form.edit}
            </button>
            <button
              className="btn ghost"
              disabled={action.busy}
              onClick={async () => {
                const result = await action.run(() =>
                  api(`/wishlist/${item.id}`, { method: "DELETE" }),
                );
                if (result) {
                  content.refresh();
                  setMessage(
                    "Wish removed. Any existing reward request keeps its status.",
                  );
                }
              }}
            >
              {en.wishlist.remove}
            </button>
            {item.reward_id && (
              <button
                className="btn secondary"
                disabled={action.busy}
                onClick={async () => {
                  if (!requestKeys.current.has(item.id))
                    requestKeys.current.set(item.id, crypto.randomUUID());
                  const result = await action.run(() =>
                    api(`/wishlist/${item.id}/request`, {
                      method: "POST",
                      body: JSON.stringify({
                        request_key: requestKeys.current.get(item.id),
                      }),
                    }),
                  );
                  if (result) {
                    requestKeys.current.delete(item.id);
                    setMessage(
                      "Reward requested. Points are held for your caregiver’s decision.",
                    );
                    onChange();
                  }
                }}
              >
                {en.wishlist.request}
              </button>
            )}
          </div>
        </article>
      ))}
    </section>
  );
}
export function WishlistReview({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const resource = new URLSearchParams(window.location.search).get("resource");
  const wishes = useResource<{ items: Wish[] }>("/caregiver/wishlist");
  const rewards = useResource<{
    items: { id: string; title: string; points: number; child_id?: string }[];
  }>("/caregiver/rewards");
  const action = useAction();
  const visibleWishes =
    wishes.data?.items.filter(
      (wish) =>
        childrenProfiles.some((child) => child.id === wish.child_id) &&
        (!resource || wish.id === resource),
    ) || [];
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  return (
    <section className="panel stack">
      <h2>Wishlist reward review</h2>
      <p>
        Connect a child’s idea to an existing approved reward and its configured
        point cost. Create or edit rewards in Routines & goals. Linking a wish
        does not reserve points.
      </p>
      <ErrorBox message={wishes.error || rewards.error || action.error} />
      {message && <Status>{message}</Status>}
      {!visibleWishes.length && <p>No wishes are waiting.</p>}
      {visibleWishes.map((wish) => (
        <div className="subtle-card stack" key={wish.id}>
          <h3>
            {wish.title} ·{" "}
            {childrenProfiles.find((c) => c.id === wish.child_id)?.display_name}
          </h3>
          {wish.category && <small>{buildingCategories[wish.category]}</small>}
          {wish.notes && <p>{wish.notes}</p>}
          {wish.product_url && (
            <a
              href={wish.product_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open product reference
            </a>
          )}
          <WishImage item={wish} />
          <label className="field">
            Approved reward for {wish.title}
            <select
              value={choices[wish.id] ?? wish.linked_reward_id ?? ""}
              onChange={(e) =>
                setChoices({ ...choices, [wish.id]: e.target.value })
              }
            >
              <option value="">Choose a reward</option>
              {rewards.data?.items
                .filter((r) => !r.child_id || r.child_id === wish.child_id)
                .map((reward) => (
                  <option key={reward.id} value={reward.id}>
                    {reward.title} · {reward.points} points
                  </option>
                ))}
            </select>
          </label>
          <button
            className="btn secondary"
            disabled={
              action.busy || !(choices[wish.id] || wish.linked_reward_id)
            }
            onClick={async () => {
              const value = await action.run(() =>
                api(`/caregiver/wishlist/${wish.id}/approve`, {
                  method: "POST",
                  body: JSON.stringify({
                    reward_id: choices[wish.id] || wish.linked_reward_id,
                    revision: wish.revision,
                  }),
                }),
              );
              if (value) {
                wishes.refresh();
                setMessage("Wish connected to the approved reward.");
              }
            }}
          >
            Approve reward connection
          </button>
        </div>
      ))}
    </section>
  );
}
export function WalletCorrection({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  const [amount, setAmount] = useState(0);
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const key = useRef<string | null>(null);
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        key.current ||= crypto.randomUUID();
        const value = await action.run(() =>
          api<{ balance: number; reserved: number; available: number }>(
            "/caregiver/wallet/corrections",
            {
              method: "POST",
              body: JSON.stringify({
                child_id: child,
                amount,
                reason,
                request_key: key.current,
              }),
            },
          ),
        );
        if (value) {
          markSaved(form);
          key.current = null;
          setResult(
            `Correction recorded. Balance: ${value.balance}; reserved: ${value.reserved}; available: ${value.available}.`,
          );
          setAmount(0);
          setReason("");
        }
      }}
    >
      <h2>Correct a points entry</h2>
      <p>
        Add an explicit correcting entry. Original awards stay in the ledger,
        and points reserved for rewards are protected.
      </p>
      <ErrorBox message={action.error} />
      {result && <Status>{result}</Status>}
      <label className="field">
        {en.form.child}
        <select
          value={child}
          onChange={(e) => {
            setChild(e.target.value);
            key.current = null;
          }}
        >
          {childrenProfiles.map((c) => (
            <option key={c.id} value={c.id}>
              {c.display_name}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Points adjustment
        <input
          type="number"
          min={-100000}
          max={100000}
          required
          value={amount}
          onChange={(e) => {
            setAmount(Number(e.target.value));
            key.current = null;
          }}
        />
      </label>
      <label className="field">
        Reason for correction
        <textarea
          value={reason}
          minLength={5}
          maxLength={178}
          required
          onChange={(e) => {
            setReason(e.target.value);
            key.current = null;
          }}
        />
      </label>
      <button
        className="btn secondary"
        disabled={action.busy || !child || amount === 0}
      >
        Record points correction
      </button>
    </form>
  );
}
