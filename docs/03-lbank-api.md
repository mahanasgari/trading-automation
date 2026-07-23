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

## 2. Trading params (defaults in this bot)

```env
TRADING_SYMBOL=DOGEUSDT
LEVERAGE=10
MARGIN_MODE=CROSS
ORDER_SIZE_MODE=balance_pct
ORDER_SIZE_BALANCE_PCT=10
ORDER_SIZE_USDT=100
STOP_LOSS_PCT=0.01
TAKE_PROFIT_PCT=0.02
POSITION_MODE=ONE_WAY
```

| Setting | Meaning |
|---------|---------|
| Futures | `lbkperp` + `SwapU` USDT-M perpetual |
| Market | Opens are always `MARKET` |
| 10x | `LEVERAGE=10` |
| Cross | `MARGIN_MODE=CROSS` (also set Cross in LBank UI if API set fails) |
| Size 10% | Notional ≈ `available_balance * 10%` (set `ORDER_SIZE_BALANCE_PCT=1` for safer first LIVE tests) |
| Fixed size | `ORDER_SIZE_MODE=fixed` then uses `ORDER_SIZE_USDT` |
| Long SL/TP | SL = entry −1%, TP = entry +2% |
| Short SL/TP | SL = entry +1%, TP = entry −2% |

The bot tries to send SL/TP on the LBank order. It also runs a **bot-side watcher** that market-closes if mark price hits SL or TP (in case the exchange ignores attached fields).

## 3. Go LIVE safely

1. Set `EXCHANGE_MODE=live` and a strong non-default `WEBHOOK_SECRET` (see [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md)).
2. Prefer `ORDER_SIZE_BALANCE_PCT=1` for the first live smoke.
3. In LBank futures UI, confirm **Cross** margin for your symbol if needed.
4. Restart the bot.
5. Open `/ui` — banner must say **LIVE**.
6. Send one small open signal → check Orders / Logs / Telegram.
7. Confirm SL/TP levels in Logs (`bracket` payload) or wait for a small move.

## 4. What the bot calls

Configurable paths in `.env` (`LBANK_PUBLIC_*`, `LBANK_PRIVATE_*`, including `LBANK_PRIVATE_SET_MARGIN_MODE_PATH`).

Always validate with tiny size before full automation.

## Related

- [04-mock-vs-live.md](04-mock-vs-live.md) · [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md) · [05-vps-deploy.md](05-vps-deploy.md)
