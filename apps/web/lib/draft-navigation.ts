"use client";
import { useEffect } from "react";

// Only DOM references are retained. Removing a form (including a session switch)
// drops its draft, and draft contents never enter URLs or browser storage.
const changedFields = new Set<HTMLElement>();
const fieldEdits = new WeakMap<HTMLElement, number>();
let submittingForm: HTMLFormElement | null = null;
export function submittedDraft() {
  const form = submittingForm;
  if (!form) return;
  const snapshot = [...changedFields]
    .filter((field) => form.contains(field))
    .map((field) => ({ field, edit: fieldEdits.get(field) }));
  return () => {
    for (const { field, edit } of snapshot)
      if (fieldEdits.get(field) === edit) changedFields.delete(field);
  };
}
function hasDraft() {
  for (const field of changedFields)
    if (!field.isConnected) changedFields.delete(field);
  return changedFields.size > 0 || liveDrafts.size > 0;
}
export function confirmLeaveDraft() {
  if (!hasDraft()) return true;
  if (!window.confirm("Leave this draft? Unsaved changes will be discarded."))
    return false;
  changedFields.clear();
  liveDrafts.clear();
  return true;
}
export function markSaved(form: HTMLElement) {
  for (const field of changedFields)
    if (form.contains(field)) changedFields.delete(field);
}
export function useDraftGuard() {
  useEffect(() => {
    const change = (event: Event) => {
      const field = event.target;
      if (
        !(field instanceof HTMLElement) ||
        !field.closest("main") ||
        field.closest("[data-navigation-control]")
      )
        return;
      if (
        field.matches("textarea,input:not([type=search]),select") &&
        field.closest("form,[data-draft]")
      ) {
        changedFields.add(field);
        fieldEdits.set(field, (fieldEdits.get(field) || 0) + 1);
      }
    };
    const unload = (event: BeforeUnloadEvent) => {
      if (hasDraft()) {
        event.preventDefault();
        event.returnValue = true;
      }
    };
    const submit = (event: SubmitEvent) => {
      if (!(event.target instanceof HTMLFormElement)) return;
      submittingForm = event.target;
      window.setTimeout(() => {
        if (submittingForm === event.target) submittingForm = null;
      }, 0);
    };
    document.addEventListener("submit", submit, true);
    document.addEventListener("input", change);
    window.addEventListener("beforeunload", unload);
    return () => {
      document.removeEventListener("submit", submit, true);
      document.removeEventListener("input", change);
      window.removeEventListener("beforeunload", unload);
      changedFields.clear();
    };
  }, []);
}
const liveDrafts = new Set<symbol>();
export function usePrivateDraft(changed: boolean) {
  useEffect(() => {
    if (!changed) return;
    const token = Symbol();
    liveDrafts.add(token);
    return () => {
      liveDrafts.delete(token);
    };
  }, [changed]);
}
