# MACD Bot : signaux MACD + moyenne 200 sur Telegram

Ce bot surveille l'or, le BTC/USD, le Step Index et 11 indices Volatility en **M15, M30, H1 et H4**, et envoie un message Telegram à chaque signal.
**Il ne prend aucune position.** Les prix viennent de l'API publique de Deriv : ni compte, ni MT5, ni mot de passe.

Projet indépendant de [TrendBot](https://github.com/Leandre99/Trenbot) ; seule la façon de lire Deriv et d'écrire sur
Telegram en est reprise.

## La stratégie

« Ligne bleue » = MACD (12, 26), « ligne orange » = signal (9), « moyenne 200 » = moyenne simple des 200 dernières
clôtures. Seules les bougies terminées comptent. Pour une **vente**, tout est inversé.

**Règle du niveau 0 :** pour un achat, la bleue est au-dessus de l'orange **et les deux lignes sont au-dessus de 0**.
Pour une vente, la bleue est sous l'orange et les deux sont sous 0. Il faut en plus un de ces cas :

| Signal | Achat (prix au-dessus de la moyenne 200) |
|---|---|
| **Élan** | La bleue vient de repasser au-dessus de l'orange |
| **Cassure** | Le prix, resté 10 bougies sous la moyenne 200, vient de clôturer au-dessus (3 bougies au plus) |
| **Rebond** | Le prix, resté 20 bougies au-dessus de la moyenne 200, est venu la toucher, puis la bleue repasse au-dessus de l'orange |

**Filtre contre les signaux bizarres.** Un achat n'est envoyé que si :
- la ligne bleue est au-dessus de l'orange (MACD et prix d'accord) ;
- la moyenne 200 monte (plus haute qu'il y a 24 bougies) ;
- le prix ne l'a pas traversée plus de 4 fois en 100 bougies (sinon le marché n'a pas de direction).

- **SL** : 4 ATR (4 fois la taille moyenne d'une bougie).
- **TP** : 2 fois la distance du SL.
- Un seul signal suivi à la fois par marché et par unité. Tant que son TP ou son SL n'est pas touché, le
  bot n'en envoie pas d'autre sur ce marché et cette unité. Il n'envoie pas de message quand il est touché.

## Ce que disent les tests

Prix de MetaTrader (Deriv), or depuis 2011 et 9 indices Volatility, spread compris, avec le filtre. R = montant risqué
par trade. Il faut 33,3 % de gagnants pour être à zéro avant le spread.

| Unité | Trades | Gagnants | Moyenne par trade | Signaux par jour (13 marchés) |
|---|---|---|---|---|
| M15 | 10 018 | 33,3 % | -0,016 R (±0,028) | 5 à 6 |
| M30 | 5 027 | 34,0 % | +0,009 R (±0,039) | 3 |
| H1 | 2 559 | 33,8 % | +0,005 R (±0,055) | 1 à 2 |
| **H4** | **623** | **36,4 %** | **+0,089 R** (±0,113) | 1 tous les 3 jours |

Le BTC/USD a été ajouté ensuite, avec trop peu de trades pour conclure (H1 : 46 trades en 11 mois).

Aucune unité n'est prouvée gagnante ; H4 est la plus prometteuse. L'ancienne règle (croisement du côté opposé de 0)
donnait +0,058 R en H1 et +0,012 R en H4.

**À lire avant de trader :**
- L'avantage **n'est pas prouvé** : la marge d'erreur est plus grande que le gain sur toutes les unités.
- Le SL et le TP ont été choisis parmi 30 placements, le filtre parmi 7 : le vrai résultat peut être moins bon.
- Les **frais de nuit ne sont pas comptés**, alors que les positions peuvent durer plusieurs jours.
- Environ 2 trades sur 3 sont perdants, avec de longues séries de pertes. **À utiliser en démo d'abord.** Ceci n'est pas un conseil financier.

## Installation

```bash
pip install -r requirements.txt
python bot.py --once --sans-notif     # essai : lit les marchés, n'envoie rien
```

### Telegram
1. Écris à **@BotFather**, envoie `/newbot`, garde le jeton. **Ne le partage avec personne.**
2. Ouvre ton nouveau bot et appuie sur **Démarrer**.
3. `python bot.py --telegram`, puis colle le jeton. Il est rangé dans `config.json`, qui ne part jamais sur GitHub.

### Sur ton PC
```bash
python bot.py                         # tourne en continu, tant que le PC est allumé
```

### Sur GitHub, sans PC allumé
1. Dans le dépôt : **Settings → Secrets and variables → Actions → New repository secret**.
   Crée `TELEGRAM_TOKEN` et `TELEGRAM_CHAT_ID` (les deux valeurs sont dans ton `config.json`).
2. Onglet **Actions → signaux → Run workflow**, coche « Envoyer seulement un message d'essai ».
3. Ensuite le bot passe tout seul plusieurs fois par heure.

4. Horloge Cloudflare (conseillé) : crée un worker, colle [`cloudflare/worker.js`](cloudflare/worker.js), ajoute le
   secret `GITHUB_TOKEN` (jeton fine-grained, ce dépôt seulement, « Actions : Read and write ») et le cron
   `1,6,16,21,31,36,46,51 * * * *`.

Sans horloge, GitHub peut retarder ou sauter des passages : un signal peut arriver en retard, ou manquer si aucun passage n'a lieu
avant la fermeture de la bougie suivante. Un dépôt **public** est gratuit ; un dépôt privé a un quota de minutes. N'utilise pas le bot sur ton PC et
sur GitHub en même temps, sinon tu reçois tout en double.

## Réglages (`config.json`)

| Clé | Rôle |
|---|---|
| `marches` | nom affiché -> code Deriv |
| `unites` | unités surveillées : `M15`, `M30`, `H1`, `H4` |
| `types` | signaux actifs : `elan`, `cassure`, `rebond` |
| `filtre` | `true` : écarte les signaux bizarres ; `false` : les envoie tous |
| `prevenir_fin` | `true` : un message aussi quand le TP ou le SL est touché, avec le bilan (`false`) |
| `sl_atr` | distance du SL, en ATR (4) |
| `objectif_r` | TP = N fois la distance du SL (2) |

`config.json` n'est pas envoyé sur GitHub : pour changer un réglage là-bas, modifie `DEFAUT` dans `bot.py`.

## Fichiers

| Fichier | Rôle |
|---|---|
| `strategie.py` | les règles : signaux, SL, TP |
| `services.py` | prix Deriv et messages Telegram |
| `bot.py` | la surveillance |
| `backtest.py` | test sur le passé : `python backtest.py --unite H1 --jours 80` (plus de 2000 bougies : lent, Deriv limite les demandes) |
| `test_bot.py` | vérifications : `python -m unittest` |
| `cloudflare/worker.js` | horloge : réveille GitHub après chaque bougie M15 |
| `.github/workflows/` | passages automatiques et tests sur GitHub |
