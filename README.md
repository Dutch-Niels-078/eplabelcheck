# eplabelcheck

Nieuwe energielabels (afgelopen 30 dagen) van vrijstaande woningen, 2-onder-1-kap en hoekwoningen in de gekozen woonplaatsen (`steden.json`, begint met Dordrecht).
Kies woonplaats, type en oppervlakte; exporteer als CSV. De gegevens worden elke zaterdag bijgewerkt.

## Instellen
1. API-key aanvragen: https://apikey.ep-online.nl/
2. Settings > Secrets and variables > Actions: `EP_API_KEY` en `APP_CODE` (toegangscode van de app, minimaal 10 tekens).
3. Settings > Pages > Source: **GitHub Actions**.
4. Actions > Energielabels > Run workflow.

## Woonplaats toevoegen
Actions > Energielabels > Run workflow, en vul de woonplaats in. De run haalt meteen de afgelopen 30 dagen op.

Starten kan ook vanuit de app (Data verversen) met een fine-grained token voor alleen deze repository, permissie Actions: Read and write.
