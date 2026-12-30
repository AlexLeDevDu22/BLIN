# BLIN — Bittensor Lightweight Intelligence Network
## Feuille de route, état de l'art et questions à trancher

*Rédigé le 13 décembre 2026. Document de travail : on le met à jour au fil des décisions.*

---

## 0. Le hackathon en 30 secondes (ce qui conditionne tout)

| Élément | Valeur |
|---|---|
| Track visée | **Track 1 — Build a Subnet** (11 000 $ : 7k / 2k / 1k + incubation Bitstarter) |
| Livrable obligatoire Track 1 | **Subnet live sur le testnet Bittensor + son NetUID**, repo GitHub open-source, vidéo démo, pitch court (deck ou texte avec go-to-market) |
| Checkpoint #2 « Working Prototype » | **13 → 22 déc. 2026, 23:59 UTC+8 (= 16:59 Paris)** — **soumis le 22 déc. à 08:39** (formulaire Typeform) |
| Pause | 22 déc. → 3 janv. |
| Phase finale | 3 → 18 janv. |
| **Soumission finale** | **19 janv. 2027, 23:59 UTC+8 (= 16:59 Paris)**, relu sur HackQuest le 22 déc. (la date était le 12 janv.). Les dates internes du plan ne bougent pas : la semaine gagnée est de la marge. |
| Résultats | 16 janv. 2027 (date d'avant le report de la soumission : à relire sur HackQuest) |

**Grille de notation Track 1 (c'est elle qui doit guider nos priorités) :**

| Critère | Poids | Ce que ça veut dire pour nous |
|---|---|---|
| **Design du mécanisme d'incitation** | **30 %** | Le cœur : comment on note et paie les mineurs, et pourquoi c'est dur à tricher. |
| **Exécution technique** | **25 %** | Ça tourne vraiment sur testnet, et le code correspond au mécanisme décrit. |
| Pertinence marché / potentiel commercial | 15 % | Qui paie pour ces tokens ? |
| Adéquation à Bittensor | 10 % | Pourquoi ça a besoin d'incitations décentralisées ? |
| Scalabilité / soutenabilité économique | 10 % | Ça tient à 1 000 nœuds ? |
| Go-to-market | 10 % | Plan pour passer du testnet au mainnet et à des clients. |

➡️ **55 % de la note = mécanisme d'incitation + que ça marche sur testnet.** La vitesse brute d'inférence n'est pas notée en tant que telle. On ne doit pas se perdre dans l'optimisation bas niveau avant d'avoir un subnet complet qui tourne.

Jury : Bitstarter, General Tensor, Yuma Group, et des fondateurs des subnets 114 (Dendrites), 44 (Score) et 80 (Openroboto). Ce sont des gens qui ont construit des subnets : ils repèrent tout de suite un mécanisme naïf ou facile à exploiter.

---

## 1. Comprendre Bittensor (pour pouvoir l'expliquer)

- **Bittensor** = une blockchain (*subtensor*) qui distribue un token, le **TAO**, à des « marchés » appelés **subnets**.
- Chaque **subnet** produit une marchandise numérique (ici : du texte généré par des LLM) et définit **ses propres règles de notation**.
- **Mineurs** : ils produisent le travail (chez nous : faire tourner des morceaux de LLM).
- **Validateurs** : ils envoient des tâches aux mineurs, notent les réponses, et écrivent régulièrement sur la blockchain un **vecteur de poids** (« le mineur 3 vaut 12 %, le 7 vaut 4 %… »).
- Le consensus **Yuma** combine les poids de tous les validateurs (pondérés par leur stake) et en déduit la part des émissions de chaque mineur. Un validateur qui note n'importe comment s'écarte du consensus et perd des récompenses.
- Depuis **dTAO** (2025), chaque subnet a son propre token « alpha ». Les stakers achètent l'alpha des subnets qu'ils jugent utiles, ce qui oriente les émissions.
- **Le code qu'on écrit pour un subnet** = (1) un programme *miner*, (2) un programme *validator*, (3) le protocole entre les deux (les *Synapses*), (4) **la fonction de score**. La blockchain, elle, existe déjà.

**Pour développer sans plusieurs machines :** Bittensor fournit un **localnet**, une blockchain privée qui tourne dans Docker sur ton Mac (blocs rapides, faux TAO illimités). On y crée notre subnet, on y enregistre 1 validateur + N mineurs (chacun = un processus avec sa propre clé), et tout se passe comme sur le vrai réseau. Ensuite on déploie le même code sur le **testnet** public.

---

## 2. Ce qui existe déjà (on ne réinvente pas la roue)

### 2.1 Les subnets d'inférence LLM actuels
| Subnet | Ce qu'il fait | Ce qu'on en retient |
|---|---|---|
| **Chutes (SN64)** | Le subnet d'inférence le plus utilisé : « serverless » pour modèles open source, gros fournisseur sur OpenRouter (des dizaines de milliards de tokens/jour revendiqués). Mineurs = clusters GPU (Kubernetes). | Le modèle commercial (API compatible OpenAI, présence sur OpenRouter). **C'est très probablement le subnet auquel tu pensais.** |
| **Targon (SN4, Manifold Labs)** | Inférence vérifiable + marché de GPU, orienté entreprise. | L'importance de la **vérification** (prouver que le mineur a bien fait tourner le bon modèle). |
| **IOTA (SN9, Macrocosmos)** | **Entraînement** d'un LLM découpé en couches entre mineurs hétérogènes (pipeline parallèle), avec **compression des activations jusqu'à 128×**. | Le précédent le plus proche de notre architecture, mais pour l'entraînement. Preuve que le découpage en couches entre mineurs Bittensor marche. |
| **Engy (SN53)** | Dit avoir servi Kimi K3 (2,8 T paramètres) à 20 tok/s sur 80 RTX 5090 : 10 serveurs de 8 cartes, reliés en Ethernet 25 Gb/s. Contrôle par empreintes (TOPLOC). | **Concurrent direct depuis la nouvelle directive.** Chez eux, chaque mineur porte le modèle entier avec ses propres cartes. **Chez BLIN, chacun apporte une seule machine et des inconnus se partagent le modèle par internet.** Repo `hanlinai/engy`. |

Constat général : les subnets d'inférence populaires sont devenus un marché de **matériel professionnel**. C'est exactement l'angle de BLIN.

### 2.2 Les projets qui coupent un modèle entre des machines éloignées *(relu à la source le 23 déc.)*
| Projet | Ce qu'il fait | Ce qu'on en retient |
|---|---|---|
| **[Shard](https://github.com/leyten/shard)** (moteur de c0mpute.ai) | DeepSeek V4 Flash sur six RTX 5090 dans quatre pays d'Europe, à 30 tok/s pour une personne ; reçus signés | Le plus proche de nous. Partis de 1,9 tok/s : les liens directs, puis un brouillon sur la dernière machine et plusieurs passages en vol ont fait le reste. |
| **[Lampas](https://pluralis.ai/blog/decentralized-serving-of-1t-models/)** (Pluralis, publié le 16 déc.) | DeepSeek V4 Pro sur 11 cartes de 96 Go louées dans 7 pays d'Europe : 17,8 tok/s en médiane | **La preuve qu'un modèle de 1 600 milliards de paramètres répond à travers l'internet.** Une demande à la fois ; ni paiement ni contrôle des machines trouvés dans le dépôt. |
| **[Mesh LLM](https://github.com/Mesh-LLM/mesh-llm)** | Couches réparties entre les machines d'un groupe d'amis | Pas de contrôle : on doit se faire confiance. |
| **Petals** (BigScience, NeurIPS 2023) | Pipeline sur internet, le client choisit ses serveurs selon leur vitesse et leur distance | L'ancêtre : routage, reprise après une panne. |
| **exo, distributed-llama, prima.cpp** | Grappes dans une même pièce, reliées par câble | Couper *l'intérieur* d'une couche n'a de sens que là. |
| **llama.cpp** | Le moteur, sur toutes les puces, pour tous les modèles ouverts | On part de lui : notre patch lui apprend à couper n'importe quel modèle, et à porter des dizaines de conversations par ligne. |

➡️ **On n'est ni les premiers ni les plus rapides à couper un modèle géant, et on ne le dit pas.** Ce qui manque à tous : des inconnus **payés** pour ce qu'ils calculent, **contrôlés** sans refaire tout le modèle, et une ligne qui sert **beaucoup de monde** à la fois. C'est là qu'est BLIN.

### 2.3 Vérifier que l'inférence a été faite honnêtement
- **TOPLOC** (Prime Intellect, ICML 2025) : hachage des activations internes, ~258 octets pour 32 tokens, détecte un mauvais modèle / prompt / précision sans faux positif selon les auteurs. Utilisé en production pour INTELLECT-2.
- **LOGIC** (comparer les top-k log-probabilités) et **Token-DiFR** : variantes plus légères.
- Les preuves à connaissance nulle (ZK) coûtent 100× à 10 000× le calcul : hors de portée.

---

## 3. Comment marche l'idée BLIN (version explicable)

### 3.1 Le principe
Un LLM est une pile de **couches** identiques (24 pour un petit modèle, 80 pour un 70B). Le texte entre en haut, traverse chaque couche, et ressort sous forme de prédiction du token suivant. Entre deux couches circule un vecteur de nombres : l'**activation**.

BLIN découpe la pile : le nœud A fait les couches 1 à 6, envoie l'activation au nœud B qui fait 7 à 12, etc. Chaque nœud n'a besoin de stocker **que ses couches** : une carte de 96 Go peut tenir une tranche d'un modèle qui en demande 1 560.

### 3.2 La physique du problème (à connaître par cœur pour le pitch, c'est là qu'un jury technique attaque)
- **Un géant est un mélange d'experts : un mot n'utilise que quelques pour cent des poids.** DeepSeek V4 Pro pèse 865 Go, et un mot en lit 38. La mémoire décide du nombre de machines ; chacune a peu à calculer. C'est pour ça que ces modèles vont bien à BLIN.
- **Pour écrire un mot, il faut traverser toute la ligne.** Avec 8 machines à 30 ms l'une de l'autre, 240 ms de réseau par passage avant tout calcul. **Une personne seule ne lira jamais aussi vite que sur un serveur.** Deux remèdes : des lignes courtes et de machines voisines (peu de grosses machines, l'algorithme des lignes les choisit par leur distance), et plusieurs mots par passage (la dernière machine en propose, la ligne les vérifie ensemble).
- **Le débit, lui, ne dépend pas de la distance.** Pendant qu'une machine calcule pour une personne, les autres calculent pour d'autres, comme une chaîne de montage : une ligne porte des dizaines de conversations.
- **Ce qui passe entre deux machines est petit :** 6 à 67 Ko par mot selon le géant. C'est en lisant une longue question que les volumes comptent : d'où les états sur 8 bits et les questions coupées en morceaux.
- **Couper l'intérieur d'une couche** demande des échanges à chaque couche : seulement entre machines d'un même lieu.

➡️ **Conséquence, honnête :** BLIN est un réseau de **capacité** : porter des modèles qu'aucune de ses machines ne porte seule, pour beaucoup de monde à la fois (travaux de fond, agents, lots de textes), pas un concurrent des centres de données sur la vitesse d'une conversation.

### 3.3 Les idées qui font BLIN, et où elles en sont
1. **La dernière machine propose, la ligne vérifie** (décodage spéculatif) : fait. DeepSeek V4 et GLM 5.3 ont une couche faite pour ça ; Kimi K3.1 demande un petit modèle à part, déjà publié : à faire.
2. **Des lignes de voisines** : fait. Chaque machine est placée sur la carte du réseau par quelques allers-retours, et les états vont droit de l'une à l'autre.
3. **À chacune selon ce qu'elle peut** : fait. Le validateur mesure lui-même chaque machine, et lui donne les couches qu'elle peut tenir et calculer à temps.
4. **Contrôler une machine sans refaire le modèle** : fait. Une fois le travail rendu, on tire une de ses couches au sort et on ne rejoue que celle-là.
5. **Payer le travail contrôlé, jamais la taille ni la promesse** : fait ([INCENTIVE.md](INCENTIVE.md)).

---

## 4. Les grandes questions, et ce qu'on a tranché

| Question | Réponse | Détail |
|---|---|---|
| Q1. Qui forme les lignes ? | Le validateur : il reçoit les questions, mesure les machines, forme les lignes et contrôle. Il a ainsi toutes les mesures pour noter. | `ARCHITECTURE.md` §4 et §5 |
| Q2. Par où passent les états ? | Droit d'une machine à la suivante, chiffrés ; par le validateur si le lien direct échoue, et pour ce qu'il contrôle. | `ARCHITECTURE.md` §4 |
| Q3. Quel moteur ? | llama.cpp avec notre patch : toutes les puces, tous les modèles ouverts qui écrivent mot après mot. | `ARCHITECTURE.md` §2 |
| Q4. Quels modèles ? | **Les plus grands modèles ouverts** : Kimi K3.1 Pro, DeepSeek V4, GLM 5.3. Le petit Qwen3.5-0.8B sert à mesurer pour de vrai sur le matériel qu'on a. | `GIANTS.md` |
| Q5. Comment payer ? | Couches tenues × mots gardés, une fois le contrôle passé, jamais plus que ce que la machine a prouvé savoir faire. Ni prime aux petites machines (une grosse se déguiserait en cinquante), ni prime à la taille. | `INCENTIVE.md` §1 |
| Q6. Comment vérifier ? | En rejouant **une** couche d'une machine, tirée au sort une fois le travail rendu, sur des entrées qu'elle a vraiment reçues, avec des seuils mesurés entre puces. Elle ne sait pas quand. | `INCENTIVE.md` §4 |
| Q7. Et si une machine tombe ? | La réponse reprend sur une autre ligne à partir des mots déjà écrits. | `ARCHITECTURE.md` §6 |
| Q8. Qui paie ? | D'abord ceux qui ont des lots de texte à traiter et à qui un prix bas importe plus que la vitesse ; l'API parle le langage d'OpenAI. Côté offre : les stations de travail et les cartes de 96 Go qui dorment. « Ta machine ne peut pas porter la plus grande IA du monde. À quelques-unes, si. » | `PROPOSAL.md` |

---

## 5. Travailler sans le réseau dont on parle

On n'a pas mille grosses machines. On prouve donc chaque chose là où elle peut l'être, et on dit toujours laquelle est laquelle :

| Où | Ce que ça prouve | Ce que ça ne prouve pas |
|---|---|---|
| **Maquette Docker** (`scripts/demo.sh`) : une blockchain locale, un validateur, six machines simulées avec leur vitesse, leur mémoire et leur distance, une septième qui triche | Le mécanisme de bout en bout : lignes, pannes, tricheur attrapé, poids sur la chaîne | La taille : le modèle est petit |
| **Testnet, subnet 733**, avec le matériel d'Alex (un portable, un petit serveur, un téléphone) | De vraies puces différentes, sur de vrais réseaux | Le public visé : ce matériel sert à prouver le principe, **on ne le montre jamais en exemple** |
| **Horloge simulée** (`scripts/scale.py`) : le vrai code du validateur, des centaines de grosses machines, les géants à leur taille | L'algorithme des lignes, la file d'attente, les contrôles, à grande échelle | La vitesse des machines : elle est calculée à partir de couches mesurées à leur vraie taille |
| **Moteur seul** (`tests/test_architectures.py`, `scripts/capacity.py`) | N'importe quel modèle ouvert se coupe au bit près ; le temps d'une vraie couche de géant | Un géant entier sur des cartes graphiques : **étape 4 bis** |

Limites du Mac d'Alex (16 Go, sans ventilateur) : la simulation Docker prend 8 Go ; il ralentit après quelques minutes de calcul, donc on mesure à froid.

---

## 6. Plan par étapes (calé sur le calendrier du hackathon)

> **Ordre revu le 18 déc.** (demande d'Alex) : 3 optimisation → 4 mécanisme → 5 supports → 6 vidéo → 7 soumission → 8 après la présentation. Dans les journaux plus anciens, « étape 3 » désigne le mécanisme (aujourd'hui l'étape 4) et « étape 4 » la présentation (aujourd'hui 5 à 7).

### 6.0 Règles du jeu (à relire avant chaque séance)
1. **On ne passe pas à l'étape suivante tant que tous les critères « ✅ Pour valider l'étape » ne sont pas cochés.** Si tu dis « on passe à la suite » alors qu'il reste un point ouvert, Claude doit le signaler et dire précisément ce qui manque, même si on est en retard. Seule exception : tu décides en connaissance de cause de reporter un point. On l'écrit alors dans le journal des écarts (§6.7) avec la raison.
2. **Chaque choix important est justifié.** Avant de valider une étape, on vérifie qu'on a comparé les alternatives et gardé la meilleure, pas la première qui marche. La décision et sa raison vont dans le journal des décisions (§6.8).
3. **Claude coche les cases au fur et à mesure**, dans ce fichier, dès qu'une tâche est faite **et vérifiée** (test passé, commande qui marche, sortie observée). Une tâche commencée mais pas vérifiée reste décochée.
4. **Niveau de réflexion** : chaque tâche indique le niveau d'effort avec lequel lancer Claude (sélecteur d'effort de l'app). L'objectif est le meilleur résultat, pas l'économie. Mais un niveau plus élevé n'améliore pas une tâche mécanique, il la rend juste plus lente : le niveau indiqué est celui qui donne le meilleur résultat pour cette tâche.

| Niveau | Quand l'utiliser |
|---|---|
| **Low** | Tâche mécanique, sans décision : cocher, renommer, lancer une commande connue. |
| **Medium** | Installation, configuration, suivre une doc officielle. |
| **Extra** | Écrire du code qui doit être correct, débugger, choisir entre plusieurs solutions techniques. |
| **Max** | Conception difficile où une erreur coûte cher : mécanisme d'incitation, vérification anti-triche, architecture. |
| **Ultracode** | Travail lancé avec plusieurs agents en parallèle (mettre le mot « ultracode » dans ton message). Réservé à deux moments : la **revue « red team »** du mécanisme d'incitation (plusieurs agents cherchent chacun une façon de tricher) et la **revue finale** du code et de la soumission. Très coûteux en tokens, mais c'est là que ça paie le plus. |

---

### Étape −1 — Recherche et feuille de route (13–14 déc.) — **terminée**
- [x] Lire les règles du hackathon (dates, critères, livrables) — *Medium*
- [x] Étudier les subnets existants et les techniques d'inférence distribuée — *Extra*
- [x] Rédiger cette feuille de route — *Extra*
- [x] Adapter le plan au matériel réel (Mac 16 Go + Pi 5 16 Go) — *Medium*

---

### Étape 0 — Démarrage (14–15 déc.) — **validée le 14 déc.** — niveau par défaut : **Medium**
- [x] Vérifier qu'on est bien inscrits sur HackQuest — *toi* *(14 déc. : inscrit. Le Checkpoint #1, fermé le 9 déc., a été envoyé en retard le 22 déc. avec `docs/PROPOSAL.md` ; les organisateurs ont répondu sur Telegram que c'était bon)*
- [x] Installer Docker Desktop, Python 3.12, `bittensor` v11 (qui inclut maintenant `btcli`) via `uv` — *Medium*
- [x] Créer les portefeuilles **de dev localnet** (owner, validateur, 2 mineurs, sans mot de passe, dans `.localnet/wallets`) — *Medium*
- [x] Créer la coldkey **testnet** « blin-owner » **avec mot de passe**, sur ton Mac, toi-même (voir §6.6) — *toi* *(14 déc. : `5EZmEzuLou53Baaz7QRNnfcaVUYLxLWEcVdNfWEbDHnyNTPU`)*
- [x] Lire le coût actuel de création de subnet sur testnet : **τ1** le 14 déc. (`btcli query subnet-registration-cost --network test`) — *Low*
- [x] **Envoyer la demande de TAO testnet** (message prêt en §6.6) — *toi* *(14 déc., Telegram du hackathon)*
- [x] Lancer la blockchain locale (localnet) dans Docker — *Medium*
- [x] ~~Faire tourner le template officiel~~ → le template est obsolète avec le SDK v11 (voir journal des décisions). À la place : **subnet minimal BLIN v11** (`blin/miner.py`, `blin/validator.py`) : requêtes signées, score, poids sur la chaîne, 1 validateur + 2 mineurs — *Medium*
- [x] Script reproductible `scripts/localnet_setup.sh` + README, `git init` local — *Low*
- [x] Créer le repo GitHub (public, licence MIT) et y pousser le code — *Low* *(IP personnelles masquées avant publication)*
- [x] Préparer le Pi : Docker installé, conteneur test avec mémoire et CPU plafonnés, Jellyfin vérifié intact — *Medium*
  - [x] Accès SSH par clé depuis le Mac (`ssh <IP-box-maison>`) : Debian 13 arm64, 4 cœurs, 16 Go, Docker 29.9, Jellyfin actif
  - [x] Plafond CPU testé : conteneur limité à 3 cœurs, Jellyfin répond en < 25 ms pendant toute la charge
  - [x] **Plafond mémoire inopérant** au départ (`cgroup_disable=memory` mis par le firmware). Corrigé le 14 déc. : `cgroup_enable=memory` ajouté à `/boot/firmware/cmdline.txt` (sauvegarde en `.bak`), redémarrage — *toi (sudo)*
  - [x] Test de charge refait le 14 déc. : 8 Go sous un plafond de 10 Go → OK ; 12 Go demandés → conteneur tué par le noyau (OOM), Jellyfin intact (réponses < 40 ms tout du long)

**✅ Pour valider l'étape 0**
- [x] La demande de TAO testnet est envoyée (et on sait à qui relancer). *(14 déc., Telegram du hackathon ; relance là-bas, puis Discord Bittensor si pas de réponse sous 48 h)*
- [x] Sur le localnet, `btcli` montre notre subnet de test avec 1 validateur et 2 mineurs, et des poids non nuls. *(14 déc. : poids 0,5/0,5 ; mineur coupé → retombe à 0, l'autre passe à 1,0)*
- [x] On sait reproduire l'installation depuis zéro avec des commandes écrites dans le README. *(testé le 14 déc. : tout supprimé puis réinstallé via le README)*
- [x] ~~Le Pi exécute un conteneur bridé sans gêner Jellyfin (lecture d'une vidéo pendant le test).~~ → remplacé par : le Pi exécute un conteneur bridé (CPU et mémoire plafonnés, dépassement tué par le noyau). *(14 déc. : prouvé ; le test « pendant une lecture » est abandonné, voir journal des écarts)*

---

### Étape 1 — L'inférence découpée, sans Bittensor (15–18 déc.) — **validée le 14 déc.** — niveau par défaut : **Extra**
- [x] **Décision Q3 (moteur)** : comparer PyTorch/transformers et llama.cpp sur le Mac et le Pi (vitesse, RAM, accès aux activations), puis choisir et noter la raison — *Max* → moteurs hétérogènes (MLX + llama.cpp patché), voir §6.8
- [x] **Décision Q4 (modèles)** : choisir le modèle de simulation et celui de la démo Mac + Pi — *Extra* → famille Qwen3.5, voir §6.8
- [x] Découper le modèle en N tranches, chacune dans un processus séparé, qui se passent les activations — *Extra* → patch llama.cpp + `blin-shard`, `blin/engines.py`, jusqu'à 7 tranches, n'importe quelle coupe
- [x] Cache KV par tranche (chaque nœud garde la mémoire de la conversation pour ses couches) — *Extra* → cache KV + état récurrent, seulement pour les couches locales (16 + 6,4 Mio par tiers du modèle)
- [x] Test de référence automatique : la chaîne produit le même texte que le modèle complet — *Extra* → `tests/test_reference.py`, écart **nul** au bit près
- [x] Mesures : temps par token, temps par tranche, taille des activations, RAM par processus — *Medium* → `docs/MEASURES.md`
- [x] Même test entre le Mac et le Pi en réseau : écart numérique mesuré entre les deux puces — *Extra* → 20 tok/s par internet, écart 1,2 % entre puces (99 % de tokens identiques)

**✅ Pour valider l'étape 1**
- [x] Le test de référence passe (sortie identique au modèle complet, ou écart mesuré et expliqué). *Identique au bit près sur Mac GPU, Mac CPU et Pi ; mélange de moteurs aussi fidèle qu'un moteur seul.*
- [x] La chaîne marche entre deux vraies machines (Mac + Pi). *Deux réseaux différents, le Pi derrière sa box sans port ouvert pour BLIN.*
- [x] Les mesures sont notées dans `docs/MEASURES.md` (ce sont nos chiffres pour le pitch).
- [x] Q3 et Q4 sont tranchées et écrites dans le journal des décisions, alternatives comprises.

*Ce que l'étape a appris (à garder en tête) :* l'aller-retour réseau Mac ↔ Pi (~17 ms) coûte autant que le calcul du Pi, donc le décodage spéculatif est le levier n°1 ; la tête de sortie coûte plus que 8 couches sur le Pi, donc le scheduler doit la placer ; les poids 8 bits sont quasi sans perte (99 %) quand les 4 bits ne le sont pas (75–85 %) ; voir `docs/ARCHITECTURE.md`.

---

### Étape 2 — Le subnet minimal (18–22 déc.) → **Checkpoint #2 avant le 22 déc. 08:59 (Paris)** — niveau par défaut : **Extra**
- [x] **Décisions Q1 (qui orchestre) et Q2 (comment circulent les activations)** — *Max* → le validateur orchestre, les activations passent par lui (étoile), voir §6.8
- [x] Protocole : présentation/capacités, chargement de tranche, `forward` — *Extra* → WebSocket ouvert par le mineur, **authentification mutuelle par hotkey** (le mineur signe sa connexion, le validateur prouve la sienne en retour), hotkey vérifiée sur le métagraphe, le mineur ne sert que des validateurs avec permis
- [x] Mineur BLIN : charge sa tranche, répond aux `Forward` — *Extra* → `blin/miner.py`, trouve le validateur sur la chaîne, se reconnecte seul
- [x] Validateur v0 : assigne les tranches, construit une chaîne, génère du texte, note simplement (débit + exactitude), écrit les poids — *Extra* → mieux que v0 : mesure lui-même chaque appareil, découpe le modèle en « lignes », contrôle par rejeu, paie le travail vérifié, écrit les poids au rythme permis par la chaîne (`blin/validator.py`, `planner.py`, `audit.py`)
- [x] Le tout sur le localnet, avec tests automatiques — *Extra* → `tests/test_subnet.py` (de bout en bout sur la simulation Docker : réponse juste à plusieurs mineurs, appareil débranché, tricheur), plus `test_audit`, `test_planner`, `test_reference` *(15 déc. : tous passent)*
- [x] Vidéo courte et captures, soumission du Checkpoint #2 — *Medium* *(22 déc. : film de 4 min 04, [en ligne](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2))*

**✅ Pour valider l'étape 2**
- [x] Sur le localnet, une requête traverse plusieurs mineurs et produit du texte correct. *(14 déc. : ligne old-laptop → raspberry-pi → phone, même réponse mot pour mot que le modèle entier sur le validateur)*
- [x] Un mineur coupé ou lent voit son score baisser, et les poids sur la chaîne le reflètent. *(15 déc. : laptop débranché en pleine réponse → requête finie sur une autre ligne, poids sur la chaîne 0,382 → 0,206)*
- [x] Le Checkpoint #2 est soumis. *(22 déc. : page de confirmation du formulaire, capture gardée)*
- [x] Q1 et Q2 sont dans le journal des décisions.

---

### Pause des fêtes (22 déc.–3 janv.) — selon ta disponibilité
- [x] **Spécification écrite du mécanisme d'incitation (Q5)** dans `docs/INCENTIVE.md` : formule de score, chaque attaque connue et sa parade — *Max* *(15 déc. : v1 réécrite après la revue red team : prix, places de séquence, lignes équilibrées, 22 attaques et leurs parades, paramètres, limites ; avancée sur la pause des fêtes)*
- [x] **Spécification de la vérification (Q6)** : recalcul ponctuel de tranche, tolérance, fréquence des contrôles — *Max* *(15 déc. : `docs/INCENTIVE.md` §4 : seuils calibrés, qui est tiré et quand, paie seulement après contrôle, période d'essai, sanction, régulateur)*
- [x] **Revue red team du mécanisme** : plusieurs agents cherchent chacun à tricher, on corrige la spec — *Ultracode* *(15 déc. : trois agents (protocole, économie, systèmes) ; corrigé dans le code ou programmé avant le 12 janv., limites dans `docs/INCENTIVE.md` §5 et §7)*
- [x] Si les TAO de testnet sont arrivés : créer le subnet sur testnet, noter le NetUID ici : **`NetUID = 733`** — *Medium* *(17 déc., 03:13, bloc finalisé 8677449)*

**✅ Pour valider la pause** (au plus tard le 3 janv.)
- [x] `INCENTIVE.md` couvre chaque attaque de la liste Q5 avec une parade testable. *(§5 ; celles qui restaient à coder l'ont été à l'étape 4, le 22 déc.)*
- [x] La revue red team est faite et ses failles sont corrigées ou consignées comme limites assumées.
- [x] Le NetUID testnet existe : **733**. **Sinon : alerte rouge**, relancer la demande tous les jours.

---

### Étape 3 — Le réseau le plus optimisé (18 déc.–2 janv.) — niveau par défaut : **Max**
Avancée avant la présentation à la demande d'Alex (18 déc.). Catalogue, équations et algorithmes : [`docs/OPTIMIZATIONS.md`](OPTIMIZATIONS.md) (les codes A1, B1… y renvoient). Résultats mesurés, un par un, et courbe : [`docs/PERFORMANCE.md`](PERFORMANCE.md). Constat de départ, **mesuré** sur le testnet : le réseau fait 80 % du temps d'un token.

**Règle du jeu** : une optimisation à la fois. On mesure avant, on l'ajoute, on mesure après, sur le même banc. Elle reste si elle accélère **et** si la réponse est la même ; sinon on la retravaille ou on l'enlève, et on l'écrit. **Arrêt le 2 janv.** quoi qu'il arrive : ce qui n'est pas fini passe à l'étape 8, l'étape 4 ne doit pas en souffrir.

**3.0 Le point de départ**
- [x] Banc de mesure reproductible sur le simulateur (mêmes questions, mêmes appareils) : tokens/s pour une question, tokens/s au total quand toutes les places sont prises, temps avant le premier mot — *Extra* → `scripts/bench_network.py` sur Docker (chaque appareil simulé met le temps **mesuré** sur un vrai Pi 5 ou une vraie puce M5), et `scripts/bench.py` sur une horloge virtuelle, insensible à la chaleur du Mac
- [x] Performances de départ notées dans `docs/PERFORMANCE.md` — *Medium* → 9,5 tok/s pour un utilisateur, 56 tok/s réseau plein, premier mot en 0,45 s (4,1 s pour 500 mots à lire)

**3.1 Plusieurs tokens par aller-retour (décodage spéculatif)**
- [x] B2 — Tête MTP de Qwen3.5 sur le dernier appareil : il propose les mots suivants, la ligne les vérifie en un passage — *Max* → vitesse d'un utilisateur ×1,8 ; il a fallu apprendre à notre moteur à revenir en arrière dans les couches récurrentes
- [x] B5 — Brouillon sans modèle : relecture du prompt et des réponses passées — *Extra* → ×2 sur un texte à corriger, rien sur une histoire
- [x] B6 — Longueur de brouillon choisie en direct pour chaque ligne et chaque question — *Max* → les questions calculées ensemble décident ensemble ; aucune longueur fixe n'est bonne à la fois pour un utilisateur seul et pour un réseau plein
- [x] B3 — Arbres de brouillons — *Max* → **évalué, rejeté** : +7 % de tokens par passage pour 30 à 70 % de calcul en plus, car les couches récurrentes recalculent chaque branche
- [x] B4 — Spéculation en continu — *Max* → **évaluée, rejetée pour l'instant** : 15 % au mieux avec nos brouillons, pour un utilisateur seul, payés en calcul *(23 déc. : elle rapporte beaucoup plus avec un meilleur brouillon, comme chez Shard : à rejuger après B1)*

**3.2 Moins d'octets, prompts en morceaux**
- [x] D1 — États cachés en int8 par groupes de 32 sur le fil — *Extra* → deux fois moins d'octets ; même mot suivant que le modèle en pleine précision 99,3 % du temps (99,0 % avant)
- [x] C1 — Prompt découpé en morceaux qui avancent en même temps dans la ligne (Sarathi) — *Extra* → premier mot d'une longue question 24 % plus tôt, et 11 % de travail en plus quand le réseau est plein
- [x] D4 — Activations sous 8 bits — *Max* → **mesuré, rejeté** : 97,4 % à 6 bits, 94,1 % à 5, 88,5 % à 4

**3.3 Plusieurs questions à la fois**
- [x] E1 — Vrais lots : un appareil calcule en un seul passage les morceaux de plusieurs questions, en choisissant les groupes qui lui coûtent le moins — *Max* → 1,6 fois plus de tokens quand le réseau est plein
- [x] C4 — Cache des conversations : la question suivante va vers la ligne qui a déjà lu le début — *Max* → premier mot en 180 ms au lieu de 569 ; un début partagé entre plusieurs utilisateurs : plus tard

**3.4 L'orchestrateur**
- [x] C2 — Coût de chaque appareil selon la phase — *Max* → mesuré sur un Pi 5 et un M5 pour chaque forme de passage (`blin/timing.py`). *(19 déc. : la lecture de la question compte aussi ; sans elle, un Pi avait pris la place du portable dans la ligne rapide, et le premier mot d'une longue question passait de 1,3 à 4,6 s)*
- [x] A9 — Chaque question prend la ligne qui la finit le plus tôt, files d'attente comprises, et les utilisateurs sont servis dans l'ordre — *Extra*
- [x] A10 — Placement global sur un réseau énorme, vérifié en simulation à grande échelle — *Max* → lignes cherchées par fenêtres de 32 appareils : 99 % d'une recherche complète, 0,4 s par changement ; 488 appareils simulés avec le vrai code du validateur
- [x] A5 — Ordre des appareils d'une ligne selon le plus court chemin — *Extra* → inutile tant que tout passait par le relais ; *(23 déc. : fait avec A7. Chaque machine est placée sur la carte du réseau par quelques allers-retours, et les lignes sont faites de voisines)*
- [x] A6 — Des relais proches des appareils — *Extra* → **simulé**, puis refait avec de grosses machines et trois géants le 23 déc. (`docs/ARCHITECTURE.md` §10) : 500 machines au plus par région, et pas moins d'une centaine, sinon il manque des machines de même vitesse pour faire de bonnes lignes. Le code à plusieurs relais est à l'étape 8 (il faut d'abord additionner les notes de plusieurs relais)
- [x] G8 — Les utilisateurs d'abord : les questions de contrôle du validateur ne passent que dans les trous — *Max* → un utilisateur seul passe de 14,8 à 24,8 tok/s
- [x] G9 — Un appareil muet (réseau gelé, sans déconnexion) est lâché en quelques secondes — *Extra* → **trouvé sur le vrai réseau** Mac + Pi : la liaison a gelé 45 s et la réponse a attendu 38 s. Chaque côté envoie un ping toutes les 2 s et lâche l'autre après 5 s de silence : appareil lâché en 5,2 s au lieu de 38,4, réponse finie en 7,5 s au lieu de 40,8 (`tests/test_silent.py`)

**3.5 Le bon modèle pour le réseau**
- [x] D2 — Quantification par appareil et par couche — *Extra* → **mesurée, rejetée pour le 0.8B** : 12 couches sur 24 en 4 bits = 90 % de mots identiques au lieu de 99 % ; à refaire sur un plus gros modèle, qui la supporte mieux

**3.6 Le résultat**
- [x] Courbe d'amélioration : le gain de chaque optimisation, avec son nom technique, prête pour la vidéo — *Extra* → `docs/perf/curve.jpg` (page à animer : `scripts/video/curve.html`). *(19 déc. : un utilisateur ×2,8, réseau plein ×2,6, premier mot d'une longue question 4,7 fois plus tôt, question suivante d'une conversation 14 fois plus tôt)*
- [ ] Les gains vérifiés sur le vrai réseau de test (Mac, Pi, iPhone), pas seulement en simulation — *Extra* → *(22 déc. : mesuré sur le Mac et le Pi par internet, 3 essais avant et 3 après : un utilisateur 1,4 fois plus rapide, question suivante 4 fois plus tôt, mais premier mot plus lent et débit total inchangé, `docs/PERFORMANCE.md`. La mesure avec l'iPhone a été commencée, pas finie : pas de chiffre. Depuis la directive du 22 déc., les chiffres qui comptent sont ceux de grosses machines : voir l'étape 4 bis.)*

**✅ Pour valider l'étape 3**
- [x] Chaque optimisation gardée a un gain **mesuré**, comparé au modèle de `scripts/split_cost.py` quand il existe. *(19 déc. : neuf étapes mesurées une par une, puis le réseau final privé de chacune. Le modèle n'existait que pour la spéculation : ×1,9 prévu, ×1,75 mesuré avec la tête MTP seule, car un passage ramène 2,2 mots et non 3)*
- [x] Le test de référence passe toujours (la spéculation ne change aucun mot ; l'int8 reste dans l'écart mesuré et noté). *(19 déc. : `test_reference` et `test_speculation`, sur carte graphique et sur processeur)*
- [x] Les contrôles par rejeu restent valides avec tout activé. *(19 déc. : `test_audit`, `test_speculation`, et `test_subnet` sur la simulation Docker : aucun appareil honnête accusé, le tricheur attrapé en 172 s)*
- [x] Ce qui n'a pas marché est écrit, avec la raison. *(`docs/PERFORMANCE.md`, « What we tried and did not keep » : 13 idées)*
- [x] `docs/OPTIMIZATIONS.md` est à jour : ✅ avec le chiffre mesuré, ou ❌ avec la raison. *(22 déc. : B1, F1, F4 et C5 passent à l'étape 8.5)*

---

### Étape 4 — Le vrai mécanisme (3–8 janv., commencée le 22 déc.) — niveau par défaut : **Extra**
Elle passe après l'optimisation pour une raison technique : la spéculation, les lots et l'int8 changent ce qu'un appareil calcule, donc ce qu'on paie et ce qu'on contrôle. On écrit la version finale du mécanisme sur le moteur final. **Elle reste obligatoire avant la présentation : 30 % de la note.**
- [x] Fonction de score complète, conforme à `INCENTIVE.md` — *Max* → relue ligne par ligne contre le code, puis complétée *(22 déc. : paie plafonnée à la vitesse prouvée, poids à peine plus légers reconnus à la forme de leurs erreurs, doute avant l'échec, appareils qui lâchent leur ligne, ralentissement mesuré en service, notes et exclusions gardées après un redémarrage, poids rendu au propriétaire quand personne n'a rien gagné)*
- [x] Paie et contrôles adaptés à la spéculation : seuls les tokens **gardés** sont payés, le contrôle rejoue aussi les retours en arrière — *Max* → fait avec la spéculation *(19 déc. : `tests/test_speculation.py` vérifie les deux)*
- [x] Endpoint compatible OpenAI (le point d'entrée des clients) — *Extra* → `blin/api.py` : `/v1/models` et `/v1/chat/completions`, en direct ou d'un bloc, avec `top_p`, `stop`, `seed`, des limites par client, et la réponse qui s'arrête quand le client part *(22 déc. : `tests/test_api.py`, et le client officiel d'OpenAI contre la simulation Docker)*
- [x] Vérification par recalcul ponctuel d'une tranche — *Max* → `blin/audit.py`, période d'essai, seuils calibrés (`docs/INCENTIVE.md` §2)
- [x] Reconnaître nos questions ne rapporte plus rien — *Max* → nos questions de contrôle sont publiques, et un tricheur pouvait utiliser des poids plus légers pour les seuls utilisateurs : il gagnait 113 % de la paie d'un honnête. Un contrôle en doute n'est maintenant plus jamais payé : il gagne 57 % *(25 déc. : `scripts/strategies.py` joue onze façons de travailler sur le vrai code de paie, l'honnêteté gagne toujours ; 2 040 contrôles de machines honnêtes sur des textes bizarres, aucun doute ; `docs/MEASURES.md` §6)*
- [x] Mineur tricheur de démo, détecté et pénalisé — *Extra* → `scripts/demo.sh cheat` : honnête 90 s (poids 0,067 gagné), puis attrapé au premier contrôle, poids retombé à 0 *(15 déc. : `tests/test_subnet.py` passe sur la simulation Docker)*
- [x] Scheduler adaptatif (couches assignées selon capacités et latence) — *Max* : programmation dynamique sur les couches sous contrainte mémoire, la tête de sortie comme unité à part, temps **mesurés** en conditions réelles (le GPU du Mac ralentit quand il attend) *(15 déc. : lignes équilibrées par remplissage sous contrainte mémoire, tête comptée comme 10 couches, temps mesurés par le validateur puis suivis en service ; **égale l'optimum exact** sur les 203 regroupements possibles des 6 appareils de démo, `tests/test_planner.py`)*
- [x] Tolérance aux pannes (rejeu sur un nœud de remplacement) — *Extra* → la requête repart sur une autre ligne depuis les tokens déjà produits *(15 déc. : `tests/test_subnet.py` passe sur la simulation Docker)*
- [x] Simulation Docker : profils matériels, latences, pannes provoquées — *Extra* → `docker/compose.yml` + `scripts/demo.sh` : 6 profils (vitesse, mémoire sans swap, latence réseau), pannes avec `unplug`/`plug`, tricheur avec `cheat`. *Avancée pour le Checkpoint #2.*
- [x] **Déploiement sur testnet** : validateur + mineurs (Mac et Pi) actifs, poids écrits — *Medium* *(18 déc. : validateur du Mac derrière un tunnel, adresse sur la chaîne ; le Mac (app), le Pi (client `blin --plain`) et l'iPhone (app) inscrits sur le subnet 733, ligne formée, contrôles réussis, poids écrits sur la chaîne à 06:17 et 06:38. Avancé pour le Checkpoint #2)* *(22 déc. : refait avec le mécanisme final, et une journée d'incidents répétée en 24 minutes sur le vrai réseau : appareil débranché, tricheur attrapé en 25 s, validateur redémarré, adresse perdue puis retrouvée ; l'app iPhone et l'API publique vérifiées aussi, `docs/MEASURES.md` §11. Trois défauts trouvés et corrigés : le client terminal ne calculait plus depuis les lots du 18 déc., le validateur redémarré faisait oublier les notes trop vite, une adresse perdue ne revenait pas)*

**✅ Pour valider l'étape 4**
- [x] Chaque parade de `INCENTIVE.md` a un test automatique qui passe. *(25 déc. : 43 attaques, 42 parades testées et une limite assumée, la copie des poids ; `tests/test_attacks.py` vérifie que chaque ligne du tableau a son test 30 déc. : 47 attaques, chacune avec sa parade testée, copie des poids comprise)*
- [x] En simulation, le tricheur perd ses récompenses et un mineur coupé en pleine génération ne fait pas échouer la requête. *(15 déc. : `tests/test_subnet.py` passe sur la simulation Docker)*
- [x] Le subnet tourne sur testnet depuis au moins 24 h, avec des poids qui évoluent. *(29 déc. : **69 h d'affilée sur le VPS, sans une minute de coupure** : 32 999 réponses, 24 158 contrôles, aucune machine honnête accusée, 204 écritures des poids, `docs/MEASURES.md` §16. Un seul serveur et deux machines à nous : pas encore d'opérateur extérieur)*
- [x] Un second validateur qui contrôle le premier — *Max* → `blin/second.py` : il tire lui-même des contrôles du premier, les recalcule avec sa propre copie du modèle et écrit ses propres poids. Un ami favorisé ou une machine punie pour rien se voit sur la chaîne *(29 déc. : `tests/test_second.py`, 8 verdicts identiques sur 8 ; puis en vrai sur le testnet, depuis un autre ordinateur et un autre réseau : 278 contrôles, 278 fois le même verdict, 6 écritures de poids. Les deux validateurs sont à nous)*
- [x] Montrer que le réseau marche avec plusieurs validateurs — *Max* → `tests/test_validators.py` : de 2 à 64 validateurs (le maximum de Bittensor), un premier validateur qui ment ne fait plus rien gagner à son ami dès que les autres ont la majorité du stake, et sa victime est payée ; s'il s'arrête, ses machines vont au suivant *(29 déc., simulé sur le vrai code. Le test a trouvé un défaut, corrigé : un travail refusé à tort n'était pas payé par les autres)*
- [x] Régler la copie des poids — *Max* → `blin/paydays.py` : un validateur qui recopie les poids des autres gagnait 102 % de ce que gagne un validateur honnête. Chaque machine touche maintenant exactement sa part, mais à une heure tirée au hasard sur 8 époques, dite seulement aux validateurs qui prouvent qu'ils refont les calculs (ils donnent leur résultat avant de voir celui de la machine). Le meilleur copieur tombe à 37 % *(30 déc. : simulé avec les règles de la chaîne lues dans son code, `scripts/copiers.py`, `tests/test_copiers.py` ; aucun copieur réel n'est encore venu. Reste possible, comme sur tout subnet : un validateur qui donne ses réponses à un ami)*
- [ ] Voir un tour complet des jours de paie sur le testnet (9,6 h), avec les trois validateurs qui écrivent les mêmes poids
- [x] Des preuves que n'importe qui peut recalculer — *Max* → `scripts/verify.py` et `evidence/testnet-733/`, un guide pour le jury (`JUDGES.md`), et les tests sur les ordinateurs de GitHub à chaque envoi *(29 déc. : 10 contrôles réels sur 10 recalculés à l'identique)*
- [x] La liste des modèles que BLIN sait servir — *Extra* → `docs/MODELS.md`, faite par `scripts/models.py` : 254 des 300 modèles ouverts les plus téléchargés de Hugging Face *(29 déc.)*
- [x] L'économie avec la lecture comptée — *Extra* → `scripts/earns.py` : lire coûte 5,5 fois moins qu'écrire, et sur des documents une machine gagne 1,3 à 4 fois son électricité avec DeepSeek V4 Pro *(29 déc., simulé à partir de couches à leur vraie taille)*
- [x] Le code correspond au mécanisme décrit : c'est noté dans les 25 % d'exécution technique. *(22 déc. : relu ligne par ligne, et `tests/test_attacks.py` compare les paramètres du document à ceux du code ; ils sont 46 depuis le 24 déc.)*

---

### Étape 4 bis — Les géants (dès le 23 déc.) — niveau par défaut : **Max**
**Nouvelle directive d'Alex (22 déc.) :** BLIN, c'est des milliers de grosses machines qui font tourner à plusieurs les plus grandes IA ouvertes du monde. Le Mac, le Pi et l'iPhone ne sont que notre banc d'essai : on ne les montre plus.
- [x] Choisir les géants et calculer ce qu'il faut pour les porter — *Max* → `docs/GIANTS.md` et `site/public/giants.js`, vérifiés par `tests/test_site.py` *(22 déc. : Kimi K3.1 Pro = 4 stations de 512 Go ou 19 cartes de 96 Go ; calcul, pas mesure)*
- [x] F1 — La coupe par couches sur un MoE, au bit près comme sur le petit modèle — *Max* → *(23 déc. : au bit près sur toutes les architectures de MoE de notre llama.cpp, avec de petits modèles aux poids tirés au hasard. **30 déc. : avec de vrais poids.** Qwen3.5 35B, 12,2 Go, entier puis coupé en quatre : les mêmes notes au bit près pendant 24 passages. Fait sur un ordinateur de GitHub, donc rien à télécharger chez Alex : `python -m mission.ladder exact`, `docs/MEASURES.md` §12)*
- [x] La coupe sur les architectures DeepSeek V4 et Kimi K3.1 — *Max* → se teste avec un modèle minuscule aux poids tirés au hasard, sans rien télécharger *(23 déc. : mieux, le moteur trouve tout seul où couper **n'importe quel modèle** et ce qui traverse la coupe. 149 architectures sur 156 donnent les mêmes bits une fois coupées, aucune ne donne un résultat faux, et les géants passent par le routeur et les contrôles : `tests/test_architectures.py`, `docs/MEASURES.md` §12)*
- [x] A11 — L'algorithme des lignes repensé pour les géants — *Max* → chaque machine reçoit des couches comptées une par une, aux endroits où le modèle se coupe, pour que toutes mettent le même temps ; les groupes sont cherchés en échangeant des machines entre les lignes ; une machine qui part est remplacée sans que les autres bougent ; de 2 à 128 questions par ligne, autant que ses machines en calculent sans faire attendre *(23 déc. : 100 grosses machines et un modèle de 1,56 To planifiés en 2 s ; la formule de débit vérifiée sur 36 lignes tirées au hasard, `scripts/capacity.py` ; `tests/test_planner.py`)*
- [x] Le moteur sur cartes NVIDIA (CUDA), et les seuils des contrôles vérifiés sur elles — *Max* → prêt le 24 déc. : la même commande d'installation reconnaît une carte NVIDIA ou AMD et compile pour elle, et `scripts/new_card.sh` vérifie tout en une commande. *(30 déc. : l'essai ne coûte plus rien. Google prête une carte T4 sans demander de carte bancaire : on ouvre [le carnet](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb), on clique « Tout exécuter », on renvoie les fichiers. GitHub vérifie à chaque envoi que le moteur se compile pour NVIDIA et que le script va au bout, sans carte : tout passe.)* **Fait le 30 déc. par Alex, sur une T4 : 1 500 contrôles d'une carte honnête sur 1 500 acceptés, les tricheurs attrapés, aucun seuil à changer** (`docs/MEASURES.md` §20).
- [ ] Les seuils des contrôles pour un MoE calculé par une carte NVIDIA — *Max* → un écart d'arrondi peut réveiller d'autres experts : une carte honnête passe-t-elle quand même ? Essai prêt le 30 déc., gratuit, avec les vrais poids de Qwen3.5 35B (12,2 Go) : [le carnet](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card_moe.ipynb). **Reste : le lancer, par Alex, sur Google Colab**
- [x] A12 — Une machine par carte graphique — *Max* → un serveur de 8 cartes se connecte 8 fois avec une seule clé : ses cartes travaillent toutes en même temps au lieu de s'attendre *(24 déc. : 5 à 8 fois plus de débit sur les géants, calculé par `scripts/servers.py` ; `tests/test_cards.py` joue un serveur à deux cartes simulées contre le vrai validateur ; tricher avec une carte fait exclure toute la clé)*
- [x] Mistral 5, une architecture toute neuve, douze jours après sa sortie — *Max* → la partie calcul vient de llama.cpp (`engines/llamacpp/mistral-5.patch`) ; trois lignes à nous suffisent pour la couper après chaque couche *(29 déc. : au bit près sur une copie minuscule, routeur, plusieurs personnes et contrôles compris ; taille vraie calculée, 233 Go. Pas encore essayé avec ses vrais poids, et sa licence demande un accord avec Mistral pour vendre l'accès)*
- [x] N'importe quel modèle ouvert, par son nom — *Max* → `--model auteur/depot/fichier.gguf` : le découpage, les mots et le format des conversations sont lus dans le fichier du modèle, et chaque machine ne télécharge que ses propres couches *(23 déc. : `blin/weights.py`, `blin/words.py` ; `tests/test_weights.py` sert un modèle inconnu du réseau avec deux machines, sans rien télécharger d'Internet ; pas encore essayé sur un vrai géant)*
- [x] A7 — Liens directs entre machines (les états ne passent plus par le validateur) — *Max* → `blin/links.py` : chiffrés, contrôlés quand même par rejeu, et le validateur reprend la main si un lien casse *(23 déc. : `tests/test_links.py` et la simulation ; **pas encore essayé entre deux villes**, voir la preuve ci-dessous)*
- [x] H1 à H6 — Le moteur pour les géants — *Max* → des dizaines de conversations par ligne sans ralentir (8 conversations dispersées : 230 → 20 ms), la mémoire de DeepSeek V4 en anneau, la couche qui propose les mots suivants de DeepSeek V4 et GLM 5.3 *(23 déc. : mesuré sur des couches de DeepSeek V4 Flash à leur vraie taille, `docs/MEASURES.md` §12)*
- [x] G2 — Contrôler une seule couche d'une machine, tirée après coup — *Max* → une machine qui porte 30 couches de DeepSeek V4 Pro en a pour 425 Go : tout recalculer à chaque contrôle était impossible. Elle déclare maintenant, à chaque mot, l'empreinte de ce qu'elle avait entre ses couches ; le validateur tire une couche ensuite, et n'en relit que 14 Go *(24 déc. : `tests/test_one_layer.py`, `scripts/calibrate_audit.py` ; aucun appareil honnête mis en doute, et ceux qui gardent les bons poids seulement pour montrer leur travail sont attrapés ; `docs/MEASURES.md` §6)*
- [x] Des lignes mieux réglées pour les géants — *Max* → une ligne pleine d'un modèle à experts ne parie plus sur les mots suivants (trois mots calculés ensemble en coûtent 2,4 et en rapportent 2,1), et une ligne courte de grosses machines prend moins de monde à la fois *(24 déc., simulé : 40 machines autour de Paris et DeepSeek V4 Pro passent de 265 à 337 mots par seconde, et un utilisateur seul de 11 à 14 ; `docs/MEASURES.md` §14)*
- [x] Les cinq idées notées par Alex, étudiées une par une — *Max* → `docs/IDEAS.md` : la classification en un passage et le droit des mineurs à utiliser le modèle sont dans le code ; l'entraînement par blocs, le chiffrement matériel et Android sont écartés pour l'instant, avec les raisons *(23 déc.)*
- [ ] B1 — Brouillon par un petit modèle entraîné pour le géant — *Max* → pour Kimi K3.1 seulement : il n'a pas de couche faite pour ça, et des petits modèles sont publiés (DSpark)
- [x] F4 — Menu de modèles — *Max* → un même réseau sert plusieurs modèles : un relais par modèle, et un validateur principal qui répartit les machines, additionne leur travail, partage les exclusions et écrit une seule note pour tous (`blin/relays.py`) *(24 déc. : `tests/test_relays.py` le joue en entier avec cinq vrais mineurs et deux modèles, et l'arrêt d'un relais ; une machine gagne à peu près autant sur DeepSeek et GLM, 26 % de moins sur Kimi, en simulation)*
- [x] DeepSeek V4.1 Flash, un géant que les gens utilisent déjà (2 millions de téléchargements d'une de ses copies en dix jours) — *Max* → 507 Go, dont une table de 209 Go qui reste sur le disque de la première machine. Sa deuxième moitié, 20 couches qui lisent la même mémoire, se coupe maintenant toutes les quatre couches : la ligne de cette mémoire voyage avec chaque mot. Cinq cartes de 96 Go suffisent, au lieu d'une machine de 150 Go. En simulation, 36 mots par seconde pour une personne seule, contre 17 avec V4 Pro *(24 déc. : `tests/test_architectures.py`, au bit près sur un petit modèle de même structure ; vrais poids : voir les essais ci-dessous)*
- [x] Une machine qui revient reprend sa place — *Max* → avant, une coupure de quelques secondes ou un redémarrage du validateur redistribuait les couches : avec un géant, des centaines de Go à télécharger à nouveau. Maintenant sa ligne l'attend (5 min au plus, et jamais plus que le temps de charger ses couches), elle garde les mêmes couches, et le validateur note qui porte quoi pour tout retrouver s'il redémarre. Elle doit quand même refaire ses preuves : sinon, il suffirait à un tricheur de raccrocher quand on lui demande la couche qu'il a sautée *(24 déc. : vérifié sur la démo dans les trois cas, coupure, machine et validateur redémarrés ; pas encore vu sur un géant. En simulation, avec un redémarrage toutes les deux minutes parmi 20 grosses machines, 91 à 99 % travaillent au lieu de 23 à 34 %, et plus rien n'est retéléchargé ; `docs/MEASURES.md` §15)*
- [x] Réparer une ligne sans arrêter les autres — *Max* → avant, tout le réseau attendait la fin des téléchargements d'une réparation (une heure pour un géant), et recommençait si quelqu'un d'autre partait. Maintenant une ligne cassée se répare à part *(24 déc., simulé sur quatre heures avec un départ définitif tous les quarts d'heure : avec 40 machines, la part au travail passe de 39 à 70 % autour de Chicago, et de 63 à 72 % autour de Paris ; `docs/MEASURES.md` §15)*
- [x] De vraies couches de quatre géants dans notre moteur, avec leurs vrais poids — *Max* → Qwen3.5 122B et 397B, DeepSeek V4 Flash (291 milliards) et GLM 5.3 (753 milliards) : la première, une au milieu et la dernière se téléchargent seules, se chargent et calculent *(29 déc. : sur les ordinateurs de GitHub, `python -m mission.ladder try`, à refaire avec `[models]` dans le message d'un commit ; **des couches, pas encore une réponse entière**)*
- [x] **Un premier géant entier répond, avec ses vrais poids** — *Max* → DeepSeek V4 Flash (291 milliards, 97 Go) coupé entre 14 ordinateurs de 16 Go prêtés par GitHub, reliés par internet seulement, 0 € *(30 déc. : [l'essai](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143), 3 bonnes réponses sur 3, jusqu'à 21 personnes à la fois, 14 machines contrôlées sur 14 ; `MEASURES.md` §19. **Ce que ça ne prouve pas** : la vitesse (des processeurs, 0,8 mot par seconde) ni la chaîne)*
- [x] La machine qui tient les dernières couches de ce géant passe aussi ses contrôles — *Max* → au premier essai, une machine honnête sur 14 n'était jamais payée. Cause, trouvée en la rejouant seule avec les vrais poids : le premier jeton d'un texte y atteint 68 457, et 16 bits s'arrêtent à 65 504. Corrigé (`wide16` dans `blin/wire.py`), avec un test *(30 déc. : revu sur le géant entier, **14 machines contrôlées sur 14**)*
- [ ] **La mission : une vingtaine de PC prêtés par l'école d'Alex, vers le 5 janvier** — *Max* → `mission/` : une clé USB, une commande par PC, une sur le Mac ; ils portent ensemble le plus gros modèle possible, tout est mesuré, puis tout est effacé des PC. Mode d'emploi : `mission/LISEZMOI.md` *(29 déc. : le kit est prêt et répété en entier dans des conteneurs, sous Fedora (le système de l'école) et Ubuntu, sur x86 et sur Arm, et une fois derrière un pare-feu qui ferme tous les PC : 7 machines, un modèle de 9 milliards, une machine tuée en pleine réponse, un tricheur attrapé, tout effacé. 30 déc. : le même kit a porté un modèle de 291 milliards sur les ordinateurs de GitHub ; les PC de l'école ont 16 Go et les clés USB y sont permises, donc à 20 PC le calcul donne Qwen3.5 397B, si l'un d'eux a 120 Go de disque libre ; reste à regarder cette place, puis le jour J)*
- [ ] **La preuve sur des cartes graphiques** *(sur des processeurs, elle est faite depuis le 30 déc., gratuitement : la location ne sert plus qu'à mesurer la vitesse)* — *Max* → DeepSeek V4 Flash (160 Go) sur 2 ou 3 cartes de 96 Go louées dans des lieux différents (**location à faire valider par Alex**), en deux essais :

  | Essai | Machines | Ce qu'on fait | Durée | Prix (24 déc.) |
  |---|---|---|---|---|
  | **1. La carte** | Une NVIDIA T4 prêtée par Google Colab | Un bouton : [`scripts/new_card.ipynb`](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb). Il lance `scripts/new_card.sh`, qui compile, compare la carte au processeur, refait nos essais de triche, et chronomètre une couche de DeepSeek à sa vraie taille, sans télécharger le modèle | 2 h 30 le 30 déc., 1 h 30 maintenant | **0 $** · ✅ fait le 30 déc., bon |
  | **2. Le géant** | 3 machines à une carte de 96 Go (RTX PRO 6000), dans 3 villes ; 250 Go de disque et 64 Go de mémoire pour la première, 150 Go de disque pour les autres | La première porte le validateur (`MODEL=… scripts/testnet.sh up`), les trois lancent `blin --plain`. On mesure la vitesse, les contrôles, puis on éteint une machine en pleine réponse : deux suffisent pour porter le modèle | 3 à 4 h | 15 à 35 $ (1,06 à 2,69 $/h par carte) |

  On ne loue pour l'essai 2 que si l'essai 1 est bon. Fichier : `unsloth/DeepSeek-V4-Flash-GGUF/UD-Q4_K_XL/DeepSeek-V4-Flash-UD-Q4_K_XL-00001-of-00005.gguf` (155 Go). Le petit serveur du site (2 cœurs, 4 Go) ne peut pas contrôler un géant : le contrôleur relit de vraies couches de 3,6 Go. À copier sur la première machine, par Alex : la hotkey de `blin-owner` (jamais la coldkey) et le portefeuille `blin-devices` (tokens de test seulement). Prix vus chez [RunPod](https://www.runpod.io/gpu-models/rtx-pro-6000), [Vast.ai](https://computeprices.com/providers/vast/gpus/rtx-pro-6000) et [RTX 4090](https://www.runpod.io/gpu-models/rtx-4090) : à revérifier le jour même

**✅ Pour valider l'étape 4 bis**
- [ ] Ce modèle répond sur le testnet, contrôles compris, et sa vitesse mesurée est comparée au calcul de `GIANTS.md`.

---

### Étape 5 — Les supports de présentation (8–9 janv.) — niveau par défaut : **Extra**
- [x] Tableau de bord de démo — *Extra* → `blin/static/index.html`, servi par le validateur. *Avancé pour le Checkpoint #2.*
- [x] Site de présentation avec simulateur — *Extra* → **https://blin.garinio.com** *(22 déc. : refait de zéro selon la nouvelle directive : un monde en 3D à parcourir et à toucher, les géants, presque pas de texte ; chiffres vérifiés par `tests/test_site.py`, mise à jour par `site/deploy.sh`. Le film y reviendra quand il sera refait)*
- [x] Page `/simulation` : on choisit l'IA et le nombre de personnes, le routeur compose les lignes, et on voit les tokens par seconde pour tout le monde ; on peut changer la ligne pour voir — *Extra* → https://blin.garinio.com/simulation/ *(29 déc. : demandé par Alex, pour montrer ce qu'on attend et non les petites vitesses d'aujourd'hui ; c'est un calcul, et la page le dit ; comparé aux couches qu'on a chronométrées et à deux lignes réelles d'autres équipes, plus rapides que notre calcul : `docs/SIMULATION.md`, `test_site`)*
- [x] README : installation en une commande, explication du mécanisme, schémas, courbe de performance — *Extra* → *(24 déc. : le mécanisme en cinq étapes et une image de la ligne, dont les couches sont celles que le planificateur donne vraiment (`tests/test_planner.py`) ; vu en ligne sur GitHub. À relire quand le géant aura tourné)*
- [ ] `INCENTIVE.md` finalisé pour le jury — *Max* → *(25 déc. : une page de résumé en tête, avec ce que gagne chaque façon de tricher. 30 déc. : les seuils tiennent sur une carte NVIDIA. Reste : une relecture)*
- [x] **La différence avec BLIN, en grand** : les mêmes machines chacune seule, puis ensemble — *Extra* → *(30 déc., demandé par Alex : une ville la nuit où chaque fenêtre est une personne, dans la simulation et sur l'accueil du site ; un « ? » explique pourquoi, et pourquoi l'écart grandit avec le nombre de personnes (4,1 fois plus pour une personne, 8,7 pour 30, sur la même ligne) ; repris en haut du README, dans `JUDGES.md`, `PROPOSAL.md` et `SIMULATION.md`. C'est un calcul, et c'est écrit partout ; chaque chiffre est vérifié par `tests/test_site.py`)*
- [x] La même chose dans le deck et dans le texte à dire, avec Mistral 5 — *Extra* → *(30 déc. : une page « Same machines. 8.7 times more. », et les chiffres du routeur pour sept modèles)*
- [ ] La même chose dans la vidéo — *Extra*
- [x] Texte à dire ramené sous 5 minutes — *Medium* → *(30 déc. : 595 mots, 4 min 54 comptées à 130 mots par minute ; à chronométrer en le disant)*
- [ ] Deck : problème → solution → démo → optimisations → mécanisme → anti-triche → marché → go-to-market → roadmap mainnet — *Max*. *25 déc. : 18 pages faites et relues (privées, lien chez toi) ; restent les chiffres du premier géant, pages 6 et 17.*

**✅ Pour valider l'étape 5**
- [ ] Une personne extérieure installe et lance BLIN à partir du README seul.
- [x] Chaque chiffre du deck se retrouve dans `docs/` avec sa mesure. *(30 déc. : cherchés un par un par un script dans les 19 pages ; un seul était dépassé, 278 contrôles du second validateur au lieu de 551, corrigé. À refaire après le dernier relevé des compteurs)*

---

### Étape 6 — La vidéo (9–10 janv.) — niveau par défaut : **Extra**
Faite en dernier, quand tout le reste est figé : elle montre le vrai produit final.
- [ ] Scénario technique (3–5 min) : le réseau, une question qui traverse la ligne, panne et reprise, tricheur détecté, poids sur la chaîne, NetUID — *Max*
- [ ] **La courbe d'amélioration** : on part de la performance de départ, puis chaque optimisation s'ajoute avec son nom technique (MTP, prompt lookup, int8, chunked prefill, batching…) et son gain mesuré — *Extra*
- [ ] **Les géants d'abord** : des milliers de grosses machines, les plus grandes IA ouvertes, la preuve de l'étape 4 bis. Ni Mac, ni Pi, ni iPhone à l'image ; calculs et simulations annoncés comme tels — *Extra*
- [ ] Les technologies derrière BLIN, nommées (Petals, Helix, SpecExec, Sarathi, TOPLOC…) — *Medium*
- [ ] Tournage, montage, voix, son, relecture — *Extra*

**✅ Pour valider l'étape 6**
- [ ] Alex a regardé la vidéo en entier et l'a validée.
- [ ] Tout ce qui est montré comme fait est fait ; ce qui est simulé ou prévu est annoncé comme tel.

---

### Étape 7 — Soumettre le projet (10–11 janv.) → **limite : 19 janv. 16:59 (Paris)** — niveau par défaut : **Medium**
- [ ] **Revue finale** (code, README, deck, vidéo, cohérence code ↔ mécanisme) — *Ultracode*
- [ ] Check-list de soumission du §6.9 entièrement cochée — *Medium*
- [ ] **Compteurs relevés une dernière fois** sur le testnet (heures, réponses, contrôles, écritures de poids), dans `evidence/`, le README, `JUDGES.md`, le site et le deck — *Medium*
- [ ] **Version 0.4.0 publiée** : sans elle, les machines déjà installées gardent l'ancien moteur, sans Mistral 5 — *Medium*
- [ ] Site et simulation vus sur Safari, sur Firefox et sur un vrai téléphone — *Medium* → *(30 déc. : accueil et simulation vus dans WebKit, le moteur de Safari, sur le Mac (60 images par seconde), et dans Firefox 162 sur un ordinateur de GitHub, en grand, moyen et format téléphone : aucune erreur, rien qui dépasse, après avoir réduit la police de secours et les nombres sur téléphone. Reste un vrai téléphone)*
- [ ] Un second validateur sur une machine qui reste allumée : aujourd'hui, c'est le Mac et le Pi — *Medium*
- [ ] Étiquette `submission` posée sur le dépôt, tous les tests de GitHub verts ce jour-là — *Medium*
- [ ] Validateur et appareils actifs sur le testnet jusqu'à la fin du jugement (date à relire sur HackQuest, la soumission ayant été repoussée au 19 janv.) — *Medium*
- [ ] Soumission sur HackQuest : dépôt, vidéo, deck, NetUID, au plus tard le 11 janv. au soir — *toi*

**✅ Pour valider l'étape 7**
- [ ] La revue finale ne laisse aucun problème bloquant ouvert.
- [ ] La soumission est confirmée sur HackQuest (capture d'écran gardée).

---

### Étape 8 — Après la présentation : un réseau sûr et vraiment déployable (à partir du 12 janv.) — niveau par défaut : **Max**
Ce qui sépare un projet de hackathon d'un réseau où des inconnus branchent leurs appareils.

**8.1 Être sûr que ça marche**
- [ ] Une semaine sans arrêt sur le testnet, avec des pannes provoquées chaque jour (appareils coupés, réseau lent, validateur redémarré) — *Extra*
- [ ] Plusieurs validateurs indépendants en même temps, d'accord sur les notes — *Max*
- [ ] Des centaines d'appareils réels ou simulés sur plusieurs machines — *Extra*
- [ ] Surveillance et alertes : on sait qu'une panne arrive avant qu'un utilisateur le dise — *Medium*

**8.2 Qu'on ne puisse pas tricher**
- [ ] Revue par des personnes extérieures, avec une récompense pour qui trouve une triche — *Ultracode*
- [ ] Collusion entre appareils, identités multiples, validateur malhonnête : chaque attaque jouée en vrai — *Max*
- [x] G2 — Contrôles moins chers par engagement d'activations (l'idée de TOPLOC) — *Max* → avancé au 24 déc. : un contrôle ne relit plus qu'une couche au lieu de toutes celles de la machine (étape 4 bis)

**8.3 Que ce soit sécurisé**
- [ ] Confidentialité des questions : ce qu'un appareil peut deviner des états cachés qu'il reçoit, et comment le réduire — *Max*
- [ ] Le client n'exécute que du code signé ; mises à jour signées ; limites contre les abus (débit, taille, déni de service) — *Max*
- [ ] Clés : rotation, coldkey hors ligne, aucun secret sur un serveur — *Extra*

**8.4 Que ce soit déployable**
- [ ] A6 — Plusieurs relais, un par région — *Max* → fait le 24 déc. : les relais existent et leurs notes s'additionnent (F4). Reste : qu'une machine et un utilisateur choisissent le relais le plus proche
- [ ] Au-delà des 256 places (UID) d'un subnet : des groupes d'appareils derrière une même clé, payés entre eux selon leurs contrôles — *Max* → fait le 24 déc. : une clé tient jusqu'à 64 machines ou cartes (A12). Reste : partager ses gains entre plusieurs propriétaires
- [ ] Installation sans terminal sur iPhone, Mac, Windows, Linux et Android ; apps signées et sur les stores — *Extra*
- [ ] Validateur sur un serveur loué, installable par un tiers avec une seule commande — *Extra*
- [ ] Passage sur mainnet : coût, budget, règles d'inscription sans identités gratuites — *Max*

**8.5 Les optimisations à plus long terme**
- [ ] A8 — Groupes locaux : tensor parallèle dans une maison, pipeline entre maisons — *Max*
- [ ] C3 — Prompt calculé par un appareil riche en calcul, état envoyé aux autres — *Max*
- [ ] D3 — Cache KV en 2 bits pour les longs contextes — *Max*
- [ ] G3 — Réplication de l'état d'une session (reprise sans recalcul) — *Max*
- [ ] G4 — Étage doublé quand un appareil prend du retard — *Max*
- [ ] C5 — Le meilleur moteur par puce et par phase — *Extra* → fait pour le client Python (MLX sur Mac, llama.cpp sur CPU) ; MLX dans l'appli Mac et iPhone : pas fait *(22 déc. : reporté, MLX dans les applis est un gros chantier ; le client Python a déjà le meilleur moteur par puce)* *(23 déc. : MLX retiré du code. Il faut y réécrire chaque modèle à la main, alors que notre moteur les accepte tous)*

**✅ Pour valider l'étape 8**
- [ ] Un mois sur le testnet avec des appareils d'inconnus, sans intervention manuelle et sans triche réussie.

---

### 6.6 Demande de TAO testnet (étape 0)

**Ce qu'il faut savoir avant de demander**
- On demande pour **une seule adresse publique** : celle de la coldkey « owner » (elle commence par `5…`). Tu la crées toi-même dans ton terminal, avec un mot de passe que toi seul connais :
  ```bash
  uv run btcli wallet create -w blin-owner -H default
  ```
  Note la phrase de récupération **sur papier**. L'adresse à envoyer s'affiche avec `uv run btcli wallet show -w blin-owner`. N'utilise pas ton portefeuille existant « moi » : on sépare le projet du reste. **Ne jamais partager la phrase de récupération (mnemonic) ni un fichier de clé**, même à quelqu'un qui se présente comme admin. Toute personne qui demande ça est un arnaqueur.
- Coût lu le 14 déc. : **création de subnet = τ1** (`btcli query subnet-registration-cost --network test`). Il faut aussi payer l'inscription du validateur et de 4–6 mineurs, plus une mise sur le validateur pour qu'il obtienne le droit de noter (« validator permit »). **On demande 50 τ** : assez de marge sans paraître gourmand. Relire le coût juste avant d'envoyer, il varie.
- Où : le serveur **Discord officiel de Bittensor** (canal d'aide développeurs / testnet) et le **Telegram du hackathon** (lien sur la page HackQuest). Ne passer que par les liens officiels de docs.learnbittensor.org ou de HackQuest.
- Règles lues sur le testnet le 14 déc. : 720 subnets sur 1 024 maximum ; un nouveau subnet est protégé de la suppression pendant 864 000 blocs (≈ 120 jours) ; une seule création **pour tout le réseau** toutes les 720 blocs (~2,4 h), prise par des scripts dans le bloc qui suit l'ouverture : il faut tirer au bloc près (`scripts/snipe_subnet.py`).

**Message prêt à copier** (remplacer les crochets) :

> Hi! I'm building **BLIN** (Bittensor Lightweight Intelligence Network) for the **2026 Bittensor Global Hackathon (Track 1: Build a Subnet)**. It's a subnet that runs open-source LLMs split layer-by-layer across low-end devices (Raspberry Pi, old laptops), with validators spot-checking each miner's layers.
>
> Track 1 requires a live subnet on testnet with a NetUID, so I'd need testnet TAO to register the subnet and a validator + a few miners.
>
> - Current subnet registration cost on test: **1 τ**
> - Requested amount: **50 τ** (subnet + validator stake + a few miner registrations)
> - Testnet coldkey (SS58): **5EZmEzuLou53Baaz7QRNnfcaVUYLxLWEcVdNfWEbDHnyNTPU**
>
> Thanks a lot!

**Suivi**
- [x] Demande envoyée le : `14 déc. 2026` sur : `Telegram du hackathon`
- [x] TAO reçus le : `14 déc. 2026` (montant : `50 τ`)

---

### 6.7 Journal des écarts (points reportés en connaissance de cause)
| Date | Étape | Point reporté | Raison | À reprendre quand |
|---|---|---|---|---|
| 14 déc. | 0 | Test de charge pendant une lecture sur le serveur musique du Pi | Décision d'Alex : le Pi n'est qu'un appareil de test parmi d'autres, BLIN doit marcher sur n'importe quel appareil. Les plafonds CPU/mémoire sont déjà prouvés. | Seulement si on fait la démo vidéo avec le Pi en usage réel. |

| 22 déc. | 3 | Les gains de l'optimisation mesurés sur les vrais appareils (Mac, Pi, iPhone) | Le Pi est éteint, et Alex demande de faire l'étape 4 sans l'attendre. Les gains sont mesurés sur la simulation ; rien dans l'étape 4 n'en dépend. | Dès que le Pi est rallumé, et avant les supports de présentation (étape 5) : le jury doit voir des chiffres réels. |
| 25 déc. | 4 et 4 bis | Les 24 h d'affilée sur le testnet (étape 4) ; l'essai sur de vraies cartes NVIDIA, puis le vrai géant (étape 4 bis) | Le Pi ne répond plus, et Alex préfère ne pas louer de cartes maintenant. Alex décide de commencer la présentation (étape 5) sans attendre : elle n'a besoin que des chiffres déjà mesurés, et la place du géant y reste annoncée comme « à venir ». Les cases des étapes 4 et 4 bis restent ouvertes. | Avant la vidéo (étape 6) : la présentation reçoit alors les chiffres du géant, ou dit qu'il n'a pas tourné. |

### 6.8 Journal des décisions
| Date | Question | Décision | Alternatives écartées et pourquoi |
|---|---|---|---|
| 14 déc. | Version du SDK Bittensor | **SDK v11** (11.3), Python 3.12, géré par `uv` | **Ancien template + SDK v9/v10** : écarté, la v11 a supprimé Axon/Dendrite/Synapse et le template officiel en dépend. Construire sur une API abandonnée nous ferait paraître datés devant un jury de builders, et `btcli` n'est plus maintenu séparément. **Python 3.14** (installé sur le Mac) : écarté, risque de compatibilité avec PyTorch à l'étape 1. |
| 14 déc. | Transport validateur ↔ mineur | **HTTP FastAPI + httpx, requêtes signées par hotkey** (`bt.http_auth`, recette officielle v11). Le mineur n'accepte que les validateurs avec permis, lus sur la chaîne. | Websockets / gRPC : possibles plus tard pour le flux d'activations (Q2), inutiles pour l'étape 0. |
| 14 déc. | Q3 — Moteur d'inférence | **Moteurs hétérogènes derrière une interface de tranche commune** (états cachés en entrée/sortie) : **MLX** sur puces Apple, **llama.cpp patché** (notre patch : exécuter une plage de couches) sur CPU, ARM et le reste, **transformers float32** seulement comme référence dans les tests. Mesures : Mac MLX 209 tok/s, llama.cpp Metal 151 ; Pi llama.cpp 15 tok/s. | **PyTorch/transformers partout** (recommandation initiale) : 0,2 tok/s sur CPU (noyaux de repli pour l'attention linéaire de Qwen3.5), 4–5× plus lent que llama.cpp sur le Pi même en int4. **MLX partout** : 0,6 tok/s sur le CPU du Pi. **llama.cpp RPC / prima.cpp** : un maître qui doit avoir tout le modèle, pensé pour un réseau local de confiance. **Un seul moteur** : on perdrait 38 % sur le Mac et la porte vers WebGPU (navigateurs, téléphones). |
| 14 déc. | Q4 — Modèles | **Famille Qwen3.5** (Apache-2.0, de 0,8B à 397B, même tokenizer, gérée par llama.cpp et MLX) : 3 couches sur 4 en attention linéaire à état fixe (peu de mémoire par appareil), tête MTP native (décodage spéculatif). **Simulation et tests : 0.8B.** **Démo Mac + Pi : 35B-A3B** (MoE, ~20 Go en 4 bits : ne tient sur aucun des deux seul, tient sur les deux ; 3B paramètres actifs par token, donc supportable par le CPU du Pi). Poids 8 bits quand la mémoire le permet (99 % d'accord avec la pleine précision contre 75–85 % en 4 bits). | **Qwen2.5 / Qwen3 denses 0,5–3B** (plan initial) : cache KV sur toutes les couches (la mémoire grandit avec le contexte sur chaque appareil), pas de tête MTP. **Llama 3.x** : licence restrictive. **27B dense** pour la démo : ~15 Go en 4 bits, 27B paramètres actifs par token, trop lent pour le Pi. *Risque : le patch MoE n'est pas encore testé, à valider à l'étape 3.* |
| 14 déc. | Format des activations sur le réseau | **float16** : 2 048 octets par token et par saut pour le 0.8B. Plus grande valeur mesurée à toutes les coupes : 5,9 (limite float16 : 65 504). Aussi fidèle que float32 face à la pleine précision (KL 5,07e-4 contre 5,08e-4 sur GPU, 1,46e-3 contre 1,50e-3 sur CPU). | **float32** : 2× plus d'octets pour aucun gain mesuré. **bfloat16** : même effet que float16 sur CPU, moins précis sur GPU (KL 2,0e-6 contre 6,2e-7). |
| 14 déc. | Critères du test de référence | (1) Découpe : écart **nul** exigé, même moteur, même appareil. (2) Format float16 : **aussi fidèle que float32** face à la référence pleine précision. (3) Mélange de moteurs : KL dans l'enveloppe des deux moteurs purs (+10 %) et accord à moins de 2 écarts-types. | Deux critères écrits d'abord ont été **remplacés après des échecs, en le disant** : « mêmes tokens gloutons en float16 » (sur CPU, llama.cpp re-quantifie les activations en 8 bits, donc toute perturbation, même un autre CPU en float32, peut faire bifurquer une génération sans perte de qualité ; mesuré : bifurcation sur le CPU du Mac, KL identique à float32) ; « accord à 2 points près » (bruit statistique de ±4,5 points sur 102 tokens ; texte allongé à 304 tokens et KL comme critère principal). |
| 14 déc. | Isolation des portefeuilles | Dev localnet dans `.localnet/wallets` (sans mot de passe, ignorés par git) ; testnet dans une coldkey dédiée **avec** mot de passe | Utiliser `~/.bittensor/wallets` : écarté, on risquerait de mélanger des clés jetables avec ton portefeuille existant « moi ». |
| 14 déc. | **Q1 — Qui orchestre** | **Le validateur** (option a) : il mesure chaque appareil lui-même, découpe le modèle en « lignes » (une ligne = une copie complète du modèle répartie sur quelques appareils), route les requêtes, contrôle, note et écrit les poids. | **Orchestrateur séparé** : un acteur de confiance de plus, hors du jeu des incitations. **Coordination entre mineurs** : chaque mineur annoncerait ses propres capacités, faciles à falsifier, et personne ne mesurerait. |
| 14 déc. | **Q2 — Circulation des activations** | **Par le validateur (étoile)**, sur la connexion WebSocket que le mineur ouvre lui-même. Trois gains : aucun port à ouvrir chez le mineur (box, 4G : prouvé à l'étape 1 avec le Pi) ; le validateur voit l'entrée et la sortie de chaque tranche, donc il peut la recalculer seul (contrôle par rejeu, sans faire confiance à personne) ; il chronomètre chaque saut. Coût : deux trajets réseau par saut au lieu d'un, compté dans le coût fixe par saut que le planificateur mesure. | **Mineur → mineur direct** : plus rapide sur un même réseau local, mais exige des ports ouverts et des reçus signés pour vérifier. Gardé pour plus tard, pour des groupes d'appareils sur un même réseau. |
| 14 déc. | Transport (remplace l'entrée « HTTP + httpx » ci-dessus) | **WebSocket ouvert par le mineur, authentification mutuelle par hotkey** : le mineur signe sa connexion (`bt.http_auth`), le validateur vérifie qu'elle est inscrite sur le subnet et prouve sa propre hotkey en signant le nonce du mineur. | HTTP requête/réponse : le validateur devrait joindre le mineur, donc le mineur devrait ouvrir un port. |
| 14 déc. | Mesure de la vitesse | **Le validateur chronomètre chaque appareil sur son horloge**, en deux points (1 couche puis 4) : coût par couche + coût fixe par saut (réseau, moteur). Les vitesses annoncées par les mineurs sont ignorées ; un appareil peut paraître plus lent qu'il n'est, jamais plus rapide. | **Auto-évaluation du mineur** : falsifiable, et trompeuse même honnête (le GPU du Mac paraissait le plus lent : son coût fixe par saut écrasait tout). |
| 14 déc. | Planificateur (v1) | **Règles + deux plans candidats** (« glouton » et « chaque gros appareil seul d'abord »), on garde celui qui produit le plus de tokens/s au total. Testé sur 7 cas (`tests/test_planner.py`). | **Programmation dynamique exacte** (prévue à l'étape 3) : pas encore comparée à l'optimum. C'est la seule réserve sur la case « Scheduler adaptatif » de l'étape 3, qui reste décochée. |
| 14 déc. | Contrôle par rejeu (vérification) | **Après chaque requête, tirage au sort d'au plus un mineur de la ligne**, dont le validateur recalcule les couches sur ses entrées enregistrées. Seuils calibrés sur 448 appels honnêtes (GPU Metal contre CPU) : états cachés 8 % (honnête ≤ 3,7 %, triche ≥ 13 %) ; dernière tranche : écart médian ≤ 0,6 logit par requête (honnête ≤ 0,18, poids 4 bits ≥ 1,53). **Période d'essai** : 3 contrôles réussis d'affilée avant de servir des utilisateurs. Échec : score à 0 et 10 min d'exclusion. Détail : `docs/INCENTIVE.md`. | **Égalité exacte** : impossible entre puces différentes (1,2 % d'écart mesuré). **Hachage type TOPLOC** : moins coûteux, gardé pour quand le coût du rejeu comptera. |
| 14 déc. | Tableau de bord et simulation Docker **avancés** (prévus aux étapes 4 et 3) | Demande d'Alex pour le Checkpoint #2 : une démo lançable qui montre le réseau, les requêtes, et marche sur n'importe quelle machine. Faits maintenant : `blin/static/index.html` (carte des lignes en direct), `docker/compose.yml` + `scripts/demo.sh` (6 appareils simulés : CPU, mémoire et latence réseau propres à chacun). | Les garder pour la fin : le Checkpoint #2 n'aurait montré que des logs. |
| 14 déc. | Blockchain locale | **Un seul nœud** (le seul producteur de blocs de la chaîne `dev`) au lieu des 3 de l'image officielle : 0,6 Go au lieu de 5,5 Go, ~5 % de CPU au lieu de plusieurs cœurs. Sur le localnet, **inscription par preuve de travail**, rendue facile par Alice (l'administrateur de la chaîne locale) : les inscriptions payantes doivent passer par le « MEV shield », dont les transactions chiffrées expirent sur une chaîne à blocs de 0,25 s avant d'être finalisées ; et une preuve n'est valable que 5 blocs (1,25 s), trop court à la difficulté normale (9 min pour 8 inscriptions). Alice lève aussi le gel des réglages, qui couvre ici presque tout le temps (époques de 10 blocs, gel de 10 blocs). Sur testnet (blocs de 12 s), les mineurs paient leur inscription normalement. | **3 nœuds** : la mémoire et le CPU manquaient à la simulation des appareils. **Contourner le shield** : refusé par le SDK, à raison. |
| 14 déc. | Dépôt « master repo » du Track 1 (abhirupinspace) | **On reprend ses informations et check-lists, pas son code** : notre pile SDK v11 (sans Axon/Dendrite) est plus récente que son template, et son script de création de subnet est moins précis que `snipe_subnet.py`. Repris : `SPEC_VERSION` envoyé avec les poids (`weights_version`), trafic de validation aléatoire, check-list de soumission (§6.9). | Copier son template : ce serait revenir à une API abandonnée. |
| 14 déc. | Mémoire de la tête de sortie | La dernière tranche calcule par **micro-lots de 64 tokens** au lieu de 512 : sa mémoire de calcul pour les scores des 248 000 mots passe de 485 Mio à 61 Mio. Le prompt est un peu plus lent à traiter sur cette tranche seulement. Le planificateur compte ces 61 Mio dans le coût de la tête. | 512 : trois processus du validateur tués faute de mémoire dans Docker, et une tête de sortie trop lourde pour les petits appareils. |
| 14 déc. | Vitesse des appareils simulés | **Un facteur de lenteur par appareil** (`--slow`, simulation seulement) : chaque calcul prend N fois plus de temps, comme sur un appareil N fois plus lent. Docker limite le temps CPU d'un conteneur mais ne ralentit pas un cœur : un « Pi Zero » limité à ¼ de cœur calculait les petits morceaux à pleine vitesse, et les mesures donnaient n'importe quoi (le « gaming PC » mesuré 100 fois plus lent que le « Pi Zero », donc 1 couche sur 24). | **Limite CPU seule** : mesures fausses, plan absurde. |
| 15 déc. | Mémoire des appareils simulés | **Limite stricte, sans swap** (`memswap_limit` = `mem_limit`), et un tricheur de 768 Mo au lieu de 2 Go. Avec swap, le « Pi Zero » au bord de ses 512 Mo envoyait son propre programme dans le swap : chaque requête de sa ligne attendait des minutes. Avec un tricheur de 2 Go, la machine virtuelle de Docker (8 Go) saturait et tout se figeait 5 min. | Garder le swap : un appareil à court de mémoire rampe au lieu d'échouer franchement. |
| 15 déc. | **Mécanisme v1 : les petits appareils travaillent et sont payés** | Constat d'Alex sur le tableau de bord : le « gaming PC » prenait presque tout. Mesuré : en v0 (une requête à la fois par ligne), les quatre petits appareils étaient occupés 4 à 44 % du temps et touchaient 9 % de la paie. **v1** : (1) chaque tranche a 6 places de séquence, une ligne traite plusieurs requêtes à la fois comme une chaîne de montage (`tests/test_pipeline.py` : résultat identique au bit près, CPU et GPU) ; (2) le planificateur équilibre les étapes de chaque ligne (chaque appareil reçoit autant de couches que sa vitesse le permet) ; (3) le trafic de validation garde chaque ligne pleine ; (4) la paie reste **linéaire** : couches × tokens vérifiés. Résultat sur les 6 appareils de démo : 106,6 tok/s au lieu de 58,4, les petits passent de 9 % à 35 % de la paie pour 35 % du calcul (`docs/MEASURES.md` §7, `docs/INCENTIVE.md`). | **Bonus pour petits appareils** : un gros serveur se déguiserait en 50 « Pi » (sybil). **Paie selon le temps passé** plutôt que le travail : payer la lenteur. **Plusieurs requêtes par ligne sans places de séquence** : les états se mélangent entre requêtes. |
| 15 déc. | Tirage des contrôles payés | **Un mineur payé de tout le réseau**, sur sa dernière requête, d'autant plus probable que sa paie attend depuis longtemps (un petit appareil est payé aussi souvent qu'un gros) ; à 30 % des requêtes, et chaque fois que le vérificateur est libre (au plus toutes les 10 s). Période d'essai sur des requêtes de 16 tokens. | **Tirer parmi les membres de la requête qui vient de finir** : la paie se débloquait surtout pour la ligne la plus rapide ; en direct, les petits restaient à 0 % payé pendant des minutes. **Au prorata de ce qui est dû** : le plus rapide accumule le plus, donc il est tiré le plus, et les petits attendaient encore. |
| 15 déc. | Vitesse mesurée en service | **Une couche coûte ce que l'appareil calcule** (jamais moins que la mesure du validateur à son arrivée), **le reste du saut est un coût par saut** (réseau, travail du validateur). | **Tout le temps du saut divisé par le nombre de couches** : le surcoût du validateur était facturé autant de fois que l'appareil a de couches en moins ; sur la simulation, le « Pi Zero » (4 couches) paraissait 8 fois plus lent que sa mesure d'arrivée et le planificateur le mettait de côté. |
| 15 déc. | Replanification | **Une ligne cassée (départ, panne, tricheur) est refaite tout de suite** ; un nouvel appareil n'est placé que si le débit gagne 10 % ; une replanification pour le seul gain (25 %), au plus toutes les 5 min. Les requêtes de validation d'une ligne qui recharge s'arrêtent aussitôt. | Replanifier à chaque arrivée ou à chaque nouvelle mesure : chaque rechargement coûte des dizaines de secondes, et en direct les lignes passaient plus de temps à recharger qu'à servir. |
| 17 déc. | Réponse en cours quand les lignes changent | **Elle déménage** : elle s'arrête au prochain token et continue sur une autre ligne, avec les mots déjà écrits. Les deux lignes sont payées pour ce qu'elles ont fait et contrôlées chacune sur leur partie (`tests/test_move.py`). Vu en direct : nouveau plan 1 s après un débranchement. | Attendre la fin des réponses avant de redistribuer : une longue réponse laissait tous les autres appareils sans ligne pendant des minutes (le bug vu par Alex sur la vidéo). |
| 17 déc. | Tolérance du contrôle | **La médiane de la requête et presque tous les appels sous 8 %**, quelques pics permis (2 + 1 appel sur 32), jamais au-delà de 30 %. | Même limite pour chaque appel : un appareil honnête a été banni pour un seul calcul à 11,9 % (un pic naturel, environ 1 appel sur 8 000). Un tricheur, lui, est au-dessus à chaque appel. |
| 17 déc. | Mesure d'un appareil rapide | **Le plus grand de deux temps** : celui du validateur et celui que l'appareil déclare, sur le quart le plus rapide de 24 essais. | L'horloge du validateur seule : sur un réseau chargé, le « gaming PC » a paru calculer gratuitement et a reçu 19 couches sur 24. Une déclaration ne peut que faire paraître plus lent, donc mentir ne rapporte rien. |
| 17 déc. | Appareils de la démo | **Aucun ne prête de quoi porter plus des deux tiers du modèle**, et le « gaming PC » est 1,5 fois plus lent qu'avant : deux lignes de trois appareils, tous utiles (demande d'Alex : montrer que l'union fait la force). Sur un Mac, son GPU est prêté aux appareils simulés : environ 50 tok/s au lieu de 21. | Un gros appareil qui tient presque une ligne à lui seul : on montrait le contraire de notre idée. |
| 17 déc. | **App iPhone** (demande d'Alex : l'iPhone mine pour de vrai sur le testnet, et le jury peut l'essayer) | **App SwiftUI native**, avec le même moteur llama.cpp que les autres appareils, compilé en bibliothèque : mêmes calculs, donc même contrôle par rejeu. Elle trouve le validateur sur la chaîne, ne télécharge que ses couches, montre le réseau en direct. Points affichés comme virtuels partout, aucun portefeuille dans l'app. | **Page web (WebGPU)** : pas de mémoire garantie, un second moteur à auditer. **App qui ne fait que regarder** : ce ne serait pas du vrai minage. |
| 17 déc. | Diffusion de l'app au jury | **Lien public TestFlight** d'abord. L'App Store refuse les versions de test (règle 2.2) et le minage de crypto sur l'appareil (3.1.5) ; l'app prête du calcul à une IA, sans jeton ni portefeuille, et il faut le présenter ainsi, honnêtement. | App Store directement : un refus pendant la semaine du jugement nous laisserait sans app. |
| 17 déc. | Clé d'un téléphone | **ed25519**, créée dans l'iPhone, gardée dans son trousseau. Le validateur tient la liste des téléphones et exige ce schéma pour eux. | sr25519 (le standard Bittensor) : absent d'iOS, il aurait fallu embarquer du code cryptographique tiers. Croire le schéma annoncé par la requête : faille connue, refusée par le SDK. |
| 17 déc. | Inscription d'un téléphone | **Le validateur inscrit le téléphone**, payé par un portefeuille à part qui ne contient que des TAO de test (`blin-devices`), 20 par heure au plus. | Demander au jury un portefeuille et des TAO de test : personne n'essaierait l'app. *À ne jamais faire sur mainnet : des identités gratuites.* |
| 17 déc. | Adresse publique du validateur | **Tunnel https + adresse écrite sur la chaîne**, signée par la hotkey. Tout le direct passe en WebSocket : les tunnels gratuits retiennent les flux SSE (vu dans la doc de Cloudflare avant de lancer). | Ouvrir un port de la box : impossible sur beaucoup de connexions. VPS : un coût de plus, pas nécessaire pour le test. |
| 18 déc. | Mac et Linux sur le réseau de test | **L'app existe aussi en app Mac native** (cible `BLINMac`, même code, grande fenêtre : l'appareil à gauche, le réseau ou Ask à droite ; elle se nomme d'après sa puce) et **un client terminal `blin`** pour Linux et macOS, installé en une ligne depuis GitHub, avec une vue en direct ou des lignes simples (`--plain`, le Pi). Même chemin que le téléphone : sa propre clé ed25519, place demandée au validateur, pas de portefeuille. Il télécharge le fichier du modèle avant de se connecter. Chaque app et le client s'ouvrent sur un avertissement : démo sur le subnet de test, questions générées, pas encore stable, rien à gagner. | L'app iPhone telle quelle sur Mac (« Designed for iPhone ») : une petite fenêtre de téléphone, moche sur un écran de Mac. Garder le mineur Python à portefeuille pour le public : il faut une coldkey, un mot de passe et payer l'inscription, trop pour un test. |
| 18 déc. | Comment découper et optimiser | **Pipeline par couches sur internet, et tout le reste pour réduire les allers-retours** : décodage spéculatif, int8 sur le fil, MoE à peu de paramètres actifs, orchestrateur qui place modèles, couches et phases (`docs/SPLITTING.md`, `docs/OPTIMIZATIONS.md`, étape 3). | Tensor ou experts parallèles par internet : 2 attentes par couche, 5 à 12× plus lent (modélisé) ; gardé à l'intérieur d'une maison (A8). Modèles de diffusion : pas encore mûrs. Top-k sur les activations : erreurs qui s'accumulent. |
| 18 déc. | Ordre des étapes | **L'optimisation avant le mécanisme final, puis les supports, la vidéo et la soumission comme étapes à part**, et une étape 8 après la présentation (sécurité, triche, déploiement). Limite : l'optimisation s'arrête le 2 janv. | **Tout optimiser après le 12 janv.** (ordre précédent) : le jury n'aurait vu que des promesses. **Optimiser sans date de fin** : le mécanisme d'incitation (30 % de la note) en aurait payé le prix. |
| 22 déc. | **Attraper des poids à peine plus légers** (6 ou 5 bits au lieu de 8) | **On regarde la forme de l'erreur, pas sa taille.** Une puce arrondit chaque mot à sa façon ; de mauvais poids poussent tous les mots dans le même sens. Le contrôle mesure cette part commune. Une petite erreur est un doute, qui suspend la paie ; deux de suite sur nos propres questions valent un échec. Limites calibrées sur les questions du validateur (`scripts/calibrate_audit.py`) : sur 100 questions et 15 découpes, aucun appareil honnête n'est mis en doute (4 500 contrôles : le GPU, le processeur du Mac, et le moteur du Raspberry Pi) ; des poids 6 bits ne passent que 1,1 % du temps, 5 bits 0,7 %, 4 bits 0,1 %, presque toujours sur une réponse de moins de 16 mots, trop courte pour juger. | **Baisser la limite de 8 %** : un GPU honnête monte à 2,3 %, des poids 6 bits commencent à 1,5 %, aucune limite ne les sépare. **Comparer chaque mot à la moyenne du texte** (première version) : une page de retours à la ligne faisait accuser un GPU honnête. **Exclure au premier doute** : n'importe qui pourrait écrire un texte pour faire exclure un appareil honnête. |
| 22 déc. | Réponses connues par cœur (nos questions sont publiques) | **Un plafond de paie** : une ligne n'est jamais payée pour plus de passages que ses appareils n'ont prouvé pouvoir en calculer, sur l'horloge du validateur. Les appareils honnêtes n'y perdent rien (100 % de leur travail payé, sur la démo et dans une région simulée de 100 appareils). | **Garder nos questions secrètes** : le code est public. **Ne payer qu'une fois une question identique** : il suffit de changer un chiffre. |
| 22 déc. | Quatre défenses prévues, abandonnées après examen | Contrôle d'une ligne entière, longues questions de validation, coût de la tête mesuré par appareil, questions identiques payées une fois par heure : aucune n'apporte quelque chose de plus que ce qui existe (raisons dans `docs/INCENTIVE.md` §5). | Les coder parce qu'elles étaient dans le plan : du code en plus, aucune triche en moins. |
| 22 déc. | Point d'entrée des clients | **Le format de l'API d'OpenAI**, que la plupart des programmes parlent déjà, avec une limite par adresse (8 réponses à la fois, 12 000 tokens puis 50 par seconde). Ce que le réseau ne sait pas faire est refusé avec la raison. | **Notre propre format** : il faudrait écrire un client pour chaque langage. **Des clés d'API** : une clé gratuite ne limite personne ; elles viendront avec les clients payants. |
| 22 déc. | **Nouvelle directive** (Alex) | **Viser les plus grandes IA ouvertes, portées à plusieurs par des milliers de grosses machines.** Site refait, documents réorientés, étape 4 bis créée. | **Le réseau des petits appareils** (Pi, téléphones, vieux portables) : gardé comme banc d'essai et toujours accepté, mais ce n'est plus le message. |
| 23 déc. | **Q2 revue : les états vont droit d'une machine à l'autre** | **Liens directs chiffrés**, le validateur présente les voisines et contrôle toujours par rejeu : chaque bout déclare l'empreinte de ce qu'il a envoyé ou reçu, et montre les états quand il est tiré. | **Tout par le validateur** (décision du 14 déc.) : deux trajets par saut ; sur une ligne de onze machines, c'est le plus gros du temps. Gardé comme secours. |
| 23 déc. | **Accepter tous les modèles ouverts** | **Le moteur lit le graphe du modèle et trouve seul où le couper** et ce qui traverse la coupe : aucun nom de modèle dans le code. | **Une règle par architecture** : cent cinquante règles à écrire, et une de plus à chaque nouveau modèle. |
| 23 déc. | Ce qu'on montre et ce qu'on vend | **Montrer avec DeepSeek V4 Pro** (licence MIT, 11 cartes, une couche qui propose les mots suivants) ; **viser ensuite Kimi K3.1 Pro**, pour du travail qui peut attendre (lots de textes). | **Une conversation en direct** : des dizaines d'hébergeurs répondent plus vite que nous ne pourrons jamais le faire. **GLM 5.3** : ses prix de gros sont sous le coût de l'électricité de nos machines. |
| 24 déc. | **Contrôler une couche au lieu de toutes** | **La machine s'engage d'abord, le tirage vient après** : pour chaque mot, 32 sommes de ce qu'elle avait entre ses couches ; pour un mot sur huit, les nombres eux-mêmes. | **Des sommes seules** (première version, écrite puis jetée le même jour) : une machine qui connaît les sommes qu'elle a déclarées peut ajuster après coup ce qu'elle montre. **Tout garder** : huit fois plus de mémoire. **Tout recalculer** (avant) : 425 Go à relire pour une seule machine. |
| 25 déc. | **Que faire d'un contrôle en doute** | **Ne jamais le payer**, qui que ce soit qui ait posé la question : tricher sur les seuls utilisateurs fait perdre plus que cela ne rapporte. | **Cacher quelles questions sont les nôtres** : le rythme des calculs les trahit de toute façon, et la page publique perdrait ses réponses en direct. **Faire écrire nos questions par le modèle** : plus dur à reconnaître, jamais impossible. **Exclure au deuxième doute d'un utilisateur** : quelqu'un pourrait chercher un texte qui fait exclure des honnêtes. |
| 23 déc. | Le mode « une question par ligne » (version 0) | **Retiré du code** : il ne servait plus qu'à se comparer à une version de neuf jours. | Le garder : du code que personne ne lance et que chaque changement doit contourner. |
| 23 déc. | Les six machines simulées | **Renommées en grosses machines** (station de travail, serveurs, mini PC), mêmes réglages : la démo est la maquette d'un réseau qui porte un géant. | Le téléphone et le Raspberry Pi d'avant : on montrait le contraire de la directive. |
| 29 déc. | **La mission à l'école** (demande d'Alex : une vingtaine de PC prêtés, un modèle bien plus gros) | **Un kit à part, `mission/`** : un pilote sur le Mac donne les ordres, un des PC sert de validateur, les autres portent le modèle. Clés du jour, poids calculés mais pas écrits sur la chaîne, et la paie commence après un seul contrôle. Tout tient dans un dossier qui s'efface seul. Les PC trouvent le Mac par notre propre site ; si un pare-feu les ferme, le validateur appelle le Mac, qui lui passe les autres. | Inscrire vingt clés sur le testnet pour une heure ; passer par les tunnels gratuits de Cloudflare : limités en nombre, et une adresse neuve met des minutes à répondre |

### 6.9 Check-lists testnet et soumission (reprises du dépôt « master repo » du Track 1)

**Testnet (étape 3)**
- [x] NetUID obtenu : **733** (17 déc., bloc 8677449, 1 TAO). Une seule création pour tout le testnet toutes les 720 blocs (~2,4 h), prise au bloc près : `scripts/snipe_subnet.py`. *14 déc. : le créneau de 21:57 a été pris par quelqu'un d'autre dès le premier bloc (8661469). Notre script avait planté au même instant (bug corrigé et vérifié à blanc sur le Pi). Le script n'a pas été relancé ensuite : aucune demande n'est partie. 17 déc. : script renforcé (coupure réseau, jamais de second achat) et création réussie sur une chaîne locale jetable ; à 03:10, le créneau du testnet était ouvert et libre.*
- [x] `start-call` juste après la création : le subnet n'émet rien avant. *(17 déc. : actif, première émission au bloc 8677462)*
- [x] Hyperparamètres (réglables par le propriétaire) : `commit_reveal_weights_enabled` = oui, `yuma3_enabled` = oui, `liquid_alpha_enabled` = oui, `weights_version` = 2. *(17 déc. : les quatre relus sur la chaîne. 22 déc. : `SPEC_VERSION` est passé à 3 avec le mécanisme final ; la chaîne accepte les versions plus récentes que la sienne, nos poids sont bien écrits)*
- [x] Mineurs sur une **coldkey distincte** de celle du propriétaire (sinon leur émission est brûlée). *(22 déc. : relu sur la chaîne, le validateur, uid 0, est sur la coldkey du propriétaire, les uid 1 à 8 sur celle de `blin-devices`)*
- [x] Validateur joignable depuis internet : il publie son adresse sur la chaîne et les mineurs l'appellent. Les mineurs, eux, n'ont besoin d'aucun port. *(22 déc. : un tunnel gratuit depuis le Mac. Cloudflare a oublié son adresse pendant que le Mac était fermé ; `scripts/testnet.sh` en prend maintenant une nouvelle tout seul, et les appareils l'ont retrouvée sur la chaîne en moins de deux minutes. Pour une adresse qui ne change pas : un petit serveur)*
- [x] RPC public limité à ~1 requête/s par IP : le validateur lit la chaîne toutes les 12 s en une seule session ; à garder ainsi. *(30 déc. : relu dans `blin/validator.py`)*
- [ ] Neurones (validateur + mineurs) actifs **jusqu'à la fin du jugement**.
- [ ] Après la création : changer le mot de passe de la coldkey et retirer la coldkey du Pi. *(Alex : `uv run python scripts/change_password.py blin-owner`, puis effacer le fichier `coldkey` du Pi)*

**Soumission (étape 7)**
- [x] README : installation, démo en une commande, section « Hackathon disclosure » (ce qui existait avant le hackathon, ce qui vient de tiers : llama.cpp patché, SDK Bittensor). *(30 déc. : relu, les trois y sont)*
- [ ] Vidéo de 5 min maximum : le problème → le métagraphe en direct → un tour du validateur → un tricheur ramené à 0 → le pitch.
- [x] NetUID testnet dans le README : **733**, en badge tout en haut.
- [ ] NetUID testnet sur HackQuest, avec les liens : dépôt, site, vidéo, deck. *(Alex, le jour de la soumission)*

---

## 7. Risques principaux
| Risque | Parade |
|---|---|
| Pas de TAO de testnet à temps → pas de NetUID → disqualifiant en Track 1 | Demander **aujourd'hui**, relancer, prévoir de créer le subnet dès réception. |
| Trop ambitieux pour ~3 semaines effectives | Ordre strict : d'abord un subnet complet simple, ensuite les optimisations. Chaque étape doit produire quelque chose de démontrable. |
| « C'est lent » (objection du jury) | Assumer et chiffrer : réseau de débit, pas de latence ; montrer le pipelining et le décodage spéculatif comme réponses. |
| Différences numériques entre architectures qui font échouer la vérification | **Mesuré à l'étape 1** : identique au bit près sur un même type d'appareil ; 1,2 % d'écart entre puces différentes (99–99,7 % de tokens identiques). Tolérance calibrée sur ces chiffres. |
| Un géant avec ses vrais poids se comporte autrement que nos copies minuscules | La coupe est vérifiée au bit près sur 150 modèles minuscules et la vitesse sur des couches à leur vraie taille. **30 déc. : DeepSeek V4 Flash a répondu avec ses vrais poids, coupé en 14** (`MEASURES.md` §19), sur des processeurs ; il reste les cartes graphiques. |
| Lampas, Shard, Mesh LLM font déjà répondre un géant coupé | Les nommer nous-mêmes. Ils répondent plus vite à une personne ; aucun ne paie ni ne contrôle des inconnus. |
| Nos machines d'essai tombent pendant le jugement (comme le Pi le 23 déc.) | Le validateur sur un serveur avant le jugement, et une deuxième série de clients ailleurs. |
| Engy (SN53) perçu comme « la même chose » | Le dire nous-mêmes : eux, une grappe par mineur ; nous, une machine par mineur. Reconnaître qu'ils servent déjà de gros modèles, et réussir la preuve de l'étape 4 bis. |

---

## 8. Glossaire express
- **Couche (layer)** : un étage du LLM. **Activation** : le vecteur qui passe d'une couche à la suivante.
- **Pipeline parallèle** : chaque machine fait des couches différentes, l'une après l'autre.
- **Tensor parallèle** : chaque couche est coupée entre plusieurs machines, qui doivent se parler en permanence.
- **Prefill / decode** : lecture du prompt d'un coup / génération token par token.
- **Cache KV** : mémoire de la conversation gardée par chaque couche pour ne pas tout recalculer.
- **Quantification** : stocker les nombres sur moins de bits (16 → 4) pour réduire la RAM.
- **Décodage spéculatif** : un petit modèle devine plusieurs tokens, le gros les valide d'un coup.
- **Localnet / testnet / mainnet** : blockchain privée sur ton Mac / réseau public de test / réseau réel.
- **NetUID** : le numéro de notre subnet sur la chaîne.
- **Synapse / axon / dendrite** : message / serveur du mineur / client du validateur, dans le SDK Bittensor.

---

## Sources
- Hackathon : https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon
- Subnets d'inférence : https://www.coingecko.com/learn/top-bittensor-subnets-dtao · https://cryptobriefing.com/chutes-surplus-onchain-inference-growth/
- IOTA (SN9) : https://arxiv.org/html/2507.17766v1 · https://docs.macrocosmos.ai/subnets/subnet-9-iota
- Engy (SN53) : https://github.com/hanlinai/engy · https://www.remio.ai/post/bittensors-80-gpu-kimi-k3-claim-puts-consumer-ai-infrastructure-to-the-test
- Petals : https://arxiv.org/abs/2312.08361
- prima.cpp : https://arxiv.org/html/2504.08791v2
- exo : https://www.cnx-software.com/2025/02/18/exo-software-a-distributed-llm-solution-running-on-a-cluster-of-computers-smartphones-or-sbcs/
- TOPLOC : https://arxiv.org/abs/2501.16007
- Localnet : https://docs.learnbittensor.org/local-build/deploy · https://bittensor.com/docs/guides/local-development
- Création de subnet / testnet : https://docs.learnbittensor.org/subnets/create-a-subnet · https://github.com/opentensor/bittensor-subnet-template/blob/main/docs/running_on_testnet.md
