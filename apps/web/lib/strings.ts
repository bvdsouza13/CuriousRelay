/** English is the only shipped locale. Keep stable keys so real translations can be reviewed later. */
import type { Child } from "@curious-relay/api-client";
export const en = {
  navigation: {
    today: "Today",
    coaches: "Coaches",
    explore: "Explore",
    space: "My Space",
    goals: "My Goals",
    caregiver: "Parent view",
    caregiverAccess: "Parent access",
    signOut: "Sign out",
    main: "Main navigation",
    open: "Open navigation",
    close: "Close navigation",
    skip: "Skip to main content",
    help: "Need a hand?",
  },
  modules: {
    reading: "Reading Coach",
    soccer: "Soccer Coach",
    journal: "My Journal",
    routines: "My daily rhythm",
    projects: "Create & Build",
    discoveries: "Discover & Learn",
    games: "Approved games",
    help: "Help & Talk",
    rewards: "Goals & Rewards",
    money: "Money learning",
  },
  form: {
    email: "Email address",
    password: "Password",
    signIn: "Sign in",
    signingIn: "Signing in…",
    save: "Save",
    cancel: "Cancel",
    remove: "Remove",
    edit: "Edit",
    title: "Title",
    notes: "Notes",
    child: "Child profile",
    saveChanges: "Save changes",
    working: "Working…",
    consent:
      "I have permission to share this. I asked anyone pictured or recorded.",
    choosePhoto: "Choose a photo",
    upload: "Upload with permission",
  },
  personalization: {
    title: "Make this space theirs",
    avatar: "Profile avatar",
    preview: "Child navigation preview",
    labels: "Names and order",
    hint: "Rename activities and areas, then preview before saving. Permissions stay separate.",
    photos: "Allow optional journal photos",
    practice: "Allow optional practice photos and silent videos",
    retention: "Keep journal photos for days",
    practiceRetention: "Keep practice media for days",
    up: "Move up",
    down: "Move down",
  },
  wishlist: {
    title: "My wishlist",
    hint: "Keep ideas here. Your caregiver can connect a wish to a reward. Adding a wish uses no points.",
    add: "Add a wish",
    name: "Wish name",
    notes: "Why I would like this",
    waiting: "Waiting for caregiver reward review",
    request: "Request my wish",
    remove: "Remove wish",
    saved: "Wish saved for caregiver review.",
    editNotice:
      "Changing a wish needs a new caregiver review. Existing reward requests keep their status.",
  },
  communication: {
    meaning: "What might they mean?",
    text: "Words I am wondering about",
    context: "What was happening? (optional)",
    explore: "Explore possible meanings",
    pause: "Pause or skip",
    conversation: "Conversation practice",
    interest: "Choose an interest",
    starter: "My editable conversation starter",
    save: "Save my starter",
    none: "Choose an interest with your caregiver, or write your own starter.",
    notice:
      "Practice in your own way. No scores, judging, or required eye contact. Nothing is sent to another person.",
    reset: "Practice cleared. You can return whenever you want.",
  },
} as const;
export function strings(language = "en") {
  void language;
  return en;
}
export const defaultLabels: Record<string, string> = {
  ...en.navigation,
  ...en.modules,
};
export const configurableModules = [
  "today",
  "coaches",
  "explore",
  "space",
  "goals",
  "reading",
  "soccer",
  "journal",
  "routines",
  "projects",
  "discoveries",
  "games",
  "help",
  "rewards",
  "money",
];
export function moduleLabel(
  child: Child | undefined,
  id: string,
  fallback?: string,
) {
  const labels = child?.preferences.module_labels;
  const value =
    labels && typeof labels === "object"
      ? (labels as Record<string, unknown>)[id]
      : undefined;
  return typeof value === "string" && value.trim()
    ? value.slice(0, 50)
    : fallback || defaultLabels[id] || id;
}
export function moduleOrder(child: Child | undefined, id: string) {
  const order = child?.preferences.module_order;
  const index = Array.isArray(order) ? order.indexOf(id) : -1;
  return index >= 0 ? index : configurableModules.indexOf(id) + 100;
}
export const avatars: Record<string, string> = {
  initial: "",
  leaf: "🍃",
  star: "⭐",
  rocket: "🚀",
  fox: "🦊",
  ball: "⚽",
  book: "📚",
  art: "🎨",
};
export function avatarFor(child: Child) {
  return (
    avatars[String(child.preferences.avatar)] || child.display_name.slice(0, 1)
  );
}
