# SergeAgent

Serge est un programme qui gagne de l'argent tout seul, sous le contrôle
de son propriétaire. Il cherche des besoins sur le web, teste des idées de
business auprès de vrais prospects, garde la meilleure, la construit, la
vend et encaisse.

Il a une adresse e-mail, un numéro de téléphone, une carte bancaire, un
compte Stripe et un accès permanent à Internet. Le propriétaire (Julien)
valide les décisions importantes, depuis une console web (Mission Control)
ou Discord.

La seule vraie limite de Serge est la légalité. Il ne trompe personne et
assume d'être un agent IA.

---

## Deux pipelines

Le B2B, en 8 étapes, vend à des entreprises par la prospection :

```text
1. Pré-prospection     trouver des besoins, choisir des business à tester
        ↓
2. Conception du POC   écrire le plan du test, construire un livrable d'essai
        ↓
3. Prospection légère  tester auprès d'une quarantaine de prospects
        ↓
4. Choix               garder le meilleur des 3 tests
        ↓
5. Construction        construire le vrai produit, brancher le paiement
        ↓
6. Prospection lourde  vendre à plus grande échelle, livrer, améliorer
        ↓
7. Mémoire             tirer des leçons de ce qui s'est passé
        ↓
8. Caisse              encaisser, relancer les impayés
```

Le B2C, en 6 étapes, vend à des particuliers par des vidéos sur TikTok et
Instagram, publiées par un humain (les six étapes sont construites, pas
encore essayées sur le serveur) :

```text
1. Idées pour particuliers   trouver un service trop cher, choisir des idées
        ↓
2. Petit produit gratuit     les fonctions principales, sur téléphone
        ↓
3. Test par les vidéos       trois vidéos en trois jours, puis un humain décide
        ↓
4. Choix de l'idée           garder la meilleure
        ↓
5. Produit fini              la version payante
        ↓
6. Vie du produit            des vidéos régulières, des évolutions
```

Tout le reste du projet s'organise autour de ces deux chaînes.

## Où lire la suite

| Pour… | Lire |
|---|---|
| Comprendre comment Serge fonctionne | [`docs/PIPELINE.md`](docs/PIPELINE.md) |
| Comprendre une étape en détail | [`docs/etapes/`](docs/etapes/) |
| Comprendre la mémoire | [`docs/MEMOIRE.md`](docs/MEMOIRE.md) |
| Comprendre la base de données | [`docs/DB.md`](docs/DB.md) |
| Utiliser la console | [`docs/MISSION_CONTROL.md`](docs/MISSION_CONTROL.md) |
| Installer une instance | [`docs/installation/INSTALL.md`](docs/installation/INSTALL.md) |
| Écrire du code | [`docs/CHARTE.md`](docs/CHARTE.md) et [`docs/DEV_TOOLING.md`](docs/DEV_TOOLING.md) |
| Savoir ce qui reste à faire | [`TODO.md`](TODO.md) |
| Connaître les décisions prises (questions et réponses de Julien et Clem) | [`docs/DECISIONS_REVUE.md`](docs/DECISIONS_REVUE.md) |

## État

Serge sort d'une refonte (le lot 6) : tout le
pipeline est en base, et le code n'en est plus que l'interpréteur. Le
runner (deux files de tâches), l'interpréteur et la page « Pipeline » de
Mission Control sont en place. `config/pipeline.yaml` décrit l'étape 1
(lot 7) : la veille des flux RSS et le cycle d'écoute, qui trouve des
besoins sur le web, en tire des idées de business et choisit celles à
tester. Les étapes suivantes restent à décrire : Serge ne peut donc pas
encore être allumé pour de vrai. L'ancien code écrit
en dur pour chaque enchaînement (étape 1, envois, relève de la boîte mail,
réponses, consolidation) est rangé dans
[`pas_encore_branche/`](pas_encore_branche/README.md).

Ce qui tourne aujourd'hui :

- Mission Control, qui montre et règle tout ce qui est en base ;
- le bot Discord (tickets et leurs boutons) ;
- les deux files de tâches et l'interpréteur, avec l'étape 1 : la veille
  des flux RSS et le cycle d'écoute, lancé depuis la page Écoute ;
- la réception des paiements Stripe et des SMS.

**Serge est arrêté par défaut**, même après un déploiement : les files et
la voix ne font rien tant que personne n'a cliqué « Démarrer Serge » en
haut de la page En direct de Mission Control.

Chaque page de [`docs/etapes/`](docs/etapes/) dit ce qui marche aujourd'hui
et ce qui est décidé mais reste à construire.

## Démarrer

Installer une instance :

```sh
bin/serge-install
```

Détails : [`docs/installation/INSTALL.md`](docs/installation/INSTALL.md).

Développer :

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync --group dev
uv run pre-commit install
scripts/ci.sh
```

Chaque push sur `main` est déployé automatiquement sur le VPS de Julien.
On ne pousse donc jamais directement sur `main` : une branche, une PR, la
CI verte.

## Le code

```text
kit/             l'installeur (fichier d'instance, secrets chiffrés, assistants)
serge/           Serge lui-même
  db/            la base : ouverture, migrations
  interpreter/   l'interpréteur du pipeline en base : tâches, outils, écritures
  llm/           appels au LLM, budget
  listen/        l'écoute (étape 1)
  channels/      les canaux de conversation : e-mail, appel
  conversations/ envoyer, relever, le fil d'un contact, les relances
  funnels/       contacts, campagnes, statuts des business, grille de points
  guards/        les garde-fous avant un envoi
  tickets/       les tickets
  collect/       la caisse (Stripe, relances)
  memory/        leçons, résumés, recherche
  voice/, sms/   téléphone
  discord/       le bot Discord
  ingress/       l'accès web (Caddy)
  mc/            Mission Control
pas_encore_branche/  le code retiré au lot 6, gardé pour les lots suivants
config/          valeurs de départ : pipeline, policy, types de tickets
systemd/         services du serveur
tests/           les tests
docs/            la documentation
```

## Licence

MIT, voir [LICENSE](LICENSE).
