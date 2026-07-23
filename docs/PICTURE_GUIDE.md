# Picture guide (what you should see)

Use this while clicking around http://127.0.0.1:8000/ui  
Full guides also open under **Docs**.

---

## Login screen

**You should see:** box asking for password / OPS token. You may also use `WEBHOOK_SECRET`.

**If wrong:** red text about wrong password.

**Fix:** open `backend/.env`, copy `OPS_TOKEN=` (or `WEBHOOK_SECRET=`) exactly (no spaces).

---

## Mode banner (every page after login)

**You should see:** a strip saying **DEMO** or **LIVE** so you always know the stage.

---

## Home

**You should see:**

- Big badge **MOCK** (demo) or **LIVE**
- Badge **RUNNING** or **PAUSED**
- One sentence like: `DEMO mode · Running · FLAT DOGEUSDT`
- Colored dots for webhook / worker / exchange / database / telegram
- Buttons: Pause, Resume, Setup wizard, Demo / Live, Docs
- Open position + balance cards

**If Loading forever:** bot is not running — start uvicorn again.

---

## Status

Five cards with green/yellow/red dots.

| Dot | Meaning |
|-----|---------|
| Green OK | That part is fine |
| Yellow WARN | Works but check settings (Telegram off, or paused) |
| Red ERROR | Broken — read Logs |

---

## Orders

**Open position:** what the bot thinks you hold (FLAT / LONG / SHORT).  
**History:** every fill — simulated in DEMO, real in LIVE.

---

## Signals

Incoming TradingView messages.

| Status | Meaning |
|--------|---------|
| queued / processing | Waiting or working |
| processed | Bot finished handling it |
| ignored | Refused (wrong symbol, too old, etc.) |
| failed | Error — open Logs |

---

## Logs

Full timeline. Newest on top. `info` / `warn` / `error`.

---

## Setup

Step-by-step checklist. Links jump into **Docs** for webhook, email, VPS, API, Telegram.

---

## Demo / Live

Current mode + Switch to DEMO / Switch to LIVE. After switching: restart, then refresh until the banner matches.

**LIVE refuses?** Add LBank keys and change `WEBHOOK_SECRET` away from `change-me`.

---

## Docs

Index of every handbook page. Open any card to read it in the browser.
