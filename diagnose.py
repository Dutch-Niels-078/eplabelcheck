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
for terug in (1, 2, 3, 5, 7, 10, 14, 20, 25, 30):
    d = dt.date.today() - dt.timedelta(days=terug)
    t = time.time()
    code, body = toon(f"{p}/{d}")
    uit = body[:250].decode(errors="replace")
    if code == 200:
        info = json.loads(body)
        with urllib.request.urlopen(info["downloadUrl"], timeout=60) as r: data = r.read()
        z = zipfile.ZipFile(io.BytesIO(data))
        uit = f"{len(data)//1024} kB, " + ", ".join(f"{i.filename} {i.file_size//1024} kB" for i in z.infolist())
    print(d, code, f"{time.time()-t:.1f}s", uit, flush=True)
