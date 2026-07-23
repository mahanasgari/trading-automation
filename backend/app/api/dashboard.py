from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.core.docs_catalog import list_docs, read_doc_markdown
from app.core.env_utils import update_exchange_mode_in_env

import markdown as md_lib

router = APIRouter()
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "ui" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
logger = logging.getLogger(__name__)

OPS_COOKIE = "lbank_ops_token"


class ModeBody(BaseModel):
    mode: str = Field(pattern="^(mock|live)$")


def _runtime(request: Request):
    return request.app.state.runtime


def _settings(request: Request):
    return request.app.state.settings


def _authed(request: Request) -> bool:
    settings = _settings(request)
    cookie = request.cookies.get(OPS_COOKIE, "")
    header = request.headers.get("X-Ops-Token", "")
    token = (header or cookie or "").strip()
    return _token_accepted(settings, token)


def _token_accepted(settings, token: str) -> bool:
    provided = (token or "").strip()
    accepted = {settings.ops_token.strip(), settings.webhook_secret.strip(), settings.effective_ops_token.strip()}
    accepted.discard("")
    return bool(provided) and provided in accepted


def require_ui_auth(request: Request) -> None:
    if not _authed(request):
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="login required")


def _page_ctx(request: Request, **extra: Any) -> dict[str, Any]:
    settings = _settings(request)
    ctx: dict[str, Any] = {
        "request": request,
        "authed": True,
        "mode": settings.exchange_mode,
        "is_live": settings.is_live_exchange,
    }
    ctx.update(extra)
    return ctx


def _page(request: Request, template: str, **ctx: Any) -> HTMLResponse:
    require_ui_auth(request) if template != "login.html" else None
    base = _page_ctx(request, active=ctx.pop("active", ""))
    base.update(ctx)
    return templates.TemplateResponse(request, template, base)


def _require_page(request: Request) -> Response | None:
    if not _authed(request):
        return RedirectResponse(url="/ui/login", status_code=303)
    return None


# --- Auth pages ---


@router.get("/ui/login", response_class=HTMLResponse)
async def ui_login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "login.html", {"error": None, "active": "login"})


@router.post("/ui/login")
async def ui_login(request: Request, token: Annotated[str, Form()] = "") -> Response:
    settings = _settings(request)
    provided = (token or "").strip()
    if not _token_accepted(settings, provided):
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "error": "Wrong password. Open backend/.env and use the value of OPS_TOKEN (or WEBHOOK_SECRET).",
                "active": "login",
            },
            status_code=401,
        )
    response = RedirectResponse(url="/ui", status_code=303)
    response.set_cookie(OPS_COOKIE, provided, httponly=True, samesite="lax")
    runtime = _runtime(request)
    runtime.repository.add_event(level="info", source="ui", message="User logged into dashboard")
    return response


@router.post("/ui/logout")
async def ui_logout(request: Request) -> Response:
    if _authed(request):
        _runtime(request).repository.add_event(level="info", source="ui", message="User logged out")
    response = RedirectResponse(url="/ui/login", status_code=303)
    response.delete_cookie(OPS_COOKIE)
    return response


# --- Pages ---


@router.get("/ui", response_class=HTMLResponse)
async def ui_home(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    return templates.TemplateResponse(request, "home.html", _page_ctx(request, title="Home", active="home"))


@router.get("/api/dashboard/home-panel", response_class=HTMLResponse)
async def home_panel(request: Request) -> HTMLResponse:
    require_ui_auth(request)
    summary = await dashboard_summary(request)
    return templates.TemplateResponse(request, "partials/home_panel.html", {"summary": summary})


@router.get("/ui/status", response_class=HTMLResponse)
async def ui_status(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    return templates.TemplateResponse(
        request, "status.html", _page_ctx(request, title="System status", active="status")
    )


@router.get("/ui/orders", response_class=HTMLResponse)
async def ui_orders(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    return templates.TemplateResponse(request, "orders.html", _page_ctx(request, title="Orders", active="orders"))


@router.get("/ui/signals", response_class=HTMLResponse)
async def ui_signals(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    return templates.TemplateResponse(request, "signals.html", _page_ctx(request, title="Signals", active="signals"))


@router.get("/ui/logs", response_class=HTMLResponse)
async def ui_logs(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    return templates.TemplateResponse(request, "logs.html", _page_ctx(request, title="Full log", active="logs"))


@router.get("/ui/setup", response_class=HTMLResponse)
async def ui_setup(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    settings = _settings(request)
    return templates.TemplateResponse(
        request,
        "setup.html",
        _page_ctx(
            request,
            title="Setup wizard",
            active="setup",
            webhook_secret_hint=settings.webhook_secret[:4] + "…" if settings.webhook_secret else "",
            symbol=settings.trading_symbol,
            strategy=settings.strategy_name,
        ),
    )


@router.get("/ui/mode", response_class=HTMLResponse)
async def ui_mode(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    settings = _settings(request)
    return templates.TemplateResponse(
        request,
        "mode.html",
        _page_ctx(
            request,
            title="Demo / Live",
            active="mode",
            current_mode=settings.exchange_mode,
            allow_ui_restart=settings.allow_ui_restart,
            has_keys=bool(settings.lbank_api_key and settings.lbank_api_secret),
            webhook_ok=not settings.webhook_secret_is_default,
        ),
    )


@router.get("/ui/docs", response_class=HTMLResponse)
async def ui_docs_index(request: Request) -> Response:
    if (redir := _require_page(request)) is not None:
        return redir
    entries = list_docs()
    topics: dict[str, list] = {}
    for entry in entries:
        topics.setdefault(entry.topic, []).append(entry)
    return templates.TemplateResponse(
        request,
        "docs_index.html",
        _page_ctx(request, title="Docs", active="docs", topics=topics, entries=entries),
    )


@router.get("/ui/docs/{slug}", response_class=HTMLResponse)
async def ui_docs_page(request: Request, slug: str) -> Response:
    from fastapi import HTTPException

    if (redir := _require_page(request)) is not None:
        return redir
    # Reject path-like slugs early
    if "/" in slug or "\\" in slug or ".." in slug:
        raise HTTPException(status_code=404, detail="doc not found")
    loaded = read_doc_markdown(slug)
    if loaded is None:
        raise HTTPException(status_code=404, detail="doc not found")
    entry, md_text = loaded
    html_body = md_lib.markdown(md_text, extensions=["tables", "fenced_code", "nl2br"])
    return templates.TemplateResponse(
        request,
        "docs_page.html",
        _page_ctx(
            request,
            title=entry.title,
            active="docs",
            entry=entry,
            html_body=html_body,
            all_docs=list_docs(),
        ),
    )


# --- JSON APIs ---


@router.get("/api/dashboard/summary")
async def dashboard_summary(request: Request) -> dict:
    require_ui_auth(request)
    runtime = _runtime(request)
    snap = await runtime.status_snapshot()
    system = runtime.system_status()
    pos = snap["position"]
    sentence_bits = [
        f"{'LIVE' if runtime.settings.is_live_exchange else 'DEMO'} mode",
        "Paused" if runtime.paused else "Running",
        f"{pos.get('side')} {runtime.settings.trading_symbol}",
    ]
    return {
        **snap,
        **system,
        "headline": " · ".join(sentence_bits),
        "signals_queued": runtime.repository.count_signals_by_status("queued"),
        "signals_processed": runtime.repository.count_signals_by_status("processed"),
        "signals_failed": runtime.repository.count_signals_by_status("failed"),
    }


@router.get("/api/dashboard/system")
async def dashboard_system(request: Request) -> dict:
    require_ui_auth(request)
    return _runtime(request).system_status()


@router.get("/api/dashboard/signals")
async def dashboard_signals(request: Request, limit: int = 40) -> dict:
    require_ui_auth(request)
    runtime = _runtime(request)
    rows = runtime.repository.list_signals(limit=limit)
    enriched = []
    for row in rows:
        item = dict(row)
        try:
            payload = json.loads(row.get("payload_json") or "{}")
        except json.JSONDecodeError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        item["tv_meta"] = payload.get("tv_meta")
        item["planned_order"] = payload.get("planned_order")
        item["pre_order"] = payload.get("pre_order")
        item["filled_order"] = payload.get("filled_order")
        enriched.append(item)
    return {"items": enriched}


@router.get("/api/dashboard/trades")
async def dashboard_trades(request: Request, limit: int = 40) -> dict:
    require_ui_auth(request)
    rows = _runtime(request).repository.list_trades(limit=limit)
    enriched = []
    for row in rows:
        item = dict(row)
        try:
            raw = json.loads(row.get("raw_response_json") or "{}")
        except json.JSONDecodeError:
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        item["raw_response"] = raw
        item["bracket"] = raw.get("bracket") if isinstance(raw.get("bracket"), dict) else None
        enriched.append(item)
    return {"items": enriched}


@router.get("/api/dashboard/events")
async def dashboard_events(request: Request, limit: int = 100, level: str | None = None) -> dict:
    require_ui_auth(request)
    items = _runtime(request).repository.list_events(limit=limit, level=level)
    for item in items:
        try:
            item["payload"] = json.loads(item.get("payload_json") or "{}")
        except json.JSONDecodeError:
            item["payload"] = {}
    return {"items": items}


@router.post("/api/dashboard/pause")
async def dashboard_pause(request: Request) -> dict:
    require_ui_auth(request)
    runtime = _runtime(request)
    runtime.pause()
    return {"paused": True}


@router.post("/api/dashboard/resume")
async def dashboard_resume(request: Request) -> dict:
    require_ui_auth(request)
    runtime = _runtime(request)
    runtime.resume()
    return {"paused": False}


@router.post("/api/dashboard/mode")
async def dashboard_mode(request: Request, body: ModeBody) -> Response:
    require_ui_auth(request)
    runtime = _runtime(request)
    settings = runtime.settings
    mode = body.mode.lower()
    if mode == "live":
        if not settings.lbank_api_key or not settings.lbank_api_secret:
            return JSONResponse(
                status_code=400,
                content={"detail": "Add LBANK_API_KEY and LBANK_API_SECRET in .env before switching to LIVE."},
            )
        if settings.webhook_secret_is_default:
            return JSONResponse(
                status_code=400,
                content={"detail": "Change WEBHOOK_SECRET from the default before switching to LIVE."},
            )
    env_path = Path(settings.env_file_path)
    if not env_path.is_absolute():
        env_path = Path.cwd() / env_path
    update_exchange_mode_in_env(env_path, mode)
    runtime.repository.add_event(
        level="warn",
        source="ui",
        message=f"Requested mode change to {mode}",
        payload={"mode": mode, "env_path": str(env_path)},
    )
    return JSONResponse(
        {
            "ok": True,
            "requested_mode": mode,
            "current_runtime_mode": settings.exchange_mode,
            "restart_required": True,
            "allow_ui_restart": settings.allow_ui_restart,
            "message": "Saved to .env. Restart the bot to apply.",
        }
    )


@router.post("/api/dashboard/restart")
async def dashboard_restart(request: Request) -> Response:
    require_ui_auth(request)
    runtime = _runtime(request)
    if not runtime.settings.allow_ui_restart:
        return JSONResponse(
            status_code=403,
            content={"detail": "Set ALLOW_UI_RESTART=true in .env to enable restart from the UI."},
        )
    runtime.repository.add_event(level="warn", source="ui", message="UI requested process restart")

    async def _exit_soon() -> None:
        await asyncio.sleep(0.4)
        os._exit(0)

    asyncio.create_task(_exit_soon())
    return JSONResponse({"ok": True, "message": "Restarting…"})


# --- HTMX fragments ---


@router.get("/api/dashboard/status-panel", response_class=HTMLResponse)
async def status_panel(request: Request) -> HTMLResponse:
    require_ui_auth(request)
    system = await dashboard_system(request)
    return templates.TemplateResponse(request, "partials/status_panel.html", {"system": system})


@router.get("/api/dashboard/orders-panel", response_class=HTMLResponse)
async def orders_panel(request: Request) -> HTMLResponse:
    require_ui_auth(request)
    runtime = _runtime(request)
    snap = await runtime.status_snapshot()
    trades = (await dashboard_trades(request, limit=50))["items"]
    bracket = runtime.brackets.active
    return templates.TemplateResponse(
        request,
        "partials/orders_panel.html",
        {
            "position": snap["position"],
            "balance": snap["balance"],
            "trades": trades,
            "active_bracket": None
            if bracket is None
            else {
                "side": bracket.side.value,
                "entry_price": bracket.entry_price,
                "stop_loss": bracket.stop_loss,
                "take_profit": bracket.take_profit,
            },
            "settings": {
                "leverage": runtime.settings.leverage,
                "margin_mode": runtime.settings.margin_mode,
                "order_size_mode": runtime.settings.order_size_mode,
                "order_size_balance_pct": runtime.settings.order_size_balance_pct,
            },
        },
    )


@router.get("/api/dashboard/signals-panel", response_class=HTMLResponse)
async def signals_panel(request: Request) -> HTMLResponse:
    require_ui_auth(request)
    signals = (await dashboard_signals(request, limit=50))["items"]
    return templates.TemplateResponse(request, "partials/signals_panel.html", {"signals": signals})


@router.get("/api/dashboard/logs-panel", response_class=HTMLResponse)
async def logs_panel(request: Request) -> HTMLResponse:
    require_ui_auth(request)
    events = (await dashboard_events(request, limit=120))["items"]
    return templates.TemplateResponse(request, "partials/logs_panel.html", {"events": events})


# Keep legacy panels endpoint for compatibility
@router.get("/api/dashboard/panels", response_class=HTMLResponse)
async def dashboard_panels(request: Request) -> HTMLResponse:
    return await home_panel(request)
