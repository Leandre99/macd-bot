"""Prix (API publique de Deriv, sans compte) et messages Telegram. Repris et allégé de TrendBot."""
import asyncio
import json
import logging
import time
import urllib.error
import urllib.request

import websockets
import websockets.exceptions

WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
log = logging.getLogger("macd")


async def _demande(ws, code, unite, fin, nombre):
    """Une page de bougies (Deriv en renvoie 2000 au plus). Attend si Deriv demande de ralentir."""
    for essai in range(8):
        await ws.send(json.dumps({"ticks_history": code, "count": nombre, "end": str(fin),
                                  "granularity": unite, "style": "candles"}))
        r = json.loads(await asyncio.wait_for(ws.recv(), 30))
        erreur = r.get("error", {}).get("message")
        if not erreur:
            return [(int(x["epoch"]), *(float(x[k]) for k in ("open", "high", "low", "close"))) for x in r["candles"]]
        if "rate limit" not in erreur:
            raise ValueError(erreur)
        await asyncio.sleep(min(30, 4 * 2 ** essai))      # insister trop vite fait couper la connexion
    raise ValueError("Deriv limite les demandes")


async def _bougies(demandes, nombre, out, encours):
    async with websockets.connect(WS_URL, open_timeout=20, close_timeout=5, max_size=2 ** 24) as ws:
        for code, unite in demandes:
            fin, recu = int(time.time()), {}
            try:
                while len(recu) < nombre:
                    page = [x for x in await _demande(ws, code, unite, fin, min(2000, nombre - len(recu) + 1)) if x[0] <= fin]
                    if not page:
                        break
                    recu.update({x[0]: x for x in page})
                    fin = page[0][0] - 1
            except ValueError as e:
                log.warning("%s (%d s) : %s", code, unite, e)
            if nombre > 2000:
                log.info("%s : %d bougies reçues", code, len(recu))
            maintenant = time.time()
            out[code, unite] = [recu[t] for t in sorted(recu) if encours or t + unite <= maintenant][-nombre:]


def bougies(demandes, nombre, encours=False):
    """demandes = [(code, secondes)] -> {(code, secondes): bougies}. encours : avec la bougie pas encore fermée. Si Deriv coupe : nouvel essai après 20 s,
    seulement pour ce qui manque ; ce qui est déjà reçu est gardé."""
    out = {}
    for essai in range(2):
        try:
            asyncio.run(_bougies([d for d in demandes if d not in out], nombre, out, encours))
            break
        except (websockets.exceptions.WebSocketException, OSError, asyncio.TimeoutError) as e:
            log.warning("Deriv injoignable : %s", e)
            if essai == 0:
                time.sleep(20)
    return out


def telegram(jeton, methode, **donnees):
    """Appel à Telegram, 3 essais si la connexion coupe ; le jeton n'apparaît jamais dans les erreurs."""
    req = urllib.request.Request(f"https://api.telegram.org/bot{jeton}/{methode}", json.dumps(donnees).encode(),
                                 {"Content-Type": "application/json"})
    for essai in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)["result"]
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Telegram refuse (erreur {e.code})") from None
        except OSError:
            if essai < 2:
                time.sleep(3)
    raise RuntimeError("Telegram injoignable")


def envoie(cfg, texte, reponse=None):
    """Envoie et renvoie le numéro du message (False si échec). reponse = numéro du message auquel répondre."""
    plus = {"reply_parameters": {"message_id": reponse, "allow_sending_without_reply": True}} if reponse else {}
    try:
        return telegram(cfg["telegram_token"], "sendMessage", chat_id=cfg["telegram_chat_id"], text=texte, **plus)["message_id"]
    except RuntimeError as e:
        log.error("message non envoyé : %s", e)
        return False
