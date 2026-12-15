"""Which code a running service was built from, for /health.

Railway sets RAILWAY_GIT_COMMIT_SHA on deploys it builds from GitHub. A deploy
uploaded with `railway up` has no commit; set GIT_COMMIT_SHA on the service
(or let it read "unknown") and use the deployment id to tell deploys apart.
"""

from __future__ import annotations

import os
from functools import lru_cache


@lru_cache(maxsize=1)
def deployed() -> dict[str, str]:
    commit = (os.environ.get("GIT_COMMIT_SHA") or os.environ.get("RAILWAY_GIT_COMMIT_SHA") or "").strip()
    info = {"commit": commit[:40] or "unknown"}
    deployment = (os.environ.get("RAILWAY_DEPLOYMENT_ID") or "").strip()
    if deployment:
        info["deployment"] = deployment[:64]
    return info
