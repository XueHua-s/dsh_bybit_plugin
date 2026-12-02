"""Reject browser and off-scope callers before serving private loopback data."""

import asyncio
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


async def read_bounded_control_json(request: Request) -> bytearray:
    """Share the existing control-frame budget across native account environments."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json" or request.url.query:
        raise HTTPException(422, "invalid_request")
    body = bytearray()
    async with asyncio.timeout(1):
        async for chunk in request.stream():
            if len(body) + len(chunk) > 1024:
                raise HTTPException(422, "invalid_request")
            body.extend(chunk)
    return body
