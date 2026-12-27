# MACD Bot : signaux MACD + moyenne 200 sur Telegram

Ce bot surveille l'or, le Step Index et 11 indices Volatility en **H1**, et envoie un message Telegram à chaque signal.
**Il ne prend aucune position.** Les prix viennent de l'API publique de Deriv : ni compte, ni MT5, ni mot de passe.

Projet indépendant de [TrendBot](https://github.com/Leandre99/Trenbot) ; seule la façon de lire Deriv et d'écrire sur
Telegram en est reprise.

## La stratégie

« Ligne bleue » = MACD (12, 26), « ligne orange » = signal (9), « moyenne 200 » = moyenne simple des 200 dernières
clôtures. Seules les bougies terminées comptent. Pour une **vente**, tout est inversé.

| Signal | Achat |
|---|---|
| **Creux** | Le prix est au-dessus de la moyenne 200 et la bleue passe au-dessus de l'orange, **sous zéro** |
| **Cassure** | Le prix, resté 10 bougies sous la moyenne 200, clôture au-dessus, et la bleue est au-dessus de l'orange (les deux en 3 bougies au plus) |
| **Rebond** | Le prix, resté 20 bougies au-dessus de la moyenne 200, vient la toucher, puis la bleue repasse au-dessus de l'orange |

**Filtre contre les signaux bizarres.** Un achat n'est envoyé que si :
- la ligne bleue est au-dessus de l'orange (MACD et prix d'accord) ;
- la moyenne 200 monte (plus haute qu'il y a 24 bougies) ;
- le prix ne l'a pas traversée plus de 4 fois en 100 bougies (sinon le marché n'a pas de direction).

- **SL** : 4 ATR (4 fois la taille moyenne d'une bougie).
- **TP** : 2 fois la distance du SL.
- Un seul signal suivi à la fois par marché. Le bot prévient quand le TP ou le SL est touché et tient un bilan par type.

## Ce que disent les tests

Prix H1 de MetaTrader (Deriv), or depuis 2011 et 8 indices Volatility, spread compris, une position à la fois par
marché. R = montant risqué par trade.

| | Trades | Gagnants | Moyenne par trade |
|---|---|---|---|
| **Avec filtre (réglage du bot)** | **3 276** | **35,3 %** | **+0,050 R (±0,049)** |
| dont creux | 2 567 | 35,2 % | +0,048 R (±0,055) |
| dont cassure | 474 | 36,7 % | +0,093 R (±0,130) |
| dont rebond | 235 | 33,2 % | -0,013 R (±0,181) |
| Sans filtre | 4 315 | 35,8 % | +0,066 R (±0,043) |

Le filtre donne moins de signaux et des signaux plus propres, mais il n'améliore pas le gain moyen dans ce test.

**À lire avant de trader :**
- L'avantage **n'est pas prouvé** : la marge d'erreur est presque aussi grande que le gain.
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
   secret `GITHUB_TOKEN` (jeton fine-grained, ce dépôt seulement, « Actions : Read and write ») et le cron `1,11 * * * *`.

Sans horloge, GitHub peut retarder ou sauter des passages : un signal peut arriver en retard, ou manquer si aucun passage n'a lieu
dans l'heure. Un dépôt **public** est gratuit ; un dépôt privé a un quota de minutes. N'utilise pas le bot sur ton PC et
sur GitHub en même temps, sinon tu reçois tout en double.

## Réglages (`config.json`)

| Clé | Rôle |
|---|---|
| `marches` | nom affiché -> code Deriv |
| `types` | signaux actifs : `creux`, `cassure`, `rebond` |
| `filtre` | `true` : écarte les signaux bizarres ; `false` : les envoie tous |
| `sl_atr` | distance du SL, en ATR (4) |
| `objectif_r` | TP = N fois la distance du SL (2) |

`config.json` n'est pas envoyé sur GitHub : pour changer un réglage là-bas, modifie `DEFAUT` dans `bot.py`.

## Fichiers

| Fichier | Rôle |
|---|---|
| `strategie.py` | les règles : signaux, SL, TP |
| `services.py` | prix Deriv et messages Telegram |
| `bot.py` | la surveillance |
| `backtest.py` | test sur le passé : `python backtest.py --jours 80` (plus de 80 jours : lent, Deriv limite les demandes) |
| `test_bot.py` | vérifications : `python -m unittest` |
| `cloudflare/worker.js` | horloge : réveille GitHub chaque heure |
| `.github/workflows/` | passages automatiques et tests sur GitHub |
