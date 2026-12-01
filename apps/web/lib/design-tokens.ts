import {
  BookOpen,
  Volleyball,
  Compass,
  MessageCircle,
  Flag,
} from "lucide-react";
const themes = {
  reading: { icon: BookOpen, color: "var(--reading)" },
  soccer: { icon: Volleyball, color: "var(--soccer)" },
  explore: { icon: Compass, color: "var(--explore)" },
  space: { icon: MessageCircle, color: "var(--space)" },
  goals: { icon: Flag, color: "var(--goals)" },
};
export function areaTheme(area: keyof typeof themes) {
  return themes[area];
}
export function appearance(theme: unknown) {
  return theme === "quiet" ? "quiet" : "vivid";
}
