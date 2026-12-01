# Project: Curious Relay — Multi-Agent Family Learning Companion

## The one-liner

My agent helps **a parent** plan and run **their child's daily learning (reading, soccer practice, routines, journaling and social practice)** in **a private tablet web app**, replacing **the daily juggling of separate reading apps, YouTube searches, paper routine charts and sticker rewards, which takes evening planning time and leaves no single private record of progress**. It **gathers the child's approved activities, goals and routines and drafts a daily plan, routine suggestions or a social-story draft** on its own using **5 read-only tools**, hands off to the parent **before anything is saved or shown to the child (every plan, routine, story or library item)**, and I'll know it works when **a parent** can **go from a new account to their child starting a parent-approved first activity** in under **10 minutes**, with **8 out of 10 drafted daily plans approved without edits**.

## Description

Build a private, local-first family learning app that supports a child's day from parent setup to completed activities. Parents plan and approve; children read, practice, reflect and work towards goals in a focused space of their own.

The system should let a parent create a private family and add a child. The parent then reviews and activates age-appropriate starter content, which includes reading passages from Pre-K to grade 12, soccer drills and videos, routines, social stories and building projects. An agent plans the child's day, and the parent approves or rejects that plan before the child sees it. The child then gets one clear next step, with guided reading, a private journal, social-story practice, building projects and wishes linked to rewards. After each activity, the system keeps a structured record for the parent: what was completed, how much help was used, which practice needs confirming, and which reward requests or content are waiting for review.

This project shows how several specialized AI agents can work inside a real family workflow without taking control away from the parent. It does not use one general-purpose chatbot. Four bounded specialist agents (planner, curator, reading coach and soccer coach) prepare scoped, expiring proposals from approved sources only. Two LangGraph workflows (daily plan and social-story draft) pause for parent review using a durable `interrupt`, survive page reloads through PostgreSQL checkpoints, and check permissions and sources again before applying anything. Agents propose; deterministic services decide authentication, scoring, points, reward settlement, journal saves and deletion.

Learners can build this with Next.js, FastAPI, PostgreSQL and LangGraph, using deterministic local selection rules, with no cloud model key needed. Advanced learners can extend the system with an evaluated local GGUF model, local speech-to-text journaling (faster-whisper), Neo4j and Pinecone retrieval with exact-version grants, durable background workers, or a hosted multi-family deployment with row-level security.

## Best For

AI Engineers, full-stack developers, Solutions Architects, EdTech product managers, privacy and compliance teams, QA engineers, parents who build software, and students interested in human-in-the-loop agent design, safe handling of children's data, and local-first AI.

## Submission

Demo recording + project documentation

- **Demo recording:** [narrated walkthrough, 4 min 25 s](demo/curious-relay-walkthrough.mp4) ([WebM copy](demo/curious-relay-walkthrough.webm) for VS Code and browsers, [captions](demo/curious-relay-walkthrough.srt)). It is reproducible with `npm run demo:record`.
- **Project documentation:** [README](../README.md), [architecture](architecture.md), [data flow](data-flow.md), [demo guide](demo.md), [privacy](privacy.md), [delivery status](status.md) and [Phase 1–2 verification](verification/phase-1-2-2026-12-01.md).

## Difficulty

Advanced

## Agent design framework

![Curious Relay agent design framework: goal, surface, steps, tools, memory, hard limits, human review, failure handling and success measure](diagrams/agent-design-framework.png)

| Field | Curious Relay |
|---|---|
| **Agent goal** | Turns a parent's request, such as "help with reading after school", into a reviewed plan or suggestion for one child, built only from content the parent has already approved. |
| **Where do people use it?** | A private tablet web app (Next.js) that runs locally on the family's Mac. Parents use **Family plan → Caregiver workflows** and the Overview review inbox; children see the result on **Today**. |
| **What steps does it take, in order?** | 1. Check the parent's live session and permission for this child. 2. Collect eligible approved sources (at most 16 per tool). 3. Pick and order them, using local rules or an optional evaluated local model. 4. Validate the pick and fingerprint the exact sources. 5. Pause for parent review (LangGraph `interrupt`). 6. On approval, check permission and sources again, then save. |
| **What can it actually do?** | **Looks up (autonomous):** `read_routines`, `read_enabled_goals`, `read_approved_passages`, `read_approved_drills`, `read_approved_sources`. **Changes something (only after parent approval):** save a daily plan for Today, add a routine, create an unpublished social-story draft, create a library draft for separate publication review. |
| **What does it need to remember?** | Within a workflow, a scoped PostgreSQL record (goal text and preview snapshot) and a LangGraph checkpoint holding only IDs, hashes and status. Both expire after 24 hours and survive page reloads. Across sessions, it reads only canonical records: approved content, coach settings, parent-chosen interests and goals. It never builds memory from journals or answers. |
| **What should it never do?** | Never award points, settle rewards or touch money. Never publish content to a child or invent a source or action outside the supplied list. Never read journals, reading answers, finances or relationship cards. Never send child data to a cloud model or external trace. Never score, assess or diagnose a child. |
| **Human-in-the-loop** | The parent reviews after the plan is drafted and before any write. They can inspect the exact sources and workflow steps, edit the title or weekdays, then **Save** or **Reject**. Story drafts need a second, separate approval before a child can see them. Children never trigger agent actions. |
| **What happens when something breaks?** | If a tool finds nothing, the agent tries another permitted tool. If there is still nothing, it stops with "No eligible approved sources" and saves nothing. If sources change during review, apply is refused and the parent prepares a new proposal. If the local model errors or exceeds its 30-second deadline, the proposal is marked failed rather than guessed. The queue retries transient database errors up to 3 times, and the scheduler re-dispatches lost work. A failed apply can still be rejected. |
| **How do you know it worked?** | **Target:** a new parent reaches their child's first approved activity in under 10 minutes, and 8 out of 10 drafted daily plans are approved without edits. **Evidence so far:** the end-to-end signup → starter review → child → first reading flow passes in Chromium and WebKit, and the agent benchmark picked the expected source in 8 of 8 synthetic cases (median 1.12 ms, zero model calls). Approval rates with real families have not been measured yet. |

