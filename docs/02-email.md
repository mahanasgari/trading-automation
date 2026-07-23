# How your email relates to this bot

Your TradingView account is tied to an **email**. That does **not** mean the bot reads email or trades from inbox messages.

## Short answer

| What you do with email | Does it drive the bot? |
|------------------------|-------------------------|
| Sign up / log in to TradingView | No — account only |
| Turn on “Notify by Email” on an alert | No — inbox copy only |
| Point the alert **Webhook URL** at this bot | **Yes** — this is required |

## How email fits the real workflow

1. You sign up / log in to TradingView with your email (the “message connected to my email” is your TV account).
2. You create strategy alerts on the chart.
3. On each alert, set **Webhook URL** to your public HTTPS endpoint (see [01-tradingview-webhook.md](01-tradingview-webhook.md)).
4. Optionally also enable email on the same alert for your personal inbox — that copy is informational only.

```text
TradingView account (email)  →  you manage strategies
TradingView webhook HTTPS    →  bot receives JSON → DEMO or LIVE trade
TradingView email notify     →  your inbox only (bot ignores it)
```

## Why we do not parse email

Email delivery is delayed, hard to authenticate, and easy to spoof. The bot only accepts HTTPS webhooks with `?token=` or `X-Webhook-Token`.

## Checklist

- [ ] Alert has Webhook URL `https://YOUR_DOMAIN/signal?token=...`
- [ ] Token matches `WEBHOOK_SECRET` in `backend/.env`
- [ ] Bot is reachable from the public internet (VPS + TLS, or a tunnel for tests)
- [ ] You are **not** relying on “Notify by Email” alone

## Related

- [01-tradingview-webhook.md](01-tradingview-webhook.md) — webhook setup
- [05-vps-deploy.md](05-vps-deploy.md) — public HTTPS for TradingView
- [08-docs-hub.md](08-docs-hub.md) — read this guide inside `/ui/docs`
