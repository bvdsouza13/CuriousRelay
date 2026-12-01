import type { Child } from "@curious-relay/api-client";
import { appearance } from "@/lib/design-tokens";
export function childShellClass(child?: Child) {
  return [
    "app-shell",
    child?.preferences.text_size === "large" ? "large-text" : "",
    appearance(child?.preferences.theme) === "quiet" ? "quiet-theme" : "",
  ]
    .filter(Boolean)
    .join(" ");
}
