"""Reversible rollout switches; disabling a flow never erases its records."""

from fastapi import HTTPException, Request

NAMES = ("starter_setup", "video_library", "guided_journal", "social_practice", "supervisor")


def feature_values(settings):
    return {name: getattr(settings, name + "_enabled") for name in NAMES}


def require_feature(name):
    def enabled(request: Request):
        if not feature_values(request.app.state.settings)[name]:
            raise HTTPException(404, "This experience is currently unavailable.")

    return enabled
