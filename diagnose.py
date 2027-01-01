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

import time, zipfile, io
p = "/api/v5/Mutatiebestand/DownloadInfo"
for terug in (1, 2, 2, 3, 7, 14, 25):
    d = dt.date.today() - dt.timedelta(days=terug)
    t = time.time()
    code, body = toon(f"{p}/{d}")
    print(d, "info", code, f"{time.time()-t:.1f}s", "" if code == 200 else body[:250].decode(errors="replace"), flush=True)
    if code != 200: continue
    t = time.time()
    try:
        with urllib.request.urlopen(json.loads(body)["downloadUrl"], timeout=60) as r: data = r.read()
        print(d, "download 200", f"{time.time()-t:.1f}s", len(data) // 1024, "kB", flush=True)
    except urllib.error.HTTPError as e:
        print(d, "download", e.code, f"{time.time()-t:.1f}s", e.read(300).decode(errors="replace"), flush=True)
    except OSError as e:
        print(d, "download mislukt", f"{time.time()-t:.1f}s", e, flush=True)
    time.sleep(10)
