import type { GradeCode } from "./reading-curriculum";
import type { components } from "@curious-relay/api-client";
export type Points = { balance: number; reserved: number; available: number };
export type CoachProgress = {
  soccer: {
    confirmed_practices: number;
    by_skill: Record<string, number>;
  } | null;
  reading: {
    completed_sessions: number;
    answers: number;
    independent_answers: number;
    assisted_answers: number;
    repeat_answers: number;
  } | null;
};
export type Routine = {
  id: string;
  title: string;
  points: number;
  completed: boolean;
};
export type NextAction = { kind: "reading" | "reading_session" | "routine" | "soccer"; resource_id: string; version_id: string | null; title: string; reason: string; estimated_minutes: number | null; route: string; mode?: "learning" | "independent"; read_with_adult?: boolean };
export type Dashboard = {
  child: { id: string; display_name: string };
  brand: string;
  demo: boolean;
  points: Points | null;
  routines: Routine[];
  next_activity: NextAction | null;
  alternatives: NextAction[];
  pending_confirmations: number;
  recent_activity: { id: string; title?: string; reason?: string }[];
  provider_status: {
    transcription: string;
    generation: string;
    retrieval: string;
  };
};
export type Passage = {
  id: string;
  version_id: string;
  version: number;
  title: string;
  text: string;
  word_count: number;
  topics: string[];
  estimated_level: string;
  age_min: number;
  age_max: number;
  review_status: string;
  grade_min: GradeCode | null;
  grade_max: GradeCode | null;
  challenge: number;
  accessibility_estimate: string;
};
export type Question = {
  id: string;
  version: number;
  prompt: string;
  type: string;
  options?: string[];
  permitted_visual_ids?: string[];
};
export type ReadingSession = {
  id: string;
  passage: Passage;
  questions: Question[];
  status: string;
  prior_exposure: boolean;
  mode?: "learning" | "independent";
  responses?: Record<string, unknown>;
  skipped?: string[];
  assistance?: Record<string, unknown>;
  strategies?: {version_id: string; title: string; stage: "before" | "during" | "after"}[];
};
export type Drill = {
  id: string;
  version: string;
  title: string;
  description: string;
  duration_minutes: number;
  min_participants: number;
  max_participants: number;
  required_equipment: string[];
  required_space_m2: number;
  allowed_locations: string[];
  setup: string;
  steps: string[];
  coaching_cues: string[];
  skills: string[];
  diagram_svg?: string;
  visual_ids?: string[];
  safety_notes?: string[];
  explanation?: string;
};
export type Cue = {
  id: string;
  start_ms: number;
  end_ms: number;
  text: string;
};
export type Lesson = {
  id: string;
  title: string;
  instructions: string[];
  media_url: string | null;
  provider: "local" | "youtube" | null;
  provider_id: string | null;
  transcript_status: string;
  transcript_version_id: string | null;
  cues: Cue[];
  text?: string;
  demo: boolean;
  playback: components["schemas"]["PlaybackDescriptor"];
};
export type Draft = {
  id: string;
  revision: number;
  text: string;
  status: string;
  prompt_id?: string;
  latest_job?: Job | null;
};
export type JournalEntry = {
  id: string;
  prompt_id: string;
  text: string;
  created_at: string;
};
export type Journal = {
  prompts: { id: string; text: string }[];
  entries: JournalEntry[];
  drafts?: Draft[];
  caregiver_visibility: string;
  transcription: {
    enabled: boolean;
    available: boolean;
    provider: string;
    reason: string;
  };
};
export type Job = {
  id: string;
  status:
    | "queued"
    | "processing"
    | "review_ready"
    | "failed"
    | "canceled"
    | "complete";
  text?: string;
  error?: string;
  draft_revision?: number;
};
export type ReviewItem = {
  id: string;
  kind: string;
  title: string;
  version: number | string;
  canonical_id?: string;
  lesson_id?: string;
  transcript_version_id?: string;
  status: string;
  payload_hash: string;
  payload: Record<string, unknown>;
};
export type GenericItem = {
  child_id?:string|null;
  id: string;
  kind: string;
  title: string;
  description?: string;
  url?: string;
  steps?: string[];
  status?: string;
  source_date?: string;
  provenance?: string;
  materials?: string[];
  payload?: Record<string, unknown>;
  payload_hash?: string;
};
