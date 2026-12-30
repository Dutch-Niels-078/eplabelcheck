"""Zoekt nieuwe energielabels in Dordrecht in de openbare bestanden van EP-Online."""
import json, os, sys, tempfile, zipfile, datetime as dt
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET

DAGEN, MIN_M2 = 30, 115
API = "https://public.ep-online.nl/api/v5/Mutatiebestand/DownloadInfo"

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
    try: m2 = float(r.get("Gebruiksoppervlakte_thermische_zone", "0"))
    except ValueError: return False
    pc = r.get("Postcode", "")[:4]
    return (pc.isdigit() and 3311 <= int(pc) <= 3329 and m2 >= MIN_M2
            and soort(r) is not None and r.get("Registratiedatum", "") >= vanaf)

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

def adres(r):
    """Straatnaam en woonplaats via PDOK."""
    basis = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free?"
    vbo = r.get("BAGVerblijfsobjectID")
    q = f"adresseerbaarobject_id:{vbo}" if vbo else f"{r['Postcode']} {r.get('Huisnummer','')}"
    url = basis + urllib.parse.urlencode({"q": q, "fq": "type:adres", "rows": 1})
    with urllib.request.urlopen(url, timeout=30) as res:
        docs = json.load(res)["response"]["docs"]
    return docs[0] if docs else {}

def item(r):
    a = adres(r)
    nr = r.get("Huisnummer", "") + r.get("Huisletter", "")
    if r.get("Huisnummertoevoeging"): nr += "-" + r["Huisnummertoevoeging"]
    d = r["Registratiedatum"]
    return {"id": sleutel(r), "woonplaats": a.get("woonplaatsnaam"),
            "adres": f"{a.get('straatnaam', r['Postcode'])} {nr}", "postcode": r["Postcode"],
            "soort": soort(r), "m2": round(float(r["Gebruiksoppervlakte_thermische_zone"])),
            "label": r.get("Energieklasse", "?"), "datum": f"{d[:4]}-{d[4:6]}-{d[6:]}"}

def push(tekst):
    topic = os.environ.get("NTFY_TOPIC")
    if not topic: return print("Geen NTFY_TOPIC ingesteld, dus geen push.")
    headers = {"Title": "Energielabels Dordrecht", "Tags": "house"}
    if os.environ.get("APP_URL"): headers["Click"] = os.environ["APP_URL"]
    urllib.request.urlopen(urllib.request.Request(
        "https://ntfy.sh/" + topic, data=tekst.encode(), headers=headers), timeout=30)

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

    huizen = [item(r) for r in gevonden.values()]
    huizen = [h for h in huizen if h["woonplaats"] in ("Dordrecht", None)]
    huizen.sort(key=lambda h: h["datum"], reverse=True)

    try:
        with open("results.json", encoding="utf-8") as f: oud = json.load(f)
    except FileNotFoundError: oud = {}
    bekend = set(oud.get("gemeld", []))
    for h in huizen: h["nieuw"] = h["id"] not in bekend
    nieuw = [h for h in huizen if h["nieuw"]]

    regels = [f"{h['adres']}: {h['soort']}, {h['m2']} m2, label {h['label']}" for h in nieuw[:8]]
    if len(nieuw) > 8: regels.append(f"... en nog {len(nieuw) - 8}")
    push(f"{len(nieuw)} nieuw\n" + "\n".join(regels) if nieuw else "Deze week niets nieuws.")

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump({"bijgewerkt": vandaag.isoformat(), "huizen": huizen,
                   "gemeld": sorted(bekend | {h["id"] for h in huizen})},
                  f, ensure_ascii=False, indent=1)
    print(f"{len(huizen)} huizen, waarvan {len(nieuw)} nieuw")

if __name__ == "__main__": main()
