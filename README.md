# MACD Bot : signaux MACD + moyenne 200 sur Telegram

Ce bot surveille l'or, le BTC/USD, le Step Index et 11 indices Volatility en **M15, M30, H1 et H4**, et envoie un message Telegram à chaque signal.
**Il ne prend aucune position.** Les prix viennent de l'API publique de Deriv : ni compte, ni MT5, ni mot de passe.

Projet indépendant de [TrendBot](https://github.com/Leandre99/Trenbot) ; seule la façon de lire Deriv et d'écrire sur
Telegram en est reprise.

## La stratégie

« Ligne bleue » = MACD (12, 26), « ligne orange » = signal (9), « moyenne 200 » = moyenne simple des 200 dernières
clôtures. À chaque passage, le bot relit tous les marchés et toutes les unités, mais il n'envoie un
signal que lorsque la bougie est fermée et que toutes les conditions sont confirmées. Pour une **vente**, tout est inversé.

**Règle du niveau 0 :** pour un achat, la bleue est au-dessus de l'orange **et les deux lignes sont au-dessus de 0**.
Pour une vente, la bleue est sous l'orange et les deux sont sous 0. Il faut en plus un de ces cas :

| Signal | Achat (prix au-dessus de la moyenne 200) |
|---|---|
| **Élan** | La bleue vient de repasser au-dessus de l'orange |
| **Cassure** | Le prix, resté 10 bougies sous la moyenne 200, vient de clôturer au-dessus (3 bougies au plus) |
| **Rebond** | Le prix, presque toujours au-dessus de la moyenne 200 (30 des 40 dernières bougies), l'a touchée il y a 12 bougies au plus, et le MACD vient de se mettre d'accord |

**Filtre contre les signaux bizarres :**
- élan et rebond : la moyenne 200 monte (plus haute qu'il y a 24 bougies) ;
- élan : le prix ne l'a pas traversée plus de 4 fois en 100 bougies (sinon le marché n'a pas de direction) ;
- cassure : pas de filtre, car la moyenne 200 tourne toujours après la cassure.

- **SL** : 2 ATR (2 fois la taille moyenne d'une bougie).
- **TP** : 4 ATR, soit 2 fois la distance du SL.
- **Sortie avant le TP** : à toi de couper quand la bleue repasse de l'autre côté de l'orange. Le bot n'annonce aucune sortie.
- Chaque signal est envoyé, même si un trade précédent est encore ouvert sur ce marché : à toi de choisir.

## Ce que disent les tests

Prix de MetaTrader (Deriv), or depuis 2011 et 9 indices Volatility, spread compris, avec le filtre et une position à la fois par marché. R = montant risqué
par trade. Il faut 33,3 % de gagnants pour être à zéro avant le spread.

| Unité | Trades | Gagnants | Moyenne par trade | Signaux par jour (13 marchés) |
|---|---|---|---|---|
| M15 | 32 333 | 33,8 % | -0,019 R (±0,015) | 18 |
| M30 | 16 158 | 32,7 % | -0,042 R (±0,022) | 9 |
| H1 | 8 160 | 33,7 % | -0,005 R (±0,031) | 4 à 5 |
| **H4** | **2 062** | **35,8 %** | **+0,066 R** (±0,062) | 1 |

Ces chiffres attendent toujours le TP ou le SL. En prenant **tous** les signaux (environ 45 par jour, dont 25 en M15) et en
coupant au croisement si le TP et le SL n'ont pas été touchés avant : M15 -0,030 R (±0,009), M30 -0,026 R (±0,012), H1 -0,011 R (±0,017),
H4 +0,029 R (±0,035) ; environ 1 trade sur 3 gagnant.

Le BTC/USD a été ajouté ensuite, avec trop peu de trades pour conclure (H1 : 46 trades en 11 mois).

H4 est la plus prometteuse, mais seulement sur la 1re moitié du passé (+0,148 R, puis -0,007 R) et après plusieurs essais
de règles : ce n'est pas une preuve.

**À lire avant de trader :**
- L'avantage **n'est pas prouvé** : M15 et M30 perdent un peu, H1 est proche de zéro, et le gain de H4 disparaît sur la 2e moitié du passé.
- Le SL et le TP ont été choisis après avoir comparé des dizaines de placements, le filtre parmi 7 : le vrai résultat peut être moins bon.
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
| `sl_atr` | distance du SL, en ATR (2) |
| `objectif_r` | distance du TP : N fois celle du SL (2) |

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
