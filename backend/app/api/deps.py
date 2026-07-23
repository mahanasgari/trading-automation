from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Header, HTTPException, Query, Request, status


def require_ops_token(
    request: Request,
    x_ops_token: Annotated[str | None, Header(alias="X-Ops-Token")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    settings = request.app.state.settings
    expected = settings.effective_ops_token
    provided = x_ops_token
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid ops token")


def verify_webhook_token(request: Request, *, token: str | None = None, header_token: str | None = None) -> None:
    settings = request.app.state.settings
    expected = settings.webhook_secret
    provided = header_token or token
    if not provided or not hmac.compare_digest(str(provided), str(expected)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid webhook token")
