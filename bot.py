"""Bot de SIGNAUX MACD + moyenne 200 en M15, M30, H1 et H4. Il n'ouvre aucune position.

    python bot.py --telegram            # une fois : branche Telegram (jeton de @BotFather)
    python bot.py --test                # message d'essai
    python bot.py --once --sans-notif   # un passage, n'envoie rien
    python bot.py --passage             # un passage avec mémoire (GitHub Actions)
    python bot.py                       # tourne en continu
"""
import argparse
import getpass
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from services import bougies, envoie, log, telegram
from strategie import NOMS, TYPES, UNITES, sortie, tous_les_signaux

ICI = Path(__file__).parent
CONFIG, ETAT = ICI / "config.json", ICI / "etat.json"
NB_BOUGIES = 1000
DEFAUT = {
    "marches": {
        "Or": "frxXAUUSD", "BTC/USD": "cryBTCUSD", "Step Index": "stpRNG",
        "Volatility 10": "R_10", "Volatility 25": "R_25", "Volatility 50": "R_50", "Volatility 75": "R_75",
        "Volatility 100": "R_100",
        "Volatility 10 (1s)": "1HZ10V", "Volatility 15 (1s)": "1HZ15V", "Volatility 25 (1s)": "1HZ25V",
        "Volatility 50 (1s)": "1HZ50V", "Volatility 75 (1s)": "1HZ75V", "Volatility 100 (1s)": "1HZ100V",
    },
    "unites": list(UNITES),     # unités surveillées : M15, M30, H1, H4
    "types": list(TYPES),       # signaux actifs : elan, cassure, rebond
    "filtre": True,             # écarte les signaux bizarres (moyenne 200 à plat ou traversée sans arrêt)
    "sl_atr": 4.0,              # SL à 4 fois la taille moyenne d'une bougie
    "objectif_r": 2.0,          # TP du backtest seulement (2 fois le SL) : les messages n'en donnent pas
    "telegram_token": "", "telegram_chat_id": "",
}


def lis(f, defaut):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else defaut


def ecris(f, x):
    f.write_text(json.dumps(x, indent=1, ensure_ascii=False), encoding="utf-8")


def reglages():
    cfg = {**DEFAUT, **lis(CONFIG, {})}
    inconnus = set(cfg["types"]) - set(TYPES)
    if inconnus:
        raise SystemExit(f"Type de signal inconnu dans config.json : {inconnus}. Choix : {TYPES}")
    inconnues = set(cfg["unites"]) - set(UNITES)
    if inconnues:
        raise SystemExit(f"Unité inconnue dans config.json : {inconnues}. Choix : {list(UNITES)}")
    for k in ("telegram_token", "telegram_chat_id"):        # secrets GitHub : jamais écrits sur disque
        cfg[k] = os.environ.get(k.upper(), "").strip() or cfg[k]
    return cfg


def prix(x):
    return f"{x:.5f}" if abs(x) < 10 else f"{x:.3f}" if abs(x) < 1000 else f"{x:.2f}"


def passage(cfg, etat, dire, data=None, maintenant=None):
    """Un passage : analyse TOUS les marchés et toutes les unités, bougie en cours comprise. Renvoie (lues, demandées).

    dire(texte, reponse) envoie le message et renvoie son numéro ; False = échec, retenté au passage suivant.
    Un même signal (marché, unité, bougie, sens) n'est envoyé qu'une fois.
    """
    maintenant = maintenant or time.time()
    envoyes = etat.setdefault("envoyes", {})    # signaux déjà envoyés pour les dernières bougies
    suivis = etat.setdefault("suivis", {})      # signaux envoyés dont il faut encore annoncer la sortie
    etat.pop("vus", None)                       # mémoire de l'ancienne version
    afaire = [(nom, code, u) for u in cfg["unites"] for nom, code in cfg["marches"].items()]
    if data is None:
        data = bougies([(code, UNITES[u]) for _, code, u in afaire], NB_BOUGIES, encours=True)
    lus = nouveaux = 0
    for nom, code, u in afaire:
        g = UNITES[u]
        b, cle = data.get((code, g)), f"{code}|{u}"
        if not b:
            continue
        lus += 1
        fermees = [x for x in b if x[0] + g <= maintenant]
        reste = []
        uniques = {(p["epoch"], p["sens"]): p for p in suivis.get(cle, [])}      # jamais deux « coupe » pour un signal
        for p in uniques.values():
            fin = sortie(p, fermees)            # la sortie, elle, attend la fermeture de la bougie
            if fin == "COUPE":
                gain = (b[-1][4] - p["prix"]) * (1 if p["sens"] == "ACHAT" else -1)
                if dire(f"✂️ COUPE {'ton achat' if p['sens'] == 'ACHAT' else 'ta vente'} {nom} ({u})\n"
                        f"Entrée : {prix(p['prix'])}\nPrix actuel : {prix(b[-1][4])} ({'en gain' if gain > 0 else 'en perte'})",
                        p["message"]):
                    continue
            elif fin == "SL":                   # SL touché : le trade est déjà fermé, aucun message
                log.info("SL touché : %s %s", p["sens"], cle)
                continue
            reste.append(p)
        suivis[cle] = reste
        # Dernière bougie fermée, puis bougie en cours. Trop vieux (marché fermé) : rien.
        deja = [x for x in envoyes.get(cle, []) if x[0] >= maintenant - 3 * g] + [list(k) for k in uniques]
        deja = [x for k, x in enumerate(deja) if x not in deja[:k]]
        for vue in ((fermees, b) if len(fermees) < len(b) else (b,)):
            if not vue or vue[-1][0] + 2 * g <= maintenant:
                continue
            for s in tous_les_signaux(vue, cfg["sl_atr"], cfg["objectif_r"], cfg["types"], cfg["filtre"]):
                if s["index"] != len(vue) - 1 or [s["epoch"], s["sens"]] in deja:
                    continue
                attente = "" if s["epoch"] + g <= maintenant else "\n⏳ Bougie pas encore fermée : peut changer"
                numero = dire(f"{'🟢' if s['sens'] == 'ACHAT' else '🔴'} {s['sens']} {nom} ({u})\n{NOMS[s['type']]}\n"
                              f"Prix : {prix(s['prix'])}\nSL : {prix(s['sl'])}{attente}")
                if numero:
                    deja.append([s["epoch"], s["sens"]])
                    suivis[cle].append({k: s[k] for k in ("sens", "epoch", "prix", "sl")} | {"message": numero})
                    nouveaux += 1
        envoyes[cle] = deja
    log.info("passage : %d séries lues sur %d, %d signaux", lus, len(afaire), nouveaux)
    return lus, len(afaire)


def branche_telegram(cfg):
    print("Copie le jeton dans Telegram (message de @BotFather), puis reviens ici.")
    jeton = getpass.getpass("Appuie sur Entrée : le jeton copié sera lu tout seul (ou colle-le, il reste invisible) : ").strip()
    if not jeton and os.name == "nt":
        jeton = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                               capture_output=True, text=True, timeout=20).stdout
    trouve = re.search(r"\d{6,}:[A-Za-z0-9_-]{30,}", jeton)      # même au milieu du message entier de @BotFather
    jeton = trouve.group() if trouve else ""
    if not jeton:
        raise SystemExit("Aucun jeton trouvé. Copie-le (il ressemble à 123456789:AA...), puis relance la commande.")
    try:
        chats = [u["message"]["chat"]["id"] for u in telegram(jeton, "getUpdates") if "message" in u]
    except RuntimeError as e:
        raise SystemExit(f"{e}. Erreur 401 ou 404 : jeton faux ou remplacé. Injoignable : réessaie dans une minute.")
    if not chats:
        raise SystemExit("Aucun message reçu : ouvre ton bot dans Telegram, appuie sur Démarrer, puis relance.")
    ecris(CONFIG, {**lis(CONFIG, {}), "telegram_token": jeton, "telegram_chat_id": str(chats[-1])})
    ok = envoie({"telegram_token": jeton, "telegram_chat_id": str(chats[-1])}, "✅ Bot MACD branché : les signaux arriveront ici.")
    print("Message d'essai envoyé." if ok else "ÉCHEC de l'envoi.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("--once", "--passage", "--test", "--telegram", "--sans-notif"):
        ap.add_argument(a, action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    cfg = reglages()
    if args.telegram:
        return branche_telegram(cfg)
    if not args.sans_notif and not (cfg["telegram_token"] and cfg["telegram_chat_id"]):
        raise SystemExit("Telegram n'est pas branché. Lance d'abord : python bot.py --telegram")
    if args.test:
        if not envoie(cfg, "✅ Essai : le bot MACD peut t'écrire."):
            raise SystemExit("ÉCHEC de l'envoi")
        return print("Message d'essai envoyé.")

    def dire(texte, reponse=None):
        log.info(texte.replace("\n", " | "))
        return True if args.sans_notif else envoie(cfg, texte, reponse)
    etat = {} if args.once else lis(ETAT, {})
    while True:
        try:
            lus, voulus = passage(cfg, etat, dire)
            if not args.once:
                ecris(ETAT, etat)
            if args.passage and voulus and not lus:
                raise SystemExit("Aucun prix reçu de Deriv")
        except Exception:  # noqa: BLE001
            log.exception("erreur pendant le passage")
            if args.once or args.passage:
                raise SystemExit(1)
        if args.once or args.passage:
            return
        time.sleep(300 - time.time() % 300 + 10)     # toutes les 5 min, 10 s après la clôture des bougies


if __name__ == "__main__":
    main()
