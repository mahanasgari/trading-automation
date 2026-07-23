# LBank Futures Trading Bot (backend)

**Non-technical users: start at [`../docs/START_HERE.md`](../docs/START_HERE.md).**  
**In the running app:** open http://127.0.0.1:8000/ui/docs for the full handbook.

TradingView → webhook → DEMO/LIVE LBank bot, with an ops website and Docs hub.

## Website pages

Home · Status · Orders · Signals · Logs · Setup · Demo/Live · **Docs**

Login: `OPS_TOKEN` or `WEBHOOK_SECRET` from `.env`.

## Run (DEMO)

```bash
cd backend
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --reload
```

## Docs

- Folder: [`../docs/`](../docs/00-overview.md)
- In-app: `/ui/docs`
- VPS env checklist: [`deploy/ENV_CHECKLIST.md`](deploy/ENV_CHECKLIST.md)

## Test

```bash
cd backend
python -m pytest
```
