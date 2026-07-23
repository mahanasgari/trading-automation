# Mock ↔ live switching (technical)

Hot-swapping exchange mode inside a running process is **disabled** (unsafe). Always **restart** after changing `EXCHANGE_MODE`.

Beginner checklist: [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md). Website page: **Demo / Live**.

## Mock (test / paper)

```env
EXCHANGE_MODE=mock
```

- No real orders on LBank
- Website banner / badge: **DEMO** / **MOCK**
- Use while wiring TradingView, UI, and Telegram

## Live (production)

```env
EXCHANGE_MODE=live
LBANK_API_KEY=...
LBANK_API_SECRET=...
WEBHOOK_SECRET=non-default-secret
OPS_TOKEN=another-secret
ORDER_SIZE_USDT=small
WORKER_CONCURRENCY=1
```

## Switch mock → live

1. Confirm mock signals/trades look correct in `/ui`
2. Edit `.env` (or use **Demo / Live** in the UI)
3. Restart: `sudo systemctl restart lbank-bot` (VPS) or restart uvicorn locally
4. Check `/health` → `"exchange_mode":"live"`
5. Tiny live smoke order + close

## Switch live → mock (reverse)

1. Pause via UI **Pause** or Telegram `/stop` (optional — stops new executions)
2. Set `EXCHANGE_MODE=mock`
3. Restart service
4. Confirm banner **DEMO** / badge **MOCK**

## Rollback

Keep known-good `.env.mock` / `.env.live` backups on the VPS. Restore + restart.

Optional: `ALLOW_UI_RESTART=true` enables **Restart bot now** on the Demo / Live page.
