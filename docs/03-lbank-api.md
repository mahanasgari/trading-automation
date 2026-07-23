# How to use the LBank API

Needed only for **LIVE** (`EXCHANGE_MODE=live`). DEMO (`mock`) never calls LBank with your money.

## 1. Create API keys

1. Log in to LBank → API management.
2. Create a key with **futures / contract trade + read** permissions.
3. Do **not** enable withdrawal unless you truly need it.
4. Whitelist your **VPS public IP** if LBank requires IP binding.
5. Copy Key and Secret into `backend/.env`:

```env
LBANK_API_KEY=...
LBANK_API_SECRET=...
LBANK_BASE_URL=https://lbkperp.lbank.com
LBANK_PRODUCT_GROUP=SwapU
LBANK_ASSET=USDT
```

## 2. Trading params in `.env`

```env
TRADING_SYMBOL=DOGEUSDT
LEVERAGE=10
ORDER_SIZE_USDT=20
POSITION_MODE=ONE_WAY
MARGIN_MODE=ISOLATED
```

Start with a **small** `ORDER_SIZE_USDT` (above instrument `minOrderCost`, often ≥ 5 USDT).

## 3. Go LIVE safely

1. Set `EXCHANGE_MODE=live` and a strong non-default `WEBHOOK_SECRET` (see [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md)).
2. Restart the bot.
3. Open `/ui` — top banner and badge must say **LIVE**.
4. Send one small open signal via TradingView or curl.
5. Confirm fill on LBank + **Orders** / Telegram.
6. Close the position.

## 4. What the bot calls

Configurable paths in `.env` (`LBANK_PUBLIC_*`, `LBANK_PRIVATE_*`). Public market endpoints are used for pricing; private account / position / order for LIVE trading.

Always validate with tiny size before full automation.

## Related

- [04-mock-vs-live.md](04-mock-vs-live.md) · [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md) · [05-vps-deploy.md](05-vps-deploy.md)
