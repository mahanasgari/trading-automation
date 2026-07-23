# LBank TradingView Bot

TradingView strategy alerts → this bot → LBank USDT-M futures (or safe **DEMO** paper trades).

## Quick start

1. Non-technical path: **[docs/START_HERE.md](docs/START_HERE.md)**
2. After the bot is running, open the website: http://127.0.0.1:8000/ui  
   Login with `OPS_TOKEN` from `backend/.env`, then open **Docs** in the top menu to read every guide visually.

```powershell
cd backend
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --reload
```

## What each channel does

| Channel | Role |
|---------|------|
| TradingView **webhook** | Drives trades (required) |
| Your **email** | Only for TradingView login / optional inbox copy — does **not** drive the bot |
| Website `/ui` | See mode, signals, orders, logs; switch DEMO ↔ LIVE; read Docs |
| Telegram | Pause/resume trading, status, order push logs |
| VPS + HTTPS | So TradingView can reach your webhook on the public internet |

## Documentation map

All guides live in [`docs/`](docs/00-overview.md) and are also browsable inside the app at `/ui/docs`.

| Topic | Guide |
|-------|--------|
| First run | [START_HERE](docs/START_HERE.md) |
| Email vs webhook | [02-email](docs/02-email.md) |
| Webhook setup | [01-tradingview-webhook](docs/01-tradingview-webhook.md) |
| LBank API keys | [03-lbank-api](docs/03-lbank-api.md) |
| DEMO ↔ LIVE | [DEMO_TO_LIVE](docs/DEMO_TO_LIVE.md) |
| VPS deploy | [05-vps-deploy](docs/05-vps-deploy.md) |
| Telegram | [06-telegram](docs/06-telegram.md) |
| Website UI | [07-ui](docs/07-ui.md) |
| In-app Docs hub | [08-docs-hub](docs/08-docs-hub.md) |

## Backend

See [`backend/README.md`](backend/README.md).
