# Lancer le relais EyesEdge

Comment démarrer le relais, y relier un iPhone, et quoi faire dans chaque
situation courante. Pour la personne qui héberge le relais.

- Ce que le relais sait faire, fonction par fonction : [`CAPACITES.md`](CAPACITES.md)
- Les services appelés par l'application : [`INTEGRATION-iOS.md`](INTEGRATION-iOS.md)
- La sécurité : [`SECURITE.md`](SECURITE.md)

## En bref

| Je veux… | Commande | Scénario |
|---|---|---|
| vérifier la configuration | `python -m relay check` | [1](#1-première-installation) |
| lancer le relais | `python -m relay serve` | [2](#2-lancer-le-relais-réel) |
| relier un iPhone | `python -m relay pair` | [3](#3-relier-un-iphone-au-relais) |
| voir les iPhone reliés | `python -m relay devices` | [5](#5-retirer-un-iphone) |
| retirer un iPhone | `python -m relay revoke <id>` | [5](#5-retirer-un-iphone) |
| arrêter le relais | `Ctrl-C` dans son terminal | [6](#6-arrêter-et-relancer) |

Toutes les commandes se lancent à la racine du dépôt, environnement Python
activé. Le relais n'a pas de page d'administration : tout passe par ces
commandes, par son terminal et par un journal
([scénario 10](#10-savoir-ce-qui-se-passe)).

## Les deux relais

| | Relais réel | Relais simulé |
|---|---|---|
| Sert à | utiliser la vraie caméra | développer l'application sans caméra |
| Caméras | celles du compte du fabricant | deux fausses caméras, image de test |
| Réglages | le fichier `.env` | des variables sur la ligne de commande |
| Port habituel | 8443 | 8444 |
| Contacte le fabricant | oui en `hybrid` et `meari`, jamais en `onvif` | jamais |

Chaque relais a **son dossier de données** (`RELAY_DATA_DIR`). Ce dossier
contient son certificat et la liste des iPhone reliés. Deux conséquences :

- un iPhone relié à un relais n'est pas relié à l'autre ;
- supprimer ce dossier, ou en changer, oblige à relier de nouveau chaque iPhone.

## 1. Première installation

Il faut Python 3.12 et `ffmpeg`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r relay/requirements.txt
```

Copier `relay/env.example` vers `.env` à la racine du dépôt, le remplir, puis :

```bash
chmod 600 .env
```

```bash
python -m relay check
```

`check` affiche l'adresse, le port, le mode, et dit pour chaque secret s'il est
présent (`set`) ou absent (`MISSING`). Il n'affiche jamais la valeur d'un secret.

À régler dans `.env` :

| Réglage | Valeur |
|---|---|
| `RELAY_HOST` | l'adresse du serveur sur le réseau de la maison. Une adresse précise, jamais `0.0.0.0` |
| `RELAY_PORT` | `8443` |
| `RELAY_BACKEND` | le mode, voir [scénario 8](#8-choisir-le-mode) |

Laissé à `127.0.0.1`, le relais ne répond qu'à la machine elle-même : un iPhone
ne peut pas le joindre.

## 2. Lancer le relais réel

1. Fermer l'application du fabricant (CloudEdge) sur le téléphone. Une connexion
   au compte du fabricant coupe celle des autres : les deux ne tiennent pas
   ensemble.
2. Lancer :

```bash
python -m relay serve
```

Le relais affiche son adresse, son mode et l'empreinte de son certificat. Il
occupe le terminal tant qu'il tourne.

Vérifier qu'il répond, depuis un autre terminal :

```bash
curl -k https://<adresse-du-serveur>:8443/v1/health
```

Réponse attendue : `{"status":"ok"}`.

Ne lancer **qu'un seul** relais réel à la fois : deux relais connectés au même
compte se coupent l'un l'autre.

## 3. Relier un iPhone au relais

À faire une fois par iPhone et par relais. Le relais doit tourner.

```bash
python -m relay pair
```

La commande affiche un code et dessine son QR code dans le terminal.
L'application le lit avec l'appareil photo.

| Règle | Valeur |
|---|---|
| Durée de vie du code | 10 minutes |
| Nombre d'usages | un seul |
| iPhone reliés au maximum | 5 |

- Le QR code doit apparaître en entier : agrandir la fenêtre s'il est coupé.
- Code périmé ou scan raté : relancer la commande, elle crée un nouveau code.
- La commande ne redémarre pas le relais.

Ce QR code relie **l'iPhone au relais**. Ce n'est pas le QR code imprimé sur la
caméra, et il n'ajoute aucune caméra.

## 4. Ajouter une caméra

Cela se fait dans l'application, pas sur le relais. Une fois l'iPhone relié,
« Ajouter une caméra » montre la liste des caméras que le relais connaît.

| Mode | D'où vient la liste | Nom affiché |
|---|---|---|
| `hybrid`, `meari` | le compte du fabricant | celui donné dans CloudEdge, sinon le numéro de série |
| `onvif` | la caméra réglée dans `.env` | son numéro de série |
| `fake` | deux fausses caméras | « Caméra » suivi des quatre derniers chiffres du numéro |

Le relais donne à l'application le nom **et** le numéro de série de chaque
caméra : c'est l'application qui choisit lequel afficher.

Limites :

- une caméra neuve, ou remise à zéro, doit d'abord être installée une fois avec
  CloudEdge : le relais ne sait pas le faire ;
- le relais ne sait pas renommer une caméra.

## 5. Retirer un iPhone

```bash
python -m relay devices
```

```bash
python -m relay revoke <id>
```

`devices` donne l'identifiant, le nom et la dernière connexion de chaque iPhone.
`revoke` retire celui dont on donne l'identifiant : il ne peut plus se
connecter. Relancer ensuite le relais pour couper une connexion déjà ouverte.

## 6. Arrêter et relancer

- Arrêter : `Ctrl-C` dans le terminal du relais.
- Relancer : `python -m relay serve`. Les iPhone restent reliés, les réglages
  des caméras sont gardés.

Si le terminal est fermé, arrêter le relais par son numéro de processus :

```bash
lsof -nP -iTCP:8443 -sTCP:LISTEN
```

```bash
kill <numéro>
```

Ne jamais arrêter « tout ce qui s'appelle relay » (`pkill`) : cela coupe aussi
les autres relais de la machine.

## 7. Lancer le relais simulé

Pour développer l'application sans caméra. Il peut tourner **en même temps**
que le relais réel, à condition d'avoir un autre port et un autre dossier de
données.

```bash
RELAY_BACKEND=fake RELAY_ENV_FILE=none RELAY_HOST=<adresse-du-serveur> RELAY_PORT=8444 RELAY_DATA_DIR=<autre-dossier> python -m relay serve
```

| Variable | Rôle |
|---|---|
| `RELAY_BACKEND=fake` | caméras simulées |
| `RELAY_ENV_FILE=none` | ne lit pas `.env` : aucun secret, aucun contact avec le fabricant |
| `RELAY_HOST` | sans elle, le relais n'écoute que sur `127.0.0.1` |
| `RELAY_PORT`, `RELAY_DATA_DIR` | différents de ceux du relais réel |

Les commandes `pair`, `devices` et `revoke` du relais simulé demandent **les
mêmes variables** devant elles. Sans elles, elles s'adressent au relais réel.

Ce que montre le relais simulé : deux fausses caméras, et une mire de couleur
à la place de la vidéo. Une mire qui s'affiche veut dire que le
direct marche.

## 8. Choisir le mode

Le mode se règle dans `.env` (`RELAY_BACKEND`), puis relancer le relais.

| Mode | Vidéo, mouvement, détection, redémarrage | Sirène, lumière, réglage du Wi-Fi | Contact avec le fabricant |
|---|---|---|---|
| `hybrid` | réseau de la maison | par le fabricant | oui |
| `onvif` | réseau de la maison | indisponibles | jamais |
| `meari` | par le fabricant | par le fabricant | oui |

Le mode `onvif` demande en plus l'adresse de la caméra (`RELAY_ONVIF_HOST`) et
son mot de passe ONVIF (`RELAY_ONVIF_PASSWORD`). Donner à la caméra une adresse
fixe sur le routeur : sinon elle change et le relais la perd.

## 9. Passer un iPhone d'un relais à l'autre

L'application ne connaît qu'un relais à la fois. Pour passer du relais simulé
au relais réel, ou l'inverse :

1. Lancer **l'ancien** relais, celui auquel l'iPhone est relié.
2. Y retirer l'iPhone ([scénario 5](#5-retirer-un-iphone)), avec les variables
   de ce relais.
3. Fermer puis rouvrir l'application : elle apprend qu'elle a été retirée et
   propose de s'appairer.
4. Créer un code sur le **nouveau** relais ([scénario 3](#3-relier-un-iphone-au-relais))
   et le scanner.

Si l'ancien relais est arrêté, l'application affiche « Relay Unreachable » et
ne propose rien : il faut le relancer d'abord. Supprimer l'application ne
suffit en général pas, iOS garde son appairage.

## 10. Savoir ce qui se passe

Deux endroits où regarder :

| Où | Contenu |
|---|---|
| le terminal du relais | ses avertissements et ses erreurs, par exemple une coupure du flux de la caméra |
| `audit.log`, dans le dossier de données | codes créés, appairages, connexions, retraits, caméras ajoutées, directs ouverts, séquences téléchargées |

| Ce qu'on voit | Cause probable | Quoi faire |
|---|---|---|
| `Configuration refused: … readable by other users` | `.env` lisible par d'autres comptes | `chmod 600 .env` |
| `Configuration refused: RELAY_HOST must be one precise address` | `RELAY_HOST=0.0.0.0` | mettre l'adresse du serveur |
| Le relais ne démarre pas, port occupé | un relais tourne déjà | [scénario 6](#6-arrêter-et-relancer) |
| « Relay Unreachable » dans l'application | relais arrêté, iPhone hors du Wi-Fi de la maison, ou adresse du serveur changée | relancer le relais ; vérifier `RELAY_HOST` |
| La caméra passe hors ligne dès qu'on ouvre CloudEdge | les deux se disputent le compte | fermer CloudEdge |
| Le QR code n'est pas lu | code périmé, ou dessin coupé | relancer `pair`, agrandir la fenêtre |

Si l'adresse du serveur change : corriger `RELAY_HOST` dans `.env`, relancer le
relais, puis relier de nouveau chaque iPhone. L'application garde l'adresse lue
dans le QR code.

## Ce qui a été essayé

| Scénario | État |
|---|---|
| 1, 2, 5, 6, 7 | essayés sur le serveur |
| 3 | QR code relu par un lecteur ; appairage d'un iPhone essayé avec le relais simulé |
| 4 | essayé avec le relais simulé |
| 8 | `hybrid` et `onvif` essayés sur la caméra ; `onvif` pas encore essayé caméra coupée d'Internet |
| 9 | côté relais essayé ; côté iPhone pas encore confirmé |
| Changement d'adresse du serveur | pas essayé |
