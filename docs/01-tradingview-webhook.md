# TradingView webhook (how to use it)

This is the **only** channel that drives trades. Email alone does not (see [02-email.md](02-email.md)).

## 1. Put the bot on a public HTTPS URL

TradingView cannot call `http://127.0.0.1`. Use:

- a VPS with nginx + TLS ([05-vps-deploy.md](05-vps-deploy.md)), or
- a temporary tunnel (e.g. ngrok) to port `8000` for local DEMO tests

## 2. Webhook URL

In TradingView → Alert → **Webhook URL**:

```text
https://YOUR_DOMAIN/signal?token=YOUR_WEBHOOK_SECRET
```

`YOUR_WEBHOOK_SECRET` must match `WEBHOOK_SECRET` in `backend/.env` (no spaces).

Or set header (if your relay supports it): `X-Webhook-Token: YOUR_WEBHOOK_SECRET`.

## 3. Alert message (paste this JSON)

```json
{
  "ticker":"{{ticker}}",
  "action":"{{strategy.order.action}}",
  "position":"{{strategy.market_position}}",
  "size":"{{strategy.position_size}}",
  "price":"{{strategy.order.price}}",
  "comment":"{{strategy.order.comment}}"
}
```

Example fired payload:

```json
{
  "ticker":"DOGEUSDT.P",
  "action":"buy",
  "position":"long",
  "size":"1398856.571",
  "price":"0.07160",
  "comment":"Entry Long by Conv+Kumo"
}
```

## 4. How the bot maps the alert

| TV fields | Bot signal |
|-----------|------------|
| `position=long` | `LONG_ENTRY` |
| `position=short` | `SHORT_ENTRY` |
| `position=flat` + `action=sell` | `LONG_EXIT` |
| `position=flat` + `action=buy` | `SHORT_EXIT` |

- `DOGEUSDT.P` → `DOGEUSDT`
- TV `size` is **ignored** for order quantity (logged only). Size comes from `ORDER_SIZE_USDT` in `.env`.
- Inbound symbol must match `TRADING_SYMBOL`. Strategy name on adapted signals uses `STRATEGY_NAME`.

## 5. Verify in the website

After an alert fires:

1. **Signals** — row appears (`processed` / `ignored` / `failed`)
2. **Orders** — DEMO or LIVE fill if executed
3. **Logs** — timeline of what happened

## Advanced signed contract

You can still POST a HMAC-signed body with `signature`, `nonce`, `signal`, etc. (used by tests / advanced relays). Most users only need the TradingView JSON above.

## Related

- [START_HERE.md](START_HERE.md) · [05-vps-deploy.md](05-vps-deploy.md) · [07-ui.md](07-ui.md)
