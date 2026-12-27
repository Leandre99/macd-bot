"""python -m unittest"""
import random
import unittest
from unittest import mock

import bot
import services
from strategie import TYPES, UNITES, achats, ema, issue, miroir, sortie, tous_les_signaux

H1 = UNITES["H1"]


def marche(graine=11, n=6000):
    r, p, b = random.Random(graine), 1000.0, []
    for i in range(n):
        w = [p]
        for _ in range(20):
            p += r.gauss(0, .8)
            w.append(p)
        b.append((i * H1, w[0], max(w), min(w), p))
    return b


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = marche()
        cls.sig = tous_les_signaux(cls.b)

    def test_trois_types_et_prix(self):
        longue = tous_les_signaux(marche(5, 40000))      # le rebond est rare
        self.assertEqual({s["type"] for s in longue}, set(TYPES))
        for s in longue:
            self.assertEqual(s["sl"] < s["prix"] < s["tp"], s["sens"] == "ACHAT")
            self.assertAlmostEqual(abs(s["tp"] - s["prix"]), 2 * abs(s["sl"] - s["prix"]))

    def test_achat_et_vente_symetriques(self):
        autre = {"ACHAT": "VENTE", "VENTE": "ACHAT"}
        m = tous_les_signaux(miroir(self.b))
        self.assertEqual({(s["index"], s["sens"], s["type"]) for s in self.sig}, {(s["index"], autre[s["sens"]], s["type"]) for s in m})

    def test_regles(self):
        c = [x[4] for x in self.b]
        moy = lambda i: sum(c[i - 199:i + 1]) / 200
        for i, t, _ in achats(self.b):
            self.assertGreater(c[i], moy(i))
            if t == "cassure":
                j = next(k for k in range(i, i - 3, -1) if c[k - 1] <= moy(k - 1))
                self.assertTrue(all(c[k] <= moy(k) for k in range(j - 10, j)))

    def test_filtre_et_rebond(self):
        """Élan et rebond : moyenne 200 dans le bon sens. Élan : 4 traversées au plus. Rebond : moyenne touchée."""
        b = marche(5, 40000)
        c = [x[4] for x in b]
        somme, moy = 0.0, []
        for i, v in enumerate(c):
            somme += v - (c[i - 200] if i >= 200 else 0)
            moy.append(somme / 200)
        for i, t, a in achats(b):
            if t != "cassure":
                self.assertGreater(moy[i], moy[i - 24])
            if t == "elan":
                self.assertLessEqual(sum((c[k] > moy[k]) != (c[k - 1] > moy[k - 1]) for k in range(i - 99, i + 1)), 4)
            if t == "rebond":
                self.assertTrue(any(b[k][3] <= moy[k] + 0.5 * a for k in range(i - 11, i + 1)))
                self.assertGreaterEqual(sum(c[k] > moy[k] for k in range(i - 40, i)), 30)
        self.assertLess(len(achats(b)), len(achats(b, filtre=False)))

    def test_niveau_zero(self):
        """Achat : bleue au-dessus de l'orange, les deux au-dessus de zéro. Vente : l'inverse exact."""
        c = [x[4] for x in self.b]
        m = [p - q for p, q in zip(ema(c, 12), ema(c, 26))]
        s = ema(m, 9)
        for q in self.sig:
            i = q["index"]
            self.assertTrue(m[i] > s[i] > 0 if q["sens"] == "ACHAT" else m[i] < s[i] < 0)

    def test_direct_egal_backtest(self):
        """Avec 1000 bougies et sans voir la suite, le direct retrouve les signaux du backtest."""
        voulu = {(s["index"], s["sens"], s["type"]) for s in self.sig if s["index"] >= 1000}
        for i in sorted({x[0] for x in voulu} | set(range(1000, len(self.b), 50))):
            f = {(i, s["sens"], s["type"]) for s in tous_les_signaux(self.b[i - 999:i + 1]) if s["index"] == 999}
            self.assertEqual(f, {x for x in voulu if x[0] == i})

    def test_sl_avant_tp(self):
        p = {"sens": "ACHAT", "epoch": 0, "sl": 9, "tp": 12}
        self.assertEqual(issue(p, [(0, 10, 99, 1, 10), (1, 10, 11, 9.5, 10), (2, 10, 13, 8, 10)]), ("SL", 2))
        self.assertEqual(issue(p, [(1, 10, 12, 9.5, 10)]), ("TP", 0))
        self.assertEqual(issue(p, [(1, 10, 11, 9.5, 10)]), (None, None))

    def test_passage(self):
        cfg = {**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"]}
        s = next(s for s in self.sig if s["index"] > 1000)
        i, etat, msgs = s["index"], {}, []
        fen = lambda k: {("X", H1): self.b[k - 999:k + 1]}
        envoie = lambda m, r=None: msgs.append(m) or len(msgs)
        encours, ferme = self.b[i][0] + H1 - 60, self.b[i][0] + H1 + 60
        self.assertEqual(bot.passage(cfg, etat, lambda m, r=None: False, fen(i), encours), (1, 1))
        self.assertEqual(etat["envoyes"], {"X|H1": []})          # envoi raté : sera retenté
        for t in (encours, encours + 30, ferme, ferme + 300):    # tout est relu, mais un seul message
            self.assertEqual(bot.passage(cfg, etat, envoie, fen(i), t), (1, 1))
        self.assertEqual(len(msgs), 1)
        self.assertIn("(H1)", msgs[0])
        self.assertIn("SL :", msgs[0])
        self.assertIn("pas encore fermée", msgs[0])
        self.assertNotIn("TP", msgs[0])
        bot.passage(cfg, {}, envoie, fen(i), ferme)              # vu seulement après la fermeture : envoyé, sans ⏳
        self.assertNotIn("pas encore", msgs[1])
        bot.passage(cfg, {}, lambda m, r=None: self.fail(m), fen(i), ferme + 5 * H1)     # marché fermé : rien

    def test_signal_annule(self):
        """Signal parti en cours de bougie, puis annulé à la fermeture : le bot envoie COUPE."""
        s = next(s for s in self.sig if s["index"] > 1000 and s["sens"] == "ACHAT")
        i, etat, msgs = s["index"], {}, []
        cfg = {**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"]}
        envoie = lambda m, r=None: msgs.append((m, r)) or len(msgs)
        b = self.b[i - 999:i + 1]
        bot.passage(cfg, etat, envoie, {("X", H1): b}, b[-1][0] + 1800)
        t, o, h, l, c = b[-1]
        bas = c - 60
        bot.passage(cfg, etat, envoie, {("X", H1): b[:-1] + [(t, o, h, bas, bas)]}, t + H1 + 60)
        self.assertTrue(msgs[0][0].startswith("🟢"))
        self.assertIn(("COUPE" in msgs[1][0], msgs[1][1]), [(True, 1)])

    def test_tous_les_signaux_sont_envoyes(self):
        """Bougie après bougie, le bot envoie chaque signal, même si le précédent est encore en cours."""
        cfg, etat, msgs = {**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"]}, {}, []
        for i in range(1000, 1600):
            bot.passage(cfg, etat, lambda m, r=None: msgs.append(m) or len(msgs), {("X", H1): self.b[i - 999:i + 1]}, self.b[i][0] + H1 + 60)
        voulu = [s for s in self.sig if 1000 <= s["index"] < 1600]
        self.assertGreater(len(voulu), 3)
        self.assertEqual([m.split()[1] for m in msgs if "COUPE" not in m], [s["sens"] for s in voulu])

    def test_coupe_en_reponse(self):
        """Chaque « coupe » répond au bon signal, au croisement inverse ; rien si le SL a été touché avant."""
        cfg, etat, envois = {**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"]}, {}, []
        panne = [True]

        def dire(m, r=None):
            if "COUPE" in m and panne.pop() if panne else False:     # le premier « coupe » échoue une fois
                return False
            envois.append((m, r))
            return len(envois)
        for i in range(1000, 1900):
            for _ in range(2):
                bot.passage(cfg, etat, dire, {("X", H1): self.b[i - 999:i + 1]}, self.b[i][0] + H1 + 60)
        coupes = {r: m for m, r in envois if "COUPE" in m}
        self.assertEqual(len(coupes), sum("COUPE" in m for m, _ in envois))      # jamais deux fois
        signaux = [s for s in self.sig if 1000 <= s["index"] < 1800]
        numeros = [n for n, (m, _) in enumerate(envois, 1) if "COUPE" not in m]
        fins = {}
        for s, n in zip(signaux, numeros):
            fins[n] = sortie(s, self.b)
            self.assertEqual(n in coupes, fins[n] == "COUPE")
            if n in coupes:
                self.assertIn(bot.prix(s["prix"]), coupes[n])
        self.assertIn("COUPE", fins.values())

    def test_sl_touche_silence(self):
        v = {"sens": "VENTE", "epoch": 0, "prix": 10, "sl": 15, "message": 7}
        for haut, voulu in ((16, 0), (14, 1)):
            b = [(k * H1, 10, 11, 9, 10) for k in range(5)] + [(5 * H1, 10, haut, 10, 13)]
            self.assertEqual(sortie(v, b), "COUPE" if voulu else "SL")
            recus, etat = [], {"suivis": {"X|H1": [v]}}
            bot.passage({**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"]}, etat,
                        lambda m, r=None: recus.append(r) or 1, {("X", H1): b}, 6 * H1 + 60)
            self.assertEqual((recus, etat["suivis"]["X|H1"]), ([7] * voulu, []))

    def test_changement_de_version(self):
        """Mémoire d'une ancienne version (signal suivi en double, sans « envoyes ») : rien n'est renvoyé, un seul COUPE."""
        i = next(s["index"] for s in self.sig if s["index"] > 1000)
        s = next(s for s in self.sig if s["index"] == i)
        p = {k: s[k] for k in ("sens", "epoch", "prix", "sl")}
        etat, msgs = {"vus": {"X|H1": 1}, "suivis": {"X|H1": [{**p, "message": 1}, {**p, "message": 2}]}}, []
        cfg = {**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"], "types": []}
        for c in ({**cfg, "types": list(TYPES)}, cfg):
            bot.passage(c, etat, lambda m, r=None: msgs.append(m) or 3, {("X", H1): self.b[i - 999:i + 1]}, s["epoch"] + H1 + 60)
        self.assertEqual(msgs, [])
        for k in range(i + 1, i + 300):
            bot.passage(cfg, etat, lambda m, r=None: msgs.append(m) or 3, {("X", H1): self.b[k - 999:k + 1]}, self.b[k][0] + H1 + 60)
        self.assertEqual(len(msgs), int(sortie(s, self.b) == "COUPE"))

    def test_unites_independantes(self):
        """Les 4 unités sont lues à chaque passage ; un signal par unité, chacun dans son message."""
        cfg = {**bot.DEFAUT, "marches": {"X": "X"}}
        i = next(s["index"] for s in self.sig if s["index"] > 1000)
        t = 1_800_014_400 // 86400 * 86400 + 12 * 3600
        data = {("X", g): [(t - g * (i + 1 - k), *self.b[k][1:]) for k in range(i - 999, i + 1)] for g in UNITES.values()}
        etat, msgs = {}, []
        self.assertEqual(bot.passage(cfg, etat, lambda m, r=None: msgs.append(m) or len(msgs), data, t + 60), (4, 4))
        self.assertEqual([next(u for u in UNITES if f"({u})" in m) for m in msgs], list(UNITES))
        self.assertEqual(bot.passage(cfg, etat, lambda m, r=None: self.fail(m), data, t + 120), (4, 4))

    def test_coupure_deriv(self):
        """Deriv coupe au milieu : ce qui est reçu est gardé, seul le reste est redemandé."""
        demandes = []

        async def faux(lot, nombre, out, encours):
            demandes.append(list(lot))
            out[lot[0]] = ["prix"]
            if len(demandes) == 1:
                raise OSError("coupure")
            out.update({d: ["prix"] for d in lot})
        with mock.patch.object(services, "_bougies", faux), mock.patch.object(services.time, "sleep"):
            r = services.bougies([("A", 900), ("B", 900)], 10)
        self.assertEqual(demandes, [[("A", 900), ("B", 900)], [("B", 900)]])
        self.assertEqual(set(r), {("A", 900), ("B", 900)})


if __name__ == "__main__":
    unittest.main()
