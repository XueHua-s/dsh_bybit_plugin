"""Reject browser and off-scope callers before serving private loopback data."""

from hmac import compare_digest

from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials

from .paper_config import Capability


def authorize_local_capability(
    request: Request,
    principal: HTTPAuthorizationCredentials | None,
    expected: Capability,
    authority: str,
    scope: str,
) -> None:
    if request.headers.getlist("host") != [authority] or request.headers.get("origin") is not None:
        raise HTTPException(403, "observation_forbidden")
    supplied = b"" if principal is None else principal.credentials.encode("utf-8")
    if (
        len(request.headers.getlist("authorization")) != 1
        or len(supplied) > 128
        or not compare_digest(supplied, expected.token)
    ):
        raise HTTPException(401, "authentication_required")
    if scope not in expected.scopes:
        raise HTTPException(403, "observation_forbidden")
