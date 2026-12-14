# Le pipeline de Serge

Ce document explique comment Serge fonctionne, de bout en bout. Il est
écrit pour quelqu'un qui arrive sans rien connaître du projet, humain ou
LLM. Chaque partie distingue ce que le code fait **aujourd'hui** de ce que
Julien et Clem ont **décidé** et qui reste à construire. La liste des
chantiers, dans l'ordre, est dans [`TODO.md`](../TODO.md) ; les échanges qui
ont mené à chaque décision sont dans
[`DECISIONS_REVUE.md`](DECISIONS_REVUE.md).

---

## Serge en quelques phrases

Serge est un programme qui cherche des besoins sur le web, teste des idées
de business auprès de vrais prospects, garde la meilleure, la construit, la
vend et encaisse. Il agit seul la plupart du temps, et demande à Julien de
valider les décisions importantes par un ticket Discord, où l'on peut
discuter avant de trancher.

Serge tourne en continu sur un serveur (le VPS de Julien). Chaque fois
qu'une modification du code arrive sur la branche `main`, il est
redéployé automatiquement. Julien le voit et le règle depuis **Mission
Control**, une console web.

Quelques mots reviennent souvent. Une **invocation** est une brique de
travail : soit un appel au LLM avec son prompt, soit un traitement sans
LLM. Un **business** (appelé « venture » dans le code) est une idée de
produit que Serge teste puis vend. Un **POC** est le petit livrable d'essai
qu'on montre aux prospects pendant le test.

---

## Deux pipelines, chacun sa chaîne d'étapes

Serge a deux pipelines (décision Q131) : le **B2B**, des produits pour des
entreprises, vendus par la prospection, et le **B2C**, des produits pour
des particuliers, vendus par des vidéos sur TikTok et Instagram. Chacun
est une chaîne d'étapes ; un business avance d'étape en étape dans son
pipeline, et n'en change jamais. Les pipelines et leurs étapes sont en
base (`pipelines`, `pipeline_steps`), remplis par `config/pipeline.yaml` ;
le code ne connaît le nom d'aucune étape. Chaque étape a sa page dans
[`docs/etapes/`](etapes/), et un interrupteur dans Mission Control (page
En direct) : une étape coupée ne lance plus rien, un pipeline coupé coupe
toutes ses étapes.

**Les deux pipelines ne se voient pas.** Une tâche d'une étape du B2C ne
lit que les business du B2C, et un business qu'elle écrit est du B2C ; de
même pour le B2B (`serge/trial.py`, comme le couloir d'essai). Une
invocation hors étape (un ticket, un compte web, l'atelier vidéo) n'est
d'aucun pipeline : elle voit tous les business. Une table liée à un
business (les demandes des clients, les vidéos…) ne montre à une tâche
que les lignes des business de son pipeline, et une ligne écrite d'un
pipeline ne lance jamais une invocation d'une étape de l'autre : un
paiement pour un produit du B2C ne réveille que l'enregistrement de vente
du B2C (décision Q132). Chaque pipeline a ses places, ses tables et ses
statuts ; le registre des business
(`ventures`), les tickets, le chantier, les mises en ligne et les ventes
sont communs. Exemple : « Choisir les business à tester » du B2B ne voit
jamais une idée du B2C, et une idée du B2C n'est pas le doublon d'un
business du B2B.

### Le B2B, huit étapes

1. **La pré-prospection.** Serge lit le web et des flux RSS, repère des
   besoins réels, en tire des idées de business et choisit celles à
   tester.
2. **La conception du POC.** Serge écrit le plan du test et la fiche du
   produit d'essai, les fait critiquer par une deuxième invocation, Julien
   les valide, puis Serge construit le livrable et le met en ligne.
3. **La prospection légère.** Serge trouve une quarantaine de prospects,
   leur écrit ou les appelle, relance ceux qui n'ont pas répondu, et
   répond à ceux qui ont répondu. Chaque réaction rapporte des points.
4. **Le choix du business principal.** Quand les trois tests légers sont
   finis, Serge propose le meilleur, Julien valide, et les autres sont mis
   de côté.
5. **La construction.** Serge construit le vrai produit, écrit sa fiche
   produit, le met en ligne sur un domaine acheté pour lui et branche le
   paiement.
6. **La prospection lourde.** Serge prospecte à plus grande échelle, vend,
   livre, et améliore le produit avec les retours des clients.
7. **La mémoire.** Serge tire des leçons de ce qui s'est passé, et un
   humain garde ou jette chaque leçon ; d'ici là, aucune invocation ne la
   reçoit.
8. **La caisse.** Serge encaisse par Stripe, relance les impayés et
   rembourse.

### Le B2C, six étapes

Le détail est dans les pages `docs/etapes/b2c-*.md`. Les six étapes sont
construites (décisions Q131 et Q132), pas encore essayées sur le serveur ;
un humain décide toujours de garder ou d'arrêter une idée testée, les
chiffres ne sont que des repères pour Serge. Le produit d'une idée a une
seule adresse, un sous-domaine de Serge à son nom, du petit produit
gratuit à sa version payante ; il tient lui-même ses compteurs et sa
liste d'attente, que Serge lit par « Lancer une commande dans un produit
en ligne ».

1. **Les idées pour particuliers.** Serge cherche ce dont des
   particuliers se plaignent (un service trop cher, trop lent), en tire
   des idées avec leur fiche, et choisit celles à tester. Un humain peut
   lui suggérer une idée.
2. **Le petit produit gratuit.** Un produit petit, gratuit, utilisable sur
   un téléphone sans compte, avec une liste d'attente.
3. **Le test par les vidéos.** Trois vidéos, une par jour, publiées par
   un humain (« Publiée » sur leur ticket) ; trois jours après la
   première, Serge relève les vues dans son navigateur et les compteurs du
   produit, puis un humain décide sur son bilan.
4. **Le choix de l'idée.** Serge propose l'idée qui devient le produit
   principal du B2C ; un humain décide.
5. **Le produit fini.** La version payante, par abonnement ou à l'unité.
6. **La vie du produit.** Le point du lundi décide du produit et des
   vidéos, trois par semaine au plus.

---

## La vie d'un business

Un business est une seule ligne dans la table des business. Seul son
statut change au fil de sa vie. Les business trouvés par l'étape 1 y sont
écrits directement, avec leur fiche (description, observations, offre
vendable) ; les pages web qui prouvent le besoin sont rangées à côté. Les
dates de début et de fin du test léger sont sur la fiche.

Aujourd'hui, les statuts possibles sont : candidat, choisi pour un POC,
prêt pour le test léger, en test léger, test léger fini, prêt pour le test
lourd, en test lourd, passage à l'échelle, pivot, extension, arrêté, et
invalide.

Julien a décidé le parcours suivant ; le lot 12 en fixe les statuts
(décision Q92, détail dans [`LOT12_CONCEPTION.md`](LOT12_CONCEPTION.md)) :

```text
CANDIDATE        trouvé par l'étape 1
   ↓
POC_SELECTED     choisi pour être testé (prend une place de test léger)
   ↓
SMOKE_READY → SMOKE_RUNNING → SMOKE_DONE     test léger (étapes 2 et 3)
   ↓                                   sous les seuils ──→ KILLED
choisi comme business principal (étape 4)  ──→  sinon PARKED
   ↓
PRODUCT_BUILDING → PRODUCT_READY     construction (étape 5)
   ↓
FULL_RUNNING     prospection lourde et ventes (étape 6)
   ↓
MAINTENANCE      plus de nouveaux prospects, mais on livre, on répond,
   ↓             on corrige et on encaisse (pas encore fait)
CLOSED           plus rien à faire : fermé et archivé (pas encore fait)
```

Un business mis de côté (`PARKED`) a été testé mais pas choisi. Il libère
sa place, et il peut être repris si le business principal s'arrête, tant
que son test date de moins de 60 jours. Un business arrêté (`KILLED`)
n'avait aucun client, ou un test sous les seuils (Q92). Chaque changement
de statut est écrit au journal, avec qui l'a décidé, quand et pourquoi.
Un produit fini en vente (`PRODUCT_READY`, `FULL_RUNNING`) ne change
plus de statut pour évoluer : chaque semaine, et quand un client signale
un bug, Serge fait le point sur lui, et peut le corriger, le faire
évoluer ou relancer sa prospection (lot 16, décision Q119 ;
[`etapes/6-prospection-lourde.md`](etapes/6-prospection-lourde.md)).
`MAINTENANCE` et `CLOSED` ne sont pas encore faits.

### Les places de test

Serge ne teste pas tout en même temps. Il a trois places en prospection
légère et une seule en prospection lourde, et ces deux nombres se règlent
dans Mission Control. Un business prend une place de prospection légère dès
qu'il est choisi à l'étape 1, et la garde pendant les étapes 2 et 3. Il n'y
a pas de file d'attente : quand les trois places sont prises, rien de
nouveau n'entre, et l'étape 1 ne cherche plus de business. Dès qu'une
place se libère, l'étape 1 repart toute seule (Q92). Le business
principal n'est choisi que lorsqu'aucun test léger ne tourne plus, et son
arrêt ou son passage en maintenance libère la place de prospection
lourde.

Aujourd'hui, le code impose seulement « un seul business actif à la
fois ». Les places sont à construire.

---

## Comment Serge exécute le travail

Tout le travail de Serge passe par une **file de tâches**. Une tâche, c'est
« lancer telle invocation, avec tels paramètres ». Un programme, le
**runner**, prend toujours la tâche prête la plus prioritaire et l'exécute.
Une tâche entre dans la file de trois façons : parce que l'invocation
d'avant l'a lancée, parce qu'un événement s'est produit (un prospect a
répondu), ou parce qu'une heure est arrivée (relever la boîte mail toutes
les 5 minutes). Une tâche peut aussi porter une date « pas avant », ce qui
permet d'attendre quelques minutes avant de répondre à un prospect.

C'est ce qui permet à une chaîne fixe (les étapes d'un pipeline) de réagir à ce qui
arrive : quand un prospect répond, une tâche « Traiter une réponse »
s'ajoute à la file, avec la priorité la plus haute.

Le runner tourne en continu, en deux copies, une par file
(`scripts/serge-queue.py`, services `serge-queue@conversations` et
`serge-queue@works`) :

- **Serge est arrêté par défaut.** Les deux services tournent, mais ne
  créent ni ne prennent aucune tâche tant que personne n'a cliqué
  « Démarrer Serge » dans Mission Control. Un déploiement ou une instance
  neuve ne démarre jamais Serge tout seul. Même chose pour la voix : elle
  ne décroche pas et n'appelle pas tant que Serge est arrêté.
- La file des conversations prend les tâches courtes (relever les boîtes,
  traiter une réponse, envoyer, relancer). La file des travaux prend les
  tâches longues (écoute du web, conception, construction). Ainsi, une
  construction de quarante minutes ne retarde jamais la réponse à un
  prospect. La file de chaque invocation se règle dans Mission Control.
- Chaque file exécute une tâche après l'autre et enregistre en base après
  chacune. Si une tâche échoue, seules ses écritures sont annulées ; elle
  est marquée en échec, avec la raison, et la file continue. Chaque échec
  ouvre un ticket « Tâche échouée » (décision Q142), sur Discord et dans
  Mission Control : « Relancer » la fait repartir avec sa suite,
  « Laisser » la garde en échec. Tant que ce ticket attend, la même
  invocation qui échoue encore pour le même business n'envoie pas d'autre
  message : le ticket compte les échecs (« 12 fois » pour une relève
  cassée toute une nuit), et « Relancer » repart du dernier. Si le
  programme est arrêté au milieu d'une tâche (un redéploiement, par
  exemple), la tâche est reprise depuis le début au redémarrage, et c'est
  noté au journal.
- Chaque invocation a une priorité, réglable dans Mission Control. Valeurs
  de départ : 100 pour traiter une réponse ou une désinscription, 80 pour
  relever les boîtes et les messages entrants, 50 pour les envois et les
  relances, 30 pour la construction, 10 pour l'écoute, la veille et la
  consolidation.
- Une **consigne d'un humain** arrive à tout instant (décision Q138) :
  envoyée depuis la fiche du business dans Mission Control (« Envoyer à
  Serge », avec des fichiers si on veut), elle est ajoutée à la fin de
  l'historique de la tâche qui travaille sur ce business, avant son
  prochain appel au modèle. La tâche ne s'arrête pas, et le début de son
  historique reste en cache. Les tâches suivantes la lisent dans « Ce que
  les humains ont demandé » ; ses fichiers sont copiés dans les chantiers
  du business (`/work/fichiers-des-humains/`). Un constructeur a 300 tours
  d'outils par passage, et chacune de ses commandes rend la main en moins
  de quatre minutes, pour que son historique reste en cache.
- Dans une boucle d'outils, tout l'historique repart au modèle à chaque tour.
  Pour les modèles d'Anthropic, qui n'ont pas de cache automatique, le client
  demande à OpenRouter de le garder en cache (`cache_control`) dès que
  l'historique contient des résultats d'outils : lire en cache coûte dix fois
  moins que lire normalement, écrire 25 % de plus, donc le gain commence au
  troisième appel d'une conversation. Les autres fournisseurs cachent seuls.
  Le cache est propre à chaque fournisseur : un modèle d'Anthropic part
  donc d'abord chez Anthropic, les autres fournisseurs seulement s'il ne
  répond pas (le 15 novembre 2026, un appel sur deux partait chez un autre,
  sans cache, et coûtait dix fois plus). Chaque appel note chez qui il est
  parti et combien de jetons il a lus et écrits en cache
  (`llm_usage.provider`, `cached_tokens`, `cache_write_tokens`). Retirer
  une vieille capture d'écran change le début de l'historique, et tout
  est réécrit au prix fort : les captures sortent donc par paquets,
  seulement au-delà du double du réglage « Captures gardées » (10 au
  départ, page Pipeline).
- **Appeler Anthropic directement** (réglage « Modèles d'Anthropic,
  appeler Anthropic directement », page Pipeline, « non » au départ) : à
  « oui », les modèles `anthropic/…` sont appelés chez Anthropic avec la
  clé de l'instance (`secrets/anthropic-api-key`), sans OpenRouter ; les
  autres modèles passent toujours par OpenRouter. Pour les essais, avec le
  crédit d'API de l'abonnement Claude (décision Q97). Le client traduit
  l'historique au format d'Anthropic, coupe la réflexion quand le modèle
  le permet, demande le cache dans une boucle d'outils, et calcule le coût
  avec les jetons et les prix du catalogue d'OpenRouter (Anthropic ne le
  donne pas). Exemple : 10 000 jetons lus, 90 000 relus en cache et 1 000
  écrits avec Sonnet 5.5 coûtent 0,039 $. Si le modèle refuse une demande
  (ses filtres de sécurité), un autre modèle d'Anthropic la reprend.
  Sans clé, l'appel échoue et le dit. Une clé qui vaut pour tous les
  workspaces du compte (celle d'un abonnement) doit dire lequel sert :
  le réglage « Anthropic, identifiant du workspace » (`wrkspc_…`, lu dans
  la Console d'Anthropic) part avec chaque appel ; sans lui, Anthropic
  refuse, et l'erreur de la tâche nomme ce réglage.
- Une tâche s'arrête en plein travail, avant son appel au modèle ou son
  outil suivant : si Serge est coupé (elle repart du début au
  redémarrage) ; si elle a dépensé son plafond (« Dépense maximale d'une
  tâche », page Policy, 5 € au départ, compté sur sa tentative en cours :
  elle échoue et un ticket prévient Julien et Clem) ; si elle demande quelque chose à Julien (« Demander une
  nouvelle capacité » : elle est gelée, statut `blocked`, jusqu'à sa
  réponse, puis repart du début avec la réponse dans ses paramètres,
  `reponses_de_julien`). Sans crédit chez OpenRouter (ou chez Anthropic,
  appelé directement), elle attend une demi-heure au lieu d'échouer, et
  un ticket prévient. Chaque appel
  d'outil est noté au journal (`tool.call` : l'outil, ses paramètres en
  court, s'il a marché). Un appel aux paramètres illisibles ne part pas
  et ne compte pas dans la limite d'appels de son outil.
- Deux plafonds de dépense, réglés sur la page Policy : celui du jour (par
  exemple 5 €) et celui du mois (par exemple 50 €), qui borne ce que Serge
  nous coûte en IA ; les achats de Serge pour ses business n'y comptent pas.
  Quand l'un est atteint, les tâches LLM attendent le lendemain ou le mois
  suivant ; les autres continuent. La dépense est le coût réel facturé par
  OpenRouter pour chaque appel (`llm_usage.cost_usd`), jamais une
  estimation ; appelé directement chez Anthropic, il est calculé avec ses
  jetons et ses prix ; les appels dont le coût n'est pas connu sont
  signalés à part.
- Aucune température n'est envoyée au modèle : il garde celle de son
  fournisseur, et le prompt fait le reste (décisions Q62 et Q68).
- Les appels au modèle se règlent sur la page Pipeline (famille « Appels
  au modèle ») : l'attente maximale d'une réponse (180 secondes au
  départ), les pauses avant de réessayer un appel raté pour une raison
  passagère (3 puis 10 secondes), le nombre de redemandes d'une réponse
  mal formée (2, sans outil) et la taille maximale d'un résultat d'outil
  (20 000 caractères). Les textes ajoutés au modèle (outils épuisés,
  consigne de format, redemande, résultat coupé) sont en base, modifiables
  sur la même page.
- À chaque tour, les tickets dont le délai est passé sont expirés : leur
  choix par défaut s'applique.

Une capacité qui agit à l'extérieur (aujourd'hui : envoyer un message)
enregistre « en cours » avant d'agir et « fait » après, pendant la tâche,
pour ne jamais agir deux fois : reprise après un arrêt, elle demande
d'abord au canal si son message est parti (décision Q79).

Les appels téléphoniques sont à part : le standard téléphonique décroche et
confie l'appel au pont vocal, qui parle en direct et tourne en parallèle
du runner. L'agent vocal est pourtant une invocation comme les autres
(« Parler au téléphone », file « Appels ») : chaque appel devient une de
ses tâches, menée en direct par le pont, avec son prompt, ce qu'il reçoit
et ses outils lus en base.

---

## Le pipeline est décrit dans la base

La base de données SQLite (`state/serge.db`) est la seule source de
vérité. Julien et Clem ont décidé d'aller jusqu'au bout de cette idée : **le
code n'est qu'un interpréteur de la base.** L'ordre des invocations et tous
leurs paramètres sont en base, et seulement en base. Pour chaque tâche, le
code lit en base la description de l'invocation à lancer et l'exécute
exactement comme elle est décrite.

Pour une invocation LLM, la base dit : son rôle, son étape, le modèle
appelé, son prompt, ce qu'elle reçoit dès le départ, les outils qu'elle peut
appeler et avec quels paramètres figés, le format de sa réponse et où
cette réponse est écrite, sa priorité et sa file, et si elle est allumée.
Ce qu'elle voit des autres tables pour comparer suit des règles réglées
une fois par table, les mêmes pour toutes les invocations (voir
[`MEMOIRE.md`](MEMOIRE.md)).
Les **liens** entre invocations sont aussi en base : un lien dit
« quand cette invocation a produit tel résultat, lance celle-ci, avec ces
données en paramètre ». Par exemple, chaque business choisi à l'étape 1
lance la conception de son POC, avec l'identifiant du business. Un lien
peut avoir une condition (« seulement si la réaction est
`désinscription` ») et un délai tiré entre deux réglages (la réponse à un
e-mail part entre 5 et 20 minutes plus tard). Les
**déclencheurs** sont en base eux aussi : « quand un message arrive d'un
prospect, lance "Traiter une réponse" pour ce prospect ». Le bac à sable
suit la même règle depuis le lot 10 : un chantier (un conteneur Docker par
business et par livrable) et ses outils (lancer une commande, voir et
modifier ses fichiers par un éditeur au format de celui d'Anthropic,
regarder une image du chantier ; décision Q144) sont des capacités
générales ; le business, le
livrable et le profil du chantier sont des paramètres figés en base sur
l'invocation, et les chiffres du profil sont sur la page Policy. La
navigation sur le web et les connecteurs vers des services suivent la
même règle depuis le lot 10, les canaux du navigateur depuis le lot 13
(un canal comme LinkedIn est une ligne en base, sans code à lui). Depuis
le lot 11
(décision Q97), une invocation navigue soit dans le navigateur sans
écran, soit dans le vrai Chrome (un Chromium normal, sur un écran
virtuel, pour les pages qui refusent le premier) : on lui donne les
outils de l'un ou de l'autre. « Appeler un humain » lui fait passer la
main pour un captcha : la tâche s'arrête, un administrateur se dit prêt
sur Discord, puis résout le captcha dans l'écran du vrai Chrome, montré
par Mission Control, pendant que la tâche attend. Un connecteur n'est
pas du code écrit par Serge, mais la description du service en base
(`api_services`, `api_endpoints` : son adresse, le nom de son secret, ses
points d'entrée et leurs paramètres permis), utilisée par une seule
capacité « Appeler une API ». Exemple : l'outil « Créer un prix Stripe »
est le point d'entrée `POST /v1/prices` du service `stripe_test` ou
`stripe_live`, et l'identifiant du business y est un paramètre figé. Un
point d'entrée peut porter un verrou : un prix maximum, vérifié avant un
achat (un domaine), ou un préfixe, qui oblige un paramètre choisi par le
modèle à commencer par un paramètre figé (la clé de recherche du prix
d'une offre commence par le numéro de son business, décision Q119).

Depuis le lot 13 (décision Q104), Serge a **des comptes web**, un par
site (`web_accounts`) : une invocation à qui la base donne un compte sur
ses outils de navigateur navigue connectée, et chaque action passe par la
garde du compte (un plafond par jour). Et une invocation peut **confier
une mission à une autre** (capacité « Confier une mission ») : la seconde
a son propre rôle, son niveau de modèle et ses outils, travaille dans la
même tâche, et lui rend sa réponse comme le résultat d'un outil. La base
fige l'invocation qui fait la mission et le compte qu'elle peut ouvrir ;
le modèle n'écrit que sa demande. Exemple : « Explorer le web » appelle
« Fouiller Reddit », et « Fouiller un réseau » navigue avec le compte
`reddit` puis lui rend 5 discussions avec un extrait. Une mission ne
confie pas de mission, et ne fait que répondre : ses écritures et ses
liens ne jouent pas (`serge/missions.py`). Si la mission appelle un
humain (un captcha), c'est la tâche de celle qui l'a confiée qui attend :
« Je suis prêt » la fait repartir du début, « Abandonner » la laisse
continuer sans la mission. Exemple : « Trouver des prospects » attend
qu'un humain lève le captcha d'Apollo, au lieu de chercher sur le web
sans lui (corrigé le 29 novembre 2026 : l'attente passait pour un outil
en échec).

Le code, lui, est rangé par **capacité**, jamais par invocation : lire la
base, écrire dans la base, appeler un modèle, chercher sur le web, agir
dans un bac à sable, appeler une API décrite en base, envoyer ou relever
sur un canal, ouvrir un ticket. Chaque capacité est générale et réglée par
des paramètres lus en base. Il n'y a **jamais de code propre à une
invocation** : le nom d'une invocation n'apparaît dans le code que dans le
fichier qui remplit une nouvelle instance.

Quand la suite dépend d'un fait en base, une invocation sans LLM
**aiguille** : la capacité « Lire une ligne pour décider » lit la première
ligne que rend un outil de lecture et rend ses colonnes, avec « trouve »
(oui ou non), et les liens de l'invocation choisissent d'après elles.
Exemple : après une relecture réussie du produit, « Suite d'une relecture
réussie du produit » lit la nouvelle version en cours du business ; si
c'est une correction, elle part en prod, sinon un humain l'essaie d'abord
(décision Q119).

Même l'écriture en base est générale. Pour chaque invocation, la base dit
dans quelle table elle écrit, si elle ajoute ou modifie des lignes, et
quelle colonne reçoit quel champ de sa réponse. Ce n'est jamais le modèle
qui choisit où écrire. Les protections qui ne doivent pas dépendre d'un
prompt sont, elles aussi, des règles en base appliquées par ce code
d'écriture : les tables et colonnes autorisées, les changements de statut
permis, le repérage des doublons, les champs obligatoires, la validation
par Julien. Exemple : refuser un business déjà en test, c'est déclarer en
base que le statut d'un business ne peut passer à `POC_SELECTED` que
depuis `CANDIDATE`.

Les chiffres d'une invocation sont des **réglages** rangés avec elle. Un
réglage sert partout à la fois : dans le prompt (« Propose
{nombre_idees} idées »), dans le format de la réponse (une liste
d'exactement ce nombre d'éléments, vérifiée), dans l'écriture (« au plus
N lignes ») et dans les paramètres des outils et des liens. Une table
peut aussi avoir un **quota** : « au plus 3 business choisis pour un
POC », refusé par le code d'écriture quelle que soit l'invocation. Les
réglages et les quotas marqués « policy » se changent en direct sur la
page Policy de Mission Control.

Exemple de ce que ça permet : si Julien change dans Mission Control le
modèle de « Trier les pages », ou ajoute une invocation entre « Trier les
pages » et « Formuler des business », le cycle suivant en tient compte,
sans redéploiement. À terme, une page de Mission Control permettra de
modifier tout le pipeline sans écrire de code, et de créer une invocation
de toutes pièces : son rôle, son modèle, ce qu'elle reçoit, où elle écrit,
ce qui la lance.

**Où on en est (16 novembre 2026, fin du lot 12)** : les tables qui
décrivent le pipeline existent, et un seul programme, l'interpréteur
(`serge/interpreter/`), exécute n'importe quelle invocation décrite en
base. Tout le code écrit en dur pour un enchaînement (le cycle d'écoute,
la relève du mail, le circuit des réponses, la consolidation) a été rangé
dans `pas_encore_branche/`. Le pipeline de départ (`config/pipeline.yaml`)
contient les files, les modèles, la présentation de Serge, les outils,
les protections des tables, et le pipeline entier, de l'écoute du web à
la vente, par e-mail et par appel :

- l'étape 1 entière, 12 invocations (voir
  [`etapes/1-pre-prospection.md`](etapes/1-pre-prospection.md) et
  [`LOT7_CONCEPTION.md`](LOT7_CONCEPTION.md)) ; elle repart seule dès
  qu'une place de test se libère ;
- les conversations, par e-mail et par téléphone (lots 8 et 8 bis) ;
- l'étape 2, de la conception d'un POC à sa mise en ligne, 15 invocations
  (lot 10, voir [`etapes/2-conception-poc.md`](etapes/2-conception-poc.md)) ;
- l'étape 3, le test léger (lot 12, voir
  [`etapes/3-prospection-legere.md`](etapes/3-prospection-legere.md)) :
  démarrer une campagne, trouver des prospects, écrire le premier message,
  suivre la campagne, mesurer le test, en faire le bilan, le conclure ;
- l'étape 4, le choix du business principal et son ticket (lot 12) ;
- l'étape 5, du plan du produit fini à son paiement test de 1 €, 24
  invocations (lots 10 et 11, voir
  [`etapes/5-construction.md`](etapes/5-construction.md)) : essayée de
  bout en bout sur le serveur le 16 novembre 2026 ;
- l'étape 6, la prospection lourde et les ventes enregistrées (lot 12) ;
- la première étape du B2C, la recherche d'idées pour particuliers, 8
  invocations (lot 17, décision Q131, voir
  [`etapes/b2c-1-idees.md`](etapes/b2c-1-idees.md)) ; puis ses étapes 2 à
  6, du petit produit gratuit à la vie du produit en vente (lot 17,
  décision Q132, voir `etapes/b2c-2-petit-produit.md` à
  `etapes/b2c-6-vie-du-produit.md`), pas encore essayées sur le serveur.

Les étapes 3, 4 et 6 ne sont pas encore essayées sur le serveur : c'est
le rôle de **l'essai total**, le seul essai de la page Système. Il fait
traverser tout le pipeline à un business d'essai « Calculatrice », dans
un couloir à part : tout ce qu'il écrit est marqué, il ne prend aucune
place, et les vraies invocations ne voient jamais ses lignes
([`LOT12_CONCEPTION.md`](LOT12_CONCEPTION.md), parties 18 et 19, décision
Q99). Une chaîne qui a bloqué repart d'une tâche précise, par le bouton
« Repartir d'ici » de sa fiche. Tant que l'essai total n'a pas traversé
tout le pipeline sur le serveur, Serge n'est pas allumé pour de vrai : il
est arrêté par défaut.

### Ce que le code met dans la base

Le fichier `config/pipeline.yaml` contient le pipeline de départ. Il sert
à remplir la base d'une nouvelle instance, et à ajouter sur une instance
existante les objets nouveaux. Il ne modifie jamais un objet qui existe
déjà. Exemple : Julien modifie le prompt d'une invocation dans Mission
Control ; un développeur modifie ensuite le prompt de départ dans le
fichier ; au déploiement, l'instance de Julien garde son prompt, et une
nouvelle instance reçoit celui du fichier.

Le code, lui, déclare au démarrage ses capacités (`serge/capabilities.py`)
et calcule l'empreinte de leurs fichiers. Quand un fichier change, Mission
Control peut afficher « code modifié le … ».

Rien n'est effacé au démarrage : une invocation supprimée dans Mission
Control ne revient pas. Seule une capacité retirée du code est marquée
absente, et la fiche des outils qui s'en servaient le signale.

---

## Qui décide quoi

Serge agit seul par défaut. Un ticket ouvre un fil dans le forum
« tickets » du serveur Discord de Serge et mentionne ses administrateurs
(en base, ajoutés dans Mission Control) ; la première réponse, sur
Discord ou dans Mission Control, le tranche pour tous, et réveille les
invocations réglées en base pour ce bouton (décisions Q85, Q86 et Q88). Julien valide ainsi, et l'on peut discuter, les
décisions suivantes :

- le plan d'un POC et sa fiche produit, à l'étape 2 ; sans réponse sous
  48 heures, le plan s'applique ;
- le POC lui-même, avant la prospection légère : Julien l'essaie depuis un
  lien, comme le ferait un prospect ; ce ticket n'expire jamais (Q91) ;
- le choix du business principal, à l'étape 4 ; sans réponse sous
  48 heures, le choix proposé s'applique ;
- le prix définitif, le plan, la fiche et le nom de domaine du vrai
  produit, à l'étape 5 ; ce ticket n'expire jamais ;
- le produit fini, avant la prospection lourde, essayé de la même façon ;
- un nom de domaine qui n'a pas pu être acheté (pris, trop cher) : Serge
  propose des noms libres ; ce ticket n'expire jamais ;
- pivoter ou arrêter le business principal, une nouvelle fonctionnalité
  importante ou un changement de prix, à l'étape 6 ;
- chaque message et chaque publication sur LinkedIn ;
- un connecteur vers un nouveau service, écrit par Serge ;
- un remboursement au-dessus du seuil, à l'étape 8 ;
- chaque leçon proposée (étape 7) : « Garder » la donne aux invocations,
  « Jeter » l'écarte ; ce ticket n'expire jamais, et sans réponse la
  leçon n'est donnée à personne (Q121) ;
- l'adresse de connexion d'un compte web, quand elle n'est pas sur le
  site du compte : sans un « oui », Serge n'y tape pas le mot de passe ;
  ce ticket n'expire jamais (Q122).

Un lien réglé à la main dans Mission Control ouvre aussi un ticket
« Passage » pour chaque passage qui attend : son feu vert fait passer,
comme le bouton « Passer à la suite » de la fiche du lien (Q62).

Serge ouvre enfin un ticket « Conversation » quand il ne sait pas
répondre seul à un prospect (voir plus bas).
Ce ticket doit être compréhensible par quelqu'un qui ne suit pas Serge : il
contient, dans l'ordre réglé sur son type en base, le business, le
prospect, le fil de la conversation, le brouillon de Serge, pourquoi il
demande et la question précise posée (Q50).

**La seule limite de Serge est la légalité.** Il ne trompe personne et
assume d'être un agent IA.

---

## Parler aux prospects et aux clients

Chaque prospect a un fil de discussion unique, tous canaux confondus, qui
garde les messages envoyés par Serge et les réponses reçues. Une seule
invocation, « Traiter une réponse », lit ce fil avec la fiche du prospect,
la fiche du business et la fiche produit, puis rend la réaction du
prospect (question, refus, désinscription…), la réponse à envoyer (ou
rien) et les demandes sur le produit. La règle la plus importante : Serge
ne relance jamais quelqu'un qui a déjà répondu, et il le vérifie au moment
même de l'envoi.

Le circuit est décrit en base (lot 8, décision Q79) :

- toutes les 2 minutes, chaque canal qui se relève vite (l'e-mail) est
  relevé ; toutes les 4 heures, la messagerie de chaque canal du
  navigateur (LinkedIn, Instagram, X), tant qu'une conversation y est en
  cours. Un message reçu est rattaché à son contact par le fil, sinon par
  son adresse. Le message d'un inconnu n'est pas traité : il apparaît
  dans Mission Control (page Système) ;
- un message rattaché lance « Traiter une réponse », une seule tâche en
  attente par contact ;
- la réponse part entre 5 et 20 minutes plus tard, à toute heure et tous
  les jours (réglé par canal sur la page Policy, 0 pour les tests) ;
- toutes les 15 minutes, « Préparer les relances » cherche qui n'a pas
  répondu : une relance 3 jours après le premier message, une autre
  7 jours après, sur le même canal ;
- un contact qui a refusé n'est plus démarché (ni premier message ni
  relance), mais s'il revient de lui-même, intéressé, son étape suit sa
  réponse (Q94) ;
- une désinscription bloque la personne partout, sur tous les canaux et
  pour tous les business, et un ticket prévient Julien et Clem ;
- une réponse automatique (« je suis absent », un accusé de réception) ne
  fait jamais répondre Serge sans fin (lot 10 bis, Q93). Reconnue à ses
  en-têtes, elle est rangée dans le fil sans appeler le modèle, et les
  relances continuent. « Traiter une réponse » peut aussi décider
  d'arrêter avec un contact (un robot qui répond à tout, une conversation
  qui tourne en rond) : la fiche passe « Arrêté », Serge ne lui écrit
  plus, et ce qu'il écrit reste dans son fil sans être traité. Enfin, un
  garde-fou : au plus 10 messages de Serge à un même contact en
  24 heures, réponses comprises (page Policy) ; au-delà, l'envoi est
  annulé, Serge arrête avec ce contact, et un ticket prévient Julien et
  Clem.

Julien dans la conversation (lot 8 bis, décisions Q50, Q85 et Q86) :

- « Traiter une réponse » dit quand un humain doit voir sa réponse avant
  qu'elle parte, et pourquoi : une question que la fiche produit ne
  couvre pas, un prix ou une date qu'il ne peut pas promettre, une
  proposition faite à Serge, un doute. Un business peut aussi demander
  qu'on valide chaque brouillon (interrupteur sur sa fiche), et un canal
  aussi (page Policy, « Canaux », « valider chaque message » : LinkedIn,
  Instagram et X au départ, décision Q104). L'envoi attend alors un
  humain, et un ticket « Conversation » ouvre un fil dans le forum
  « tickets » du serveur Discord ;
- quatre boutons : « Envoyer le brouillon » ; « Ma réponse », qui s'ouvre
  avec le brouillon et son objet, à modifier, part tel quel et rejoint
  les questions fréquentes de la fiche produit quand le contact avait
  posé une question sur le produit (la fois suivante, Serge répond seul) ;
  « Réécrire », avec des consignes : le nouveau brouillon revient dans le
  même ticket, en bas de son fil, avec une mention des administrateurs
  (rien ne part avant un dernier clic) ; « Ne rien envoyer » ;
- sans réponse dans le délai du type de ticket (24 heures au départ,
  réglable sur la page Décisions), une réponse d'attente prudente part
  au contact, et le ticket reste ouvert ;
- un garde-fou qui bloque un envoi (une règle légale : désinscription,
  pas d'accord, limite des 30 jours) annule l'envoi et prévient Julien et
  Clem par un ticket d'information : un humain ne peut pas le lever.

Le canal e-mail est branché : Gmail par l'outil `gog`, ou une boîte
SMTP/IMAP, selon le fichier d'instance ; au plus 40 e-mails par jour (page
Policy). Le canal appel est branché aussi : un appel part dans les heures
d'appel de la page Policy (sinon il attend le prochain créneau), l'agent
vocal sait à qui il parle, et la transcription entre dans le fil ; la
suite d'un appel part par e-mail si Serge a l'adresse, sinon il rappelle
une personne qui l'a demandé (décisions Q83 et Q133). Pour essayer les deux canaux, l'essai total de la page
Système, à partir de l'étape 3, écrit et appelle la personne indiquée ;
avec la case « Valider chaque brouillon » cochée, chaque message, le
premier compris, attend un administrateur. Le détail
est dans
[`LOT8_CONCEPTION.md`](LOT8_CONCEPTION.md).

---

## Mesurer un test : la grille de points

Chaque message reçu (un e-mail, la transcription d'un appel) est classé
par « Traiter une réponse » parmi huit réactions : rendez-vous, intéressé,
question, objection, refus, absence, hors sujet, désinscription. La grille
de points donne à chaque réaction de 0 à 10 points, selon un barème par
canal, réglé sur la page Policy (famille « Grille de points », un réglage
par canal et par réaction). Le barème de départ est le même pour l'e-mail
et l'appel : rendez-vous 10, intéressé 8, question 4, objection 3, refus 1
(un refus poli montre quand même que le besoin intéresse), 0 pour le
reste. Un nouveau canal arrive avec son barème de départ.

Un prospect compte une fois, pour sa meilleure réaction dans son business,
tous canaux confondus : on mesure jusqu'où chacun est allé, et un prospect
qui écrit cinq fois ne gonfle pas le total (décision Q84). Les points se
recalculent avec le barème du moment : le changer recompte tous les
business de la même façon. Seules les réponses comptent : Serge ne suit
ni les ouvertures ni les clics de ses e-mails.

On compare deux business avec deux chiffres, sur la fiche du business, la
page Économie et le bandeau d'En direct : le total de leurs points, et
leurs points par euro dépensé. « Dépensé » compte le coût réel des appels
au modèle faits pour les tâches du business (les jetons d'un appel sans
coût connu sont signalés à part, jamais estimés) et ses minutes d'appel,
au prix réglé sur la page Policy (« Prix d'une minute d'appel », famille
Argent) ; les achats (publicité, domaines) s'ajouteront quand ils
existeront. Chaque message, avec sa réaction, reste dans le fil du
contact.

---

## Où lire la suite

- Les étapes une par une : [`docs/etapes/`](etapes/)
- La mémoire et ce que voit chaque invocation : [`MEMOIRE.md`](MEMOIRE.md)
- La base de données : [`DB.md`](DB.md)
- La console : [`MISSION_CONTROL.md`](MISSION_CONTROL.md)
- Les règles pour écrire du code : [`CHARTE.md`](CHARTE.md)
- L'installation : [`installation/`](installation/)
