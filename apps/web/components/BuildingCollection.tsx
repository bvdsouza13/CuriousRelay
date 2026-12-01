"use client";

import Image from "next/image";
import { useState } from "react";
import type { components } from "@curious-relay/api-client";
import { Empty, ErrorBox, Loading, useResource } from "./ui";

export const buildingCategories = {
  space: "Space",
  robots: "Robots",
  landmarks: "Landmarks",
  sports: "Sports",
  open_build: "Open-ended builds",
  other: "Other",
} as const;

export type BuildingCategory = keyof typeof buildingCategories;

export default function BuildingCollection() {
  const [category, setCategory] = useState<BuildingCategory | "">("");
  const shelf = useResource<components["schemas"]["BuildingProjectShelf"]>(
    category ? `/building/projects?category=${category}` : "/building/projects",
  );
  return (
    <section className="panel stack" aria-label="Building collections">
      <h2>Building collections</h2>
      <div className="row" aria-label="Filter building collections">
        {(
          ["", ...Object.keys(buildingCategories)] as Array<
            BuildingCategory | ""
          >
        ).map((key) => (
          <button
            type="button"
            key={key}
            aria-pressed={category === key}
            className={`btn ${category === key ? "secondary" : "ghost"}`}
            onClick={() => setCategory(key)}
          >
            {key ? buildingCategories[key] : "All collections"}
          </button>
        ))}
      </div>
      <ErrorBox message={shelf.error} />
      {shelf.loading && !shelf.data && <Loading />}
      {!shelf.loading && !shelf.error && !shelf.data?.projects.length && (
        <Empty title="No reviewed builds in this collection">
          Choose another collection or try saving a project of your own below.
        </Empty>
      )}
      <div className="grid-two">
        {shelf.data?.projects.map((project) => (
          <article className="subtle-card stack" key={project.version_id}>
            <div>
              <small>{buildingCategories[project.category]}</small>
              <h3>{project.title}</h3>
            </div>
            {project.illustration && (
              <Image
                src={project.illustration}
                alt={project.illustration_alt ?? ""}
                width={640}
                height={360}
                sizes="(max-width: 700px) 100vw, 440px"
                style={{ width: "100%", height: "auto", borderRadius: 12 }}
              />
            )}
            {project.description && <p>{project.description}</p>}
            <div>
              <h4>What you’ll need</h4>
              <ul className="drill-steps">
                {project.materials.map((item, index) => (
                  <li key={index}>{item}</li>
                ))}
              </ul>
            </div>
            <div>
              <h4>How to build it</h4>
              <ol className="drill-steps">
                {project.steps.map((step, index) => (
                  <li key={index}>{step}</li>
                ))}
              </ol>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
