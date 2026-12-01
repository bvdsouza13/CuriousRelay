"use client";
import { useResource } from "@/components/ui";

type Feature = "starter_setup" | "video_library" | "guided_journal" | "social_practice" | "supervisor";
export function useFeature(name: Feature) {
  const features = useResource<{ features: Record<Feature, boolean> }>("/features");
  return features.data?.features[name] === true;
}
