"""python -m unittest"""
import random
import unittest
from unittest import mock

import bot
import services
from strategie import TYPES, UNITES, achats, ema, issue, miroir, tous_les_signaux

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

    def test_filtre(self):
        """Chaque signal gardé respecte le filtre, chaque signal écarté ne le respecte pas."""
        c = [x[4] for x in self.b]
        moy = {i: sum(c[i - 199:i + 1]) / 200 for i in range(199, len(c))}
        gardes = {x[0] for x in achats(self.b)}
        tous = {x[0] for x in achats(self.b, filtre=False)}
        self.assertTrue(gardes < tous)
        for i in tous:
            traverse = sum((c[k] > moy[k]) != (c[k - 1] > moy[k - 1]) for k in range(i - 99, i + 1))
            self.assertEqual(i in gardes, moy[i] > moy[i - 24] and traverse <= 4)

    def test_niveau_zero(self):
        """Achat : bleue au-dessus de l'orange, les deux au-dessus de zéro. Vente : l'inverse exact."""
        c = [x[4] for x in self.b]
        m = [p - q for p, q in zip(ema(c, 12), ema(c, 26))]
        s = ema(m, 9)
        for q in self.sig:
            i = q["index"]
            self.assertTrue(m[i] > s[i] > 0 if q["sens"] == "ACHAT" else m[i] < s[i] < 0)

    def test_ancien_signal_suivi(self):
        """Un signal « creux » envoyé avant le changement de règle est suivi jusqu'à sa fin."""
        etat = {"ouverts": {"X|H1": {"sens": "ACHAT", "type": "creux", "epoch": 0, "prix": 10, "sl": 5, "tp": 12}}}
        msgs = []
        bot.passage({**bot.DEFAUT, "marches": {"X": "X"}, "unites": ["H1"], "prevenir_fin": True}, etat, lambda m: msgs.append(m) or True,
                    {("X", H1): [(H1, 10, 13, 9, 11)]}, 2 * H1 + 60)
        self.assertIn("TP touché", msgs[0])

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
        t = self.b[i][0] + H1 + 60
        envoie = lambda m: msgs.append(m) or True
        self.assertEqual(bot.passage(cfg, etat, lambda m: False, fen(i), t), (1, 1))
        self.assertEqual((etat["ouverts"], etat["vus"]), ({}, {}))   # envoi raté : sera retenté
        bot.passage(cfg, etat, envoie, fen(i), t)
        for _ in range(2):                                       # passages suivants dans l'heure : rien à relire
            self.assertEqual(bot.passage(cfg, etat, envoie, fen(i), t), (0, 0))
        self.assertEqual(len(msgs), 1)
        self.assertIn("(H1)", msgs[0])
        fin, j = issue(s, self.b)
        bot.passage({**cfg, "types": []}, etat, envoie, fen(min(j, i + 900)), self.b[min(j, i + 900)][0] + H1 + 60)
        self.assertEqual(len(msgs), 1)                           # TP ou SL touché : compté, mais aucun message
        self.assertEqual(etat["bilans"]["H1"][fin], 1)
        vieux = {}                                               # marché fermé : pas de signal périmé
        bot.passage(cfg, vieux, lambda m: self.fail(m), fen(i), t + 5 * H1)
        self.assertEqual(vieux["vus"], {})

    def test_unites_independantes(self):
        """À 12:00 les 4 unités sont lues, à 12:15 seulement M15 ; un signal par unité, chacun dans son message."""
        cfg = {**bot.DEFAUT, "marches": {"X": "X"}}
        i = next(s["index"] for s in self.sig if s["index"] > 1000)
        t = 1_800_014_400 // 86400 * 86400 + 12 * 3600
        data = {("X", g): [(t - g * (i + 1 - k), *self.b[k][1:]) for k in range(i - 999, i + 1)] for g in UNITES.values()}
        etat, msgs = {}, []
        self.assertEqual(bot.passage(cfg, etat, lambda m: msgs.append(m) or True, data, t + 60), (4, 4))
        self.assertEqual([next(u for u in UNITES if f"({u})" in m) for m in msgs], list(UNITES))
        self.assertEqual(len(etat["ouverts"]), 4)
        self.assertEqual(bot.passage(cfg, etat, lambda m: True, {}, t + 16 * 60), (0, 1))

    def test_coupure_deriv(self):
        """Deriv coupe au milieu : ce qui est reçu est gardé, seul le reste est redemandé."""
        demandes = []

        async def faux(lot, nombre, out):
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
