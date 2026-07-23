# DEMO ↔ LIVE guide (simple words)

Also available inside the website under **Docs** and the **Demo / Live** page.

## DEMO (safe / test stage)

- File setting: `EXCHANGE_MODE=mock`
- Website banner: **DEMO** (badge **MOCK**)
- No real money moves on LBank

Use DEMO until:

1. Website works
2. TradingView webhook arrives (**Signals**)
3. You see a trade in **Orders** and a line in **Logs**

---

## LIVE (production / real money)

- File setting: `EXCHANGE_MODE=live`
- Website banner: **LIVE**
- Real LBank futures orders

Before LIVE, fill `.env`:

```env
LBANK_API_KEY=...
LBANK_API_SECRET=...
WEBHOOK_SECRET=not-change-me
OPS_TOKEN=strong-password
ORDER_SIZE_USDT=10
EXCHANGE_MODE=live
```

Use a **small** `ORDER_SIZE_USDT` for the first live test. Details: [03-lbank-api.md](03-lbank-api.md).

---

## Switch using the website

1. Open **Demo / Live**
2. Click **Switch to LIVE** or **Switch to DEMO**
3. Read the green/red message
4. Restart the bot:
   - Local: `Ctrl+C`, then `python -m uvicorn app.main:app --reload`
   - VPS: `sudo systemctl restart lbank-bot`
5. Refresh the website — banner must match

Optional: set `ALLOW_UI_RESTART=true` then use **Restart bot now**.

---

## Switch by editing the file

1. Pause on Home (or Telegram `/stop`)
2. Open `.env` → change `EXCHANGE_MODE=mock` or `live`
3. Save and restart
4. Refresh `/ui`

---

## First LIVE checklist

1. Banner says **LIVE**
2. Status page dots are green/yellow (not red)
3. Send **one** small open signal
4. Check LBank app/website position
5. Check bot **Orders** + **Logs** (+ Telegram push)
6. Close the position
7. If anything is weird → Switch back to DEMO and Pause / `/stop`

---

## Go back to DEMO (reverse)

Same steps with **Switch to DEMO**, then restart. Fake money again. Safe.

Technical notes: [04-mock-vs-live.md](04-mock-vs-live.md).
