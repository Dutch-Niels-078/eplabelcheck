# eplabelcheck

Zoekt elke zaterdag nieuwe energielabels in Dordrecht (vrijstaand, 2-onder-1-kap, hoekwoning, minimaal 115 m2, afgelopen 30 dagen) en stuurt een pushbericht.

## Instellen
1. API-key aanvragen: https://apikey.ep-online.nl/
2. App **ntfy** installeren en abonneren op een lange, moeilijk te raden naam.
3. Settings > Secrets and variables > Actions: `EP_API_KEY` en `NTFY_TOPIC`.
4. Settings > Pages > Source: **GitHub Actions**.
5. Actions > Energielabels > Run workflow.

Filter aanpassen: `DAGEN`, `MIN_M2` en `soort()` in `check.py`.
