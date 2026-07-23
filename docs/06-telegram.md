# Telegram — start/stop trading and order logs

Use Telegram on your phone to pause or resume trading, check status, and receive a log of each order.

## Setup

1. Talk to [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token.
2. Get your numeric user id (e.g. `@userinfobot`).
3. Set in `backend/.env`:

```env
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_ADMIN_IDS=123456789
```

Multiple admins: `TELEGRAM_ADMIN_IDS=111,222`

4. Restart the bot process.

## Commands (admins only)

| Command | Effect |
|---------|--------|
| `/help` | List commands |
| `/status` | Mode, pause, queue, position, balance |
| `/stop` or `/pause` | **Stop trading** — queued signals wait; no new executions |
| `/start` or `/resume` | **Start trading** again |
| `/mode` | Show DEMO/LIVE and how to switch |

### Soft stop vs killing the app

| Goal | Use |
|------|-----|
| Stop placing new trades (bot stays up) | Telegram `/stop` or UI **Pause** |
| Start placing trades again | Telegram `/start` or UI **Resume** |
| Kill / restart the whole process on VPS | `sudo systemctl stop\|start\|restart lbank-bot` ([05-vps-deploy.md](05-vps-deploy.md)) |
| Restart from website (optional) | `ALLOW_UI_RESTART=true` + **Restart bot now** |

## Order logs

After each executed trade (and on processing errors), admins receive a push message with action, qty, prices, order id, and mode (`MOCK` or `LIVE`).

You can also review the same history on **Orders** and **Logs** in `/ui`.

## Notes

- Non-admin users get `Unauthorized`
- If token/admins are missing, Telegram stays disabled and the app still runs
- Switching DEMO ↔ LIVE still requires editing mode + **restart** (Telegram `/mode` only reports and points you)

## Related

- [07-ui.md](07-ui.md) · [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md) · [05-vps-deploy.md](05-vps-deploy.md)
