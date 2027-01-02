"""Maakt voor de gekozen woonplaatsen een lijst met nieuwe energielabels uit de openbare bestanden van EP-Online."""
import json, os, re, shutil, sys, tempfile, time, zipfile, datetime as dt
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET

DAGEN = 30
API = "https://public.ep-online.nl/api/v5/Mutatiebestand/DownloadInfo"
STEDEN, UIT = "steden.json", "data"
PDOK = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free?"

def lokaal(tag): return tag.rsplit("}", 1)[-1]

def velden(elem):
    return {lokaal(e.tag): e.text.strip() for e in elem.iter() if e.text and e.text.strip()}

def soort(r):
    """Woningtype, of None voor gebouwen die geen woning zijn."""
    if r.get("Gebouwklasse") == "U": return None
    t = r.get("Gebouwtype", "").lower(); s = r.get("Gebouwsubtype", "").lower()
    if "vrijstaand" in t: return "Vrijstaand"
    if "kap" in t and ("twee" in t or "2" in t): return "2-onder-1-kap"
    if "rijwoning" in t: return "Hoekwoning" if "hoek" in t + s else "Tussenwoning"
    if "appartement" in t: return "Appartement"
    return "Overig" if t or r.get("Gebouwklasse") == "W" else None

def sleutel(r):
    return "|".join(r.get(k, "").upper() for k in
        ("Postcode", "Huisnummer", "Huisletter", "Huisnummertoevoeging", "Detailaanduiding"))

def past(r, vanaf):
    try: float(r.get("GebruiksoppervlakteThermischeZone", ""))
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
    # De handleiding noemt de kale key; lukt dat niet, dan proberen we ook "Bearer".
    for voorvoegsel in ("", "Bearer "):
        req = urllib.request.Request(url, headers={"Authorization": voorvoegsel + key})
        try:
            with urllib.request.urlopen(req, timeout=120) as res:
                info = json.load(res)
            break
        except urllib.error.HTTPError as e:
            if e.code != 401 or voorvoegsel:
                if e.code == 401:
                    print(f"Lengte van de key: {len(key)} tekens")
                    print("Antwoord van EP-Online:", e.read(300).decode(errors="replace"))
                raise
    pad = os.path.join(tempfile.gettempdir(), os.path.basename(info["bestandsnaam"]))
    with urllib.request.urlopen(info["downloadUrl"], timeout=120) as res, open(pad, "wb") as f:
        shutil.copyfileobj(res, f, 1 << 20)
    return pad

def pdok(q, filters, start=0, rows=100):
    url = PDOK + urllib.parse.urlencode(
        {"q": q, "fq": filters, "start": start, "rows": rows}, doseq=True)
    for poging in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as res:
                return json.load(res)["response"]
        except (OSError, ValueError, KeyError):
            if poging == 2: raise
            time.sleep(2 ** poging)

def adresgegevens(r):
    """Het PDOK-adres bij een label (voor de plek op de kaart); {} als het niet lukt."""
    nr = r.get("Huisnummer", "")
    try:
        docs = pdok("*:*", ["type:adres", f"postcode:{r['Postcode']}", f"huisnummer:{nr}"])["docs"]
    except (OSError, ValueError, KeyError):
        return {}
    wil = (r.get("Huisletter", "").upper(), r.get("Huisnummertoevoeging", "").upper())
    for d in docs:
        if (d.get("huisletter", "").upper(), d.get("huisnummertoevoeging", "").upper()) == wil: return d
    return docs[0] if docs else {}

def punt(adres):
    """[breedte, lengte] uit 'POINT(lengte breedte)'."""
    m = re.match(r"POINT\(([\d.]+) ([\d.]+)\)", adres.get("centroide_ll", ""))
    return [float(m[2]), float(m[1])] if m else None

def officiele_naam(invoer):
    """De schrijfwijze van PDOK, of None als de woonplaats niet bestaat."""
    for d in pdok(invoer, ["type:woonplaats"], rows=20)["docs"]:
        if d.get("woonplaatsnaam", "").lower() == invoer.lower(): return d["woonplaatsnaam"]

def postcodes(plaats, begin=""):
    """{postcode: straatnaam} voor een woonplaats."""
    filters = ["type:postcode", f'woonplaatsnaam:"{plaats}"']
    if begin: filters.append(f"postcode:{begin}*")
    res = pdok("*:*", filters)
    totaal = res["numFound"]
    if totaal > 10000 and len(begin) < 4:
        # PDOK bladert niet verder dan 10.000: splits op het begin van de postcode.
        uit = {}
        for cijfer in "0123456789": uit.update(postcodes(plaats, begin + cijfer))
        return uit
    docs = res["docs"]
    for start in range(100, totaal, 100):
        docs += pdok("*:*", filters, start)["docs"]
    # PDOK zoekt op losse woorden: "Dordrecht" vindt ook "Nieuw-Dordrecht". Alleen exact telt.
    return {d["postcode"]: d.get("straatnaam") for d in docs
            if d.get("postcode") and d.get("woonplaatsnaam") == plaats}

def slug(naam):
    return re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-")

def item(r, straat):
    nr = r.get("Huisnummer", "") + r.get("Huisletter", "")
    if r.get("Huisnummertoevoeging"): nr += "-" + r["Huisnummertoevoeging"]
    d = r["Registratiedatum"]
    return {"straat": straat or r["Postcode"], "nr": nr, "postcode": r["Postcode"],
            "soort": soort(r), "m2": round(float(r["GebruiksoppervlakteThermischeZone"])),
            "label": r.get("Energieklasse", "?"), "datum": f"{d[:4]}-{d[4:6]}-{d[6:]}"}

def main():
    key = "".join(os.environ.get("EP_API_KEY", "").split()).strip("\"'").removeprefix("Bearer") or sys.exit("EP_API_KEY ontbreekt")
    try:
        with open(STEDEN, encoding="utf-8") as f: steden = json.load(f)
    except FileNotFoundError: steden = ["Dordrecht"]
    invoer = os.environ.get("WOONPLAATS", "").strip()
    if invoer:
        naam = officiele_naam(invoer) or sys.exit(f"Woonplaats niet gevonden: {invoer}")
        if naam not in steden: steden.append(naam)

    # Eerst de postcodes van de gekozen plaatsen, zodat de rest meteen afvalt.
    adressen = {}
    for plaats in steden:
        gevonden_pc = postcodes(plaats) or sys.exit(f"Geen postcodes gevonden voor {plaats}")
        print(f"{plaats}: {len(gevonden_pc)} postcodes")
        for pc, straat in gevonden_pc.items(): adressen[pc] = (plaats, straat)

    vandaag = dt.date.today()
    vanaf = (vandaag - dt.timedelta(days=DAGEN)).strftime("%Y%m%d")
    gevonden = {}
    def neem(pad):
        for r in records(pad):
            if r.get("Postcode") in adressen: verwerk(gevonden, r, vanaf)
        os.remove(pad)

    # Het totaalbestand van de 1e van de maand, aangevuld met de dagbestanden daarna.
    print("Totaalbestand downloaden...", flush=True)
    totaal = download(API + "?fileType=xml", key)
    print(f"{os.path.getsize(totaal) >> 20} MB binnen, nu filteren...", flush=True)
    aantal = 0
    for r in records(totaal):
        aantal += 1
        if r.get("Postcode") in adressen: verwerk(gevonden, r, vanaf)
    os.remove(totaal)
    print(f"{aantal} labels gelezen", flush=True)
    if not aantal: sys.exit("Geen labels in het totaalbestand: de opbouw is anders dan verwacht.")

    ontbreekt = []
    dag = vandaag.replace(day=1)
    while dag <= vandaag:
        try:
            neem(download(f"{API}/{dag.isoformat()}", key))
            print(f"Dagbestand {dag} verwerkt", flush=True)
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"Dagbestand {dag} niet beschikbaar: {e}", flush=True)
            if dag < vandaag: ontbreekt.append(dag.isoformat())
        dag += dt.timedelta(days=1)

    plaatsen = {plaats: [] for plaats in steden}
    for r in gevonden.values():
        plaats, straat = adressen[r["Postcode"]]
        adres = adresgegevens(r)
        plaatsen[plaats].append({**item(r, straat), "punt": punt(adres),
                                 "wijk": adres.get("wijknaam") or "Wijk onbekend"})

    os.makedirs(UIT, exist_ok=True)
    for plaats, huizen in plaatsen.items():
        huizen.sort(key=lambda h: h["datum"], reverse=True)
        print(f"{plaats}: {len(huizen)} woningen")
        with open(f"{UIT}/{slug(plaats)}.json", "w", encoding="utf-8") as f:
            json.dump(huizen, f, ensure_ascii=False)
    with open(f"{UIT}/index.json", "w", encoding="utf-8") as f:
        json.dump({"bijgewerkt": vandaag.isoformat(), "dagen": DAGEN,
                   "plaatsen": sorted(plaatsen), "ontbreekt": len(ontbreekt)}, f, ensure_ascii=False)
    with open(STEDEN, "w", encoding="utf-8") as f:
        json.dump(steden, f, ensure_ascii=False, indent=1)
    with open("laatste-run.txt", "w") as f: f.write(vandaag.isoformat() + "\n")

if __name__ == "__main__": main()
