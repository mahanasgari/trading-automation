from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# backend/app/core/docs_catalog.py → repo root is parents[3]
REPO_ROOT = Path(__file__).resolve().parents[3]
DOCS_DIR = REPO_ROOT / "docs"
BACKEND_DIR = REPO_ROOT / "backend"


@dataclass(frozen=True)
class DocEntry:
    slug: str
    title: str
    summary: str
    topic: str
    relative_path: str  # relative to REPO_ROOT


# Fixed allowlist — never serve arbitrary paths
DOC_CATALOG: tuple[DocEntry, ...] = (
    DocEntry("start-here", "START HERE", "First DEMO run on Windows", "Getting started", "docs/START_HERE.md"),
    DocEntry("overview", "Overview", "Platform map of every guide", "Getting started", "docs/00-overview.md"),
    DocEntry("picture-guide", "Picture guide", "What each website screen should look like", "Website", "docs/PICTURE_GUIDE.md"),
    DocEntry("email", "Email & your account", "How your email relates — webhook is required", "Email", "docs/02-email.md"),
    DocEntry("webhook", "TradingView webhook", "Webhook URL, token, and alert JSON", "Webhook", "docs/01-tradingview-webhook.md"),
    DocEntry("lbank-api", "LBank API", "API keys, permissions, trading params", "LBank API", "docs/03-lbank-api.md"),
    DocEntry("demo-to-live", "DEMO ↔ LIVE", "Switch test ↔ production (simple)", "Demo / Live", "docs/DEMO_TO_LIVE.md"),
    DocEntry("mock-vs-live", "Mock ↔ live (technical)", "Restart rules and env details", "Demo / Live", "docs/04-mock-vs-live.md"),
    DocEntry("vps", "VPS deploy", "Ubuntu, nginx, TLS, systemd", "VPS", "docs/05-vps-deploy.md"),
    DocEntry("telegram", "Telegram", "Start/stop trading and order logs", "Telegram", "docs/06-telegram.md"),
    DocEntry("ui", "Website UI", "Every console page in DEMO and LIVE", "Website", "docs/07-ui.md"),
    DocEntry("docs-hub", "Docs hub", "Reading guides inside the website", "Website", "docs/08-docs-hub.md"),
    DocEntry("backend-readme", "Backend README", "How to run the backend locally", "Reference", "backend/README.md"),
    DocEntry("env-checklist", "Production .env checklist", "VPS environment variables", "VPS", "backend/deploy/ENV_CHECKLIST.md"),
)

_BY_SLUG = {entry.slug: entry for entry in DOC_CATALOG}


def list_docs() -> list[DocEntry]:
    return list(DOC_CATALOG)


def get_doc(slug: str) -> DocEntry | None:
    return _BY_SLUG.get(slug)


def resolve_doc_path(entry: DocEntry) -> Path | None:
    path = (REPO_ROOT / entry.relative_path).resolve()
    try:
        path.relative_to(REPO_ROOT.resolve())
    except ValueError:
        return None
    if not path.is_file():
        return None
    # Only allow files under docs/ or backend/ that are in the catalog path
    allowed_roots = (DOCS_DIR.resolve(), BACKEND_DIR.resolve())
    if not any(str(path).startswith(str(root)) for root in allowed_roots):
        return None
    return path


def read_doc_markdown(slug: str) -> tuple[DocEntry, str] | None:
    entry = get_doc(slug)
    if entry is None:
        return None
    path = resolve_doc_path(entry)
    if path is None:
        return None
    return entry, path.read_text(encoding="utf-8")
