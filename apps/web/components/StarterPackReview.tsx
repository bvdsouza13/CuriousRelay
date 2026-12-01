"use client";
import { useState } from "react";
import { api, type Child } from "@curious-relay/api-client";
import { ErrorBox, Loading, humanize, useAction, useResource } from "./ui";
import { usePrivateDraft } from "@/lib/draft-navigation";
import { useFeature } from "@/lib/features";

type Resource = { id: string; kind: string; title: string; payload: Record<string, unknown>; usage_basis: string; source_url?: string; action?: string; dependency?: boolean };
type Routine = { id: string; title: string; payload: { tasks: { id: string; title: string; points: number; reminder_time: string; weekdays: number[] }[] } };
type Pack = { id: string; phase: number; version: number; resources: Resource[]; routines: Routine[] };
type Preview = { preview_hash: string; resources: Resource[]; routines: Routine[]; skipped: {id: string; reason: string}[] };
const grades = ["PK", "K", ...Array.from({ length: 12 }, (_, index) => String(index + 1))];
const categories = {
  reading: { label: "Reading", module: "reading", kinds: ["passage", "external_resource"] },
  strategies: { label: "Reading strategies", module: "reading", kinds: ["reading_strategy"] },
  soccer: { label: "Soccer", module: "soccer", kinds: ["drill", "video"] },
  social: { label: "Social practice", module: "help", kinds: ["social_story", "support_card"] },
  building: { label: "Building", module: "projects", kinds: ["building_project"] },
};
type Category = keyof typeof categories;
const phaseCategories: Record<number, Category[]> = { 1: ["reading", "strategies", "soccer"], 2: ["social", "building"] };

function ResourceDetails({ resource }: { resource: Resource }) {
  const payload = resource.payload;
  const content = ["text", "guidance", "description", "setup", "situation", "example", "child_wording", "adult_wording"];
  return <div className="stack">
    {content.map(key => typeof payload[key] === "string" && <p key={key}>{String(payload[key])}</p>)}
    {["steps", "instructions", "materials", "organizer_prompts"].map(key => Array.isArray(payload[key]) && <div key={key}><strong>{humanize(key)}</strong><ol>{(payload[key] as string[]).map((step, index) => <li key={index}>{step}</li>)}</ol></div>)}
    {Array.isArray(payload.questions) && <div><strong>Questions and parent answer guide</strong>{(payload.questions as { id: string; prompt: string; acceptable_answers: unknown[]; rubric: string }[]).map(question => <div className="subtle-card" key={question.id}><p>{question.prompt}</p><small>Answer: {question.acceptable_answers.map(answer => Array.isArray(answer) ? answer.join(" → ") : String(answer)).join(" / ")}</small><p>{question.rubric}</p></div>)}</div>}
    {Array.isArray(payload.choices) && <ul>{(payload.choices as {id: string; label: string; response: string}[]).map(choice => <li key={choice.id}><strong>{choice.label}</strong>: {choice.response}</li>)}</ul>}
    {typeof payload.age_min === "number" && <small>Suggested content ages {String(payload.age_min)}–{String(payload.age_max)} · Challenge {String(payload.challenge ?? payload.difficulty ?? "parent review")}</small>}
    {typeof payload.accessibility_estimate === "string" && <p>{payload.accessibility_estimate}</p>}
    {typeof payload.url === "string" && <a href={payload.url} rel="noreferrer" target="_blank">Check this external resource ↗</a>}
    <small>{humanize(resource.usage_basis)} · {resource.kind === "video" ? "Candidate only. Add to Videos, then preview and approve playback separately." : "Check suitability for your child before approving."}</small>
  </div>;
}

type StarterPackReviewProps = { child: Child; onApplied?: () => void };

export default function StarterPackReview(props: StarterPackReviewProps) {
  const enabled = useFeature("starter_setup");
  return enabled ? <StarterPackSelection key={props.child.id} {...props}/> : null;
}

function StarterPackSelection({ child, onApplied }: StarterPackReviewProps) {
  const library = useResource<{ packs: Pack[] }>("/caregiver/starter-packs");
  const checklist = useResource<{ items: {id: string; title: string; ready: boolean}[] }>(`/caregiver/starter-packs/checklist?child_id=${encodeURIComponent(child.id)}`);
  const action = useAction();
  const [packId, setPackId] = useState("phase1");
  const [selectedCategory, setSelectedCategory] = useState<Category>("reading");
  const [grade, setGrade] = useState("3");
  const [selected, setSelected] = useState<string[]>([]);
  const [routineTaskIds, setRoutineTaskIds] = useState<string[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [reviewed, setReviewed] = useState<string[]>([]);
  const [requestKey, setRequestKey] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  usePrivateDraft(!!preview && !!reviewed.length);
  const pack = library.data?.packs.find(item => item.id === packId);
  const availableCategories = (phaseCategories[pack?.phase ?? 1] ?? []).filter(key => child.modules[categories[key].module] !== false);
  const category = availableCategories.includes(selectedCategory) ? selectedCategory : availableCategories[0];
  const routines = pack?.routines.filter(template => template.payload.tasks.some(task => routineTaskIds.includes(task.id))) ?? [];
  const body = { child_id: child.id, pack_id: packId, version: pack?.version ?? 1, selected_resource_ids: selected, routine_template_ids: routines.map(template => template.id), routine_task_ids: routineTaskIds };
  const toggle = (items: string[], id: string) => items.includes(id) ? items.filter(item => item !== id) : [...items, id];
  const shown = pack?.resources.filter(item => category && categories[category].kinds.includes(item.kind) && (item.payload.grade_min == null || grades.indexOf(grade) >= grades.indexOf(String(item.payload.grade_min)) && grades.indexOf(grade) <= grades.indexOf(String(item.payload.grade_max))));
  return <section className="panel stack" aria-labelledby={`starter-${child.id}`}>
    <div><p className="eyebrow">A useful first session</p><h2 id={`starter-${child.id}`}>Starter activities for {child.display_name}</h2><p>Choose a few activities, read them, and approve the ones that fit. Existing family content and customized routines are preserved.</p></div>
    <ErrorBox message={action.error || library.error || checklist.error} />
    {notice && <p role="status" className="notice">{notice}</p>}
    <div className="row">{checklist.data?.items.map(item => <span className="pill" key={item.id}>{item.ready ? "✓ Ready" : "To prepare"}: {item.title}</span>)}</div>
    {library.loading ? <Loading /> : !preview ? <>
      <div className="field"><label htmlFor={`pack-${child.id}`}>Activity collection</label><select id={`pack-${child.id}`} value={packId} onChange={event => { setPackId(event.target.value); setSelected([]); setRoutineTaskIds([]); setNotice(""); }}>{library.data?.packs.map(item => <option key={item.id} value={item.id}>{item.phase === 1 ? "Reading, soccer and routines" : "Social practice and building"}</option>)}</select></div>
      {!!availableCategories.length && <div className="field"><label htmlFor={`starter-category-${child.id}`}>Activity category</label><select id={`starter-category-${child.id}`} value={category} onChange={event => setSelectedCategory(event.target.value as Category)}>{availableCategories.map(key => <option key={key} value={key}>{categories[key].label}</option>)}</select></div>}
      {category === "reading" && <div className="field"><label htmlFor={`grade-${child.id}`}>Show reading grade</label><select id={`grade-${child.id}`} value={grade} onChange={event => setGrade(event.target.value)}>{grades.map(value => <option key={value}>{value}</option>)}</select><small>Grade and challenge are separate. Review content age and accessibility before choosing.</small></div>}
      <div className="starter-resources">{shown?.map(resource => <details className="subtle-card" key={resource.id}><summary>{resource.title} · {humanize(resource.kind)}</summary><ResourceDetails resource={resource}/><label className="check"><input type="checkbox" checked={selected.includes(resource.id)} onChange={() => setSelected(toggle(selected, resource.id))}/>Include {resource.title}</label></details>)}</div>
      {child.modules.routines !== false && pack?.routines.map(template => {
        const tasks = template.payload.tasks;
        const allSelected = tasks.every(task => routineTaskIds.includes(task.id));
        return <fieldset className="subtle-card stack" key={template.id}>
          <legend>{template.title} routine</legend>
          <label className="check"><input type="checkbox" checked={allSelected} onChange={() => setRoutineTaskIds(current => {
            const taskIds = tasks.map(task => task.id);
            return allSelected ? current.filter(id => !taskIds.includes(id)) : [...new Set([...current, ...taskIds])];
          })}/>Select all {template.title.toLowerCase()} tasks</label>
          {tasks.map(task => <label className="check" key={task.id}><input type="checkbox" checked={routineTaskIds.includes(task.id)} onChange={() => setRoutineTaskIds(current => toggle(current, task.id))}/>{task.title}</label>)}
        </fieldset>;
      })}
      <button className="btn" disabled={action.busy || (!selected.length && !routineTaskIds.length)} onClick={async () => { const result = await action.run(() => api<Preview>("/caregiver/starter-packs/preview", { method: "POST", body: JSON.stringify(body) })); if(result) {setPreview(result); setReviewed([]); setRequestKey(crypto.randomUUID()); setNotice("");} }}>Preview selected activities ({selected.length + routineTaskIds.length})</button>
    </> : <>
      <h3>Review the exact activities</h3><p>Associated strategies are included below. Nothing is added until you apply this selection.</p>
      {preview.resources.map(resource => <article className="subtle-card stack" key={resource.id}><h4>{resource.title}{resource.dependency ? " · included strategy" : ""}</h4><ResourceDetails resource={resource}/><small>{humanize(resource.action || "")}</small><label className="check"><input type="checkbox" checked={reviewed.includes(resource.id)} onChange={() => setReviewed(toggle(reviewed, resource.id))}/>I reviewed {resource.title}{resource.kind === "external_resource" ? " and checked its destination" : ""}</label></article>)}
      {preview.routines.map(template => <article key={template.id}><h4>{template.title}</h4><ul>{template.payload.tasks.map(task => <li key={task.id}>{task.title} · {task.reminder_time} · {task.points} points · weekdays {task.weekdays.map(day => ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][day]).join(", ")}</li>)}</ul></article>)}
      {preview.skipped.map(item => <p key={item.id}>{item.reason}</p>)}
      <div className="row"><button className="btn" disabled={action.busy || reviewed.length !== preview.resources.length || !requestKey || (!preview.resources.length && !preview.routines.length)} onClick={async () => { const result = await action.run(() => api<{created:string[];reused:string[];drafts:string[];routines:string[]}>("/caregiver/starter-packs/apply", { method:"POST", body:JSON.stringify({...body,preview_hash:preview.preview_hash,reviewed_resource_ids:reviewed,request_key:requestKey}) })); if(result) { setNotice(`${result.created.length} activities approved, ${result.routines.length} routines ready, ${result.reused.length} existing activities preserved. ${result.drafts.length ? `${result.drafts.length} video candidates await playback review in Videos.` : ""}`); setPreview(null); setSelected([]); setRoutineTaskIds([]); setReviewed([]); checklist.refresh(); onApplied?.();} }}>Apply reviewed selection</button><button className="btn secondary" disabled={action.busy} onClick={() => {setPreview(null);setReviewed([]);}}>Change selection</button></div>
    </>}
  </section>;
}
