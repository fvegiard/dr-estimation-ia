"""Emit SQL that checks the cloud functions against the local engine (returns only mismatches)."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from dre_estimation.store import Store


def main():
    rng = random.Random(7)
    s = Store()
    try:
        def choisir(requete, nombre):
            # Le générateur Python est fixé; random() de SQLite ne partage pas sa graine.
            codes = [r[0] for r in s.con.execute(requete)]
            return rng.sample(codes, min(nombre, len(codes)))

        prods = choisir("select code from products where price > 0 order by code", 200)
        prods += choisir("select code from products where price = 0 order by code", 20)
        asms = choisir("select code from assemblies order by code", 80)
        units = ["", "", "U", "C", "F", "M", "CF", "KM", "L"]
        lines = [{"code": c, "qty": rng.choice([1, 3, 12.5, 40, 250]), "unit": rng.choice(units)} for c in prods]
        lines += [{"code": c, "qty": rng.choice([1, 4, 30, 150]), "sections": rng.choice([0, 0, 2])} for c in asms]
        exp = [s.estimate([ln])["lines"][0] for ln in lines]
        cases = [ln | {"exp_m": e["material"], "exp_h": e["hours"]} for ln, e in zip(lines, exp)]
        queries = ["prise 30A 125V", "boite 4 po carre", "EMT 3/4 connector", "disjoncteur 15A 1P", "plaque 1G acier inox",
                   "cable armé 14/2 alu", "luminaire LED 4 pi", "thermostat", "interrupteur 3 voies", "TMEC 1 po", "GFI"]
        sq = [{"q": q, "exp": [r["code"] for r in s.search_products(q, 5)]} for q in queries]
        tot = s.estimate(lines, 72, 15, 10)["totals"]
        print(json.dumps({"cases": cases, "search": sq, "totals": tot, "lines": lines}))
    finally:
        s.con.close()


if __name__ == "__main__":
    main()
