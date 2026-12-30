"""Maakt per woonplaats een lijst met nieuwe energielabels uit de openbare bestanden van EP-Online."""
import json, os, re, sys, tempfile, time, zipfile, datetime as dt
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

DAGEN = 30
API = "https://public.ep-online.nl/api/v5/Mutatiebestand/DownloadInfo"
CACHE, UIT = "adressen.json", "data"

def lokaal(tag): return tag.rsplit("}", 1)[-1]

def velden(elem):
    return {lokaal(e.tag): e.text.strip() for e in elem.iter() if e.text and e.text.strip()}

def soort(r):
    t = r.get("Gebouwtype", "").lower(); s = r.get("Gebouwsubtype", "").lower()
    if "vrijstaand" in t: return "Vrijstaand"
    if "kap" in t and ("twee" in t or "2" in t): return "2-onder-1-kap"
    if "rijwoning" in t and "hoek" in t + s: return "Hoekwoning"
    return None

def sleutel(r):
    return "|".join(r.get(k, "").upper() for k in
        ("Postcode", "Huisnummer", "Huisletter", "Huisnummertoevoeging", "Detailaanduiding"))

def past(r, vanaf):
    try: float(r.get("Gebruiksoppervlakte_thermische_zone", ""))
    except ValueError: return False
    return bool(r.get("Postcode")) and soort(r) is not None and r.get("Registratiedatum", "") >= vanaf

def records(zpad):
    """Leest XML uit de zip als stroom, zodat ook het grote totaalbestand past."""
    with zipfile.ZipFile(zpad) as z:
        for naam in z.namelist():
            if not naam.lower().endswith(".xml"): continue
            with z.open(naam) as f:
                pad = []
                for event, el in ET.iterparse(f, events=("start", "end")):
                    if event == "start": pad.append(el); continue
                    pad.pop()
                    tag = lokaal(el.tag)
                    in_mutatie = any(lokaal(p.tag) == "Mutatiebericht" for p in pad)
                    if tag == "Mutatiebericht" or (tag == "Pandcertificaat" and not in_mutatie):
                        r = velden(el)
                        yield r
                        if pad: pad[-1].remove(el)

def verwerk(gevonden, r, vanaf):
    k = sleutel(r)
    if r.get("Stuurcode") == "2" or not past(r, vanaf): gevonden.pop(k, None)
    else: gevonden[k] = r

def download(url, key):
    req = urllib.request.Request(url, headers={"Authorization": key})
    with urllib.request.urlopen(req, timeout=120) as res:
        info = json.load(res)
    pad = os.path.join(tempfile.gettempdir(), os.path.basename(info["bestandsnaam"]))
    urllib.request.urlretrieve(info["downloadUrl"], pad)
    return pad

def zoek(postcode):
    """[straatnaam, woonplaats] via PDOK; None als de dienst niet antwoordt."""
    url = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free?" + urllib.parse.urlencode(
        {"q": f"postcode:{postcode}", "fq": "type:postcode", "rows": 1})
    for poging in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as res:
                docs = json.load(res)["response"]["docs"]
            d = docs[0] if docs else {}
            return [d.get("straatnaam"), d.get("woonplaatsnaam")]
        except (OSError, ValueError, KeyError):
            time.sleep(2 ** poging)
    return None

def slug(naam):
    return re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-")

def item(r, straat):
    nr = r.get("Huisnummer", "") + r.get("Huisletter", "")
    if r.get("Huisnummertoevoeging"): nr += "-" + r["Huisnummertoevoeging"]
    d = r["Registratiedatum"]
    return {"straat": straat or r["Postcode"], "nr": nr, "postcode": r["Postcode"],
            "soort": soort(r), "m2": round(float(r["Gebruiksoppervlakte_thermische_zone"])),
            "label": r.get("Energieklasse", "?"), "datum": f"{d[:4]}-{d[4:6]}-{d[6:]}"}

def main():
    key = os.environ.get("EP_API_KEY") or sys.exit("EP_API_KEY ontbreekt")
    vandaag = dt.date.today()
    vanaf = (vandaag - dt.timedelta(days=DAGEN)).strftime("%Y%m%d")
    gevonden = {}

    totaal = download(API + "?fileType=xml", key)
    for r in records(totaal): verwerk(gevonden, r, vanaf)
    os.remove(totaal)

    dag = vandaag.replace(day=1)
    while dag <= vandaag:
        try:
            pad = download(f"{API}/{dag.isoformat()}", key)
        except urllib.error.HTTPError:
            # Het bestand van vandaag kan nog ontbreken; oudere gaten zijn een fout.
            if dag == vandaag: break
            raise
        for r in records(pad): verwerk(gevonden, r, vanaf)
        os.remove(pad)
        dag += dt.timedelta(days=1)
    if not gevonden:
        sys.exit("Geen enkele woning gevonden: controleer de veldnamen in het bestand.")

    try:
        with open(CACHE, encoding="utf-8") as f: cache = json.load(f)
    except FileNotFoundError: cache = {}
    nodig = sorted({r["Postcode"] for r in gevonden.values()} - cache.keys())
    print(f"{len(gevonden)} woningen, {len(nodig)} postcodes opzoeken")
    with ThreadPoolExecutor(8) as pool:
        for pc, adres in zip(nodig, pool.map(zoek, nodig)):
            if adres: cache[pc] = adres
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)

    plaatsen, zonder = {}, 0
    for r in gevonden.values():
        straat, plaats = cache.get(r["Postcode"]) or [None, None]
        if plaats: plaatsen.setdefault(plaats, []).append(item(r, straat))
        else: zonder += 1
    print(f"{zonder} woningen zonder woonplaats overgeslagen")
    if zonder > len(gevonden) * 0.2:
        sys.exit("Te veel adressen niet gevonden bij PDOK; de oude lijst blijft staan.")

    os.makedirs(UIT, exist_ok=True)
    for plaats, huizen in plaatsen.items():
        huizen.sort(key=lambda h: h["datum"], reverse=True)
        with open(f"{UIT}/{slug(plaats)}.json", "w", encoding="utf-8") as f:
            json.dump(huizen, f, ensure_ascii=False)
    with open(f"{UIT}/index.json", "w", encoding="utf-8") as f:
        json.dump({"bijgewerkt": vandaag.isoformat(), "dagen": DAGEN,
                   "plaatsen": sorted(plaatsen)}, f, ensure_ascii=False)
    print(f"{len(plaatsen)} woonplaatsen geschreven")

if __name__ == "__main__": main()
