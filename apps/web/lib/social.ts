import {
  CircleHelp,
  Clock,
  Ear,
  Hand,
  Heart,
  Lightbulb,
  MessageCircle,
  Pause,
} from "lucide-react";

export const supportIcons = {
  hand: Hand,
  pause: Pause,
  message: MessageCircle,
  lightbulb: Lightbulb,
  help: CircleHelp,
  heart: Heart,
  ear: Ear,
  clock: Clock,
};

export type SupportIcon = keyof typeof supportIcons;
type Card = {
  id: string;
  child_id: string;
  status: "draft" | "approved";
  label: string;
  payload_hash?: string;
};
export type SupportCard = Card & {
  icon: SupportIcon;
  order: number;
  contexts: string[];
  child_wording: string;
  adult_wording: string;
};
export type RelationshipCard = Card & {
  relationship_label?: string | null;
  interests: string[];
};
export type StoryChoice = { id: string; label: string; response: string };
export type StoryPayload = {
  title: string;
  situation: string;
  example: string;
  choices: StoryChoice[];
  illustration_asset_id?: string | null;
  illustration_alt?: string | null;
  starter_illustration?: string | null;
  starter_illustration_alt?: string | null;
  source_story_version_id?: string | null;
};
export type StorySummary = {
  id: string;
  version_id: string;
  title: string;
};
export type StorySessionSummary = {
  id: string;
  story_version_id: string;
  title: string;
  revision: number;
  status: "in_progress" | "paused" | "completed" | "skipped";
};
export type StorySession = StorySessionSummary & {
  selected_choice_id: string | null;
  reflection: string | null;
  story: StorySummary & {
    situation: string;
    example: string;
    illustration_url: string | null;
    illustration_alt: string | null;
    choices: Omit<StoryChoice, "response">[];
  };
};
