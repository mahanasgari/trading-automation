# Implement this on your VPS

Put the bot on a public server so TradingView can reach your webhook over HTTPS.

## Requirements

- Ubuntu 22.04+ VPS
- Domain DNS A-record pointing to the VPS IP
- Ports 80 and 443 open

## Steps

1. Copy the project to `/opt/lbank-bot` (must contain `backend/` and `docs/`).
2. Run the installer:

```bash
sudo bash /opt/lbank-bot/backend/deploy/install.sh /opt/lbank-bot
```

3. Edit `/opt/lbank-bot/backend/.env` using [`../backend/deploy/ENV_CHECKLIST.md`](../backend/deploy/ENV_CHECKLIST.md).
4. Configure nginx + TLS:

```bash
sudo cp /opt/lbank-bot/backend/deploy/nginx-webhook.conf /etc/nginx/sites-available/lbank-bot
sudo nano /etc/nginx/sites-available/lbank-bot   # set YOUR_DOMAIN
sudo ln -sf /etc/nginx/sites-available/lbank-bot /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d YOUR_DOMAIN
```

5. TradingView webhook:

```text
https://YOUR_DOMAIN/signal?token=YOUR_WEBHOOK_SECRET
```

6. Dashboard + Docs: `https://YOUR_DOMAIN/ui` and `https://YOUR_DOMAIN/ui/docs`

## Process control (true start / stop of the app)

| Action | Command |
|--------|---------|
| Status | `sudo systemctl status lbank-bot` |
| Follow logs | `sudo journalctl -u lbank-bot -f` |
| Restart | `sudo systemctl restart lbank-bot` |
| Stop process | `sudo systemctl stop lbank-bot` |
| Start process | `sudo systemctl start lbank-bot` |

Telegram `/stop` and `/start` only **pause/resume trading** inside a running process — they do not replace `systemctl`. See [06-telegram.md](06-telegram.md).

## Security

- Never expose the SQLite DB publicly
- Use strong `WEBHOOK_SECRET` / `OPS_TOKEN`
- Prefer IP whitelist on LBank API keys
- Keep uvicorn bound to `127.0.0.1` behind nginx

## Related

- [01-tradingview-webhook.md](01-tradingview-webhook.md) · [03-lbank-api.md](03-lbank-api.md) · [DEMO_TO_LIVE.md](DEMO_TO_LIVE.md)
