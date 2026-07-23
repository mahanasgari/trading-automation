# Production .env checklist

Use this on the VPS after [docs/05-vps-deploy.md](../../docs/05-vps-deploy.md).

```env
EXCHANGE_MODE=live
WEBHOOK_SECRET=long-random-string
OPS_TOKEN=long-random-string
LBANK_API_KEY=...
LBANK_API_SECRET=...
LEVERAGE=10
MARGIN_MODE=CROSS
ORDER_SIZE_MODE=balance_pct
ORDER_SIZE_BALANCE_PCT=1
ORDER_SIZE_USDT=20
STOP_LOSS_PCT=0.01
TAKE_PROFIT_PCT=0.02
TRADING_SYMBOL=DOGEUSDT
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=from-BotFather
TELEGRAM_ADMIN_IDS=your-numeric-telegram-user-id
ALLOW_UI_RESTART=false
```

For DEMO on the same server, set `EXCHANGE_MODE=mock` and restart. Raise `ORDER_SIZE_BALANCE_PCT` to `10` only after a successful tiny LIVE smoke.

## URLs

```text
# TradingView webhook
https://YOUR_DOMAIN/signal?token=WEBHOOK_SECRET

# Dashboard + Docs hub
https://YOUR_DOMAIN/ui
https://YOUR_DOMAIN/ui/docs
```

## Related guides

- [LBank API](../../docs/03-lbank-api.md)
- [DEMO ↔ LIVE](../../docs/DEMO_TO_LIVE.md)
- [Telegram](../../docs/06-telegram.md)
