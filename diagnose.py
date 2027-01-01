"""Tijdelijk: toont de opbouw van het totaalbestand, zonder adressen."""
import os, collections, check
key = "".join(os.environ["EP_API_KEY"].split())
pad = check.download(check.API + "?fileType=xml", key)
namen, tellers = collections.Counter(), collections.defaultdict(collections.Counter)
for i, r in enumerate(check.records(pad)):
    namen.update(r.keys())
    for k in ("Gebouwklasse", "Gebouwtype", "Gebouwsubtype", "Pand_gebouwtype", "Pand_gebouwsubtype"):
        if k in r: tellers[k][r[k]] += 1
    for k in r:
        if "registratie" in k.lower(): tellers["datumvorm"]["".join("9" if c.isdigit() else c for c in r[k])] += 1
    if i >= 600000: break
print("VELD", namen.most_common())
for k, t in tellers.items(): print("WAARDE", k, t.most_common(30))
