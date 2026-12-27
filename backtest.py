"""Backtest sur l'historique de Deriv.   python backtest.py [--unite H1] [--jours 80] [--spread 0.02]

Entrée à la clôture du signal, une position à la fois par marché, SL et TP dans la même bougie = perte.
Frais de nuit NON comptés. R = montant risqué par trade.
"""
import argparse
import logging
import sys

from bot import reglages
from services import bougies
from strategie import TYPES, UNITES, issue, tous_les_signaux

# Spreads en % du prix relevés dans MetaTrader (Deriv démo) le 27/12/2026 ; les autres marchés : --spread.
SPREADS = {"frxXAUUSD": 0.011, "R_10": 0.0038, "R_25": 0.011, "R_50": 0.0378, "R_75": 0.0426, "R_100": 0.0869,
           "1HZ10V": 0.0039, "1HZ15V": 0.0057, "1HZ25V": 0.007}


def ligne(nom, ts):
    n = len(ts)
    if n < 2:
        return f"{nom:<28}{n:>7}"
    net = [t["net"] for t in ts]
    m = sum(net) / n
    e = 1.96 * (sum((x - m) ** 2 for x in net) / (n - 1)) ** .5 / n ** .5
    return f"{nom:<28}{n:>7}{100 * sum(t['r'] > 0 for t in ts) / n:>9.1f} %{sum(t['r'] for t in ts) / n:>+9.3f}{m:>+9.3f} ±{e:.3f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="  %(message)s")      # avancement du téléchargement
    ap = argparse.ArgumentParser()
    ap.add_argument("--unite", choices=UNITES, default="H1")
    ap.add_argument("--jours", type=int, default=80)
    ap.add_argument("--spread", type=float, default=0.02, help="en %% du prix, pour les marchés sans spread relevé")
    a = ap.parse_args()
    cfg, tous = reglages(), []
    data = bougies([(c, UNITES[a.unite]) for c in cfg["marches"].values()], a.jours * 86400 // UNITES[a.unite])
    zero = 100 / (1 + cfg["objectif_r"])
    print(f"{a.unite}, {a.jours} jours au plus. Équilibre avant spread : {zero:.1f} % de gagnants.\n")
    print(f"{'':<28}{'Trades':>7}{'Gagnants':>11}{'Brut R':>9}{'Net R (95 %)':>17}")
    for nom, code in cfg["marches"].items():
        b, libre, ts = data.get((code, UNITES[a.unite])) or [], -1, []
        for s in tous_les_signaux(b, cfg["sl_atr"], cfg["objectif_r"], cfg["types"], cfg["filtre"]):
            if s["index"] < libre:
                continue
            fin, i = issue(s, b)
            if fin is None:
                break
            libre = i
            r = cfg["objectif_r"] if fin == "TP" else -1.0
            cout = SPREADS.get(code, a.spread) / 100 * s["prix"] / abs(s["prix"] - s["sl"])
            ts.append({"r": r, "net": r - cout, "type": s["type"]})
        tous += ts
        print(ligne(nom, ts))
    print()
    for t in TYPES:
        print(ligne(f"Type {t}", [x for x in tous if x["type"] == t]))
    print(ligne("TOTAL", tous))


if __name__ == "__main__":
    main()
