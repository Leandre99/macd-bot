"""Stratégie MACD + moyenne 200, en M15, M30, H1 et H4. Une bougie = (epoch, open, high, low, close), de la plus ancienne à la plus récente.

Les signaux sont décrits pour l'ACHAT ; pour la VENTE on inverse le signe des prix : règles exactement symétriques.

Règle du niveau 0, obligatoire pour tous les signaux : la ligne bleue (MACD) est au-dessus de l'orange (signal), et
les DEUX lignes sont au-dessus de zéro. Avec le prix au-dessus de la moyenne 200, il faut en plus un de ces cas :

cassure : le prix, resté sous la moyenne 200 pendant 10 bougies, vient de clôturer au-dessus (3 bougies au plus).
rebond  : le prix, au-dessus de la moyenne 200 pour au moins 30 des 40 dernières clôtures, est venu la toucher (à
          0,25 ATR près, dans les 12 dernières bougies), et les conditions du MACD viennent d'être toutes réunies.
elan    : la bleue vient de repasser au-dessus de l'orange, sans cassure ni rebond.

Filtre contre les signaux bizarres :
- élan et rebond : la moyenne 200 monte (plus haute qu'il y a 24 bougies) ;
- élan seulement : le prix a traversé la moyenne 200 au plus 4 fois en 100 bougies ;
- cassure : pas de filtre, car la moyenne 200 tourne toujours après la cassure.
"""
UNITES = {"M15": 900, "M30": 1800, "H1": 3600, "H4": 14400}
TYPES = ("elan", "cassure", "rebond")
NOMS = {"elan": "Élan dans la tendance", "cassure": "Cassure de la moyenne 200",
        "rebond": "Rebond sur la moyenne 200"}


def miroir(b):
    return [(t, -o, -l, -h, -c) for t, o, h, l, c in b]


def ema(x, n):
    a, out, e = 2 / (n + 1), [], None
    for v in x:
        e = v if e is None else e + a * (v - e)
        out.append(e)
    return out


def atr(b):
    """Taille moyenne des 14 dernières bougies, écarts compris (Wilder)."""
    out, a = [], None
    for i, x in enumerate(b):
        tr = x[2] - x[3] if i == 0 else max(x[2], b[i - 1][4]) - min(x[3], b[i - 1][4])
        a = tr if a is None else a + (tr - a) / 14
        out.append(a)
    return out


def achats(b, types=TYPES, filtre=True):
    """Signaux d'achat : liste de (index, type, ATR)."""
    c = [x[4] for x in b]
    m = [p - q for p, q in zip(ema(c, 12), ema(c, 26))]
    s, a = ema(m, 9), atr(b)
    somme, moy, out = 0.0, [], []
    passages = []               # nombre de traversées de la moyenne 200 depuis le début
    dessous = 0                 # clôtures de suite sous la moyenne, avant la bougie i
    cote = []                   # 1 si la clôture est au-dessus de la moyenne
    avant = False               # le MACD était-il déjà d'accord à la bougie d'avant ?
    cassure = -99               # index de la dernière cassure encore utilisable
    for i in range(len(b)):
        somme += c[i] - (c[i - 200] if i >= 200 else 0)
        moy.append(somme / 200)
        passe = i >= 200 and (c[i] > moy[i]) != (c[i - 1] > moy[i - 1])
        cote.append(int(c[i] > moy[i]))
        passages.append((passages[-1] if passages else 0) + passe)
        if i < 300:
            continue
        haut = c[i] > moy[i]
        accord = m[i] > s[i] > 0                    # bleue au-dessus de l'orange, les deux au-dessus de zéro
        croise = accord and m[i - 1] <= s[i - 1]
        if haut and dessous >= 10:
            cassure = i
        elif not haut:
            cassure = -99
        monte = moy[i] > moy[i - 24] or not filtre
        direction = passages[i] - passages[i - 100] <= 4 or not filtre
        trouve = None
        if "rebond" in types and haut and accord and not avant and monte and sum(cote[i - 40:i]) >= 30:
            if any(b[j][3] <= moy[j] + 0.25 * a[j] for j in range(i - 11, i + 1)):
                trouve = "rebond"
        if trouve is None and "elan" in types and haut and croise and monte and direction:
            trouve = "elan"
        avant = accord
        if trouve is None and "cassure" in types and haut and accord and i - cassure < 3:
            trouve = "cassure"
        if trouve and i - cassure < 3:
            cassure = -99       # une cassure = un signal
        if trouve:
            out.append((i, trouve, a[i]))
        dessous = 0 if haut else dessous + 1
    return out


def tous_les_signaux(b, sl_atr=4.0, objectif_r=2.0, types=TYPES, filtre=True):
    """Tous les signaux de b, dans l'ordre, avec prix, SL et TP."""
    out = []
    for sens, x, v in (("ACHAT", b, 1), ("VENTE", miroir(b), -1)):
        for i, t, a in achats(x, types, filtre):
            prix, d = b[i][4], sl_atr * a
            out.append({"index": i, "epoch": b[i][0], "sens": sens, "type": t, "prix": prix,
                        "sl": prix - v * d, "tp": prix + v * objectif_r * d})
    return sorted(out, key=lambda s: s["index"])


def issue(pos, b):
    """(résultat, index) : 'TP' ou 'SL' après le signal, ou (None, None). Les deux dans la même bougie = SL."""
    v = 1 if pos["sens"] == "ACHAT" else -1
    for i in range(pos.get("index", -1) + 1, len(b)):
        t, _, h, l, _ = b[i]
        if t <= pos["epoch"]:
            continue
        if (l <= pos["sl"]) if v > 0 else (h >= pos["sl"]):
            return "SL", i
        if (h >= pos["tp"]) if v > 0 else (l <= pos["tp"]):
            return "TP", i
    return None, None


def sortie(pos, b):
    """Fin d'un signal suivi : 'SL' si le stop a été touché, 'COUPE' si la bleue est repassée de l'autre côté de
    l'orange à la clôture, None s'il est toujours en cours. SL et croisement dans la même bougie = SL."""
    v = 1 if pos["sens"] == "ACHAT" else -1
    c = [x[4] for x in b]
    m = [p - q for p, q in zip(ema(c, 12), ema(c, 26))]
    s = ema(m, 9)
    for i, (t, _, h, l, _) in enumerate(b):
        if t > pos["epoch"] and ((l <= pos["sl"]) if v > 0 else (h >= pos["sl"])):
            return "SL"
        if t >= pos["epoch"] and v * (m[i] - s[i]) < 0:     # >= : signal parti en cours de bougie, annulé à sa clôture
            return "COUPE"
    return None
