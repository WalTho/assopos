<div align="center">

# AssoPOS

**La caisse web pensée pour les associations et les événements.**
*A touch-friendly point-of-sale web app for associations: till, live kitchen screen, e-mailed receipts and sales reports.*

[![CI](https://github.com/WalTho/assopos/actions/workflows/ci.yml/badge.svg)](https://github.com/WalTho/assopos/actions/workflows/ci.yml)
[![Dernière version](https://img.shields.io/github/v/release/WalTho/assopos?style=flat-square&color=b08d57&label=version)](https://github.com/WalTho/assopos/releases/latest)
![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?style=flat-square&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local-003B57?style=flat-square&logo=sqlite&logoColor=white)
![Sans abonnement](https://img.shields.io/badge/sans-abonnement-b08d57?style=flat-square)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-b08d57?style=flat-square&logo=buymeacoffee&logoColor=0a110e)](https://buymeacoffee.com/walto)

<img src="docs/screenshots/01-caisse.png" alt="Écran de caisse" width="900">

</div>

---

## Pourquoi AssoPOS ?

Une buvette, une soirée, un marché de Noël : il vous faut une caisse simple, que des bénévoles
prennent en main en deux minutes, sans matériel spécifique ni abonnement. **AssoPOS tourne dans
un navigateur** (PC, tablette, téléphone) sur un seul ordinateur qui sert de « serveur » de caisse.
Vos données restent chez vous, dans un fichier local.

- **Caisse tactile** : touchez les produits, ajoutez une note par article (« sans oignons »), appliquez une réduction, encaissez en deux étapes avec calcul de la monnaie.
- **Écran cuisine en temps réel** : les commandes arrivent numérotées, vieillissent du blanc au jaune puis au rouge, se marquent « prêtes » en un tap. Vue « à préparer en série » qui cumule les quantités.
- **Tickets en attente** : mettez une commande de côté, modifiez-la, reprenez-la plus tard.
- **Tickets électroniques** : PDF envoyé par e-mail au client (SMTP configurable).
- **Produits et stock** : catégories, images, stock optionnel produit par produit, prix libre, billets d'événement avec date, coût des ingrédients et marge.
- **Clients** : fiche client, création directe depuis la caisse, historique.
- **Rapports** : chiffre d'affaires, panier moyen, marge, ventes par jour, part par catégorie, moyens de paiement, produits les plus vendus, heures de pointe, export CSV.
- **Sauvegardes et export/import** complets des données.
- **Deux thèmes** (vert encre sombre, graphite chaud), interface responsive et installable sur l'écran d'accueil du téléphone.

## Aperçu

| Cuisine en temps réel | Rapports de vente |
|:---:|:---:|
| <img src="docs/screenshots/02-cuisine.png" alt="Écran cuisine" width="440"> | <img src="docs/screenshots/03-rapports.png" alt="Rapports de vente" width="440"> |

<div align="center">
<img src="docs/screenshots/04-produits.png" alt="Gestion des produits" width="900">
</div>

> Les captures utilisent les données de démonstration fournies (`seed_demo.py`) : association, clients et e-mails entièrement fictifs.

## Télécharger (Windows)

La [dernière version](https://github.com/WalTho/assopos/releases/latest) contient :

- **`AssoPOS-…-windows.zip`** : décompressez le dossier entier, double-cliquez sur `AssoPOS.exe`. La caisse s'ouvre dans votre navigateur, sans fenêtre noire : l'application tourne en arrière-plan avec une icône près de l'horloge (clic droit → *Quitter AssoPOS* pour l'arrêter ; relancer `AssoPOS.exe` rouvre simplement la caisse). Un journal `AssoPOS.log` est écrit à côté de l'exécutable. Vos données (`instance/`, `tickets/`) sont créées à côté de l'exécutable : copiez ces dossiers pour sauvegarder ou mettre à jour.
- **`assopos-…-source.zip`** : le code source.
- **`SHA256SUMS.txt`** : les sommes de contrôle.

Windows peut afficher un avertissement « SmartScreen » car l'exécutable n'est pas signé : choisissez « Informations complémentaires » puis « Exécuter quand même ».

## Essayer depuis le code source (2 minutes)

```bash
git clone https://github.com/WalTho/assopos.git
cd assopos
python -m venv venv
venv\Scripts\activate           # Linux/macOS : source venv/bin/activate
pip install -r requirements.txt
python seed_demo.py             # données de démonstration fictives
python app.py                   # puis ouvrez http://localhost:5000
```

Le guide complet d'installation, de configuration et d'utilisation suit.

---

## 1. Installation (à faire une fois, sur l'ordinateur qui fera office de "serveur" de caisse)

Il faut Python 3.9 ou plus récent.

```bash
cd assopos
python3 -m venv venv
source venv/bin/activate        # sous Windows : venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Lancement

```bash
python app.py
```

Un message indique que le serveur tourne sur `http://127.0.0.1:5000`. Par défaut,
l'application n'écoute que sur l'ordinateur lui-même (réglage prudent).

- **Sur l'ordinateur lui-même** : ouvrez `http://localhost:5000`
- **Depuis un autre appareil** (téléphone, tablette, autre PC) **connecté au même
  réseau Wi-Fi** : dans **Paramètres → Téléphones et tablettes**, activez
  « Autoriser les appareils du réseau » (un mot de passe admin est exigé, section Sécurité),
  cliquez sur « Redémarrer l'application », puis ouvrez sur l'appareil l'adresse affichée
  (de la forme `http://192.168.x.x:5000`). Au premier lancement, Windows peut demander
  d'autoriser l'accès réseau : acceptez pour les réseaux **privés**. Désactivé par défaut.

Pour forcer l'ouverture au réseau sans passer par les Paramètres (développeurs) :

```bash
POS_HOST=0.0.0.0 python app.py            # Windows (PowerShell) : $env:POS_HOST="0.0.0.0"; python app.py
POS_PORT=5050 python app.py               # changer de port
```

Pour trouver l'adresse IP de l'ordinateur qui héberge l'application :
- Linux/Mac : `hostname -I` ou `ifconfig`
- Windows : `ipconfig` (ligne "Adresse IPv4")

Astuce : sur l'appareil mobile, ajoutez la page à l'écran d'accueil (menu du
navigateur → « Ajouter à l'écran d'accueil ») pour un accès en un tap, comme une app.

### Données de démonstration (facultatif)

`seed_demo.py` remplit la base avec des données **entièrement fictives** (association
« Les Amis du Pré-Vert », ~22 produits, 8 clients, ~47 tickets sur les 6 derniers jours dont
des tickets en attente, des commandes cuisine et des ventes annulées) pour explorer ou
présenter l'application :

```bash
python seed_demo.py            # ne fait rien si la base contient déjà des données
python seed_demo.py --force    # sauvegarde la base actuelle (instance/backups/), la vide, puis re-remplit
```

Les dates sont relatives à « maintenant » : relancez avec `--force` pour « rafraîchir » la démo.
Aucun e-mail n'est envoyé (aucun SMTP n'est configuré dans la démo).

## 3. Première configuration

Dans **Paramètres** :
- Renseignez le nom et l'adresse de l'association (affichés sur les tickets PDF).
- Renseignez les identifiants **SMTP** de votre messagerie pour pouvoir envoyer les
  tickets par e-mail (ex. avec Gmail : serveur `smtp.gmail.com`, port `587`, et un
  « mot de passe d'application » généré dans les paramètres de sécurité Google —
  le mot de passe habituel ne fonctionne pas).

Dans **Produits**, créez vos catégories (Boissons, Nourriture, Évènements...) puis
vos produits. Activez le suivi du stock uniquement pour les produits concernés
(le stock est optionnel, produit par produit).

## 4. Utilisation au quotidien

- **Caisse** : touchez les produits (avec leur image si vous en avez ajouté une) pour
  les ajouter au panier, choisissez un client existant ou **créez-en un directement
  depuis la caisse** (bouton "+ Client", sans quitter l'écran), une réduction
  éventuelle (0 à 100%, curseur ou raccourcis), une note libre par article visible
  sur le ticket cuisine (ex. "sans oignons"), puis **Encaisser** ou **Mettre en
  attente**. L'encaissement se fait en deux étapes : d'abord les détails du paiement
  (avec, pour les espèces, le calcul automatique de la monnaie à rendre), puis un
  écran de confirmation récapitulant le ticket avant validation définitive.
- **En attente** : reprenez un ticket sauvegardé pour l'encaisser, ou cliquez sur
  **✏️ Modifier** pour rouvrir son contenu dans la caisse (articles, quantités,
  notes, client, réduction) avant de l'enregistrer ou de l'encaisser directement.
- **Produits** : prix de vente, prix d'achat optionnel (pour calculer la marge),
  image du produit, stock optionnel. Pour un plat préparé, une option avancée
  ("🧾 Option avancée : détailler le coût des ingrédients") permet de lister,
  pour une portion, la quantité et le coût de chaque ingrédient (ex. 1 saucisse
  à 0,30€, 80g de farine à 0,10€) — le prix d'achat du produit est alors calculé
  automatiquement comme la somme de ces coûts. C'est une information
  strictement interne : elle n'apparaît jamais sur le ticket ni en caisse,
  seulement dans la fiche produit et dans les Rapports (icône 🧾 cliquable pour
  le détail d'un produit, et un tableau **"Ingrédients utilisés"** qui cumule
  automatiquement, sur toute la période choisie et tous produits confondus, les
  quantités et le coût de chaque ingrédient — par exemple "combien de saucisses
  vendues ce mois-ci, et pour combien").
- **Clients** : fiche avec catégorie (Client / Staff / Artiste), historique d'achats
  et total dépensé.
- **Ventes** : historique des ventes encaissées, avec le détail de chaque ticket et
  un bouton **Annuler cette vente** (le stock éventuellement décompté est restitué
  automatiquement, et la vente annulée n'entre plus dans le chiffre d'affaires des
  rapports). Un raccourci d'annulation est aussi disponible juste après un
  encaissement, en cas d'erreur immédiate.
- **Cuisine** : écran dédié à la préparation, qui n'affiche que les articles des
  catégories choisies dans Paramètres (par exemple "Nourriture", pour ne pas
  polluer la cuisine avec les boissons ou les places d'évènement). Deux colonnes
  claires : « À préparer » et « Prêtes », avec un code couleur selon le temps
  d'attente, mis à jour **en temps réel** (dès qu'une vente est encaissée sur un
  autre appareil, la commande apparaît immédiatement, sans attendre de rechargement).
  Chaque article peut porter une note libre saisie en caisse (ex. "sans oignons",
  "à emporter"), bien visible sur le ticket cuisine. Un ticket marqué prêt peut
  ensuite être retiré définitivement de l'écran (individuellement ou tous en une
  fois en fin de service). Un signal sonore prévient d'une nouvelle commande — il
  faut toucher l'écran une fois au chargement de la page pour l'activer (contrainte
  des navigateurs, pas de son sans interaction préalable). Un bouton plein écran
  permet d'utiliser proprement une tablette dédiée en cuisine.
  Un **historique du jour** (accessible depuis l'écran cuisine) récapitule les
  commandes servies avec leur temps de préparation, pour ajuster l'organisation
  d'un évènement à l'autre.
- **Préparation en série (ex. barbecue)** : quand beaucoup de commandes
  contiennent les mêmes articles (précommandes pour un BBQ, une buvette...),
  l'écran cuisine affiche un **cumul en haut de l'écran** ("Saucisse × 20,
  Merguez × 8...") pour préparer en une seule fournée au lieu de faire du
  ticket par ticket. Chaque article de chaque commande peut ensuite être coché
  individuellement au fur et à mesure qu'il est remis au client — une commande
  disparaît automatiquement de la file une fois tous ses articles remis. Une
  **barre de recherche** permet de retrouver en un instant le ticket d'un
  client par son nom ou son numéro.
  **Important** : cet écran est pensé pour quelqu'un qui a les mains libres
  entre deux commandes (un poste de préparation classique). Si la même
  personne cuisine ET distribue en même temps (le cas typique d'un grill
  BBQ tenu par une seule personne, les mains prises par les pinces), ce n'est
  pas praticable — dans ce cas, préférez le système de **jetons physiques** :
  achetez une fois pour toutes des jetons réutilisables (un par type
  d'article), remis au client à la caisse au moment du paiement. Le client
  les donne ensuite directement au grill, sans que la personne aux pinces
  n'ait besoin de lire quoi que ce soit sur un écran — le jeton est la preuve
  et la trace de qui a reçu quoi. Pour ne pas oublier d'en donner, la caisse
  affiche un encart **"🎟️ Jetons à remettre au client"** dès qu'une vente
  contient des articles d'une catégorie cuisine — visible à la fois avant de
  valider l'encaissement et sur l'écran de confirmation après paiement, y
  compris quand un ticket en attente est encaissé plus tard depuis "En
  attente" (cas typique d'une précommande payée à l'arrivée).
- **Rapports** : chiffre d'affaires, panier moyen, marge (prix de vente − prix
  d'achat), ventes par catégorie/produit/moyen de paiement, sur une
  période de votre choix (du jour à plusieurs années), avec export CSV.
- **Qui encaisse ?** : en caisse, un bouton en haut de l'écran permet à chaque
  bénévole d'indiquer son prénom avant de vendre (choix rapide parmi les noms
  configurés dans Paramètres, ou saisie libre). Ce n'est pas une authentification
  avec mot de passe — juste un repère pratique en cas de litige : le prénom est
  visible sur chaque ticket dans l'écran **Ventes**, pour savoir qui a encaissé
  tel ou tel ticket précis (il n'y a volontairement pas de classement ou de
  statistiques par bénévole dans les Rapports). Le prénom choisi est mémorisé sur
  l'appareil jusqu'au changement suivant.
- **Billets d'évènement** : dans la fiche produit, cochez « Billet d'évènement » (proposé
  automatiquement pour une catégorie de type évènement) et renseignez la **date** de
  l'évènement (heure facultative, heure locale). La date apparaît sur la tuile en caisse,
  dans la liste des produits, dans le détail de la vente et sur le **ticket PDF**
  (« Évènement : 20/12/2026 à 20:30 »). Elle est conservée à l'export/import.
- **Prix libre** : un produit peut être marqué "Prix libre" dans sa fiche (pour un
  concert à prix libre, un don...) — en caisse, taper dessus demande le montant à
  chaque vente au lieu d'utiliser un prix fixe.
- **Envoi du ticket par e-mail** : après une vente, téléchargez le PDF puis cliquez
  sur "Ouvrir dans ma messagerie" — votre application mail habituelle (Gmail,
  Outlook...) s'ouvre avec le message prêt, il ne reste qu'à joindre le PDF et
  envoyer. Aucune configuration requise. Un envoi automatique par SMTP reste
  disponible en option avancée dans Paramètres.
- **Paramètres → Sauvegarde** : le bouton **Exporter toutes les données** télécharge
  un fichier JSON contenant l'intégralité de la caisse (produits, catégories,
  clients, ventes, réglages — sans les mots de passe, ni le mot de passe SMTP).
  L'import est « tout ou rien » et fait une sauvegarde de la base juste avant. Copiez ce fichier sur un autre appareil et utilisez
  **Importer** là-bas pour retrouver exactement les mêmes données (utile pour
  changer d'ordinateur, faire une sauvegarde régulière, ou dupliquer la caisse pour
  un évènement).
- **Sauvegardes automatiques** : en plus de l'export manuel, l'application
  sauvegarde automatiquement la base de données en arrière-plan (fréquence
  réglable dans Paramètres, désactivable), garde les 30 dernières, et propose un
  bouton "Sauvegarder maintenant" ainsi que le téléchargement de chaque sauvegarde.
- **Thème sombre** : activable dans Paramètres → Apparence. S'applique
  immédiatement et à tous les appareils connectés à cette caisse (c'est un réglage
  global, pas propre à chaque appareil).

### Imprimer le ticket sur une imprimante thermique 80 mm

Le ticket PDF (« Ticket PDF » dans le détail d'une vente) est un rouleau de **80 mm de large**,
dont la hauteur s'adapte au nombre de lignes (une seule page, même pour un long ticket).

1. Dans le pilote de l'imprimante, choisissez le papier **80 mm** (rouleau, hauteur « continue » / « auto »).
2. Dans la boîte d'impression du lecteur PDF : **Échelle / Taille = 100 % (« Taille réelle »)**, jamais
   « Ajuster à la page » ni « Réduire » (sinon le texte est déformé et les marges changent).
3. Marges de l'imprimante : « aucune » ou minimales. Le ticket garde 6 mm de marge intérieure, car la zone
   réellement imprimable d'un rouleau 80 mm est souvent de 72 mm (4 mm perdus de chaque côté).
4. Les imprimantes thermiques impriment en noir et blanc : le bandeau jaune sort en gris tramé et le
   texte reste lisible. Pour un rendu plus net, activez l'option « noir pur / pas de tramage » si le pilote en propose une.
5. Faites un premier essai sur un petit ticket, puis sur un ticket de 20 lignes avant le service.

Vérification : `python tools/ticket_check.py DOSSIER` génère quatre tickets de test (court, noms très longs,
billets d'évènement, 40 lignes) ; avec PyMuPDF installé dans un environnement temporaire, il les convertit aussi en PNG
(203 et 300 dpi) pour les contrôler visuellement.

## 5. Sécurité et connexion

Par défaut, l'application est en **accès libre** (comme avant) — pratique pour
démarrer sans configuration. Dès que vous définissez un mot de passe admin dans
**Paramètres → 🔒 Sécurité**, toute l'application devient protégée par une page
de connexion.

- **Deux mots de passe** possibles : **admin** (accès à Produits, Clients,
  Ventes, Rapports, Paramètres) et **staff** (accès à la Caisse, En attente et
  Cuisine uniquement). Un simple mot de passe partagé par rôle — pas de compte
  individuel à créer. Le mot de passe admin fonctionne aussi pour les écrans
  staff.
- **Changer ou retirer un mot de passe** (Paramètres → 🔒 Sécurité) : il faut saisir le
  mot de passe admin **actuel**, et chaque nouveau mot de passe est à confirmer (4
  caractères minimum, le staff doit différer de l'admin). Boutons « Retirer le mot de
  passe staff » et « Retirer la protection (admin) » (avec confirmation ; retirer l'admin
  efface aussi le staff et rend l'accès libre). Activer la protection depuis Paramètres
  vous laisse connecté en admin, donc pas de verrouillage involontaire. Contrôles faits
  côté serveur (`POST /api/settings/passwords`).
- **100% hors ligne** : la vérification se fait entièrement en local (mot de
  passe haché en base), sans connexion internet ni service externe.
- **Session longue durée** : une fois connecté, un appareil reste connecté (pas
  besoin de se reconnecter à chaque service). Pour se déconnecter explicitement,
  utilisez "Déconnexion" dans le menu.
- **Verrouiller la caisse** : pour s'absenter un instant sans perdre le ticket en
  cours ni se déconnecter, le bouton "Verrouiller" affiche un écran de mot de
  passe par-dessus l'application — le panier en cours et la session restent
  intacts, il suffit de retaper le mot de passe (staff ou admin) pour reprendre
  exactement où on en était.

### Hors ligne, fuseau horaire, confirmations

- **Aucune requête externe** : Bootstrap 5.3.3 (`static/vendor/bootstrap/`) et les polices
  Inter, Space Grotesk, JetBrains Mono (`static/fonts/`, woff2 latin + latin-ext) sont
  embarqués ; aucun CDN.
- **Dates** : la base stocke de l'UTC. L'API envoie des dates ISO avec suffixe `Z`, les
  navigateurs affichent l'heure locale ; côté serveur (rapports par jour, export CSV, PDF,
  historique cuisine, filtres de dates) c'est l'**heure locale de l'ordinateur serveur** qui
  fait foi (`utils/tz.py`, changements d'heure inclus). Une vente à 00h30 est donc bien
  comptée dans le jour local. L'export JSON reste en UTC.
- **Confirmations** : toutes les confirmations (suppression, annulation, import...) passent
  par une fenêtre intégrée unique, `confirmDialog()` dans `static/js/common.js`.
- **Port de test** : Chrome/Edge refusent le port 5060 (réservé SIP) ; pour tester dans un
  navigateur lancez par ex. `POS_PORT=5160 python app.py`.

## 6. Plusieurs caisses en même temps

La base de données utilise le mode WAL de SQLite, qui permet à plusieurs
appareils d'encaisser simultanément sans se bloquer mutuellement. En usage normal
(quelques caisses actives à la fois), cela suffit largement ; ce n'est pas conçu
pour un très grand nombre d'écritures simultanées, mais c'est très confortable
pour une association avec 2 à 5 points de caisse.

## 7. Sauvegardes régulières

Le fichier `instance/pos.db` contient toute la base de données SQLite. Vous pouvez
aussi simplement copier ce fichier pour sauvegarder ou dupliquer la caisse, en plus
de l'export JSON intégré à l'application.

## Structure du projet

```
assopos/
├── app.py                  # Application Flask (routes web + API)
├── seed_demo.py            # Données de démonstration fictives (voir §2)
├── models.py                # Modèles de base de données
├── extensions.py
├── utils/
│   ├── tz.py                 # Conversion UTC / heure locale
│   ├── pdf_ticket.py         # Génération des tickets PDF
│   ├── email_sender.py       # Envoi des tickets par e-mail
│   └── export_import.py      # Export / import complet des données
├── templates/                # Pages HTML
├── static/                   # CSS et JavaScript
└── instance/pos.db           # Base de données (créée au premier lancement)
```

---

<div align="center">

### Ce projet vous est utile ?

Il est gratuit et sans publicité. Si votre association l'utilise et que vous voulez soutenir son développement :

[![Buy Me a Coffee](https://img.shields.io/badge/☕%20Offrez%20moi%20un%20caf%C3%A9-b08d57?style=for-the-badge&logoColor=0a110e)](https://buymeacoffee.com/walto)

Fait par [Thomas Flament](https://github.com/WalTho), développeur web full-stack et UI/UX freelance.

</div>
