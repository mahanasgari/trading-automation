# Overview — platform handbook

**New here?** Open **[START_HERE.md](START_HERE.md)** first, or after login open **Docs** in the website: http://127.0.0.1:8000/ui/docs

This project turns TradingView strategy alerts into LBank futures orders (or safe DEMO trades).

## How the pieces connect

1. You log into TradingView with your **email** (account only).
2. A strategy alert fires and POSTs JSON to your bot **webhook URL**.
3. The bot validates the token, maps the alert, and places a DEMO or LIVE order.
4. You watch everything on the **website** (`/ui`) and optionally get **Telegram** pushes.

Email alerts alone never open a trade. See [02-email.md](02-email.md).

## Guide map

| # | Guide | What you learn |
|---|--------|----------------|
| — | [START_HERE.md](START_HERE.md) | Install and first DEMO run on Windows |
| — | [PICTURE_GUIDE.md](PICTURE_GUIDE.md) | What each website screen should look like |
| — | [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md) | Switch fake money ↔ real money (simple) |
| 01 | [01-tradingview-webhook.md](01-tradingview-webhook.md) | Webhook URL, token, alert JSON |
| 02 | [02-email.md](02-email.md) | How your email relates (and what it does not do) |
| 03 | [03-lbank-api.md](03-lbank-api.md) | LBank API keys and trading params |
| 04 | [04-mock-vs-live.md](04-mock-vs-live.md) | Technical DEMO/LIVE notes + restart |
| 05 | [05-vps-deploy.md](05-vps-deploy.md) | Put the bot on a VPS with HTTPS |
| 06 | [06-telegram.md](06-telegram.md) | Phone start/stop trading + order logs |
| 07 | [07-ui.md](07-ui.md) | Dashboard pages in DEMO and LIVE |
| 08 | [08-docs-hub.md](08-docs-hub.md) | Reading all docs inside the website |

Deploy checklist: [`../backend/deploy/ENV_CHECKLIST.md`](../backend/deploy/ENV_CHECKLIST.md)

## Website

After the bot is running: http://127.0.0.1:8000/ui

Pages: Home · Status · Orders · Signals · Logs · Setup · Demo / Live · **Docs**
