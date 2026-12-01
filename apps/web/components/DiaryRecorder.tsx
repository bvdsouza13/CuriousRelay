"use client";
import { usePrivateDraft } from "@/lib/draft-navigation";
import JournalPhotos from "./JournalPhotos";
import JournalWeek from "./JournalWeek";
import { useFeature } from "@/lib/features";
import { useEffect, useRef, useState } from "react";
import { ApiError, api, errorMessage } from "@curious-relay/api-client";
import { Mic, Save, Square, Trash2 } from "lucide-react";
import type { Draft, Job, Journal, JournalEntry } from "@/lib/types";
import {
  Empty,
  ErrorBox,
  Loading,
  PageHeading,
  Status,
  formatDate,
  useResource,
} from "./ui";

type GuidedDay = {id: string; local_date: string; sections: {prompt_id: string; prompt_text: string; draft: Draft; entry: JournalEntry | null}[]};

export default function DiaryRecorder() {
  const guidedEnabled = useFeature("guided_journal");
  const journal = useResource<Journal>("/journal");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [prompt, setPrompt] = useState("");
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [audio, setAudio] = useState<{ blob: Blob; url: string } | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [recognized, setRecognized] = useState("");
  const [latest, setLatest] = useState<Draft | null>(null);
  const [guided, setGuided] = useState<GuidedDay | null>(null);
  const [weekRevision, setWeekRevision] = useState(0);
  usePrivateDraft(
    text !== (draft?.text || "") || !!audio || recording || !!recognized,
  );
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const alive = useRef(true);
  const generation = useRef(0);
  const audioUrl = useRef<string | null>(null);
  const stopTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const interval = useRef<ReturnType<typeof setInterval> | null>(null);
  const abort = useRef<AbortController | null>(null);
  const jobId = job?.id;
  const jobStatus = job?.status;
  const release = () => {
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    if (stopTimer.current) clearTimeout(stopTimer.current);
    if (interval.current) clearInterval(interval.current);
  };
  useEffect(() => {
    alive.current = true;
    const pageHide = () => {
      if (recorder.current?.state === "recording") recorder.current.stop();
      release();
    };
    window.addEventListener("pagehide", pageHide);
    return () => {
      alive.current = false;
      abort.current?.abort();
      if (recorder.current) {
        recorder.current.onstop = null;
        if (recorder.current.state === "recording") recorder.current.stop();
      }
      release();
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
      window.removeEventListener("pagehide", pageHide);
    };
  }, []);
  useEffect(() => {
    if (!jobId || !jobStatus || !["queued", "processing"].includes(jobStatus))
      return;
    let live = true;
    const controller = new AbortController();
    const timer = setInterval(async () => {
      try {
        const value = await api<Job>(`/jobs/${jobId}`, {
          signal: controller.signal,
        });
        if (!live) return;
        setJob(value);
        if (value.status === "review_ready") {
          setRecognized(value.text ?? "");
          if (!value.text?.trim())
            setNotice(
              "No clear speech was found. Your typed words are still here.",
            );
        }
        if (value.status === "failed")
          setError(
            value.error ||
              "Transcription did not finish. You can keep typing or try another recording.",
          );
      } catch (err) {
        if (live && !(err instanceof DOMException && err.name === "AbortError"))
          setError(errorMessage(err));
      }
    }, 1800);
    return () => {
      live = false;
      clearInterval(timer);
      controller.abort();
    };
  }, [jobId, jobStatus]);
  const handleError = async (err: unknown) => {
    setError(errorMessage(err));
    if (err instanceof ApiError && err.status === 409 && draft) {
      try {
        const current = await api<Draft>(`/journal/drafts/${draft.id}`);
        if (alive.current) {
          if (current.status !== "editing") {
            setDraft(null);
            setError(null);
            setNotice(
              current.status === "saved"
                ? "This draft has already been saved. Your current writing is kept in the editor; check your saved entries before starting a new one."
                : "This draft was closed elsewhere. Your current writing is kept in the editor and can be saved as a new entry.",
            );
            journal.refresh();
          } else setLatest(current);
        }
      } catch {}
    }
  };
  const persist = async () => {
    const value = draft
      ? await api<Draft>(`/journal/drafts/${draft.id}`, {
          method: "PATCH",
          body: JSON.stringify({ revision: draft.revision, text }),
        })
      : await api<Draft>("/journal/drafts", {
          method: "POST",
          body: JSON.stringify({
            prompt_id: prompt || journal.data?.prompts[0]?.id || null,
            text,
          }),
        });
    if (alive.current) setDraft(value);
    return value;
  };
  const openSection = (section: GuidedDay["sections"][number]) => {
    setDraft(section.draft);
    setPrompt(section.prompt_id);
    setText(section.draft.text);
    setJob(section.draft.latest_job || null);
    setRecognized(section.draft.latest_job?.status === "review_ready" ? section.draft.latest_job.text || "" : "");
    setAudio(null);
    setLatest(null);
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    audioUrl.current = null;
  };
  const refreshGuided = async () => {
    const day = await api<GuidedDay>("/journal/day/start", {method:"POST", body:"{}"});
    if (!alive.current) return;
    setGuided(day);
    const next = day.sections.find(section => section.draft.status === "editing");
    if (next) openSection(next);
    else { setDraft(null); setText(""); setNotice("Your day is ready to review. You can leave any prompt skipped."); }
  };
  const startRecording = async () => {
    setError(null);
    setNotice("");
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError(
        "Recording is not supported here. Open this app in a secure, up-to-date browser, or keep typing.",
      );
      return;
    }
    setBusy(true);
    const token = ++generation.current;
    try {
      await persist();
      if (!alive.current || token !== generation.current) return;
      const acquired = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });
      if (!alive.current || token !== generation.current) {
        acquired.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = acquired;
      const mime = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/webm",
        "audio/ogg;codecs=opus",
      ].find((value) => MediaRecorder.isTypeSupported(value));
      const capture = new MediaRecorder(
        acquired,
        mime ? { mimeType: mime } : undefined,
      );
      recorder.current = capture;
      const chunks: Blob[] = [];
      let bytes = 0;
      capture.ondataavailable = (event) => {
        if (event.data.size) {
          chunks.push(event.data);
          bytes += event.data.size;
          if (bytes > 15 * 1024 * 1024 && capture.state === "recording")
            capture.stop();
        }
      };
      capture.onerror = () => {
        release();
        if (alive.current) {
          setRecording(false);
          setError(
            "The microphone stopped unexpectedly. Your typed words are safe.",
          );
        }
      };
      capture.onstop = () => {
        release();
        if (!alive.current || token !== generation.current) return;
        setRecording(false);
        const blob = new Blob(chunks, {
          type: capture.mimeType || mime || "audio/webm",
        });
        if (!blob.size || blob.size > 15 * 1024 * 1024) {
          setError(
            "This recording was empty or too large. Please try a shorter recording.",
          );
          return;
        }
        if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
        const url = URL.createObjectURL(blob);
        audioUrl.current = url;
        setAudio({ blob, url });
      };
      capture.start(1000);
      setRecording(true);
      setSeconds(0);
      setAudio(null);
      setRecognized("");
      setJob(null);
      interval.current = setInterval(
        () => setSeconds((value) => value + 1),
        1000,
      );
      stopTimer.current = setTimeout(() => {
        if (capture.state === "recording") capture.stop();
      }, 120000);
    } catch (err) {
      release();
      if (alive.current)
        await handleError(
          err instanceof DOMException && err.name === "NotAllowedError"
            ? new Error(
                "Microphone access was not allowed. You can continue typing, or allow the microphone in browser settings.",
              )
            : err,
        );
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const transcribe = async () => {
    if (!audio) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await persist();
      if (!alive.current) return;
      const data = new FormData();
      const extension = audio.blob.type.includes("mp4")
        ? "m4a"
        : audio.blob.type.includes("ogg")
          ? "ogg"
          : "webm";
      data.append("file", audio.blob, `diary.${extension}`);
      data.append("revision", String(saved.revision));
      abort.current = new AbortController();
      const value = await api<{
        job_id: string;
        status: Job["status"];
        revision: number;
      }>(`/journal/drafts/${saved.id}/recordings`, {
        method: "POST",
        body: data,
        signal: abort.current.signal,
      });
      if (alive.current) {
        setDraft((current) =>
          current?.id === saved.id && current.revision === saved.revision
            ? { ...current, revision: value.revision }
            : current,
        );
        setJob({ id: value.job_id, status: value.status });
        setNotice(
          "Your recording is being turned into words. You can keep writing while it works.",
        );
      }
    } catch (err) {
      if (alive.current) await handleError(err);
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const saved = await persist();
      if (!alive.current) return;
      await api<JournalEntry>(`/journal/drafts/${saved.id}/save`, {
        method: "POST",
        body: JSON.stringify({ revision: saved.revision, text }),
      });
      if (alive.current) {
        setNotice("Your journal entry is saved.");
        setDraft(null);
        setText("");
        setRecognized("");
        setJob(null);
        setAudio(null);
        if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
        audioUrl.current = null;
        journal.refresh();
        setWeekRevision(value => value + 1);
        if (guided) await refreshGuided();
      }
    } catch (err) {
      if (alive.current) await handleError(err);
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const cancelJob = async () => {
    if (!job) return;
    setBusy(true);
    try {
      await api(`/jobs/${job.id}/cancel`, { method: "POST", body: "{}" });
      setJob(null);
      setRecognized("");
      setNotice("Transcription canceled. Your writing is still here.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const pending = !!job && ["queued", "processing"].includes(job.status);
  const voice = journal.data?.transcription;
  return (
    <>
      <PageHeading
        eyebrow="My Space / My Journal"
        title="A little space for your thoughts."
      >
        Write what matters to you. You can skip a question or come back another
        time.
      </PageHeading>
      <ErrorBox message={journal.error || error} />
      {journal.loading ? (
        <Loading />
      ) : (
        <div className="stack">
          <div className="notice info">
            {journal.data?.caregiver_visibility ||
              "Caregivers with journal permission can read your saved entries and see attached photos."}
          </div>
          {notice && <Status>{notice}</Status>}
          {guidedEnabled && <section className="panel stack" aria-label="Guided journal">
            {guided ? <>
              <h2>My day, one thought at a time</h2>
              <p>{guided.local_date} · Write, speak, or skip. Each thought is saved only when you choose Save entry.</p>
              <div className="stack" aria-label="Guided journal sections">
                {guided.sections.map((section, index) => <div className="subtle-card" key={section.draft.id}>
                  <strong>{index + 1}. {section.prompt_text}</strong>
                  <p>{section.entry ? "Saved" : section.draft.status === "discarded" ? "Skipped" : "Not saved yet"}</p>
                  {section.entry ? <p>{section.entry.text}</p> : section.draft.status === "editing" && <button className="btn secondary" disabled={busy || recording || pending || !!recognized || !!audio || text !== (draft?.text || "")} onClick={() => openSection(section)}>Write this thought</button>}
                </div>)}
              </div>
              <div className="row">
                <button className="btn secondary" disabled={busy || recording || pending || !!recognized || !!audio || !!text.trim() || !draft} onClick={async () => {
                  if (!draft) return;
                  setBusy(true);
                  try {
                    await api(`/journal/drafts/${draft.id}/discard`, {method:"POST",body:"{}"});
                    await refreshGuided(); journal.refresh();
                  } catch (err) {if(alive.current) setError(errorMessage(err));}
                  finally {if(alive.current) setBusy(false);}
                }}>Skip this thought</button>
                <button className="btn ghost" disabled={busy || recording || pending || !!recognized || !!audio || text !== (draft?.text || "")} onClick={() => { setGuided(null); setDraft(null); setText(""); }}>Return to free writing</button>
              </div>
            </> : <><h2>A little guidance for today?</h2><p>Try the daily prompts together, or keep writing freely below.</p>
              <button className="btn secondary" disabled={busy || recording || pending || !!recognized || !!audio || text !== (draft?.text || "")} onClick={async () => {
                setBusy(true); setError(null);
                try { await refreshGuided(); } catch (err) { if(alive.current) setError(errorMessage(err)); }
                finally { if(alive.current) setBusy(false); }
              }}>Guide me through my day</button></>}
          </section>}
          {latest && (
            <div className="recognition-review stack">
              <h3>A newer draft is available</h3>
              <p>
                Your current writing has been kept in the editor. Another update
                changed this draft, so it has not been overwritten.
              </p>
              <p style={{ whiteSpace: "pre-wrap" }}>{latest.text}</p>
              <div className="row">
                <button
                  className="btn secondary"
                  onClick={() => {
                    setDraft(latest);
                    setText(latest.text);
                    setLatest(null);
                    setError(null);
                  }}
                >
                  Use saved draft
                </button>
                <button
                  className="btn secondary"
                  onClick={() => {
                    setDraft(latest);
                    setLatest(null);
                    setError(null);
                    setNotice(
                      "Your current text is kept. Choose Save entry when you are ready to replace the saved draft.",
                    );
                  }}
                >
                  Keep my current writing
                </button>
              </div>
            </div>
          )}
          {!guided && !draft && journal.data?.drafts?.length ? (
            <div className="panel stack">
              <h3>Pick up an unfinished entry</h3>
              {journal.data.drafts.map((item) => (
                <button
                  className="btn secondary"
                  key={item.id}
                  onClick={() => {
                    setDraft(item);
                    setText(item.text);
                    setPrompt(item.prompt_id || "");
                    setJob(item.latest_job || null);
                    setRecognized(
                      item.latest_job?.status === "review_ready"
                        ? item.latest_job.text || ""
                        : "",
                    );
                    setNotice(
                      "Draft opened. Review your words before saving an entry.",
                    );
                  }}
                >
                  Continue draft · {item.text.slice(0, 60) || "Voice recording"}
                </button>
              ))}
            </div>
          ) : null}
          <section className="panel stack">
            <div className="field">
              <label htmlFor="journal-prompt">A starting thought</label>
              <select
                id="journal-prompt"
                value={prompt || journal.data?.prompts[0]?.id || ""}
                disabled={!!draft}
                onChange={(e) => setPrompt(e.target.value)}
              >
                {journal.data?.prompts.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.text}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="journal-text">Your words</label>
              <textarea
                id="journal-text"
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={7}
                placeholder="Today, I…"
              />
              <small>
                Nothing becomes a saved journal entry until you choose “Save
                entry.”
              </small>
            </div>
            <div className="recorder stack">
              <div className="row spread">
                <div className="row">
                  <Mic size={22} />
                  <h3>Say it in your own words</h3>
                </div>
                {recording && (
                  <span className="row" role="status">
                    <span className="recording-dot" />
                    Recording · {seconds}s / 120s
                  </span>
                )}
              </div>
              <p className="muted">
                {voice?.enabled && voice.available
                  ? "Your recording is processed by the configured local speech service. Read and correct the words before adding them. Temporary audio is removed according to your family’s retention settings."
                  : voice?.reason ||
                    "Voice recording has not been enabled by your caregiver. Typing is always available."}
              </p>
              <div className="row">
                {recording ? (
                  <button
                    className="btn orange"
                    onClick={() => {
                      if (recorder.current?.state === "recording")
                        recorder.current.stop();
                    }}
                  >
                    <Square size={16} />
                    Stop recording
                  </button>
                ) : (
                  <button
                    className="btn secondary"
                    disabled={
                      !voice?.enabled || !voice.available || busy || pending
                    }
                    onClick={startRecording}
                  >
                    <Mic size={18} />
                    {audio ? "Record again" : "Record my words"}
                  </button>
                )}
                {audio &&
                  !recording &&
                  !pending &&
                  job?.status !== "review_ready" && (
                    <button
                      className="btn"
                      disabled={busy}
                      onClick={transcribe}
                    >
                      Turn recording into text
                    </button>
                  )}
                {pending && (
                  <button
                    className="btn secondary"
                    disabled={busy}
                    onClick={cancelJob}
                  >
                    Cancel transcription
                  </button>
                )}
              </div>
              {audio && !recording && (
                <audio
                  controls
                  src={audio.url}
                  aria-label="Review your diary recording"
                />
              )}
              {pending && (
                <p role="status">
                  {job?.status === "queued"
                    ? "Waiting for the speech worker…"
                    : "Listening to your recording…"}
                </p>
              )}
            </div>
            {job?.status === "review_ready" && (
              <div className="recognition-review stack">
                <h3>Check what the microphone heard</h3>
                <p>
                  The words below are a preview. Correct anything that does not
                  sound like you.
                </p>
                <div className="field">
                  <label htmlFor="recognized-text">Recording preview</label>
                  <textarea
                    id="recognized-text"
                    value={recognized}
                    onChange={(e) => setRecognized(e.target.value)}
                    rows={5}
                  />
                </div>
                <div className="row">
                  <button
                    className="btn"
                    disabled={!recognized.trim()}
                    onClick={() => {
                      setText((value) =>
                        [value, recognized].filter(Boolean).join("\n\n"),
                      );
                      setRecognized("");
                      setJob(null);
                      setNotice(
                        "Recording words added. Review the complete entry before saving.",
                      );
                    }}
                  >
                    Add to my writing
                  </button>
                  <button
                    className="btn secondary"
                    disabled={!recognized.trim()}
                    onClick={() => {
                      setText(recognized);
                      setRecognized("");
                      setJob(null);
                      setNotice(
                        "Recording words now fill the editor. Review them before saving.",
                      );
                    }}
                  >
                    Replace my writing
                  </button>
                  <button className="btn ghost" onClick={cancelJob}>
                    Discard preview
                  </button>
                </div>
              </div>
            )}
            <div className="row">
              <button
                className="btn"
                disabled={
                  busy || recording || pending || !text.trim() || !!latest
                }
                onClick={save}
              >
                <Save size={18} />
                {busy ? "Working…" : "Save entry"}
              </button>
              <button
                className="btn secondary"
                disabled={busy || recording || !!latest}
                onClick={async () => {
                  setBusy(true);
                  setError(null);
                  try {
                    await persist();
                    setNotice(
                      "Draft kept. It is not a saved journal entry yet.",
                    );
                    if (guided) await refreshGuided();
                    journal.refresh();
                  } catch (err) {
                    await handleError(err);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Keep as a draft
              </button>
              {draft && (
                <button
                  className="btn ghost"
                  disabled={busy || recording}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      if (pending) await cancelJob();
                      await api(`/journal/drafts/${draft.id}/discard`, {
                        method: "POST",
                        body: "{}",
                      });
                      setDraft(null);
                      setText("");
                      setRecognized("");
                      setJob(null);
                      setAudio(null);
                      if (audioUrl.current)
                        URL.revokeObjectURL(audioUrl.current);
                      audioUrl.current = null;
                      setNotice("Draft discarded.");
                      journal.refresh();
                    } catch (err) {
                      setError(errorMessage(err));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <Trash2 size={17} />
                  Discard draft
                </button>
              )}
            </div>
          </section>
          {guidedEnabled && <JournalWeek key={weekRevision} />}
          <section className="panel">
            <div className="section-heading">
              <h2>Your saved entries</h2>
              <span className="pill">Your words, your pace</span>
            </div>
            {journal.data?.entries.length ? (
              journal.data.entries.map((entry) => (
                <article className="entry" key={entry.id}>
                  <time dateTime={entry.created_at}>
                    {formatDate(entry.created_at)}
                  </time>
                  <p>{entry.text}</p>
                  {guidedEnabled && <button className="btn ghost" disabled={busy} onClick={async () => {
                    setBusy(true); setError(null);
                    try {
                      await api("/journal/highlights", {method:"POST",body:JSON.stringify({entry_id:entry.id})});
                      if(alive.current) {setWeekRevision(value => value+1); setNotice("Added to your selected weekly highlights.");}
                    } catch(err) {if(alive.current) setError(errorMessage(err));}
                    finally {if(alive.current) setBusy(false);}
                  }}>Choose as a weekly highlight</button>}
                  <JournalPhotos entryId={entry.id} />
                </article>
              ))
            ) : (
              <Empty title="Your journal starts with you">
                When you save an entry, it will be here to look back on.
              </Empty>
            )}
          </section>
        </div>
      )}
    </>
  );
}
