import type { Child } from "@curious-relay/api-client";
import type { CoachProgress } from "@/lib/types";
import { moduleLabel, moduleOrder } from "@/lib/strings";
import { CoachCard, Empty } from "./ui";
export default function ConfiguredCoachCards({
  child,
  progress,
  onNavigate,
}: {
  child: Child;
  progress: CoachProgress | null;
  onNavigate: (area: string) => void;
}) {
  if (child.modules.reading === false && child.modules.soccer === false)
    return (
      <Empty title="Coaches are paused">
        Choose an enabled activity, or ask your caregiver to turn on a coach in
        your profile.
      </Empty>
    );
  return (
    <div className="coach-grid">
      {(["reading", "soccer"] as const)
        .filter((kind) => child.modules[kind] !== false)
        .sort((a, b) => moduleOrder(child, a) - moduleOrder(child, b))
        .map((kind) => (
          <CoachCard
            key={kind}
            kind={kind}
            title={moduleLabel(child, kind)}
            onClick={() => onNavigate(kind)}
            progressText={
              kind === "reading"
                ? progress?.reading
                  ? `${progress.reading.completed_sessions} reading sessions completed`
                  : undefined
                : progress?.soccer
                  ? `${progress.soccer.confirmed_practices} practices confirmed`
                  : undefined
            }
          />
        ))}
    </div>
  );
}
