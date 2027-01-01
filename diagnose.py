"""Tijdelijk: zoekt uit welke aanroep EP-Online accepteert. Toont geen key of downloadlinks."""
import json, os, datetime as dt, urllib.request, urllib.error
B = "https://public.ep-online.nl"
key = "".join(os.environ["EP_API_KEY"].split())

def toon(pad, auth=True):
    req = urllib.request.Request(B + pad, headers={"Authorization": key} if auth else {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read(400)
    except OSError as e: return None, str(e).encode()

code, body = toon("/swagger/v5/swagger.json", auth=False)
print("swagger", code)
if code == 200:
    for pad, ops in json.loads(body)["paths"].items():
        if "Mutatie" in pad:
            for m, o in ops.items():
                print(m, pad, [(p["name"], p["in"], p.get("schema")) for p in o.get("parameters", [])])

d = dt.date.today() - dt.timedelta(days=2)
p = "/api/v5/Mutatiebestand/DownloadInfo"
for pad in (p + "?fileType=xml", f"{p}/{d:%Y-%m-%d}", f"{p}/{d:%Y%m%d}", f"{p}?datum={d}", f"{p}/{d}?fileType=xml"):
    code, body = toon(pad)
    uit = json.loads(body).get("bestandsnaam") if code == 200 else body[:300].decode(errors="replace")
    print(pad, "->", code, uit, flush=True)
