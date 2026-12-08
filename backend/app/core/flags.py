"""Platform feature flags: parked features stay in the code, switched off for everyone.

    FEATURE_SHIPROCKET=true   # courier booking, labels, tracking sync
    FEATURE_AI_STUDIO=true    # FASHN try-on, AI image quotas and packs

Both default to off. While a flag is off:
- its API endpoints answer 403 FEATURE_DISABLED (route dependency `flag_required`);
- its scheduled jobs don't run (`enabled()` in the job);
- the plan catalogue, billing limits, packs, setup checklist and integrations
  list leave it out, and the console hides its menu items (GET /platform/flags).

A flag is not a plan feature: a plan may include Shiprocket, but nobody gets it
while the flag is off. The test suite forces every flag on (tests/conftest.py)
so the parked features' own tests keep running; tests/core/test_flags.py
checks the off state.
"""

from __future__ import annotations

from enum import Enum

from fastapi import Depends

from app.core.config import get_settings
from app.core.error_codes import CommonErrorCode
from app.core.exceptions import PermissionDeniedError


class PlatformFlag(str, Enum):
    SHIPROCKET = "shiprocket"
    AI_STUDIO = "ai_studio"


LABELS = {PlatformFlag.SHIPROCKET: "Shiprocket shipping", PlatformFlag.AI_STUDIO: "The AI studio"}

# Plan features (app.subscriptions.constants.Feature values) that a flag parks.
PARKED_FEATURES = {PlatformFlag.SHIPROCKET: "shiprocket", PlatformFlag.AI_STUDIO: "ai_studio"}
# Metered limits and packs that a flag parks.
PARKED_LIMITS = {PlatformFlag.AI_STUDIO: "ai_images"}
PARKED_PACK_KINDS = {PlatformFlag.AI_STUDIO: "ai_image"}


def enabled(flag: PlatformFlag) -> bool:
    settings = get_settings()
    return bool(getattr(settings, f"feature_{flag.value}", False))


def all_flags() -> dict[str, bool]:
    return {flag.value: enabled(flag) for flag in PlatformFlag}


def disabled_features() -> frozenset[str]:
    return frozenset(feature for flag, feature in PARKED_FEATURES.items() if not enabled(flag))


def disabled_limits() -> frozenset[str]:
    return frozenset(limit for flag, limit in PARKED_LIMITS.items() if not enabled(flag))


def disabled_pack_kinds() -> frozenset[str]:
    return frozenset(kind for flag, kind in PARKED_PACK_KINDS.items() if not enabled(flag))


def require_enabled(flag: PlatformFlag) -> None:
    if not enabled(flag):
        raise PermissionDeniedError(
            f"{LABELS[flag]} isn't available yet.",
            error_code=CommonErrorCode.FEATURE_DISABLED,
            details=[{"reason": "feature_disabled", "flag": flag.value}],
        )


def flag_required(flag: PlatformFlag):
    """A route dependency: 403 FEATURE_DISABLED while the flag is off."""

    async def gate() -> None:
        require_enabled(flag)

    gate.__name__ = f"flag_{flag.value}"
    return Depends(gate)


# ------------------------------------------------------------------ API

from fastapi import APIRouter  # noqa: E402

from app.core.responses import ApiResponse, ok  # noqa: E402

router = APIRouter(tags=["Platform"])


@router.get("/platform/flags", response_model=ApiResponse[dict[str, bool]], summary="Which parked platform features are on")
async def get_flags() -> ApiResponse[dict[str, bool]]:
    """Public and tenant-free: the console hides parked features with it. Not a secret."""
    return ok(all_flags(), message="Platform flags")
