# START HERE (for non-technical users)

This guide assumes you have never coded before.

**Goal:** run the bot in DEMO (fake money), see it in the website, then later switch to LIVE carefully.

After login, click **Docs** in the top menu to read every guide visually — including email, webhook, VPS, LBank API, Telegram, and DEMO ↔ LIVE.

---

## What this project does (one sentence)

TradingView sends a webhook message → this bot receives it → the bot opens/closes a futures trade on LBank (or pretends to, in DEMO).

Your TradingView **email** is only for logging into TradingView. The bot does **not** read email. Details: [02-email.md](02-email.md).

---

## Step 0 — What you need

1. A Windows PC
2. Internet
3. This project folder: `D:\Project\Trading\lbank` (or wherever you saved it)
4. Python installed ([python.org](https://www.python.org/downloads/) — during install, tick **Add Python to PATH**)
5. A TradingView account

Check Python works:

1. Open **PowerShell**
2. Paste this and press Enter:

```powershell
python --version
```

You should see something like `Python 3.12` or `3.13` or `3.14`.

---

## Step 1 — Install the bot’s tools

```powershell
cd D:\Project\Trading\lbank\backend
python -m pip install -r requirements.txt
```

Wait until it finishes without red ERROR text.

---

## Step 2 — Create your secret file

```powershell
copy .env.example .env
notepad .env
```

Change at least these lines:

```env
EXCHANGE_MODE=mock
WEBHOOK_SECRET=pick-a-long-secret-you-invent
OPS_TOKEN=pick-another-password
```

Save and close Notepad.

**Meaning:**

- `mock` = DEMO (safe)
- `WEBHOOK_SECRET` = password TradingView must send on the webhook
- `OPS_TOKEN` = password to open the website (you can also use `WEBHOOK_SECRET` to log in)

---

## Step 3 — Start the bot

```powershell
cd D:\Project\Trading\lbank\backend
python -m uvicorn app.main:app --reload
```

**You should see:** `Uvicorn running on http://127.0.0.1:8000`

Leave this window open.

---

## Step 4 — Open the website

1. Open Chrome / Edge
2. Go to: http://127.0.0.1:8000/ui
3. Type your `OPS_TOKEN` (or `WEBHOOK_SECRET`)
4. Click **Open dashboard**

**You should see:** a **DEMO** banner and a **MOCK** badge.

Click **Docs** to browse the full handbook, or **Setup** for the checklist.

---

## Step 5 — Connect TradingView (DEMO)

TradingView cannot talk to `localhost`. You need either:

- a VPS with HTTPS (see [05-vps-deploy.md](05-vps-deploy.md)), or
- a temporary tunnel such as ngrok pointing to port 8000

Webhook URL format:

```text
https://YOUR_PUBLIC_HTTPS_ADDRESS/signal?token=YOUR_WEBHOOK_SECRET
```

Alert message: use the JSON in Setup / [01-tradingview-webhook.md](01-tradingview-webhook.md).

---

## Step 6 — Check it worked

After one alert:

1. **Orders** → history row (DEMO)
2. **Signals** → status `processed` or `ignored`
3. **Logs** → info lines

If nothing appears: wrong token, wrong symbol (`DOGEUSDT`), or webhook URL not public.

---

## Step 7 — Go LIVE later (real money)

Only after DEMO works. Open **Demo / Live**, or read [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md).

---

## Panic buttons

| Problem | What to do |
|---------|------------|
| Website asks login forever | Wrong password; check `OPS_TOKEN` / `WEBHOOK_SECRET` in `.env` |
| `uvicorn` not found | Always use `python -m uvicorn ...` |
| Red errors installing packages | Prefer Python 3.12 or 3.13 |
| Want to stop trading | **Pause** on Home, or Telegram `/stop` |

---

## Next reading

1. [PICTURE_GUIDE.md](PICTURE_GUIDE.md) — what each screen means  
2. [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md) — switch modes safely  
3. [06-telegram.md](06-telegram.md) — phone control  
4. [05-vps-deploy.md](05-vps-deploy.md) — put it on the internet  
5. [08-docs-hub.md](08-docs-hub.md) — Docs inside the website  
