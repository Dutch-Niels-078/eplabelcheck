"""Haalt de data van de huidige site op, zodat alleen de app opnieuw gepubliceerd kan worden."""
import json, os, sys, urllib.request
from check import slug

def haal(site):
    def lees(naam):
        with urllib.request.urlopen(f"{site}data/{naam}.json", timeout=60) as r: return r.read()
    os.makedirs("data", exist_ok=True)
    index = lees("index")
    namen = ["index"] + [slug(p) for p in json.loads(index)["plaatsen"]]
    for naam in namen:
        with open(f"data/{naam}.json", "wb") as f: f.write(lees(naam))
    print(f"{len(namen) - 1} woonplaatsen opgehaald")

if __name__ == "__main__": haal(sys.argv[1])
