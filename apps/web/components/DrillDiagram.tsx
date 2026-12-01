"use client";
import { useId } from "react";
import { ErrorBox, Loading, useResource } from "./ui";
export type Visual = {
  id: string;
  alt_text: string;
  width: number;
  height: number;
  answer_revealing: boolean;
  elements: {
    kind: "player" | "ball" | "cone" | "arrow" | "box" | "text";
    x: number;
    y: number;
    x2?: number;
    y2?: number;
    label: string;
  }[];
};
/** Render typed, server-authorized primitives. No supplied markup or scripts. */
export default function DrillDiagram({
  id,
  visual,
}: {
  id?: string;
  visual?: Visual;
}) {
  const marker = useId().replaceAll(":", "");
  const resource = useResource<Visual>(
    id ? `/visuals/${encodeURIComponent(id)}` : null,
  );
  const data = visual || resource.data;
  return (
    <figure className="subtle-card stack">
      <ErrorBox message={resource.error} />
      {!visual && resource.loading ? (
        <Loading />
      ) : data ? (
        <>
          <svg
            role="img"
            aria-label={data.alt_text}
            viewBox={`0 0 ${data.width} ${data.height}`}
            style={{
              width: "100%",
              height: "auto",
              maxHeight: 360,
              background: "#f8faf2",
              borderRadius: 10,
            }}
          >
            <title>{data.alt_text}</title>
            <defs>
              <marker
                id={marker}
                markerWidth="8"
                markerHeight="8"
                refX="6"
                refY="3"
                orient="auto"
              >
                <path d="M0,0 L0,6 L6,3 z" fill="#376b53" />
              </marker>
            </defs>
            {data.elements.map((element, index) => (
              <g key={index}>
                {element.kind === "player" ? (
                  <>
                    <circle
                      cx={element.x}
                      cy={element.y}
                      r={14}
                      fill="#356d57"
                    />
                    <text
                      x={element.x}
                      y={element.y + 4}
                      textAnchor="middle"
                      fill="white"
                      fontSize="11"
                    >
                      {element.label}
                    </text>
                  </>
                ) : element.kind === "ball" ? (
                  <circle
                    cx={element.x}
                    cy={element.y}
                    r={8}
                    fill="#fff"
                    stroke="#294f43"
                    strokeWidth={2}
                  />
                ) : element.kind === "cone" ? (
                  <path
                    d={`M${element.x},${element.y - 11} l-9,18 h18 z`}
                    fill="#bf663f"
                  />
                ) : element.kind === "arrow" ? (
                  <line
                    x1={element.x}
                    y1={element.y}
                    x2={element.x2}
                    y2={element.y2}
                    stroke="#376b53"
                    strokeWidth={3}
                    strokeDasharray="6 4"
                    markerEnd={`url(#${marker})`}
                  />
                ) : element.kind === "box" ? (
                  <>
                    <rect
                      x={Math.min(element.x, element.x2 ?? element.x)}
                      y={Math.min(element.y, element.y2 ?? element.y)}
                      width={Math.abs((element.x2 ?? element.x) - element.x)}
                      height={Math.abs((element.y2 ?? element.y) - element.y)}
                      fill="none"
                      stroke="#759573"
                      strokeWidth={2}
                      rx={6}
                    />
                    <text
                      x={(element.x + (element.x2 ?? element.x)) / 2}
                      y={(element.y + (element.y2 ?? element.y)) / 2 + 5}
                      textAnchor="middle"
                      fill="#294f43"
                      fontSize="15"
                    >
                      {element.label}
                    </text>
                  </>
                ) : (
                  <text
                    x={element.x}
                    y={element.y}
                    fill="#294f43"
                    fontSize="15"
                  >
                    {element.label}
                  </text>
                )}
              </g>
            ))}
          </svg>
          <figcaption className="muted">{data.alt_text}</figcaption>
        </>
      ) : null}
    </figure>
  );
}
