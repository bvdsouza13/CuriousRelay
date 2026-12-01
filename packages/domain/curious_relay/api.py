from fastapi import APIRouter, Depends

from .api_agents import router as agents
from .api_catalog import router as catalog
from .api_coach_profiles import router as coach_profiles
from .api_coaches import router as coaches
from .api_evidence import router as evidence
from .api_experience_workflows import router as experience_workflows
from .api_family import router as family
from .api_integrations import router as integrations
from .api_journal import router as journal
from .api_journal_views import router as journal_views
from .api_lessons import router as lessons
from .api_lifecycle import router as lifecycle
from .api_memory import router as memory
from .api_money import router as money
from .api_next_activity import router as next_activity
from .api_parent_overview import router as parent_overview
from .api_social import router as social
from .api_starter_packs import router as starter_packs
from .api_supervisor import router as supervisor
from .api_supporting import router as supporting
from .api_video_resources import router as video_resources
from .features import require_feature

router = APIRouter()
for module_router in (
    agents,
    parent_overview,
    coaches,
    coach_profiles,
    family,
    journal,
    lessons,
    integrations,
    money,
    memory,
    next_activity,
    evidence,
    experience_workflows,
    supervisor,
    supporting,
    lifecycle,
    catalog,
):
    router.include_router(module_router)

for module_router, feature in (
    (starter_packs, "starter_setup"),
    (social, "social_practice"),
    (video_resources, "video_library"),
    (journal_views, "guided_journal"),
):
    router.include_router(module_router, dependencies=[Depends(require_feature(feature))])
