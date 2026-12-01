export const gradeCodes = [
  "PK",
  "K",
  "1",
  "2",
  "3",
  "4",
  "5",
  "6",
  "7",
  "8",
  "9",
  "10",
  "11",
  "12",
] as const;

export type GradeCode = (typeof gradeCodes)[number];

export function gradeLabel(grade: GradeCode) {
  if (grade === "PK") return "Pre-K";
  if (grade === "K") return "Kindergarten";
  return `Grade ${grade}`;
}

export function gradeRange(
  minimum?: GradeCode | null,
  maximum?: GradeCode | null,
) {
  if (!minimum || !maximum) return "Grade unclassified";
  if (minimum === maximum) return gradeLabel(minimum);
  return `${gradeLabel(minimum)}–${gradeLabel(maximum)}`;
}

export const readingSkills = [
  "recall",
  "sequencing",
  "main_idea",
  "inference",
  "cause_effect",
  "summarizing",
  "vocabulary_context",
  "compare_contrast",
  "text_structure",
  "author_purpose",
  "perspective",
  "theme",
  "argument_evidence",
] as const;

export type ReadingSkill = (typeof readingSkills)[number];
export type StrategyStage = "before" | "during" | "after";

export const strategyStageLabel: Record<StrategyStage, string> = {
  before: "Before reading",
  during: "During reading",
  after: "After reading",
};
