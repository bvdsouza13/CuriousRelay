"""Authenticated coach evidence and separate developer controls. No arbitrary prompt endpoint."""

from contextlib import nullcontext
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import child
from .auth import require_module, require_permission, require_principal
from .coaches.schemas import Drill, SoccerConstraints
from .coaches.soccer import select_drills
from .db import get_db
from .integrations.canonical import (
    allowed_rows,
    canonical_loader,
    has_indexing_grant,
    instructional_rows,
    project_all,
    projection,
)
from .integrations.config import IntegrationSettings
from .integrations.demo import make_demo_service
from .integrations.explanations import prepare_response
from .integrations.runtime import live_components
from .integrations.types import IntegrationError, PayloadPolicy, RetrievalRequest, Scope
from .integrations.workflows import build_coach_workflow, open_postgres_checkpointer
from .jobs import postgres_dsn
from .models.application import ContentVersion, Item, Job, Outbox, now, uid
from .models.identity import AccessToken

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Developer = Annotated[object, Depends(require_permission("evaluation:run", recent=True))]
Publisher = Annotated[object, Depends(require_permission("catalog:publish_shared", recent=True))]


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["live", "demo"] = "live"
    target_skill: str
    activity_ids: list[str] = Field(default_factory=list, max_length=50)
    soccer: SoccerConstraints | None = None
    audience_age: int = Field(default=8, ge=5, le=18)
    reading_challenge: int = Field(default=1, ge=1, le=5)
    topic: str | None = None


@router.get("/integrations/status")
def integration_status(p=Depends(require_principal)):
    return IntegrationSettings().availability() | {"explicit_demo_available": p.demo}


@router.post("/coaches/{domain}/evidence")
def evidence(
    domain: Literal["soccer", "reading"],
    data: EvidenceInput,
    request: Request,
    db: DB,
    p=Depends(require_principal),
):
    require_module(domain)(p, db)
    child(db, p)
    if data.mode == "demo" and not p.demo:
        raise HTTPException(
            403, "Demonstration retrieval is available only in isolated demonstration storage."
        )
    from .integrations.destinations import active_destination, destination_config

    try:
        config = destination_config(IntegrationSettings(), active_destination(db, p.household_id))
    except ValueError:
        raise HTTPException(503, "Active embedding destination is not configured.") from None
    if data.mode == "live" and (not config.availability()["configured"] or not config.generation_model):
        raise HTTPException(
            503, "Live graph, vector and generation services are not configured. No demo was substituted."
        )
    rows = allowed_rows(db, p, domain)
    if data.activity_ids:
        rows = [r for r in rows if r.canonical_id in data.activity_ids]
    if domain == "soccer":
        if data.soccer is None or data.soccer.target_skill != data.target_skill:
            raise HTTPException(422, "Soccer requires matching typed skill and practice constraints.")
        result = select_drills(
            data.soccer,
            [Drill.model_validate(r.payload | {"review_status": r.status}) for r in rows],
            demo=data.mode == "demo",
        )
        eligible_ids = {d.id for d in result.eligible}
    else:
        skills = {"recall", "sequencing", "main_idea", "inference", "cause_effect", "summarizing"}
        if data.target_skill not in skills:
            raise HTTPException(422, "Choose a supported reading skill.")
        eligible_ids = {
            r.canonical_id
            for r in rows
            if r.payload["age_min"] <= data.audience_age <= r.payload["age_max"]
            and r.payload["challenge"] <= data.reading_challenge
            and (not data.topic or data.topic in r.payload["interests"])
            and any(
                q["skill"] == data.target_skill and q["passage_version_id"] == r.version
                for q in r.payload.get("questions", [])
            )
        }
    rows = [r for r in rows if r.canonical_id in eligible_ids]
    work = Item(
        household_id=p.household_id,
        child_id=p.child_id,
        kind="coach_workflow",
        title="Coach evidence",
        status="processing",
        payload={
            "domain": domain,
            "mode": data.mode,
            "version_ids": [r.id for r in rows],
            "expires_at": (now() + timedelta(days=7)).isoformat(),
        },
    )
    db.add(work)
    db.flush()
    reservation_id = None
    if data.mode == "live":
        from .catalog_operations import reserve_evidence_usage

        reservation_id = reserve_evidence_usage(db, p, work.id)
    db.commit()
    response = {"mode": data.mode, "sources": [], "status": "no_evidence", "statements": []}

    def authorize(state):
        db.expire_all()
        token = db.scalar(select(AccessToken).where(AccessToken.id == request.state.auth_session_id))
        if (
            token is None
            or token.household_id != p.household_id
            or token.role != p.role
            or token.child_id != p.child_id
            or token.created_at + timedelta(seconds=request.app.state.settings.session_lifetime_seconds)
            <= now()
        ):
            raise HTTPException(401, "Your session changed during this request.")
        require_module(domain)(p, db)

    def demo_loader(candidate, scope):
        current = next(
            (
                r
                for r in allowed_rows(db, p, domain)
                if r.canonical_id == candidate.activity_id and r.version == candidate.activity_version_id
            ),
            None,
        )
        if current is None:
            return None
        value = demo.graph.corpus.get(candidate.chunk_id)
        if value is None:
            return None
        # Canonical text, never derived-store text, is returned to the learner.
        safe = projection(current)[0]
        return value.model_copy(
            update={
                "text": safe.text,
                "approved": current.status == "approved",
                "url": f"/api/sources/{current.id}",
            }
        )

    demo = make_demo_service() if data.mode == "demo" else None
    if demo:
        demo.canonical_loader = demo_loader
    context = nullcontext((demo, None)) if demo else live_components(config, canonical_loader(db, p))
    succeeded = False
    try:
        with context as (service, generator):
            if reservation_id:
                from .catalog_operations import charge_evidence_characters

                def charge(characters):
                    with (
                        request.app.state.session_factory(info={"household_id": p.household_id}) as quota_db,
                        quota_db.begin(),
                    ):
                        charge_evidence_characters(quota_db, p.household_id, reservation_id, characters)

                original_embedder, original_generator = service.embedder, generator

                class BudgetedEmbedding:
                    space_id = original_embedder.space_id
                    dimensions = original_embedder.dimensions

                    def embed(self, texts, policy):
                        charge(sum(len(value) for value in texts))
                        return original_embedder.embed(texts, policy)

                class BudgetedGeneration:
                    def generate(self, prompt, policy):
                        charge(len(prompt))
                        return original_generator.generate(prompt, policy)

                service.embedder = BudgetedEmbedding()
                generator = BudgetedGeneration() if original_generator is not None else None
            typed = RetrievalRequest(
                scope=Scope(
                    domain=domain,
                    visibility="shared",
                    household_id=p.household_id,
                    child_id=p.child_id,
                    embedding_space=service.embedder.space_id,
                ),
                target_skill=data.target_skill,
                # No learner text, name, age, diary, response or conversation is sent to a provider.
                query=data.target_skill.replace("_", " ") + " " + " ".join(r.title for r in rows[:3]),
                eligible_activity_ids=sorted(eligible_ids),
                policy=PayloadPolicy(
                    data_classes={"public_catalog"},
                    external_enabled=data.mode == "live",
                    purpose="catalog_query",
                ),
            )

            def present(bundle):
                authorize({"request_id": work.id})
                response.update(prepare_response(service, typed, bundle, provider=generator))
                if data.mode == "live":
                    private_request = typed.model_copy(
                        update={
                            "scope": typed.scope.model_copy(update={"visibility": "household"}),
                            "policy": PayloadPolicy(
                                data_classes={"instructional_resource"},
                                instructional_only=True,
                                external_enabled=True,
                                purpose="catalog_query",
                            ),
                        }
                    )
                    # Reviewed curriculum has its own namespace and current canonical grants.
                    private_bundle = service.retrieve(private_request)
                    private_response = prepare_response(
                        service, private_request, private_bundle, provider=generator
                    )
                    response["sources"].extend(private_response["sources"])
                    response["statements"].extend(private_response["statements"])
                    response["status"] = "ready" if response["sources"] else "no_evidence"
                authorize({"request_id": work.id})
                work.status = "complete"
                db.commit()
                return work.id

            with open_postgres_checkpointer(
                postgres_dsn(request.app.state.settings), household_id=p.household_id
            ) as saver:
                graph = build_coach_workflow(
                    service, authorize, lambda state: typed, present, checkpointer=saver
                )
                graph.invoke(
                    {"request_id": work.id}, {"configurable": {"thread_id": work.id}, "recursion_limit": 12}
                )
            succeeded = True
    except (IntegrationError, ValueError):
        work.status = "failed"
        db.commit()
        raise HTTPException(
            503, "Evidence processing could not finish. Ordinary lessons remain available."
        ) from None
    finally:
        if reservation_id:
            from .catalog_operations import finish_evidence_usage

            with (
                request.app.state.session_factory(info={"household_id": p.household_id}) as quota_db,
                quota_db.begin(),
            ):
                finish_evidence_usage(quota_db, p.household_id, reservation_id, succeeded)
    return response


@router.get("/sources/{id}")
def source_view(id: str, db: DB, p=Depends(require_principal)):
    row = db.get(ContentVersion, id)
    if (
        row is None
        or row.household_id != p.household_id
        or row.kind not in {"drill", "passage", "source", "discovery", "video"}
    ):
        raise HTTPException(404, "Source unavailable.")
    domain = (
        ("soccer" if row.kind == "drill" else "reading")
        if row.kind in {"drill", "passage"}
        else row.payload.get("domain")
    )
    if domain not in {"soccer", "reading"}:
        raise HTTPException(404, "Source coach is unavailable.")
    require_module(domain)(p, db)
    if not any(r.id == row.id for r in allowed_rows(db, p, domain) + instructional_rows(db, p, domain)):
        raise HTTPException(404, "This source version is unavailable.")
    try:
        evidence = project_all(row)[0]
    except (ValueError, KeyError):
        raise HTTPException(404, "Source is not available as approved instructional evidence.") from None
    return {
        "title": row.title,
        "text": "\n\n".join(item.text for item in evidence),
        "version": row.version,
        "demo": p.demo,
        "cues": [
            {"cue_ids": item.cue_ids, "start_ms": item.start_ms, "end_ms": item.end_ms, "text": item.text}
            for item in evidence
            if item.cue_ids
        ],
    }


class EnableIndexing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payload_hash: str
    acknowledge_public_catalog_processing: bool = False
    visibility: Literal["shared", "household"] = "shared"
    purpose: Literal["instructional_retrieval"] = "instructional_retrieval"
    acknowledge_instructional_only: bool = False


@router.post("/caregiver/integrations/catalog/{id}/enable")
def enable_indexing(
    id: str, data: EnableIndexing, db: DB, p=Depends(require_permission("content:approve", recent=True))
):
    row = db.scalar(
        select(ContentVersion)
        .where(ContentVersion.id == id, ContentVersion.household_id == p.household_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Content not found.")
    if (
        row.status != "approved"
        or row.payload_hash != data.payload_hash
        or not (data.acknowledge_public_catalog_processing or data.acknowledge_instructional_only)
    ):
        raise HTTPException(
            409, "Approve this exact version and explicitly acknowledge external catalog processing."
        )
    if row.kind in {"source", "discovery", "video"} and not row.payload.get("activity_ids"):
        raise HTTPException(
            422, "Associate at least one approved exact coach activity before enabling retrieval."
        )
    if data.visibility != row.payload.get("visibility", "shared"):
        raise HTTPException(422, "The approved content visibility cannot be widened by an indexing grant.")
    if data.visibility == "shared" and not p.platform_operator:
        raise HTTPException(403, "Shared publication permission is required.")
    try:
        projection(row)
    except ValueError:
        raise HTTPException(
            422, "Only original, nonprivate instructional drills and passages use this route."
        ) from None
    if not has_indexing_grant(db, row):
        db.add(
            Item(
                household_id=p.household_id,
                kind="catalog_indexing_grant",
                title="External catalog approval",
                status="approved",
                payload={
                    "content_version_id": row.id,
                    "payload_hash": row.payload_hash,
                    "external_enabled": True,
                    "visibility": data.visibility,
                    "purpose": data.purpose,
                    "authorized_by": p.caregiver_id,
                },
            )
        )
    row.indexing_status = "pending"
    db.add(
        Outbox(
            household_id=row.household_id,
            kind="catalog_index",
            resource_id=row.id,
            payload={"version": row.version},
        )
    )
    db.commit()
    return {
        "status": "pending",
        "note": "External processing also requires server configuration; no call ran here.",
    }


class DisableIndexing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payload_hash: str


@router.post("/caregiver/integrations/catalog/{id}/disable")
def disable_indexing(
    id: str, data: DisableIndexing, db: DB, p=Depends(require_permission("content:approve", recent=True))
):
    row = db.scalar(
        select(ContentVersion)
        .where(ContentVersion.id == id, ContentVersion.household_id == p.household_id)
        .with_for_update()
    )
    if row is None or row.kind not in {"drill", "passage", "source", "discovery", "video"}:
        raise HTTPException(404, "Catalog content not found.")
    if row.payload_hash != data.payload_hash:
        raise HTTPException(409, "This version changed. Review its current version before disabling.")
    grants = db.scalars(
        select(Item)
        .where(
            Item.household_id == p.household_id,
            Item.kind == "catalog_indexing_grant",
            Item.status == "approved",
        )
        .with_for_update()
    )
    for grant in grants:
        if grant.payload.get("content_version_id") == row.id:
            grant.status = "revoked"
    # Revoke canonical eligibility before asynchronous external cleanup. Late worker generations
    # cannot restore a ready status after this exact-version revocation.
    jobs = db.scalars(
        select(Job)
        .where(
            Job.resource_id == row.id,
            Job.kind == "catalog_index",
            Job.status.in_(["queued", "processing"]),
        )
        .with_for_update()
    )
    for job in jobs:
        job.status, job.generation, job.lease_until = "canceled", uid(), None
    row.indexing_status = "deletion_pending"
    if not db.scalar(
        select(Outbox.id)
        .where(Outbox.kind == "remove_index", Outbox.resource_id == row.id, Outbox.dispatched_at.is_(None))
        .limit(1)
    ):
        db.add(
            Outbox(
                household_id=row.household_id,
                kind="remove_index",
                resource_id=row.id,
                payload={"version": row.version},
            )
        )
    db.commit()
    return {
        "status": "deletion_pending",
        "note": "External retrieval is disabled now. Index deletion remains pending until verified.",
    }


@router.get("/caregiver/evaluation/status")
def evaluation_status(p: Developer):
    return {
        "available_modes": ["local_fixture", "live"],
        "live_quality_verified": False,
        "integration_status": IntegrationSettings().availability(),
        "note": "Local fixtures measure deterministic logic, not live model or retrieval quality.",
    }


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["local_fixture", "live"] = "local_fixture"
    acknowledge_external_calls: bool = False
    request_key: str = Field(default="evaluation", min_length=1, max_length=100)


@router.post("/caregiver/evaluation/run")
def evaluation_run(request: Request, db: DB, p: Developer, data: EvaluationInput = EvaluationInput()):
    if data.mode == "live":
        if not data.acknowledge_external_calls:
            raise HTTPException(422, "Live evaluation requires explicit acknowledgement of external calls.")
        from .catalog_operations import enqueue_work

        job = enqueue_work(
            db,
            p,
            "catalog_evaluation",
            {"mode": "live", "acknowledge_external_calls": True},
            data.request_key,
            auth_session_id=request.state.auth_session_id,
            request_units=42,
        )
        db.commit()
        return {
            "job_id": job.id,
            "status": job.status,
            "execution_mode": "explicit_live_requested",
            "live_quality_verified": False,
        }
    from evals.run import run_suite

    report = run_suite(request.app.state.settings.media_root / ".evaluations")
    return {
        "run_id": report["run_id"],
        "execution_mode": report["execution_mode"],
        "cases": len(report["results"]),
        "live_quality_verified": False,
    }


class UsageLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_requests_per_day: int = Field(ge=0, le=1000)
    import_requests_per_day: int = Field(ge=0, le=1000)
    characters_per_day: int = Field(ge=0, le=10000000)
    concurrent_jobs: int = Field(ge=1, le=10)


@router.get("/caregiver/integrations/usage")
def usage(db: DB, p=Depends(require_permission("settings:manage", recent=True))):
    from .catalog_operations import usage_state

    return usage_state(db, p.household_id)


@router.patch("/caregiver/integrations/usage")
def update_usage(data: UsageLimits, db: DB, p=Depends(require_permission("settings:manage", recent=True))):
    from .catalog_operations import quota_record, usage_state
    from .models.identity import Household

    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    row = quota_record(db, p.household_id)
    if row is None:
        row = Item(household_id=p.household_id, kind="ai_usage_limits", title="Household AI limits")
        db.add(row)
    row.payload = data.model_dump()
    db.commit()
    return usage_state(db, p.household_id)


class GenerationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_version_ids: list[str] = Field(min_length=1, max_length=3)
    domain: Literal["soccer", "reading"]
    instruction: Literal["select_instructional_excerpts"] = "select_instructional_excerpts"
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/caregiver/integrations/generation", status_code=202)
def generation(
    data: GenerationInput,
    request: Request,
    db: DB,
    p=Depends(require_permission("content:approve", recent=True)),
):
    from .catalog_operations import enqueue_work

    characters = 0
    for identifier in data.content_version_ids:
        row = db.get(ContentVersion, identifier)
        if not row or row.household_id != p.household_id or not has_indexing_grant(db, row):
            raise HTTPException(
                409, "Generation requires exact approved instructional versions with processing grants."
            )
        try:
            evidence = projection(row)[0]
            if evidence.domain != data.domain:
                raise ValueError("wrong coach")
            characters += len(evidence.text)
        except ValueError:
            raise HTTPException(
                422, "Only nonpersonal approved instructional text can be explained."
            ) from None
    job = enqueue_work(
        db,
        p,
        "catalog_generation",
        data.model_dump(exclude={"request_key"}),
        data.request_key,
        characters=characters,
        auth_session_id=request.state.auth_session_id,
    )
    db.commit()
    return {"job_id": job.id, "status": job.status}


@router.get("/caregiver/integrations/operations")
def operations(db: DB, p: Developer):
    rows = db.scalars(
        select(Job)
        .where(
            Job.household_id == p.household_id,
            Job.kind.in_(
                [
                    "source_import",
                    "catalog_generation",
                    "catalog_evaluation",
                    "catalog_index",
                    "catalog_remove",
                    "learner_projection",
                ]
            ),
        )
        .order_by(Job.created_at.desc())
        .limit(100)
    )
    return {
        "operations": [
            {
                "id": r.id,
                "kind": r.kind,
                "status": r.status,
                "attempts": r.attempts,
                "error": r.error,
                "result": r.result,
            }
            for r in rows
        ]
    }


@router.post("/caregiver/integrations/operations/{id}/cancel")
def cancel_catalog_work(id: str, db: DB, p: Developer):
    from .catalog_operations import WORK_KINDS, _locked

    job, resource = _locked(db, id)
    if not job or job.household_id != p.household_id or job.kind not in WORK_KINDS:
        raise HTTPException(404, "Instructional operation unavailable.")
    job.status, job.generation, job.lease_until, job.result = "canceled", uid(), None, {}
    if resource:
        resource.status = "canceled"
    db.commit()
    return {"status": "canceled"}


class DestinationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination: str = Field(min_length=1, max_length=100)
    reviewed_evaluation: bool = False
    reason: str = Field(default="", max_length=1000)


@router.get("/caregiver/integrations/destinations")
def destinations(db: DB, p: Developer):
    from .integrations.destinations import destination_status

    return destination_status(db, p.household_id)


@router.post("/caregiver/integrations/destinations/stage")
def destination_stage(data: DestinationInput, db: DB, p: Developer):
    from .integrations.destinations import stage_destination

    count = stage_destination(db, p.household_id, data.destination)
    db.commit()
    return {"status": "pending", "versions": count}


@router.post("/caregiver/integrations/destinations/{action}")
def destination_change(action: Literal["cutover", "rollback"], data: DestinationInput, db: DB, p: Developer):
    from .integrations.destinations import cutover_destination

    result = cutover_destination(
        db,
        p.household_id,
        data.destination,
        data.reviewed_evaluation,
        data.reason,
        rollback=action == "rollback",
    )
    db.commit()
    return result
