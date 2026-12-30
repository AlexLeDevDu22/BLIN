# La mission, pas à pas

## Avant, chez toi (10 minutes)

1. Prends une clé USB d'au moins 1 Go, au format **ExFAT** (Utilitaire de disque → Effacer → ExFAT ; ça efface la clé).
2. Prépare la clé, en remplaçant `NOM` par son nom :
   ```bash
   mission/key.sh /Volumes/NOM
   ```
   Le script affiche les deux commandes à taper sur les PC, avec et sans clé. Garde-les en photo.

## Sur place

**1. Sur le Mac**, dans le dossier du projet, branché au secteur :
```bash
uv run python -m mission.pilot
```

**2. Sur chaque PC**, ouvre un terminal, branche la clé, et tape :
```bash
sh /run/media/*/*/start.sh
```
(C'est l'adresse des clés sous Fedora. Sous Ubuntu ou sur un Raspberry Pi : `sh /media/*/*/start.sh`.)

Quand « You can take the key out » s'affiche (quelques secondes), retire la clé et passe au suivant. Ne ferme pas le terminal, et ne verrouille pas la session :
certaines écoles la ferment toute seule, et le PC quitterait le réseau.

**3. C'est tout.** Branche autant de PC que tu veux : rien n'est prévu d'avance. Chacun dit ce qu'il a (mémoire, disque, cœurs, vitesse), et la liste des IA
possibles se met à jour sur tous les écrans à chaque arrivée. Quand tu as fini, tape **Entrée** sur le Mac. (Sinon la mission part seule 3 minutes après le dernier PC.)

Le programme choisit lui-même : le petit modèle pour tous les tests, puis le plus gros qui tient deux fois, puis le plus gros qui tient. Un PC qui arrive ou qui part
en route est pris en compte pour le modèle suivant.

| Ce qui se passe | Durée |
|---|---|
| Les PC se cherchent entre eux ; l'un devient le validateur | 1 min |
| Petit modèle : tous les tests, avec un PC tué en pleine réponse et un tricheur | 3 min |
| Le plus gros modèle qui tient deux fois, puis le plus gros qui tient | surtout le téléchargement : l'écran donne le temps restant |
| L'écran dit combien de PC de plus il faudrait pour le modèle suivant | |

**4. À la fin**, le Mac pose une question :
- `a` : tu as ajouté des PC, il regarde s'ils permettent un modèle plus gros ;
- **un chiffre** : il teste cette IA de la liste ;
- `f` : terminé. Puis `y` : tous les PC s'arrêtent, rendent leur mémoire et effacent tout. L'écran dit « 20 of 20 computers say that nothing is left ».

Pendant un test, `s` passe au suivant.

## L'écran de chaque PC, pour filmer

Mets le terminal en plein écran (F11) et agrandis un peu le texte (Ctrl et +) : le dessin s'adapte. En or, ce PC et ses couches ; chaque point de lumière est un mot qui
traverse l'IA. Le PC validateur montre toutes les lignes et les contrôles réussis. Le PC tué et le tricheur passent au rouge.

Pour le voir avant, sur le Mac, avec des chiffres inventés : `uv run python -m mission.screen`.

## Quel modèle avec combien de PC ?

C'est la mémoire libre qui décide, pas la carte graphique (cette version calcule sur le processeur). Un PC sert de validateur, les autres portent le modèle.

Le kit fait ce calcul tout seul sur place ; ce tableau sert seulement à savoir à quoi s'attendre. Les PC de 42 Paris ont 16 Go, dont sans doute 10 à 11 utilisables (estimation) si rien d'autre n'est ouvert (ferme le navigateur sur chaque PC).

| PC de 16 Go, validateur compris | Le plus gros modèle | Taille du fichier |
|---|---|---|
| 4 | Qwen3.5 35B | 12 Go |
| 7 | Qwen3.5 122B | 42 Go |
| 12 | Qwen3.5 122B, deux fois | 42 Go |
| 17 | **Qwen3.5 397B**, ou DeepSeek V4 Flash (291 milliards) | 115 Go, ou 97 Go |
| 20 | **Qwen3.5 397B**, et le 122B deux fois en meilleure qualité | 115 Go, et 77 Go |

C'est un calcul, pas une promesse. Les nombres de ces modèles sont réduits à 2, 3 ou 4 bits pour tenir ; le rapport le dit. GLM 5.3 (254 Go) ne tient pas dans
20 PC de 16 Go. DeepSeek V4 Flash a déjà répondu sur 14 ordinateurs de 16 Go chez GitHub, avec ce même kit : c'est la solution de repli la plus sûre.

## La place sur le disque

Rien ne va dans ton dossier personnel : peu importe que ton compte soit plein. Tout va sur le disque du PC (`/goinfre` ou `/var/tmp`).

- **Chaque PC** : une quinzaine de Go libres.
- **Un seul PC, le validateur : le modèle entier.** 120 Go libres pour le 397B, 101 pour DeepSeek V4 Flash, 81 pour le 122B en bonne qualité, 46 au minimum.

Le kit choisit tout seul un PC qui a cette place. Si aucun ne l'a, il le dit et prend un modèle plus petit. À regarder avant le jour J, sur deux ou trois PC :
```bash
df -h /goinfre /var/tmp
```

## Tout est propre, quoi qu'il arrive

Sur un PC, tout est dans un seul dossier, `blin-mission-…`, sur son disque local. Il disparaît :
- quand tu confirmes sur le Mac ;
- si tu fais Ctrl-C, fermes le terminal ou la session ;
- si le Mac ne répond plus depuis 45 minutes.

Seul cas à vérifier à la main : un PC éteint de force. Avec la clé, au retour : `sh /run/media/*/*/start.sh clean`.
Si le Mac s'est arrêté avant la fin : `uv run python -m mission.pilot clean`.

## Ajouter d'autres machines

- **Raspberry Pi** : la même commande que les PC (avec ou sans clé).
- **Une machine qui n'est pas à l'école** (chez toi, en 4G) : la même commande ; elle passe toute seule par notre site. Elle ralentit la ligne où elle travaille : à l'essai, 10 mots par seconde au lieu de plus de 100. Garde-la pour montrer que ça marche, pas pour le record.
- **Un Mac** : `uv run python -m mission.agent --code LE_CODE` (le code est dans le fichier `code` de la clé). Pas sur le Mac qui pilote : il a déjà du travail.
- **iPhone** : lance le pilote avec `--phones`, puis, dans l'app, Réglages → « Another test network », tape l'adresse `map` affichée en bas de l'écran du Mac (si elle commence par 192.168 ou 10, l'iPhone doit être sur le même réseau que les PC). Il ne prend part qu'aux petits modèles. **Pas encore essayé avec un vrai iPhone.**
- **Android** : il n'y a pas d'application.

## Si quelque chose bloque

| Problème | Solution |
|---|---|
| `/run/media/*/*/start.sh` introuvable | Ouvre la clé dans les fichiers, clic droit → ouvrir un terminal, puis `sh start.sh` |
| La clé est interdite sur les PC | La commande sans clé, donnée par `key.sh` |
| « No folder with 3 GB free » | `BLIN_DISK=/un/dossier/local sh /run/media/*/*/start.sh` |
| Un PC n'apparaît pas sur le Mac | Son terminal dit pourquoi, en bas |
| « 0 direct ways out of … » : les PC n'ont pas le droit de se parler (pare-feu) | Rien à faire, la mission continue : tout passe par le Mac. Mais elle est plus lente : branche le Mac au réseau par câble si tu peux |
| « Very slow, because it goes by the site » | Le Mac n'est pas sur le réseau des PC, et ils sont fermés : à l'essai, moins de 2 mots par seconde. Branche le Mac sur leur réseau (câble), puis relance |
| « A pilot already runs on this computer » | Un autre terminal du Mac pilote déjà : ferme-le d'abord |
| Le site ne répond pas | Le Mac et les PC sur le même réseau : `uv run python -m mission.pilot --local`, il dit quoi taper sur les PC avant le script |
| Une étape est trop longue | `s` sur le Mac |

Les résultats sont dans `.localnet/mission/DATE/` : `report.md` pour lire, `results.json` pour tout. Les noms des PC n'y sont pas.

Options utiles : `--hours 1` (temps total, 2 par défaut), `--expect 20` (partir dès que 20 PC sont là), `--small` (répéter avec le petit modèle seulement).
