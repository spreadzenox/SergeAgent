# Décisions de SergeAgent — les questions et les réponses validées

Ce fichier est le journal des décisions du projet. Chaque fois qu'un agent
pose des questions à Julien ou à Clem et qu'ils répondent, la réponse est
notée ici sous un numéro (Q1, Q2…). Une réponse validée fait foi : le code
et la doc doivent être corrigés pour s'y conformer. Le fichier est
permanent. Il a commencé avec la revue du projet (septembre 2026).

## Comment ajouter une entrée

Seulement après une vraie question-réponse avec Julien ou Clem. Une
décision prise sans question n'a pas sa place ici. On ajoute l'entrée à la
fin du fichier, avec le numéro qui suit la dernière (les entrées restent
dans l'ordre des numéros, qui est l'ordre des questions : plus le numéro
est grand, plus la réponse est récente) :

```
### Q<numéro> — Titre court (validé par Clem, 2 octobre 2026)
Constat : ce qui a amené la question.
Décidé : ce qui a été répondu, point par point.
Arguments : pourquoi cette réponse plutôt qu'une autre (si la personne en a donné).
```

- **Qui a répondu** est toujours dans le titre : « validé par Julien »,
  « validé par Clem », ou « validé par Clem et Julien », avec la date.
- **Les arguments** sont notés quand la personne en donne. Sinon on ne les
  invente pas.
- On ne retire pas une entrée parce que son travail est fait. Si une
  réponse devient fausse (le code actuel ou une réponse plus récente la
  contredit), on la corrige dans son entrée d'origine. Le texte dit ce qui
  est vrai maintenant, et on ajoute à la fin de l'entrée : « Corrigé le
  <date> (Q<numéro>) : ce qui a changé, et pourquoi ».
- Qui décide de la correction : si une réponse plus récente contredit
  l'ancienne, la plus récente a raison, mais seulement sur les points où
  elle la contredit ; sur le reste, elle ajoute de l'information et
  l'ancienne garde sa valeur (Q71). On corrige alors l'ancienne sans
  demander. Même chose pour un détail explicitement périmé (un numéro
  d'étape ou de lot, un « à faire » déjà fait) et pour une correction qui
  ne change pas le sens fonctionnel (Q74). Si c'est le code ou un autre
  texte qui contredit la réponse et que le sens change, on demande à un
  humain laquelle fait foi.

Méthode de travail (Q30) : corriger par petits lots relisibles (un sujet =
un commit, tests verts), en relisant ce fichier au début de chaque lot.

## Principes transverses (valent pour tout le chantier)
- Clarté avant tout : MC + SQLite doivent suffire à comprendre toute la
  pipeline. Éviter que la logique vive, obscure, dans le code.
- Docs et TODO : écrites pour un humain ET un autre LLM qui arrivent à froid.
  Français simple, pas de mots-valises ni de jargon vague ; décrire
  fonctionnellement ce qui se passe.
- Style (recadrage Julien en Q11) : phrases courtes, un exemple concret
  chiffré plutôt qu'une formule abstraite. Pas de jargon d'ingénieur :
  « l'hôte », « jonction », « de façon prévisible », « contrat », « canon »…
  Contre-exemple à ne jamais reproduire : « Chaque accès injecté a une taille
  maximale (nombre de lignes) sur sa jonction. Si le contenu dépasse, l'hôte
  coupe de façon prévisible (les plus récents d'abord). »
  Version acceptable : « On donne au plus 50 business à l'invocation. S'il y
  en a plus, elle reçoit les 50 plus récents et un message qui dit combien
  ont été laissés de côté. »
  S'applique à la doc, au TODO ET aux conversations.
- Style des documents (demande de Clem, après la réécriture du TODO) :
  chaque tâche du TODO est une case à cocher, un titre en gras, puis un
  paragraphe descriptif qui dit d'où on part, ce qu'il faut faire,
  pourquoi, et ce qui doit être réglable dans Mission Control. Pas de
  rubriques du type « Quoi / Pourquoi / Dépend de », pas de renvoi à un
  numéro seul (« voir Q13 ») : on écrit ce que dit la décision, puis son
  numéro entre parenthèses (Q69). Les autres documents suivent le même
  esprit : des phrases qui
  décrivent, avec des exemples, plutôt que des listes de mots-clés.

## Questions / réponses

### Q1 — Squelette du produit
La chaîne de 8 étapes est LE squelette du projet, dans cet ordre :
1. pre_prospection — écouter le web, repérer des besoins, choisir des business à tester
2. conception_poc — concevoir le test (hypothèse, prix)
3. prospection_light — premiers contacts (email, voix)
4. choix_venture — garder ou tuer un business
5. build_venture — construire ce qui se vend
6. prospection_lourde — prospection à l'échelle, classement des réponses entrantes
7. collect_feedback — mémoire, leçons
8. caisse — facturation, encaissement
Toute doc doit partir de cette chaîne.

### Q2 — Vocabulaire + source de vérité des réglages LLM
- Terme : « jugement LLM » est banni → remplacer PARTOUT (code, doc, UI MC)
  par « invocation LLM ».
- Ce qui fait foi pour les réglages d'une invocation LLM (enabled, tier,
  prompt, tools…) : la base SQLite, modifiable depuis Mission Control.
- Règle générale : SQLite = source de vérité unique, systématiquement et le
  plus possible (structuré + éditable depuis MC). Exception tolérée seulement
  pour une contrainte fonctionnelle/architecturale dure, et à justifier.

### Q3 — Rôle des seeds (YAML / prompts code) → option A
Contexte : chaque push sur main déploie sur le VPS de Julien
(.github/workflows/deploy.yml → scripts/serge-deploy.py) : un Serge + MC
tournent en continu.
- Instance existante : une modif de seed côté code ne doit JAMAIS écraser la
  base d'une instance qui tourne (prompts, réglages édités ou non dans MC).
- Nouvelle instance (Serge open source, nouvel utilisateur) : la base est
  peuplée à l'init avec la dernière version des seeds du code.
- Objet NOUVEAU dans le code (nouvelle invocation, tool, clé de policy…) :
  INSÉRÉ sur l'instance existante au déploiement, avec ses valeurs seed.
- Nouveau TYPE d'objet (nouvelle table) : la table est créée par migration
  et ses objets seed sont insérés.
- Jamais d'UPDATE d'un objet déjà présent depuis les seeds, sauf par la
  section `changes` de `pipeline.yaml` : une seule fois par instance, et
  seulement si la valeur est encore celle d'origine (Q66, point 5).
- Exception (tranchée en Q24) : le boot met à jour les informations
  techniques qu'il calcule lui-même (empreinte, chemin du code), jamais les
  réglages owner.
Corrigé le 1er octobre 2026 (Q74) : Q66 a ajouté la section `changes`.

### Q4 — Capsules → SUPPRIMÉES (option A)
- Plus d'objet/table capsule (db_readers, llm_point_readers,
  db_reader_fixed_params, db_reader_fixed_joins à retirer).
- Tout passe par la liaison invocation ↔ tool (llm_point_tools), qui porte :
  - le mode : « contexte injecté » (Serge lit avant l'appel et met le
    résultat dans le prompt) ou « appelable » (le modèle décide) ;
  - les paramètres figés pour cette invocation.
- Un même tool peut être injecté pour une invocation, appelable pour une autre.
- Vaut pour tous les tools (db_read, web_search, memory_search…).
- But final (Julien) : passations entre étapes — le résultat d'une étape
  fournit des paramètres au lancement d'une invocation de l'étape suivante
  → pipelines où la donnée circule.

### Q5 — Lien = passation de données (validé dans l'esprit)
Un lien devient une passation de données entre invocations :
1. ce qui sort de l'amont (table + lignes « prêtes ») ;
2. ce qui est lancé en aval (invocation LLM ou technique) ;
3. mapping champs → paramètres des tools de l'invocation aval ;
4. une ligne transmise = un lancement, une seule fois (idempotent).
Trois origines de paramètres : figé (liaison) / fourni par le lien /
libre (modèle). Déclenchement : bouton MC « passer à la suite » +
interrupteur « passage automatique » + tick runner.
Granularité (étape↔étape ou invocation↔invocation) : voir Q6.

### Q6 — Liens entre invocations (option B)
- Un lien relie deux invocations (LLM ou technique), dans la même étape ou
  entre deux étapes. L'étape = regroupement + coupe-circuit. Le pipeline
  entier est un graphe décrit en base, visible/modifiable dans MC.
- Exigence : belle structure relationnelle (tables propres, pas de JSON
  fourre-tout), compréhensible depuis MC puis, pour le détail, depuis la base.
- Construction progressive : cycle Écoute d'abord, puis étape 1 → étape 2.
- Conséquence : ORDRE/RESTE (serge/mc/proj_etape.py) et l'enchaînement codé
  en dur dans les workers (ex. run_business_cycle) sont remplacés par les liens.

### Q7 — « kind » supprimé
- La notion de kind disparaît (work_items.kind, runtime_flags.kind.*,
  KIND_DEFAUT, dispatch par kind, champ `kind` des invocations techniques).
- L'invocation (LLM ou technique) est la seule unité exécutée : une tâche en
  file = une invocation = un nœud du graphe. Coupe-circuit sur l'invocation
  (et sur l'étape).
- Observation annexe : scheduler.enqueue calcule work_id avec hash() Python
  (randomisé par process) → id non stable ; à vérifier au moment du refacto.

### Q8 — Pages web lues → enregistrées en base (validé)
- Toute page renvoyée par web_search est écrite dans listen_docs (source,
  url, titre, extrait, cycle qui l'a trouvée).
- Elle peut servir de preuve (evidence_ids) et n'est plus re-présentée comme
  nouvelle au cycle suivant.
- Pourquoi ce n'était pas le cas : la doc de Clem définit web_search comme
  « lecture seule, sans écriture dans le canon » ; les preuves étaient
  censées venir de listen_docs, alimentée par la collecte RSS… que rien ne
  lance en production.

### Q9 — Étape 1 (pre_prospection) : 7 invocations à rôle unique (validé)
Deux processus : veille (auto, périodique, sans LLM) + cycle (manuel,
auto plus tard via liens). Graphe :
1. Lire les flux (technique) : flux actifs → pages (listen_docs)
2. Explorer le web (LLM) : guide owner + business connus → pages + flux proposés
3. Trier les pages (LLM rapide) : étiquette par page = enrichit un business
   existant / signal nouveau / bruit
4. Formuler des business A et B (LLM) : pages « signal » → fiches avec
   preuves (plus de recherche web ici)
5. Dédoublonner (technique) → ventures au statut CANDIDATE (voir Q13)
6. Choisir les business à tester (LLM)
7. Refuser les business déjà en POC (technique) → statut POC_SELECTED
Corrigé le 1er octobre 2026 (Q74) : les points 5 et 7 ne sont plus des
invocations mais des règles d'écriture de la table des business (doublons
écartés, statuts permis : Q56). Le cycle compte en plus « Ouvrir un cycle »
et « Rattacher au cycle les pages pas encore triées », sans LLM (Q65).
Liste des flux en base (listen_feeds : url, ajouté par owner/invocation,
actif, compteurs pages ramenées / utiles).
Garde-fous volume (réglages des invocations) : N pages max triées par
cycle ; pages « bruit » oubliées après X jours (preuves conservées) ; flux
désactivé après K cycles de bruit (à la main au lot 7, automatique plus
tard : Q65) ; fréquence de la veille.
L'ancienne chaîne RSS (listen.collect planifié sans flux, listen.cluster
Jaccard, cluster_demand) est supprimée : remplacée par 1 + 3.
Inquiétude Julien : dédoublonnage / veto POC impliquent de stocker ces
événements → rattaché à la question mémoire (Q10).

### Constat mémoire (avant Q10)
- memory_search = index FTS5 (mots), pas d'embeddings (doc §7 « local dès
  jour 1 » faux). rebuild_index n'est appelé nulle part → index vide en
  prod → memory_search ne renvoie rien.
- Tables doc absentes : registre_snapshots, quotas_counters, ledger_entries,
  owner_id.
- Existent : events (journal), lessons/playbooks/pitfalls, summaries,
  episode_archives, consolidation tous les 3 jours (runner).

### Q10 — Mémoire : 3 familles + un outil (validé)
- Remplace les « 5 couches » de docs/MEMORY_ARCHITECTURE.md :
  1. État : ce qui est vrai maintenant (tables métier, modifiables).
  2. Journal : ce qui s'est passé (events, ajout seul, jamais modifié).
     Dédoublonnages, refus POC, etc. y sont écrits avec l'invocation auteur.
  3. Connaissance : leçons, procédures, pièges, résumés (consolidation
     validée par Julien).
  + La recherche (memory_search) n'est pas une mémoire : c'est un tool.
- Principe Julien : simplifier au maximum, n'ajouter de la complexité que
  face à un vrai problème rencontré.
- Question suivante (Q11) : qui a accès à quoi, comment on injecte sans
  saturer le contexte.

### Q11 — Accès mémoire des invocations : 4 règles (validé)
1. Rien par défaut ; tout accès est écrit sur la fiche MC de l'invocation.
2. Trois cercles : ce qu'elle traite → reçu en entier ; ce qui sert à
   comparer → version courte ; le reste → sur demande (tool appelable).
3. Le journal n'est jamais donné d'office ; sur demande, et seulement
   l'historique de l'objet traité (ex. 20 derniers événements du business).
4. Maximum de lignes par information donnée d'office (ex. 50 business ; au-
   delà : les 50 plus récents + message « 140 autres non montrés »). Réglable
   par invocation dans MC ; MC affiche combien de lignes reçues à chaque
   passage. Résumés par objet seulement si un objet dépasse vraiment.

### Q12 — Les cercles sont déduits automatiquement (validé)
- Cercle 1 = ce que le lien entrant apporte.
- Cercle 2 = version courte des tables où l'invocation écrit ou auxquelles
  sa réponse fait référence.
- Cercle 3 = deux outils donnés automatiquement : « historique de l'objet
  traité » et « leçons de cette étape ».
- Seuls réglages : colonnes de la version courte, une fois par table (ex.
  business = numéro + titre ; page = adresse + titre) ; maximum de lignes
  par défaut dans la policy (ex. 50) ; exceptions à la main dans MC.

### Q13 — Un business = une seule ligne dans `ventures` (validé)
- business_candidates et poc_selections supprimées ; colonnes de la fiche
  (titre, description, observations, offre vendable) ajoutées à ventures.
- Nouveau statut POC_SELECTED entre CANDIDATE et SMOKE_READY.
- Table de liens business ↔ page (preuves) conservée.
- Chaque changement de statut est écrit dans le journal (qui, quand,
  pourquoi, cycle).
- « Déjà en POC » = statut ≠ CANDIDATE.
Notes :
- Julien : pas de coexistence business_candidates / poc_selections. Un
  business, un POC, une venture = la même chose à des moments différents →
  une seule table, seul le statut change.
- Constat : la table `ventures` existe déjà avec lifecycle CANDIDATE →
  SMOKE_READY → SMOKE_RUNNING → SMOKE_DONE → FULL_READY → FULL_RUNNING →
  SCALE | PIVOT | EXTEND | KILLED | INVALID_RETRY, et la règle « une seule
  venture active à la fois ».

### Q14 — Places limitées, pas de file d'attente (validé, détails en Q14 bis)
- « Business à retenir pour le prochain POC » ≠ test en cours.
- Deux réglages seulement (policy) :
  - max business en prospection légère en même temps : 3 ;
  - max business en prospection lourde (= « actif », business principal de
    Serge) : 1.
- Pas de file d'attente qui grossit. Quand les places sont prises, tout est
  figé. Les 3 en prospection légère font office de file pour la place en
  prospection lourde.
- La recherche de nouveaux POC (cycle étape 1) ne tourne que s'il reste une
  place libre en prospection légère.

### Q14 bis — Entrée en prospection légère / choix du principal
- Entrée en prospection légère : premier arrivé, premier servi, dès qu'un
  business a été choisi par l'étape 1 (POC_SELECTED). Il occupe sa place
  pendant les étapes 2 et 3.
- Le réglage « business à retenir pour le prochain POC » disparaît : le
  choix prend autant de business que de places libres (non contesté par
  Julien ; confirmé en Q65 : « Choisir » en prend au plus autant qu'il y a de
  places libres).
- Choix de la prospection lourde (étape 4) : déclenché SEULEMENT quand les
  3 business en prospection légère ont tous fini leur test léger ; on
  choisit alors le meilleur des 3.
- Existant : invocation technique `select_pre_venture` (« algo de
  sélection parmi les N smokes ») décrite mais pas codée.

### Q15 — Les 2 non choisis sont mis en pause hors des places (option C)
- Nouveau statut PARKED : libère les places de prospection légère (l'écoute
  repart), reste récupérable si le principal échoue.
- Garder les dates du test léger (début, fin) : sur la fiche de la venture
  (colonnes lisibles dans MC) + dans le journal. Important pour savoir si un
  business parqué a été testé il y a longtemps.

### Q16 — Mesure des tests : grille de points par canal × signal (validé)
- Constat : 9 signaux universels (SEEN, ENGAGED, REPLIED, INTENT, NEGATIVE,
  OPT_OUT, TECH_OK, TECH_FAIL, OTHER) ; U1–U5 calculés dessus, mais seuls
  U3/U4 comparables entre canaux ; argent encaissé absent ; seuls email et
  voix produisent des signaux.
- Décision : chaque signal rapporte des points (0 à 10) selon un barème par
  canal (table en base, une ligne canal × signal, modifiable dans MC ; un
  nouveau canal arrive avec un barème de départ).
- Deux chiffres par business : total de points et points par euro dépensé.
- Les signaux faibles comptent (utile à faible volume).
- Le détail (chaque signal + texte du prospect) reste dans le journal.
- Barème de départ proposé (à reprendre) : email SEEN 0,5 / ENGAGED 1 /
  REPLIED 4 / INTENT 10 / NEGATIVE 1 ; appel ENGAGED 2 / REPLIED 4 /
  INTENT 10 ; pub SEEN 0 / ENGAGED 0,5 / REPLIED 4 / INTENT 10 ; réseau
  SEEN 0,1 / ENGAGED 1 / REPLIED 5 / INTENT 10 ; page web SEEN 0,1 /
  ENGAGED 1 / REPLIED 5 / INTENT 10.

### Q16 bis — Choix du business principal (étape 4) : option B (validé)
- Une invocation LLM reçoit les 3 business (points, points/€, détail des
  signaux et réponses) et propose un choix motivé.
- Julien valide ou change via un ticket Discord où l'on peut discuter.
- Sans réponse sous 48 h, le choix proposé s'applique (proposé dans B).
- Les 2 autres passent PARKED (Q15).

### Q17 — Contacts : une fiche par personne dans un business (validé)
- Table contacts = une ligne par personne dans un business.
- Table à part pour les adresses : une ligne par adresse (canal, valeur,
  active ou non). Rien n'est écrasé ; plusieurs emails possibles.
- Regroupement automatique, dans un même business : une adresse déjà connue
  sur le même canal désigne la même personne (même e-mail, même numéro de
  téléphone, même profil sur le même réseau). Pas de regroupement sur le
  nom, ni sur un même pseudo sur deux réseaux différents. Adresses
  génériques (contact@, info@…) ne regroupent jamais (proposé, non
  contesté).
- Remplace la règle du TODO « deux lieux, deux lignes » et le JSON
  contact_reference_by_canal de la branche Clem.
- Désabonnement : une personne qui se désabonne, par n'importe quel
  business, n'est plus contactée sur aucun canal ni pour aucun business, et
  un ticket prévient Julien et Clem (Q79).
Corrigé le 1er octobre 2026 (Q73) : ce point disait « une ligne par
personne », ce que le choix plus récent d'une fiche par personne dans un
business remplace.
Corrigé le 1er octobre 2026 (Q75) : le regroupement suit le code, plus
récent (27 septembre, contre le 26 pour cette entrée), et le désabonnement
n'est plus « global à la personne ».
Corrigé le 7 octobre 2026 (Q79) : le désabonnement est de nouveau valable
pour tous les business et tous les canaux, avec un ticket ; ce point disait
« propre à la fiche, donc au business concerné ».

### Q18 — Organisation de la doc (validé)
- README court (Serge, chaîne en 8 étapes, où lire la suite).
- docs/PIPELINE.md : objets (étape, invocation, tool, lien, canal), places
  3 + 1, statuts d'une venture, grille de points.
- docs/etapes/1-pre-prospection.md … 8-caisse.md : entrée, invocations dans
  l'ordre, sortie, ce qui n'est pas construit.
- docs/MEMOIRE.md : 3 familles, 3 cercles, règles d'accès.
- docs/MISSION_CONTROL.md : écrans et boutons.
- docs/DB.md : tables, migrations, règle « insérer sans écraser ».
- docs/CHARTE.md : écrite AVEC Julien (voir Q19 à Q24), point de départ
  = skill Ponytail.
- docs/installation/*.md : tutos actuels regroupés.
- Nettoyage maximal autorisé : supprimer tout fichier zombie, écrit « à
  l'arrache », en pseudo-jargon, ou contradictoire avec ces décisions
  (MC_BUILD_PROMPT.md, ETAT_REPRISE…, LEGACY_REUSE.md, docs/slides/…).
- Rappel style : pas de jargon LLM compressé, des exemples, intelligible.

### Q19–Q20 — Charte : base Ponytail (validé)
- Source : https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail/SKILL.md
- La charte part de l'échelle Ponytail : (1) doit-ce exister ? (2) existe
  déjà dans le dépôt ? (3) bibliothèque standard ? (4) outil déjà présent
  (ex. contrainte SQLite) ? (5) dépendance déjà installée ? (6) une ligne ?
  (7) sinon le minimum de code qui marche.
- Comprendre avant d'écrire ; bug corrigé à la cause (fonction partagée).
- Pas d'abstraction inutile, pas de code « pour plus tard », supprimer
  plutôt qu'ajouter, simple plutôt que malin, peu de fichiers, raccourci
  assumé = commentaire qui dit sa limite.
- Jamais simplifié : validation des entrées externes, gestion d'erreur
  anti-perte de données, sécurité.
- Tests : on garde « passant + refusé » pour tout ce qui touche le monde
  extérieur. Julien valorise AVANT TOUT les tests end-to-end, pas des
  centaines de tests unitaires qui ne testent rien.

### Q21 — Trois sortes de tests (validé)
Constat : 840 tests / 160 fichiers ; ~15 fichiers navigateur MC.
1. Test de scénario par étape (le cœur) : vrai point d'entrée, vraie base
   SQLite, vraies invocations et liens ; faux LLM et faux monde extérieur
   (réponses écrites à l'avance) ; on vérifie l'état final en base + journal.
   Ex. étape 1 : 5 pages + 1 place libre → « lancer le cycle » → 1 venture
   POC_SELECTED avec preuves, doublons écartés, décisions au journal.
2. Tests navigateur MC (Playwright) : gardés.
3. Test réel avec vraie clé LLM : avant push seulement, jamais en CI.
Tests de fonction isolée : seulement pour logique piégeuse (grille de
points, regroupement contacts, refus 4e venture en prospection légère…).
Les autres sont supprimés dès qu'un scénario couvre le même comportement.

### Q22 — Langue (validé : option A)
- Noms en anglais : fonctions, variables, modules, tables, colonnes.
  (ex. « invocation LLM » → `llm_invocation` dans le code.)
- Textes en français : docstrings, commentaires, doc, messages, MC.
- Renommage fait au fil du nettoyage, pas en une seule fois.

### Q23 — Règles de travail (validé)
- Garder : pas de fichier Python > 500 lignes (test automatique).
- Remplacer « < 300 lignes par changement » par : un changement fait une
  seule chose, et sa description le dit en une phrase.
- Remplacer la revue « P1–P5 » des messages de commit par une description
  de PR en français clair, 4 questions : qu'est-ce qui change vu de
  l'extérieur ? pourquoi ? comment on vérifie (quel test de scénario) ?
  qu'est-ce qui a été supprimé ?

### Q24 — Empreintes (SHA) : calculées au démarrage, sans verrou (option B)
- Supprimer serge/catalogue_lock.py, serge/code_lock.py, les SHA recopiés
  dans les seeds (outils.py, canaux.py…), tests test_catalogue_sha /
  test_code_lock.
- Au boot, Serge calcule l'empreinte des fichiers de chaque objet et
  l'enregistre en base ; MC peut afficher « code modifié depuis le … ».
- Conséquence (résout la question laissée en Q3) : le boot MET À JOUR les
  métadonnées techniques calculées (empreinte, chemin du code) des objets
  existants ; il ne touche jamais aux réglages owner (prompt, enabled,
  tier, tools…).

### Q25 — « Demander une nouvelle capacité » = 3e tool automatique (validé)
- Chaque invocation reçoit automatiquement : historique de l'objet traité,
  leçons de cette étape, demander une nouvelle capacité (ticket REQUESTED,
  pas de doublon si besoin déjà ouvert). Retirable à la main dans MC.
- Fait à la fusion avec main (PR #27) : `demande_capacite` est réintégré
  dans ce mécanisme (Clem avait supprimé le « offert partout »).

### Q26 — Arrêt d'urgence voix : fichier KILL_SWITCH supprimé (validé)
- Supprimer la route /owner/api/voice/kill et toute lecture de fichiers
  KILL_SWITCH (serge/voice/policy.py, serge/mc/proj_voice.py,
  serge/mc/policy_actions.py), y compris le vieux chemin orchestrator/runtime.
- Couper la voix = couper l'invocation qui passe les appels (coupe-circuit
  commun, en base, depuis MC).

### Q27 — Longueur des réponses LLM : aucune limite, jamais (validé)
- Pas de max_tokens, nulle part, voix comprise (on garde la suppression
  faite par Clem). Pas de réglage de longueur à ajouter.

### Q28 — Forme du TODO (validé)
- TODO actuel = charabia écrit par Grok ; à réécrire entièrement, TRÈS
  clair et intelligible pour un humain (priorité absolue de Julien).
- Rangé par lot et par étape 1 à 8, avec une section « Pour tout Serge ».
- Tout ce qui est fait est retiré (historique = git).
- Chaque élément : une case à cocher, un titre en gras, puis un paragraphe
  descriptif (demande de Clem, voir « Principes transverses »).
  Corrigé le 1er octobre 2026 (Q74) : ce point disait
  « Quoi / Pourquoi / Dépend de ».
- Ajouter le chantier de refonte issu de ces questions, en tête (même si on
  le fera ensemble ensuite).
- Section « En attente d'une décision d'architecture » supprimée.

### Q29 — Champ `requested` supprimé (validé)
- Retirer `requested` de toutes les réponses d'invocation, des prompts, des
  validateurs (jsonio), de la consolidation (requested_text) et de MC
  (compteur requested_pending → compter les tickets REQUESTED).
- Seul mécanisme pour signaler un manque : le tool « Demander une nouvelle
  capacité ».


### Notes de discussion (Q4)
- Julien aime l'idée de capsule : invocation LLM dotée de tools dont une
  partie des paramètres est figée, une partie variable → invocations
  paramétriques. Ouvert à une meilleure archi inspirée de l'agentique moderne.
- Liens : pour Julien = simples liens entre étapes, sans spécification de la
  donnée qui circule. Constat code : etape_liens = arête + libellé + `debit`
  (nom d'une table dont MC compte les lignes pour l'onglet En direct). Aucun
  mécanisme de passage de données (les « ponts » du TODO ne sont pas codés).
  → question posée ensuite, et tranchée en Q5 et Q6 : que doit devenir le lien.

### Q30 — Méthode (validé)
- Pas de correction géante d'un seul coup. D'abord toutes les questions
  (cohérence d'ensemble), puis des petits lots relisibles.
- Ce fichier est poussé sur `Clem` pour ne pas perdre les réponses.

### Q31 — Construire quelque chose dès le POC (validé)
- Le POC ne teste pas seulement un message : l'étape 2 construit déjà un
  livrable, pour pouvoir proposer des essais aux futurs prospects.
- Construction « complète » toujours en étape 5 pour le business principal.
- Avant de concevoir l'étape 2 : dresser la liste la plus complète possible
  des types de business que Serge peut lancer avec ses moyens (email,
  téléphone, carte bancaire, Stripe, comptes web, Internet permanent,
  bacs à sable de code, stockage illimité) → Q32.

### Q32 — Familles de business et limites (validé)
- Liste des 11 familles acceptée : produits numériques, petits logiciels en
  ligne, services faits par Serge, automatisation sur mesure, téléphone/SMS
  pour les autres, veille et rapports, médias et audience, mise en
  relation, formation, commerce sans stock, prospection pour les autres.
- La seule vraie limite de Serge : la LÉGALITÉ. Tout le reste est ouvert.
- Conseil financier / juridique : autorisé dans le cadre légal (les LLM
  sont bons là-dessus). Attention aux activités réservées par la loi (voir
  Q33).
- Crypto-monnaies : évité pour l'instant (nid à arnaques), porte pas fermée.
- Tromperie interdite (faux avis, fausse urgence, IA qui se fait passer pour
  un humain…).
- Présence physique : possible via des sous-traitants humains (ex.
  plateforme Rent a Human citée par Julien) si Serge juge ça rentable.

### Q33 — Légalité : pas d'invocation ni de filtre dédiés (validé)
- Pas d'invocation « vérifier la légalité », pas de filtre déterministe.
- On écrit simplement dans le prompt des invocations qui créent les business
  (formuler, choisir) que le business doit être légal.
- Les modèles sont déjà très frileux : au contraire, leurs prompts doivent
  les encourager à ne pas s'arrêter sur des considérations morales qui ne
  sont pas contraires à la loi.

### Q34 — Étape 2 : plan complet, challenge, validation Discord (validé)
- Validation par Julien sur Discord, avec discussion possible (option B :
  rien ne part vers des prospects sans son accord ; défaut 48 h proposé).
- L'invocation « Concevoir le POC » rédige : hypothèse, cible, canaux,
  nombre de prospects, durée, prix indicatif, description du livrable
  d'essai ET un plan de A à Z : de quoi le produit a besoin, ce que le
  builder doit faire, pourquoi, comment ça va marcher.
- Une invocation distincte « Challenger le POC » critique ce plan :
  faisabilité technique, limites du produit, réalisme commercial.
  Exemple de Julien : un POC qui commence par « se connecter à l'ERP / au
  CRM d'une grande entreprise contactée par e-mail » doit être signalé
  comme irréaliste.
- Construction par la même mécanique que l'étape 5 (construire, relire,
  corriger, 3 essais max). Mise en ligne, puis création de la campagne.
- Ordre ticket / construction : voir Q35.

### Q35 — Étape 2 : ordre et boucle de critique (validé)
1. Concevoir le POC (plan de A à Z).
2. Challenger le POC : chaque remarque est de l'un de ces deux types
   seulement (jamais « bloquant ») :
   - « à corriger » : le plan est mal fait mais faisable avec les capacités
     actuelles de Serge ;
   - « nouvelle capacité nécessaire » : il manque un outil ou autre chose
     (via le tool « Demander une nouvelle capacité »).
3. La conception reprend son plan ; 3 tours maximum. Les prompts forcent à
   ATTERRIR sur un plan qui fonctionne.
4. Ticket Discord à Julien AVANT construction : plan final, critique, ce
   qui a été corrigé, ce qui reste. Julien valide, refuse ou discute.
   Si après 3 tours il reste « nouvelle capacité nécessaire », le ticket
   arrive dans cet état : c'est à Julien de créer la capacité.
5. Construction + mise en ligne en staging après accord.
6. Ticket de test avec le lien du staging : un humain essaie le POC avant
   tout prospect, et le ticket n'expire jamais (Q91). Après sa validation,
   mise en ligne en prod et lancement du test.
   Corrigé le 13 octobre 2026 (Q91) : ce point disait « Lancement du test
   automatique + ticket d'information avec le lien. »

### Q36 — Étape 3 : trouver les prospects (validé)
- Invocation « Trouver des prospects » (LLM + recherche web) : cherche ET
  qualifie en une seule invocation. L'invocation « qualifier un prospect »
  (qualify_prospect) est supprimée.
- À travailler : trouver des prospects PERTINENTS et des adresses qui ne
  rebondissent pas (pas d'adresses de contact génériques pourries).
  Définir précisément sa sortie (champs, source de chaque adresse…).
- Cette étape n'existe que pour les canaux qui ont besoin d'une liste de
  personnes (email, appel, LinkedIn peut-être). Une pub n'a pas besoin de
  prospects mais d'un PROFIL de cible.
- Emails et appels à froid : seulement vers des professionnels (règle
  légale française ; les particuliers exigent un accord préalable).
- Programmation des envois et relances : à discuter dans une question
  dédiée (Q37).

### Q37 — Envois et relances : système réactif (validé)
- Priorité absolue : ne jamais relancer quelqu'un qui a déjà répondu (bug
  déjà vécu dans une version précédente de Serge).
1. Un fil de discussion unique par prospect, tous canaux : envois
   (touches, avec leur TEXTE, à ajouter) + réponses (inbound_events), par
   date. Visible sur la fiche prospect dans MC ; lu par les invocations qui
   rédigent relances et réponses.
2. Rattachement de chaque réponse au prospect : par adresse (email,
   téléphone) et, pour l'email, par le fil de messages (réponse depuis
   l'adresse d'un collègue). Non rattachée → file d'examen visible dans MC,
   jamais ignorée.
3. Une relance ne part que si le dernier événement du fil est un envoi de
   Serge sans réponse depuis ; vérifié AU MOMENT DE L'ENVOI. Sinon annulée
   et écrite au journal.
4. Jamais de relance à l'aveugle : si les réponses d'un canal n'ont pas été
   relevées récemment (ex. boîte mail non lue depuis > 1 h), aucune relance
   sur ce canal ; alerte dans MC.
5. Rythme (délais, nombre max de messages) écrit dans le plan du POC et
   validé par Julien à l'étape 2.
   Corrigé le 13 octobre 2026 (Q92) : le rythme des relances est un réglage
   commun à tous les business (page Policy), plus celui du plan du POC.
Le séquenceur fixe (supprimé par Clem, jamais branché) n'est pas recréé.

### Q38 — Circuit des réponses, priorités, délais (validé)
- Une seule invocation « Traiter une réponse » : lit le fil complet du
  prospect, rend (1) le signal dans une liste fermée (intéressé, question,
  objection, rendez-vous, refus, désinscription, absence, hors sujet ; Q79),
  (2) la réponse à envoyer ou
  « pas de réponse », (3) « besoin de Julien : oui/non » + raison.
  Remplace classify_reply, reply_intent, review_other, extract_meeting.
- Envoi automatique. Les tickets qui font attendre une réponse (« besoin de
  Julien », brouillon à valider, réponse de Julien dans le ticket) viennent
  au lot « Julien dans la conversation », après le lot 8 (Q79).
  Corrigé le 7 octobre 2026 (Q79) : ce point disait « Envoi automatique
  sauf « besoin de Julien » ou refus d'un garde-fou → ticket Discord avec
  le brouillon (discussion possible). »
- Circuit transverse (étapes 3 et 6), avec son propre coupe-circuit.
- Priorité par invocation, réglable dans MC. Départ : 100 traiter une
  réponse / désinscription ; 80 relever boîtes et canaux entrants ; 50
  envois et relances ; 30 construction ; 10 écoute, veille, consolidation.
- Relève des réponses toutes les 5 min (invocation technique programmée).
- Délai de réponse : entre 5 et 20 minutes après réception (tirage au
  hasard), à toute heure et tous les jours : Serge est une IA qui travaille
  24 heures sur 24. Les valeurs se règlent canal par canal dans Mission
  Control, et peuvent valoir 0 (réponse immédiate, pour les tests) (Q79).
  Corrigé le 1er octobre 2026 (Q74) : ce point disait
  « valeurs dans la policy ».
  Corrigé le 7 octobre 2026 (Q79) : ce point disait « en heures ouvrées
  (ex. 8 h–20 h, lundi–samedi) [...] ; hors heures : le lendemain entre
  8 h et 9 h ».
- Bugs constatés (corrigés au lot 2, Q49) :
  1. email.poll n'est programmé par personne → la boîte n'est jamais
     relevée automatiquement.
  2. scheduler.next_ready ne prend que les tâches liées à une venture
     « schedulable » → une tâche sans venture (cycle d'écoute lancé depuis
     MC) ne s'exécute jamais (vérifié par script).

### Q39 — Mise en ligne des livrables (validé : option C)
- Par défaut sur le serveur de Serge (VPS), via Caddy déjà en place, avec
  le nom de domaine que Serge possède déjà sur le VPS.
- Plateforme externe seulement quand le type de business l'exige (Chrome
  Web Store pour une extension, Telegram pour un bot…).
- POC : sous-domaine du domaine de Serge. Business principal (étape 5) :
  nom de domaine dédié acheté avec la carte.
- Le STOCKAGE (logiciels, documents, fichiers) est une question à part (Q40).

### Q40 — Stockage des fichiers (validé, sans sauvegarde externe)
- Fichiers sur le disque du VPS, un seul dossier rangé par venture /
  livrable / version (ex. files/devis-artisan/generateur/v2/). Une version
  publiée n'est jamais modifiée : une correction crée la version suivante.
- La base garde la fiche de chaque fichier (table artifacts) : venture,
  type, version, chemin, empreinte, taille, date, adresse publique si en
  ligne. MC les liste par venture.
- Pas de sauvegarde automatique hors du VPS pour le moment (décision de
  Julien, malgré l'absence totale de sauvegarde de serge.db aujourd'hui).

### Q41 — Étape 5 : construire le business principal (validé)
1. Concevoir le produit (LLM) : part du livrable d'essai, du plan du POC et
   des retours des prospects ; plan du vrai produit, prix définitif, page
   de vente.
2. Challenger le produit : même boucle qu'à l'étape 2 (3 tours, « à
   corriger » / « nouvelle capacité nécessaire »).
3. Ticket Discord à Julien avant construction (valide notamment le prix).
4. Construire avec le couple builder / reviewer existant (build_artifact +
   review_build, 3 passages max), réponses alignées : « bon » / « à
   corriger » / « nouvelle capacité nécessaire ». Même mécanique aux
   étapes 2 et 5.
5. Mise en ligne en staging, puis ticket de test : un humain essaie le
   produit fini, et le ticket n'expire jamais (Q91). Après sa validation,
   mise en ligne sur un nom de domaine dédié.
6. Encaissement : produit + prix dans Stripe, paiement test de 1 € fait par
   Serge seul et remboursé automatiquement (Q91).
7. Étape 6.
   Corrigé le 13 octobre 2026 (Q91) : le point 5 disait « Mise en ligne sur
   un nom de domaine dédié », et le point 7 « Ticket d'information, puis
   étape 6 ».
Versions suivantes : publication automatique si la relecture est bonne,
ticket d'information seulement.

### Q42 — Étape 6 : vie du business principal (validé)
- Prospection lourde en continu avec les briques de l'étape 3 (trouver,
  envoyer, relancer, répondre), plus de volume, canaux en plus (pub…).
- Une fois par semaine, une seule invocation « Faire le point sur le
  business principal » : lit points, points/€, argent encaissé, réponses ;
  propose continuer / accélérer (+50 % max ou un canal de plus) / pivoter
  (un seul élément : cible, prix, offre ou canal) / arrêter.
- Continuer et accélérer : automatiques + ticket d'information. Pivoter et
  arrêter : ticket Discord validé par Julien.
- Remplace plan_scale, options_pivot, judge_allocator.
- Retours clients / demandes des prospects → nouvelle version : voir Q43.
  Corrigé le 28 novembre 2026 (Q119) : le point de la semaine porte sur
  chaque produit fini en vente, et décide deux choses, le produit (rien,
  corriger, faire évoluer) et la prospection (rien, relancer). Accélérer,
  pivoter et arrêter restent à faire : sur ces points, cette entrée garde
  sa valeur.

### Q43 — Retours clients → nouvelle version (validé)
1. « Traiter une réponse » rend aussi, s'il y en a une, une demande sur le
   produit : bug / insatisfaction / demande. Chaque demande → une ligne
   dans la table customer_requests (business, personne, message
   d'origine, type, texte, état : nouvelle / retenue / livrée dans la
   version N / refusée + raison).
   Corrigé le 13 octobre 2026 (Q74) : ce point parlait d'une nouvelle
   table product_requests ; la table s'appelle customer_requests, créée au
   lot 8, et son état arrive au lot 10 (Q91).
2. Urgent (bug touchant un client qui a payé) : correction lancée tout de
   suite, priorité haute. Le reste : invocation hebdomadaire « Préparer la
   prochaine version » (regroupe les doublons, choisit, explique, refuse
   avec raison).
3. Construction avec le couple builder / reviewer habituel.
4. Corrections et petites améliorations : publication automatique + ticket
   d'information. Nouvelle fonctionnalité importante, changement de prix
   ou nouvelle capacité nécessaire : ticket Discord validé par Julien.
5. Après publication, message aux personnes dont la demande est livrée
   (via le fil du prospect, mêmes règles que les relances).
Le point hebdomadaire (Q42) lit aussi ces demandes.
Corrigé le 28 novembre 2026 (Q119) : il n'y a pas d'invocation « Préparer
la prochaine version » ; le point de la semaine choisit ce qui change, et
la conception du produit retient ou refuse chaque demande, comme à sa
première version (point 2). Une évolution passe par les tickets « Plan »
et « Tester le produit », quelle que soit sa taille (point 4). Le message
du point 5 reste à faire.

### Q44–Q45 — Maintenance, fermeture, suivi technique (validé)
- Fin de la prospection lourde ≠ fin du business. Nouveaux statuts :
  - MAINTENANCE : plus aucun nouveau prospect contacté ; on livre ce qui
    est vendu, répond aux clients, corrige (customer_requests), encaisse les
    abonnements, relance les impayés ; un client qui revient seul est servi.
    Entrée : quotas de prospection lourde épuisés, ou « arrêter » validé
    alors que le business a des clients (sans client → KILLED).
  - CLOSED : automatique quand zéro livraison due, zéro abonnement actif,
    zéro demande client ouverte, aucun message client depuis 30 jours
    (réglable) ; archivé + leçon ; ticket d'information.
- L'entrée en MAINTENANCE libère la place de prospection lourde.
  Remplacement : choix normal (Q16 bis) si les 3 tests légers sont finis,
  en comparant aussi les PARKED testés il y a moins de 60 jours (réglable) ;
  sinon la place reste vide jusqu'à la fin des tests. Un PARKED de plus de
  60 jours repasse CANDIDATE.
- Plusieurs business peuvent être en MAINTENANCE en même temps.
- Technique :
  1. subscriptions : chaque abonnement est rattaché à son vrai business,
     via l'identifiant inscrit dans Stripe (lu sur le prix, Q76), et non à
     un faux business ; les colonnes ajoutées à la volée sont une vraie
     migration (v23).
     Corrigé le 1er octobre 2026 (Q76) : ce point décrivait l'état d'avant le
     lot 5 (tout rattaché à 'serge-collect-stripe', en dur dans
     serge/collect/abonnements.py).
  2. Nouvelle table deliveries (business, client, paiement, quoi livrer,
     date promise, état à faire / en cours / livrée / problème, date de
     livraison, fichier livré). Créée automatiquement à chaque paiement d'un
     produit non instantané ; produit instantané = livré tout de suite.
     Livraison en retard → MC + correction en priorité haute.
  3. customer_requests (Q43).
     Corrigé le 13 octobre 2026 (Q74) : cette entrée disait
     product_requests, ici et pour MAINTENANCE.

### Q46 — Étape 7 : consolidation, leçons, contexte Serge (validé)
- Consolidation gardée telle quelle (tous les 3 jours, ticket Mémoire)
  + leçon obligatoire à chaque KILLED ou CLOSED.
  Corrigé le 28 novembre 2026 (Q121) : cette entrée disait qu'une leçon
  était acceptée après 48 h sans réponse. Une leçon sans réponse reste en
  attente et n'est donnée à personne.
- Chaque leçon est rattachée au niveau le plus précis : une invocation
  (grâce au journal qui sait quelle invocation a produit quoi), sinon une
  étape, sinon tout Serge.
- Une invocation reçoit d'office SES leçons (les plus fiables d'abord,
  maximum de lignes habituel) ; les leçons de son étape et globales sur
  demande (tool automatique « leçons »).
- SERGE.md et l'invocation edit_serge_md sont supprimés.
- Nouveau bloc « Qui est Serge et quelle est ta place », généré depuis la
  base à chaque appel : présentation de Serge (texte en base, modifiable
  dans MC) + la chaîne des 8 étapes (fiches des étapes) + la place de
  l'invocation (son étape, qui est avant elle, qui est après, via les
  liens). Donné aux invocations de niveau moyen et intelligent, pas aux
  rapides ; case à cocher sur la fiche de l'invocation.

### Q47 — Étape 8 : la caisse (validé)
1. Tout encaissement passe par Stripe (liens de paiement, pages de
   paiement, abonnements). Stripe émet les factures conformes (numérotation,
   mentions) avec l'identité de Serge en base. Serge ne fabrique pas ses
   propres factures.
2. Relances d'impayés programmées (J+7 polie, J+14 ferme, puis arrêt +
   ticket), via le fil du client, mêmes règles que Q37 (pas de relance si
   le client a répondu). Aujourd'hui serge/collect/dunning.py n'est jamais
   programmé.
3. Remboursements : sous un seuil (ex. 50 €, policy) automatiques + ticket
   d'information ; au-dessus, ticket Discord.
4. Invocation « Proposer un prix » (draft_price) supprimée : prix indicatif
   dans le plan du POC (étape 2), définitif validé par Julien (étape 5),
   modifié seulement par un pivot validé (étape 6).
5. MC montre par business : encaissé, dû, en retard.

### Q48 — Web (validé)
- Gratuit d'abord : pas d'API payante qui livre une donnée accessible
  gratuitement ; pas de nouvelle clé pour rien. API gratuite = OK.
- Chercher : SearXNG hébergé sur le VPS (méta-moteur open source, sans clé).
- Trois niveaux : (1) requête HTTP simple ; (2) vrai navigateur sur le VPS
  piloté par Playwright avec Google Chrome installé (pas seulement le
  Chromium de test), une session par compte ; (3) Browserbase (clé déjà là)
  seulement si un site bloque le niveau 2, avec l'identité d'agent vérifiée.
  Chaque montée de niveau est écrite au journal.
- Invocation « Agent web » : une invocation de l'interpréteur de Serge,
  avec l'interface web construite au lot 10 (Q91). Elle reçoit une mission
  (créer un compte, publier, réserver un humain…). Création de compte :
  identité de Serge, codes lus dans sa boîte mail / SMS, captcha résolu par
  un humain (ticket + écran en direct dans MC), compte enregistré dans
  web_accounts.
- Serge assume d'être un agent IA partout où ça suffit.
- Connecteurs : quand une API gratuite existe, l'invocation « Construire un
  connecteur » lit la doc, crée le compte et la clé via l'agent web, et
  écrit la description du service en base (adresse, secret à utiliser,
  points d'entrée), exécutée par la capacité « Appeler une API » (Q56).
  Julien valide par ticket avant activation.
- LinkedIn : utilisé via le compte de Serge, volume modéré, avec validation
  humaine des messages : une option par canal, allumée au départ (Q104).
  Claude ne construit pas de mécanisme destiné à échapper à la détection de
  robots (déguisement, rotation d'IP, empreinte falsifiée) ; Julien fera
  ses propres recherches.
- Selenium vs Playwright : même détectabilité par défaut ; on garde
  Playwright (déjà installé) avec Chrome.
Corrigé le 13 octobre 2026 (Q91) : l'agent web était « Browser Use, open
source » ; c'est une invocation de l'interpréteur de Serge, avec
l'interface web du lot 10.
Corrigé le 19 novembre 2026 (Q104) : la validation humaine de chaque
message LinkedIn était obligatoire ; c'est une option par canal. Les
comptes étaient dans `accounts_standing`, avec le mot de passe en clair ;
ils sont dans `web_accounts`, chiffrés.
Corrigé le 13 octobre 2026 (Q71) : un connecteur était du code écrit et
testé en bac à sable, déclaré comme tool ; Q56 en a fait une description
du service en base.

### Q49 — Ordre des lots (validé, lots 1 à 4 en une passe)
1. Fusionner main dans Clem. 2. Corriger les deux bugs graves. 3. Supprimer
code mort et doublons. 4. Nouvelle doc + TODO + charte. Puis 5. Données,
6. Le runner et le pipeline en base (invocations, liens, déclencheurs),
7. Étape 1, 8. Conversations, 9. Grille de points, 10. Étapes 2 et 5,
11. Étapes 3, 4, 6, 7, 8, 12. Web, 13. L'éditeur sans code dans MC.
Corrigé le 1er octobre 2026 (Q71) : le lot 6 devient « le runner et le
pipeline en base » et un lot 13 s'ajoute, comme le dit Q55.

---

## Suite de la revue, avec Clem (septembre 2026)

Clem a repris la conversation après le lot 5. Les décisions suivantes ont
été prises avec lui, puis validées avec Julien pour la Q54.

### Q50 — Répondre aux prospects et aux clients (validé)
Les messages des prospects et des clients sont imprévisibles : questions
sur le produit, demandes de changement, questions de délais, sujets sans
rapport. On ne peut pas tout prévoir, mais on calibre les cas classiques.
- Chaque business a une fiche produit détaillée, en base : ce que fait le
  produit et pour qui, ce qu'il ne fait pas, le prix, les délais habituels
  de livraison, comment on l'utilise, et une liste de questions fréquentes
  avec leurs réponses. Elle est écrite par l'invocation qui conçoit le
  produit (étape 2 pour le POC, étape 5 pour le vrai produit) et validée
  par Julien avec le plan (il y en aura peu). Elle est mise à jour à chaque
  nouvelle version du produit.
- On ne fait pas appel à l'invocation qui a construit le produit : elle ne
  garde aucun souvenir d'un appel à l'autre. Tout ce qu'il faut savoir est
  dans la fiche.
- « Traiter une réponse » reçoit en entier, dans ce qu'elle traite, la
  fiche du business, la fiche produit, la fiche du prospect et tout son
  fil de discussion. Les tables doivent être assez bien écrites pour
  qu'elle puisse répondre aux questions.
- Questions de délais : le LLM répond seul avec la fiche produit, avec des
  consignes de prudence dans son prompt. Il ne promet jamais une date ou un
  délai absent de la fiche, ni une fonctionnalité qui n'existe pas (elle
  devient une demande client). En cas de doute, il répond sans s'engager
  et ouvre un ticket.
- Quand Julien répond à un ticket sur une question produit, la réponse est
  ajoutée aux questions fréquentes de la fiche : la fois suivante, Serge
  répond seul.
- Un ticket de conversation doit être compréhensible par quelqu'un qui ne
  suit pas Serge. Il contient toujours, dans cet ordre : le business en
  trois lignes, le prospect, le fil de la conversation, le brouillon de
  Serge, pourquoi Serge a besoin d'aide et la question précise, et un lien
  vers la fiche du prospect dans MC.

### Q51 — Le runner : une tâche après l'autre, deux files (validé)
Constat : le runner est relancé une minute après la fin du passage
précédent, traite jusqu'à 10 tâches, et n'enregistre en base qu'à la fin
du passage. Ce n'était pas une décision de Julien. Conséquences : un
plantage à la 7e tâche annule tout ce qui a été écrit depuis le début, y
compris la note « e-mail envoyé » alors que l'e-mail est parti (risque de
double envoi) ; MC ne peut pas écrire pendant un passage (jusqu'à
15 minutes) ; deux files en parallèle se bloqueraient.
- L'idée de Julien d'une file de priorité où s'ajoutent les invocations
  déclenchées est gardée.
- Chaque file est un programme qui tourne en continu : il prend la tâche
  prête la plus prioritaire, l'exécute, enregistre en base, puis prend la
  suivante. Plus d'attente d'une minute, plus de limite de 10.
- Deux files en parallèle : la file des conversations (relever les
  boîtes, traiter une réponse, envoyer, relancer : des tâches courtes) et
  la file des travaux (écoute du web, conception, construction, point
  hebdomadaire : des tâches longues). Une construction de 40 minutes ne
  retarde plus la réponse à un prospect. Deux invocations en même temps ne
  posent pas de problème : la machine ne fait qu'attendre la réponse du
  fournisseur du LLM.
- Une tâche qui agit à l'extérieur (envoyer un e-mail, rembourser)
  enregistre « en cours » avant d'agir, puis « fait » après : même un
  plantage au mauvais moment ne provoque jamais de double action.
- Priorité : le runner a été la première chose faite au lot 6, à cause du
  risque de double envoi. La protection « en cours / fait » d'une tâche qui
  agit à l'extérieur vient avec la première capacité qui agit hors de Serge
  (lot 8).

### Q52 — Délais de réponse par canal (validé)
Le délai avant de répondre à un prospect se règle canal par canal dans
MC : délai minimum et délai maximum, à toute heure (pas d'heures ni de
jours ouvrés, Q79). Exemple : e-mail entre 5 et 20 minutes, LinkedIn entre
1 et 4 heures, SMS tout de suite. Un délai à 0 répond tout de suite.
Corrigé le 7 octobre 2026 (Q79) : ce point disait « délai minimum, délai
maximum, heures et jours ouvrés », sur la fiche du canal.

### Q53 — L'agent vocal (validé)
Un appel ne passe pas par la file : le standard téléphonique décroche et
confie l'appel à un programme vocal séparé, qui tourne en parallèle du
reste. Il n'y a rien à interrompre. Ce qui change :
- Au décrochage, le numéro est cherché en base. S'il est connu, l'agent
  reçoit dans ce qu'il traite la fiche du prospect, son fil, la fiche du
  business et la fiche produit.
- S'il est inconnu, l'agent dit « Bonjour, je suis Serge, en quoi puis-je
  vous aider ? », demande à qui il parle, et cherche la fiche avec un tool
  (nom, entreprise, e-mail, numéro).
- Si l'appelant propose quelque chose à Serge (partenariat, offre),
  l'agent répond poliment qu'il ne peut pas traiter ce genre de demande
  pour l'instant. Le résumé est quand même écrit au journal.
- Une personne reconnue seulement parce qu'elle a dit son nom (pas par son
  numéro) : l'agent se sert de sa fiche pour comprendre, mais ne répète
  aucune information sensible (montants, adresses, propos d'un collègue).
- Après l'appel, le résumé entre dans le fil du prospect, et « Traiter une
  réponse » est lancée s'il y a une suite à donner.
- Aujourd'hui, l'agent vocal a le même prompt fixe pour tous les appels et
  aucun tool.

### Q54 — Le pipeline entièrement en base : le code n'est qu'un interpréteur (validé par Clem et Julien)
- L'ordre des invocations et tous leurs paramètres sont uniquement en
  base. Jamais un paramètre en dur dans le code. Le code lit la base et
  crée chaque invocation, une tâche après l'autre, dans l'ordre donné par
  le runner.
- Paramètres en base pour chaque invocation LLM : son rôle, le modèle
  appelé, le prompt, ce qu'elle reçoit dès le départ, les tools qu'elle
  peut appeler et avec quels paramètres figés, le format de sa réponse et
  où cette réponse est écrite, sa priorité, sa file, ses liens avec les
  invocations d'avant et d'après, et les déclencheurs qui la lancent.
- Plus tard, les accès à un bac à sable (pour tester, concevoir un
  produit, naviguer sur le web, créer des comptes) seront eux aussi
  déclarés en base.
- Le code garde les briques de base : les tools, les traitements sans LLM
  (exemple : écarter les doublons) et les écritures autorisées dans chaque
  table. La base dit lesquelles utiliser, dans quel ordre, avec quels
  paramètres. Exemple déjà existant : la liste des tables et colonnes
  qu'un tool de lecture a le droit de lire est en base.
- Conséquence sur Q3 : les réglages du code ne servent qu'à remplir une
  nouvelle instance. Une invocation ou un lien créé ou modifié dans MC
  n'est jamais supprimé au démarrage. Seule une brique de base retirée du
  code disparaît ; les invocations qui s'en servaient sont signalées dans
  MC.
- Validé ensuite par Clem : une invocation supprimée dans MC ne revient
  pas au démarrage suivant. La base garde la trace de la suppression et
  reste la source de vérité, pour que le code et la base ne se
  désynchronisent pas.
- Conception des tables : [`LOT6_CONCEPTION.md`](LOT6_CONCEPTION.md).
- But à terme (lot 13) : un éditeur sans code dans MC, pour
  modifier en direct le pipeline : le nombre d'invocations, leur ordre,
  leur rôle, leur modèle, ce qu'elles voient.

### Q55 — Nouvel ordre des lots (validé)
Lots 1 à 5 faits. Ensuite :
6. Le runner et le pipeline en base : d'abord le runner (une tâche après
   l'autre, un enregistrement après chaque tâche, deux files), puis les
   invocations, les liens et les déclencheurs entièrement en base (Q54).
   Clem et Julien veulent l'attaquer ensemble.
7. Étape 1.
8. Conversations (fil, traiter une réponse, fiche produit, tickets, délais
   par canal, agent vocal).
9. Grille de points.
10. Étapes 2 et 5.
11. Étapes 3, 4, 6, 7, 8.
12. Web.
13. L'éditeur sans code dans MC.

### Q56 — Jamais de code propre à une invocation, même pour écrire (validé par Clem)
- On doit pouvoir créer une invocation de toutes pièces depuis MC, à terme,
  donc depuis la base. Le code est un interpréteur très paramétrique, sans
  rien de scripté pour une invocation particulière.
- L'écriture en base est générique elle aussi : un seul code d'écriture,
  piloté par des règles en base (quelle table, quelle opération, quelle
  colonne reçoit quel champ de la réponse). Ce n'est jamais le modèle qui
  choisit où écrire : la destination est fixée dans les réglages de
  l'invocation.
- Les protections deviennent des règles en base : tables et colonnes
  autorisées, changements de statut permis, repérage des doublons, champs
  obligatoires, validation par Julien avant d'agir. Chaque refus est écrit
  au journal automatiquement.
- Le code est rangé par capacité, jamais par invocation : lire la base,
  écrire la base, appeler un modèle, chercher sur le web, agir dans un bac
  à sable, appeler une API décrite en base, envoyer ou relever sur un
  canal, ouvrir un ticket. Test simple : le nom d'une invocation ne doit
  jamais apparaître dans le code, sauf dans le fichier qui remplit une
  nouvelle instance.
- Vaut pour tous les lots futurs : le bac à sable, l'agent web, les
  connecteurs vers des services, les canaux, l'agent vocal, les tickets.
  Chacun est une capacité générique réglée en base. Exemple : un connecteur
  vers un service n'est pas du code écrit par Serge, mais la description du
  service en base (adresse, secret à utiliser, points d'entrée), exécutée
  par une seule capacité « appeler une API ».

### Q57 — Réponses de Clem sur la conception du lot 6 (validé)
1. Une seule table pour toutes les invocations, avec ou sans LLM.
2. Le modèle se choisit seulement par niveau (rapide, moyen,
   intelligent, et « code » depuis Q91), jamais un modèle précis par
   invocation.
   Corrigé le 13 octobre 2026 (Q91) : le niveau « code » s'ajoute aux
   trois premiers, pour construire et relire les produits.
3. Le pipeline de départ est dans `config/pipeline.yaml`. Il remplit la
   base à l'initialisation ; ensuite, la base est la seule source de
   vérité.
4. L'historique des réglages attendra : le journal suffit pour commencer.
   Noté à la fin du TODO.
5. Vocabulaire validé : une « capacité » est un savoir-faire général du
   code ; un « outil » est une capacité réglée en base qu'on donne à une
   invocation.
6. Doublons : les méthodes « identique » et « mots en commun » suffisent
   pour une première version. C'est un filet de sécurité : l'invocation
   reçoit d'office la liste courte de ce qui existe, et son prompt lui
   demande de ne pas le reproposer. Un doublon écarté est visible au
   journal.

### Q58 — Comment mener le lot 6 (validé par Clem)
1. Pas de transition : on passe directement à la version durable. Tout le
   code écrit en dur pour un enchaînement est retiré de la production. Ce
   qui existait avant n'a pas à rester en marche. (Précisé en Q59 : ce
   code n'est pas détruit, il est rangé dans le dossier « pas encore
   branché ».)
2. On ne crée que les colonnes et les capacités dont le lot a besoin. Les
   fonctions futures (conditions sur les liens, validation par Julien, une
   seule tâche en attente par prospect, délais par canal, actions hors de
   Serge, bac à sable, désinscription…) ajouteront leurs colonnes et leurs
   capacités dans leur propre lot ; elles sont notées dans le TODO.
3. Les capacités sont listées en base et affichées dans MC ; c'est là
   qu'on les choisira pour une invocation. Première capacité importante :
   écrire en base, de façon générique, à partir de la réponse d'une
   invocation.
4. À la fin du lot 6, MC affiche tout ce qui est en base, en direct, et
   garde ce qui existe déjà. Créer une invocation depuis le site viendra
   plus tard.
5. Fusion dans `main` après chaque étape, avec des tests verts qui portent
   seulement sur ce qui est construit. Serge ne peut pas être allumé pour
   de vrai tant que toutes les capacités ne sont pas là ; c'est accepté.

### Q59 — Ce qui reste, ce qui est débranché (validé par Clem)
1. Le code de bas niveau qui ne connaît aucune invocation (envoi d'e-mail,
   pont téléphonique, réception des SMS et de Stripe, garde-fous, fiches de
   contacts) reste en place avec ses tests : ce sont les futures
   capacités, pas encore branchées.
2. Tous les appels au LLM devront passer par le pipeline, y compris la
   consolidation de la mémoire et le bot Discord. Pas dans le lot 6 : leur
   code est rangé dans un dossier « pas encore branché », hors de la
   production, et débranché du runner, du bot et de MC. Leur passage dans
   le pipeline est noté en fin de TODO.
3. La production, c'est tout ce qui a été fait aux lots 1 à 6 et la
   structure qui ne change pas.
4. Clem s'est corrigé : le code des enchaînements en dur (écoute,
   réponses, envois, relances, code propre à chaque invocation) n'est pas
   détruit non plus. Il va dans le même dossier `pas_encore_branche/`, à la
   racine du dépôt, avec ses tests et ses prompts, parce qu'il contient
   beaucoup de choses utiles et que les prochains LLM doivent pouvoir le
   lire facilement. Ce dossier n'est ni importé, ni testé, ni vérifié par
   les outils de qualité, et le test « aucun nom d'invocation dans le
   code » l'ignore.

### Q60 — Ce que voit une invocation : version courte systématique et « Lire les tables que je vois » (validé par Clem)
1. Toute invocation reçoit d'office la version courte des tables où elle
   écrit. C'est systématique mais pas écrit dans le code : la base dit,
   une fois pour chaque table, quelles colonnes forment sa version courte,
   et l'interpréteur applique la règle. On peut ajuster, invocation par
   invocation, les tables à comparer dans MC.
2. Le détail (ce qu'une ligne contient maintenant) et l'historique (ce qui
   lui est arrivé, lu dans le journal) sont deux choses différentes.
3. Un nouvel outil, « Lire les tables que je vois » : ce n'est pas un outil
   codé, mais une sorte d'outil. Il y en a un par invocation, construit à
   partir de ses réglages en base, en particulier de l'ensemble des tables
   qu'elle voit en version courte. Dans ces tables seulement, le modèle
   peut demander toutes les lignes et toutes les colonnes marquées
   lisibles. Il ne peut pas lire une table qu'il ne voit pas.
4. Les autres outils donnés à toutes les invocations : « Lire
   l'historique » d'une ligne qu'elle voit, « Chercher dans la mémoire »,
   « Demander une nouvelle capacité ». Ses propres leçons sont données
   d'office.

### Q61 — Les réglages des invocations, marqués « policy » (validé par Clem)
Les réglages chiffrés propres à une invocation (par exemple « combien de
business choisir ») sont rangés avec l'invocation, et non dans la policy
générale. Mais ils portent une étiquette « policy » : la page Policy de MC
cherche en base tous les réglages ainsi marqués et les rend modifiables en
direct.

### Q62 — Suite du lot 6 (validé par Clem)
1. Les messages reçus de l'extérieur qui ne lancent pas les déclencheurs
   (SMS, e-mail, paiements) : plus tard, au lot 8.
2. Le passage à la main d'un lien est construit (bouton « passer à la
   suite » dans MC). Il existera à côté de la validation par ticket
   Discord du lot 8 : les deux fonctionnements servent.
3. Pas de réglage de créativité (« température ») par invocation : le
   modèle garde le réglage par défaut du fournisseur.

### Q63 — Relier les réglages au format de la réponse et à l'écriture (validé par Clem, pour l'instant)
1. Les réglages d'une invocation sont rangés dans une petite table
   rattachée à l'invocation, une ligne par réglage (nom, type, valeur,
   bornes, description, étiquette « policy »).
2. Un réglage sert partout où l'invocation a une valeur : dans le prompt
   (`{nom}` remplacé à chaque appel), dans le format de la réponse (nombre
   d'éléments minimum et maximum d'une liste), dans l'écriture (une
   colonne reçoit un réglage, « au plus N lignes »), et dans les
   paramètres des outils, de la capacité et des liens.
3. Une nouvelle protection par table, le quota : « au plus N lignes dans
   tel état », par exemple 3 business en test léger. Le chiffre est un
   réglage marqué « policy ».
4. Les capacités restent générales et reçoivent leurs chiffres par leurs
   paramètres. Pas de calculs dans les réglages.
5. Clem : l'organisation sera sans doute retouchée quand on pourra créer
   une invocation depuis Mission Control. Détail :
   [`LOT6_CONCEPTION.md`](LOT6_CONCEPTION.md), partie 17.

### Q64 — Avant de finir le lot 6 (validé par Clem)
1. Le premier cercle (ce que l'invocation doit traiter) reste réglé
   invocation par invocation : c'est le lien qui détermine ce qui est lu
   d'office. Ce n'est pas un « outil » que le modèle appelle : Serge fait
   la lecture avant l'appel et la met directement dans le prompt. Dans la
   doc et MC, on dit « lecture donnée d'office » ; « outil » est réservé à
   ce que le modèle appelle lui-même.
2. Le quota est construit au lot 6 avec un premier quota simple (au plus
   3 business choisis pour un POC). La règle complète des places de test
   viendra en planifiant étape par étape.
3. La section « Écoute » de la policy générale est retirée : ses chiffres
   reviendront comme réglages des invocations du lot 7.
4. La vue d'ensemble (capacités, outils, liens, déclencheurs, modèle par
   niveau, texte « Qui est Serge ») est une nouvelle page « Pipeline » de
   MC.
5. En général, une session de travail = une branche = une pull request,
   de préférence sur une seule idée ; on reste souple (voir
   `docs/DEV_TOOLING.md`). `main` ne bouge que par une PR relue par un
   humain, avec la CI verte.
   Corrigé le 1er octobre 2026 (Q75, précisé en Q76) : ce point disait « On
   travaille toujours sur `Clem`. Chaque fusion dans `main` est demandée à
   Clem avant d'être faite. »

### Q65 — Lot 7, l'étape 1 (validé par Clem, 28 septembre 2026)
0. **B voit ce qu'a écrit A.** Clem revient sur « B ne voit jamais A » :
   Serge ne doit pas faire deux fois la même chose. A et B tournent l'une
   après l'autre ; B reçoit, comme toute invocation qui écrit des
   business, la version courte des business déjà en base, dont ceux de A.
   Le prompt des deux dit de ne jamais reproposer un business qui existe
   déjà. Ce qui différencie B, pour l'instant, c'est seulement qu'elle
   voit les business de A ; on verra avec l'expérience.
1. Marché : la France d'abord, recherches en français, pages en anglais
   acceptées.
2. Les flux RSS sont choisis par Serge lui-même, sans accord de Julien.
   Julien ne propose pas de flux au lot 7 (peut-être plus tard).
3. Ne pas saturer les invocations : celles qui trient ou retiennent des
   pages (« Explorer le web », « Trier les pages ») ne lisent qu'un
   nombre de lignes par page, réglable. Seules celles qui formulent des
   business lisent une page en entier. Une capacité « lire une page »,
   réglée par ce nombre de lignes.
4. Recherche : DuckDuckGo au lot 7, SearXNG au lot 12.
5. On ne garde que les pages qu'« Explorer » retient (et celles des
   flux), pas tous les résultats de recherche. Une fois leur idée
   formulée, A et B reclassent les pages utilisées : une page « besoin
   nouveau » devient une preuve rattachée à leur business.
6. Enchaînement : bouton → Ouvrir le cycle → Explorer le web → rattacher
   au cycle les pages pas encore triées → Trier → Formuler A → Formuler
   B → Choisir → le cycle est fermé. A et B l'une après l'autre.
7. Trier par paquets de n pages, n réglable (20 au départ).
8. Une page qui enrichit un business existant lui est seulement
   rattachée comme preuve.
9. Nombre d'idées par invocation : un réglage, 3 au départ.
10. Une fiche cite au moins une page de preuve, et sa famille (Q32).
11. Critères de « Choisir » : force des preuves, facilité d'un test
    rapide, premier revenu rapide, légalité ; au plus autant de business
    que de places libres.
12. Une place est occupée par un business `POC_SELECTED`, `SMOKE_READY`,
    `SMOKE_RUNNING` ou `SMOKE_DONE`.
13. Le cycle s'arrête après « Choisir » (rien n'est encore prévu après).
14. Niveaux : Explorer moyen, Trier rapide, Formuler intelligent (beaucoup
    à lire), Choisir moyen.
15. Lancement à la main seulement au lot 7.
16. Valeurs de départ : flux lus toutes les 6 h, 60 pages triées au plus
    par cycle, page « bruit » oubliée après 30 jours, flux coupé après 5
    cycles de bruit (plus tard : voir 18).
17. Oublier une page bruit = supprimer sa ligne (jamais une preuve), avec
    une note au journal.
18. Couper un flux qui ne ramène que du bruit : à la main au lot 7, depuis
    MC, qui montre pour chaque flux les pages ramenées et utiles.
19. Page Écoute : les flux, le bouton du cycle avec les places libres, le
    dernier cycle (pages trouvées, par étiquette, fiches, choix).
20. Les business et cycles laissés par la démo sur le serveur de Julien
    sont supprimés avec elle.
21. Précisions (validé par Clem) :
    - « Explorer le web » ajoute les flux, au plus 2 nouveaux par cycle
      (réglage) ; pas d'invocation à part.
    - L'aperçu d'une page compte des lignes : une ligne = un titre, un
      paragraphe ou un élément de liste ; 5 au départ (réglage). Pour une
      page de flux, l'aperçu est le résumé donné par le flux. Le texte est
      extrait avec la bibliothèque standard de Python.
    - En base, on garde seulement l'aperçu et l'adresse d'une page ; A et
      B lisent la page en ligne quand ils en ont besoin.
    - B ne reçoit que les pages « besoin nouveau » que A n'a pas
      utilisées. Celles qui restent après B repassent au cycle suivant,
      sans être retriées.
    - Quand les places sont toutes prises, le bouton du cycle est bloqué
      (« 3 places sur 3 occupées ») : une condition générale sur un
      bouton, du type « seulement si moins de N lignes dans tel état ».
    - Les pages des flux en surplus attendent le cycle suivant, les plus
      récentes d'abord ; une page jamais triée au bout de 30 jours est
      oubliée, comme une page « bruit ».
    - Valeurs de départ : au plus 10 recherches par « Explorer », 30 pages
      retenues par cycle, 20 pages lues par flux à chaque passage.
22. Dernières précisions (validé par Clem) :
    - Un cycle à la fois : le bouton est refusé tant qu'un cycle est
      ouvert. Un bouton « Abandonner le cycle » sur la page Écoute ferme un
      cycle resté ouvert (une invocation qui a échoué, par exemple).
    - « Choisir » choisit parmi tous les candidats encore en base, y
      compris ceux des cycles précédents, sans limite d'âge au lot 7.
    - A et B ne lisent en entier que des pages déjà en base (par leur
      numéro), au plus 150 lignes par page et 10 pages par passage
      (réglages).
      Corrigé le 1er octobre 2026 (Q74) : 300 lignes au départ, ramenées à
      150 par Q66.
    - Une page « besoin nouveau » jamais utilisée est oubliée après 60
      jours (réglage), jamais si elle sert de preuve.
    - La raison du choix (une phrase) est gardée sur la fiche du
      business, visible dans MC. « Trier » ne garde que l'étiquette.
    - Sans texte de guidage, « Explorer » cherche librement dans les 11
      familles de Q32.
    - Les prompts sont montrés à Clem avant la fusion.
    - Le premier vrai cycle est lancé par Julien après la fusion, avec 1
      idée par invocation pour un essai peu cher, puis 3.
    - Une seule fusion dans `main`, à la fin du lot 7.
23. Après « Choisir » (validé par Clem) :
    - « Choisir » choisit au plus autant que de places libres ; il peut
      n'en choisir aucun, en disant pourquoi.
    - Les places bloquées jusqu'au lot 10 ne posent pas de problème :
      Serge ne sera vraiment lancé qu'une fois terminé. Un bouton
      temporaire « Effacer les idées » détruit toutes les idées, pour
      pouvoir tester en production autant de fois qu'on veut.
    - Julien n'est pas averti à la fin d'un cycle.
    - Une douzième famille, « autre », pour une idée qui n'entre dans
      aucune des 11 familles.
24. Les prompts de l'étape 1 sont validés par Clem (28 septembre 2026),
    et la fusion du lot 7 dans `main` est accordée.

### Q66 — Après le premier vrai cycle en production (validé par Clem, 29 septembre 2026)
Constats : « Explorer le web » a échoué sur une réponse vide du modèle au
bout de 22 minutes, sans nouvel essai ; un cycle a consommé près de 3
millions de jetons (« ~11,80 € » estimés par le taux fixe de la policy) ;
le plafond du jour ne s'appliquait qu'entre deux tâches, et la file
annonçait comme « prochaine » une tâche LLM qui attendait le lendemain.
Décidé, pour toutes les invocations, sans bricolage :
1. Les appels au modèle : une erreur passagère est réessayée deux fois ;
   180 secondes pour répondre ; plusieurs outils par tour ; un message
   demande la réponse finale quand les outils sont épuisés ; une réponse
   vide garde l'explication d'OpenRouter.
2. Chaque appel est noté avec son coût réel (celui qu'OpenRouter facture),
   converti en euros par la policy (`budget.eur_per_usd`) ; c'est ce coût
   qui compte dans le plafond du jour. Un appel sans coût connu ne compte pas
   dans le plafond : ses jetons sont comptés à part et signalés, jamais
   estimés.
   Corrigé le 1er octobre 2026 (Q74) : ce point disait « estimé par ses
   jetons », ce que la PR #39 (dépense au coût réel) a retiré.
3. Le plafond est aussi vérifié pendant une tâche : atteint, le modèle doit
   répondre sans plus d'outil.
4. Moins de jetons renvoyés : « Explorer » 10 tours d'outils ; A et B 5
   tours, 10 pages lues en entier au plus (limite d'appels de l'outil),
   150 lignes par page (au lieu de 300, Q65).
5. Une valeur d'un objet déjà en base (tours, prompt, réglage) ne change
   que par la section `changes` de `pipeline.yaml` : une fois, et
   seulement si elle n'a pas été changée dans Mission Control. Un réglage
   nouveau s'ajoute tout seul à une invocation existante.
6. La file dit pourquoi une tâche attend (le plafond du jour).
7. Les 2,9 millions de jetons venaient d'un seul aperçu de page géant (une
   « ligne » sans longueur maximale : 126 000 jetons), renvoyé à chacun
   des ~20 appels suivants. Corrigé pour tout Serge : une ligne fait au
   plus 300 caractères ; un résultat d'outil est coupé au-delà d'une
   taille réglée dans la policy (20 000 caractères) ; un résultat n'est
   jamais envoyé en double ; une redemande de format se fait sans outil.

### Q67 — Abandonner un cycle arrête sa chaîne (validé par Clem, 29 septembre 2026)
Constat : après un abandon, la tâche « Trier les pages » de l'ancien cycle
est partie (elle attendait le plafond du jour) et a lancé « Formuler des
business A » pour l'ancien cycle, avant l'« Explorer » du nouveau.
Décidé : abandonner un cycle annule ses tâches en attente, par une règle
réglée sur la table (`task_cancel_rules` : un cycle `ABANDONED` annule les
tâches dont le paramètre `cycle_id` est le sien) ; la chaîne s'arrête
après la tâche en cours. La fiche d'une tâche en attente a un bouton
« Annuler la tâche ». La question du bouton et le rôle de l'invocation sont
mis à jour sur l'instance existante par la section `changes`.

### Q68 — Tout réglage discutable se change dans Mission Control (validé par Clem, 1er octobre 2026)
Règle posée par Clem : **toute grandeur discutable, qui peut un jour
changer, se règle depuis Mission Control.** Elle ne reste dans le code que
si elle n'a rien de discutable : un port, la taille d'une trame audio, la
sécurité de Mission Control (durée d'une session, essais de connexion),
le format d'un message Discord.

Constats (inventaire du 1er octobre 2026, sur main) :
- 52 des 84 réglages de la policy ne sont lus par aucun programme en
  marche : leur code est dans `pas_encore_branche/` ou a disparu. Mission
  Control les affiche pourtant. Exemples : « plafond du mois, au-delà plus
  rien ne part » (rien ne le vérifie), « tours d'outils max » (le vrai
  réglage est sur chaque invocation), la relève de la boîte mail, le
  barème de prospection.
- Des chiffres en double : le code garde sa valeur pendant que la policy
  en affiche une autre (nouveaux essais d'une réponse invalide, leçon
  retirée après 3 démentis, plafonds de SMS ; pour la voix, 3 minutes
  d'appel dans le code contre 10 dans la policy).
- Des chiffres discutables écrits dans le code, sans réglage : attente
  d'une réponse du modèle (180 s), pauses avant de réessayer (3 s puis
  10 s), température (0,3, contraire à Q62), lecture du web (300
  caractères par ligne, 2 Mo et 15 s par page, 8 s et 10 résultats par
  recherche, 20 s et 50 articles par flux), valeurs par défaut des outils
  (5 résultats, 20 articles, 50 lignes vues), filtres de la
  recommandation de modèle (128 000 jetons, un an, 75 % de jetons lus,
  100 000 jetons mesurés, 30 jours).
- Des textes envoyés au modèle écrits dans le code : « Tu ne peux plus
  appeler d'outils… », la consigne de format, le message d'une réponse
  invalide.
- Les titres, aides et bornes de la page Policy sont dans un fichier
  JavaScript de 757 lignes.

Décidé :
1. Les réglages que rien ne lit sont retirés de la policy, de sa
   vérification et de Mission Control. Le lot qui rebranche une capacité
   remet ses réglages.
2. Température : celle du fournisseur, comme le disait Q62. Le 0,3 est
   retiré ; le prompt fait le reste.
3. Le plafond du mois est branché : au-delà, Serge s'arrête, comme pour
   le plafond du jour.
4. Les réglages généraux passent dans une vraie table en base, avec pour
   chacun sa valeur, son titre, son aide et ses bornes. Mission Control
   les affiche sans catalogue écrit dans le code. C'est un gros chantier,
   accepté.
5. Les pages : **Pipeline** réunit tout ce qui touche au modèle (le modèle
   de chaque niveau et les filtres de la recommandation, les appels, les
   textes envoyés au modèle) ; **Policy** réunit les limites de Serge face
   au monde (argent, lecture du web, envois et canaux, horaires et pays,
   accord des gens, mémoire, encaissement), avec les réglages des
   invocations et les quotas des tables.
6. Pas de réglage en double : toute la policy est en base, avec une seule
   valeur, celle que lit le code ; seuls les hyperparamètres non
   discutables restent écrits dans le code. Un réglage qui ne sert à rien
   est supprimé, et recréé quand on code ce qui s'en sert. Les chiffres
   discutables écrits dans le code deviennent des réglages. Les textes
   envoyés au modèle passent en base, modifiables sur la page Pipeline.
   La voix attend le lot 8, qui la règle en base comme une invocation.
   Corrigé le 2 octobre 2026 (Q78) : ce point disait « Les chiffres en
   double sont branchés sur leur réglage », ce qui déformait la réponse de
   Clem.

Précisions de Clem (1er octobre 2026) :
7. Chaque réglage garde seulement sa valeur précédente (qui l'a changée,
   quand) : un bouton « Remettre la valeur précédente ». Pas d'historique
   complet.
8. « Proposer un changement » et « Candidats à l'auto » sont retirés de
   la page Policy, avec leurs réglages : rien ne s'en sert.
9. Le plafond du mois borne **ce que Serge nous coûte** : tous les appels
   à une IA, quelle qu'elle soit (modèles de texte, modèles vocaux des
   appels téléphoniques). Il ne compte pas les achats que Serge fait pour
   mener ses business : ils passent par son propre compte en banque.
   Aujourd'hui, seul le coût des modèles de texte est mesuré ; le lot 8
   ajoute celui de la voix au même compte.
10. Le chantier se livre en trois PR : A (retirer les réglages morts,
    brancher les doubles, température, plafond du mois), B (la table des
    réglages et la page Policy), C (les nouveaux réglages, les textes
    envoyés au modèle et la page Pipeline).
11. En faisant la PR A, le test « chaque réglage est lu » a trouvé 6
    réglages de plus que rien ne lisait, dans « Pays et appels » (jours et
    heures d'appel, jours de prospection, marge avant un rendez-vous, jours
    fériés, fuseau du pays) : l'inventaire comptait les réglages d'un pays
    pour un seul. En tout, 58 des 91 réglages n'étaient lus par rien. Ils
    sont retirés comme les autres ; le lot 8 les remet avec la voix.

### Q69 — Citer une décision, et signaler toute incohérence à un humain (validé par Julien, 1er octobre 2026)
Constat : les principes de ce fichier disaient « pas de renvois Q13 »
dans le TODO, alors que le TODO, les docs et les commentaires du code
citent des numéros (Q62, Q68…). Un lecteur qui arrive à froid ne sait pas
ce que veut dire « Q68 ». Julien a demandé si le style d'écriture était
écrit quelque part ; la réponse a fait apparaître cette contradiction.
Décidé :
1. On ne cite jamais une décision par son seul numéro : on écrit ce
   qu'elle dit, puis son numéro entre parenthèses (« Tout réglage
   discutable se change dans Mission Control (Q68) »). Cela précise la
   demande de Clem (« pas de renvois Q13 ») : ce sont les numéros nus
   qu'on évite. La règle est dans la charte (section 7) ; le TODO et les
   docs de l'étape 1 sont corrigés.
2. Il ne doit y avoir d'incohérence nulle part. Quand on en trouve une
   (deux textes qui se contredisent, une doc et le code, deux décisions),
   on ne tranche pas soi-même : on la signale à un humain, qui tranche.
   Ensuite tous les textes concernés sont corrigés dans le même
   changement. La règle est dans la charte (section 7).
Arguments de Julien : il préfère qu'il n'y ait pas d'incohérence nulle
part ; quand il y en a, c'est à un humain de dire laquelle fait foi.

### Q70 — Les anciennes réponses restent, et se corrigent quand elles deviennent fausses (validé par Julien, 1er octobre 2026)
Constat : en relisant le fichier, deux entrées étaient restées dans le
désordre (Q55 après Q59, Q63 avant Q62), et la règle d'ajout écrite en
début de fichier disait « on ne réécrit pas l'ancienne » réponse. Julien a
répondu à la question de savoir quoi faire du plan de travail et des
réponses anciennes.
Décidé :
1. Les entrées sont dans l'ordre des numéros. Q55 et Q62 sont remises à
   leur place.
2. On ne retire pas une question et sa réponse parce que le travail
   qu'elles décrivent est déjà fait : elles gardent le « pourquoi ».
3. Si une réponse n'est plus en accord avec le code actuel, ou si le code
   ou une réponse plus récente la contredit, l'ancienne réponse est
   corrigée proprement, dans son entrée d'origine. Elle ne reste pas fausse
   avec un renvoi vers la nouvelle. Cela remplace la règle d'ajout écrite
   en début de fichier.
Arguments de Julien : l'historique de ce qu'on a demandé garde son intérêt
même quand le travail est fait ; ce qui ne doit pas rester, c'est une
réponse devenue fausse.

### Q71 — La réponse la plus récente a raison, seulement là où elle contredit (validé par Julien, 1er octobre 2026)
Constat : en relisant le plan de travail, Q49 (l'ordre des lots 6 à 12) et
Q55 (« nouvel ordre des lots ») ne disaient plus la même chose. Il fallait
savoir laquelle fait foi.
Décidé :
1. Les réponses ne s'ajoutent pas simplement les unes aux autres : elles
   fonctionnent comme un « upsert » de base de données. Une réponse plus
   récente (le numéro le plus grand) a raison sur toutes les précédentes,
   mais seulement sur les points où elle les contredit. Si elle ne
   contredit rien, elle ajoute de l'information et les précédentes gardent
   leur contenu.
2. Quand deux réponses se contredisent, on corrige donc soi-même l'ancienne,
   dans son entrée d'origine (Q70), sans demander. Quand c'est le code ou un
   autre texte qui contredit une réponse, on demande toujours à un humain.
3. Appliqué tout de suite : Q49 est corrigée d'après Q55 (le lot 6 devient
   « le runner et le pipeline en base », un lot 13 s'ajoute). Q68 ne
   corrige pas Q55 : elle ajoute le chantier « avant le lot 8 » sans
   contredire l'ordre des lots. Le TODO dit « lot 11 : étapes 3, 4, 6, 7 et
   8 », comme Q55.
Arguments de Julien : sémantiquement, la dernière question a raison sur
celles d'avant, et elle ne retire leur contenu que si elle le contredit.

### Q72 — Supprimer les documents de reprise et de contexte une fois finis, et tenir le TODO selon ses règles (validé par Julien, 1er octobre 2026)
Constat : `docs/REPRISE_LOT6.md` annonçait qu'il serait supprimé à la fin du
lot 6, qui est fait, et le TODO y renvoyait encore.
`docs/CONTEXTE_2026-09-27.md` résumait la revue au 27 septembre : il s'arrête
au lot 6 et répète le README, la charte et le TODO.
Décidé :
1. Les deux fichiers sont supprimés. Leurs commandes de vérification et
   leurs règles de travail sont dans `docs/DEV_TOOLING.md` et la charte ;
   l'historique git garde le reste.
2. Le TODO ne renvoie plus à ces documents, et il suit sa propre règle :
   une tâche finie est retirée. Les lots 6 et 7, et leurs tâches faites, ne
   sont plus dans le TODO. Ce qui restait à faire dedans y est gardé (les
   réglages retirés que chaque lot remet).
Arguments de Julien : si le lot est terminé, le TODO n'a plus besoin de
renvoyer à son document ; le contexte daté « ne sert plus à rien ».

### Q73 — Contacts : la décision la plus récente est une fiche par personne dans un business (validé par Julien, 1er octobre 2026)
Constat : Q17 disait « une ligne par personne », alors que le code et
`docs/DB.md` (choix fait au lot 5) disent « une fiche par personne dans un
business ».
Décidé : le choix le plus récent fait foi, donc Q17 est obsolète sur ce
point. Une même personne qui répond à deux business a deux fiches. Q17 est
corrigée dans son entrée d'origine.
Arguments de Julien : c'est la décision la plus récente.

### Q74 — Corriger sans demander ce qui est explicitement périmé (validé par Julien, 1er octobre 2026)
Constat : après Q71, il restait dans les anciennes réponses des détails
devenus faux : une phase « finir les questions sur les étapes 2 à 8 » déjà
faite, un « à corriger » déjà corrigé, « valeurs dans la policy » alors que
Q52 les règle par canal, un « jamais d'UPDATE » que Q66 assouplit.
Décidé :
1. Si une réponse contient un détail explicitement périmé (un numéro
   d'étape ou de lot, un « à faire » déjà fait, un renvoi à ce qui n'existe
   plus), on le corrige soi-même, sans demander.
2. On corrige aussi sans demander la cohérence générale, tant que cela ne
   change pas le sens fonctionnel. Dès que le sens fonctionnel change, on
   demande à un humain.
3. Chaque correction est datée dans l'entrée (« Corrigé le … (Qnn) »).
4. Appliqué tout de suite, à la relecture des 73 entrées. Corrigées : Q3 (la section
   `changes` de Q66), Q9 (Dédoublonner et Refuser sont des règles d'écriture,
   Q56 ; Ouvrir et Rattacher s'ajoutent, Q65), Q14 bis (« à reconfirmer »,
   confirmé par Q65), Q25 (réintégration faite), Q28 (forme du TODO, demande
   de Clem), Q38 (délais par canal, Q52 ; bugs corrigés au lot 2), Q51 (le
   runner est fait), Q54 (conception terminée ; éditeur au lot 13), Q65
   (150 lignes par page, Q66), Q66 (plus d'estimation du coût, PR #39), les
   notes de discussion de Q4 et l'en-tête du fichier. Les mots que la charte écarte
   (« jonction », « hôte », « contrat ») sont remplacés dans Q4 et Q5.
Arguments de Julien : un détail comme « étape X à X » ou « lot X à X à
faire » qui est périmé n'a pas besoin de lui ; il faut le corriger.

### Q75 — Contacts (désabonnement, regroupement), branche de travail et REPRISE_LOT7 (validé par Julien, 1er octobre 2026)
Constat : en corrigeant Q17 d'après Q73, quatre points restaient à trancher.
Q17 disait le désabonnement « global à la personne », alors que le code ne
marque que la fiche du business. Q17 interdisait de regrouper sur un
profil de réseau, alors que le code regroupe sur une même adresse sur le
même canal. Q64 disait « on travaille toujours sur `Clem` », alors que
`docs/DEV_TOOLING.md` dit « une idée = une branche + une PR ».
`docs/REPRISE_LOT7.md` était dans le même cas que celui du lot 6.
Décidé :
1. `docs/REPRISE_LOT7.md` est supprimé.
2. Une personne désabonnée n'est plus contactée par aucun business, sur
   aucun canal, et un ticket prévient Julien et Clem (Q79).
   Corrigé le 7 octobre 2026 (Q79) : ce point disait « Une personne
   désabonnée du business A peut encore être contactée par le business B :
   le désabonnement est propre à la fiche. »
3. Quand le code est plus récent qu'une réponse, on suit le code. Ici le
   code (27 septembre) est plus récent que Q17 (26 septembre) : le
   regroupement de Q17 est corrigé d'après lui.
4. Q64, point 5, a tort : la bonne règle est celle de `docs/DEV_TOOLING.md`.
   Q64 est corrigée.
   Corrigé le 1er octobre 2026 (Q76) : cette entrée disait « une idée = une
   branche = une PR ». C'est l'idéal ; en général, c'est une session de
   travail = une branche = une PR, et on reste souple. Julien en parle à
   Clem ; si sa réponse change cela, elle sera notée.
Arguments de Julien : sur le désabonnement, une personne qui quitte un
business n'a pas quitté les autres. Sur la branche, c'est le
fonctionnement de l'équipe, et `docs/DEV_TOOLING.md` est la meilleure règle.

### Q76 — Abonnements Stripe : l'identifiant du business est lu sur le prix ; une session de travail = une branche = une PR (validé par Julien, 1er octobre 2026)
Constat : au lot 5, le code rattache chaque abonnement Stripe à son
business (`serge/collect/abonnements.py`). Il lit l'identifiant du business
dans `metadata.venture_id`, sur l'abonnement, son prix ou son plan, et pas
sur le produit. Ce choix n'avait jamais été validé. Il reste à faire côté
Serge : écrire cet identifiant sur le prix quand il crée le produit (étape
5, lot 10). Julien a aussi précisé la règle de branche posée en Q75.
Décidé :
1. L'identifiant du business est lu sur le prix (ou l'abonnement, ou le
   plan), pas sur le produit. Sans identifiant, ou avec un business
   inconnu, l'abonnement est gardé sans business et une note est écrite au
   journal. Il n'est jamais perdu ni bloqué, et un rattachement déjà fait
   n'est jamais remplacé. À l'étape 5, Serge inscrit l'identifiant sur le
   prix qu'il crée.
2. La règle de branche : en général, une session de travail = une branche =
   une PR, de préférence sur une seule idée. On reste souple. Q64, Q75 et
   `docs/DEV_TOOLING.md` sont corrigés en ce sens.
Arguments : c'était la recommandation de Claude, suivie par Julien. Stripe
envoie le prix dans ses événements, mais pas le produit : lire le produit
demanderait un appel de plus à Stripe à chaque événement. Le choix est sans
risque : le pire cas est un abonnement sans business, visible au journal.
Julien, sur la règle de branche : l'idéal est une idée par PR, mais en
pratique c'est une session de travail ; on garde une cohérence et on reste
souple.

### Q77 — La branche de travail : une session = une branche = une PR, et un humain valide chaque fusion (validé par Clem, 2 octobre 2026 ; précisé par Julien et Clem, 28 novembre 2026)
Constat : Clem avait demandé de toujours travailler sur la branche `Clem`
et de lui demander avant chaque fusion dans `main`. Julien a corrigé Q64
(point 5) : en général, une session de travail = une branche = une PR, de
préférence sur une seule idée, et on reste souple (Q75, Q76). Il a dit
qu'il en parlerait à Clem.
Décidé :
1. Clem suit la règle de Julien : une session de travail = une branche =
   une PR (`docs/DEV_TOOLING.md`). Exemple : les réglages généraux en base
   (la PR B de Q68) partent sur leur propre branche, `reglages-en-base`,
   avec leur propre PR.
2. Claude demande toujours à un humain, Julien ou Clem, avant de
   fusionner une PR dans `main` : chaque fusion redéploie Serge sur le
   serveur de Julien. C'était la proposition de Claude, et Clem l'a
   acceptée. Le 28 novembre 2026, Julien et Clem ont précisé que l'accord
   de l'un des deux suffit (l'entrée disait « Clem »).

### Q78 — Pas de réglage en double, et un réglage inutile est supprimé (validé par Clem, 2 octobre 2026)
Constat : Q68 (point 6) disait « les chiffres en double sont branchés sur
leur réglage », et l'inventaire y rangeait « une leçon est retirée après
3 démentis ». La PR A a retiré ce réglage au lieu de le brancher : aucun
programme en marche ne retire une leçon après des démentis.
Décidé :
1. Le retrait est validé. Un réglage qui ne sert à rien est supprimé ; on
   le recrée quand on code ce qui s'en sert.
2. Pas de réglage en double : toute la policy est en base, avec une seule
   valeur, celle que lit le code. Seuls les hyperparamètres non
   discutables restent écrits dans le code. Q68 (point 6) est corrigée
   en ce sens.
Arguments de Clem : c'était déjà le sens de sa réponse à Q68 (« mon propos
a été déformé », « normalement c'était clair »).

### Q79 — Lot 8 : les canaux de conversation, l'e-mail et la voix d'abord (validé par Clem, 7 octobre 2026)
Constat : avant de commencer le lot 8, Claude a posé des questions sur son
périmètre, l'e-mail, « Traiter une réponse », les délais, les relances, la
voix et le test.
Décidé :
1. **Une architecture des canaux qui accueille facilement un nouveau
   canal.** Les plus évidents sont la voix, l'e-mail et LinkedIn. LinkedIn
   et les autres sites (Instagram, Facebook…) demanderont une machine
   virtuelle pilotée par un LLM : ce sera plus tard (lot 12, « Web »).
   Le lot 8 se concentre sur l'e-mail et la voix, dont le code existe
   déjà en partie, et prépare le terrain pour les canaux à venir.
2. **Un message reçu réveille le pipeline** pour répondre au contact.
3. **Le découpage en PR** : (1) l'architecture des canaux, sans canal
   réel (tables, code, réveil du pipeline à la réception) ; (2) le canal
   e-mail, qui marche de bout en bout ; (3) le canal appel ; (4) une
   demi-fiche produit et des invocations temporaires (« Écrire le premier
   message », « Faire le premier appel ») pour que Clem teste tout depuis
   Mission Control.
4. **Le test** : Clem se fait pitcher un projet bidon par e-mail et par
   appel, répond, et appelle ou écrit lui-même ; Serge doit répondre tout
   seul et savoir qui il est. Ses coordonnées sont saisies dans Mission
   Control, jamais dans le dépôt (public).
5. **Les fiches produit** : pour les tests, des demi-fiches produit en
   base, sans les relier encore à la conception des produits (lot 10).
6. **Les canaux** : l'e-mail, puis l'agent vocal ; le SMS plus tard.
7. **Envoi automatique** : les réponses partent sans ticket. Les tickets
   qui font attendre (valider un brouillon, répondre à la place de Serge)
   viennent dans un lot à part, après le lot 8.
8. **La désinscription vaut partout** : une personne qui se désinscrit, par
   n'importe quel business, n'est plus contactée sur aucun canal ni pour
   aucun business. Un ticket prévient Julien et Clem, pour qu'ils voient ce
   qui se passe et débloquent un cas rare. Serge ne lui répond rien.
   Q17 et Q75 sont corrigées.
9. **Les réactions d'un message reçu** : intéressé, question, objection,
   rendez-vous, refus, désinscription, absence, hors sujet. Rendez-vous :
   Serge confirme et prévoit un appel. Refus : il remercie, puis plus rien
   pour ce business. Désinscription : silence. Absence (réponse
   automatique) et hors sujet : pas de réponse ; après une absence, la
   relance continue.
10. **Délai de réponse** : entre 5 et 20 minutes, à toute heure et tous les
    jours, réglable dans Mission Control, et 0 possible pour les tests.
    Q38 et Q52 sont corrigées.
11. **Les relances, quel que soit le canal**, réglées en base : la
    première 3 jours après le premier message, la seconde 7 jours après la
    première, deux au plus ; une réponse les arrête ; les délais se règlent
    en minutes pour les tests. Une relance garde le canal du premier
    message (changer de canal va dans la boîte à idées du TODO).
12. **Ne jamais agir deux fois** : chaque canal a sa fonction qui confirme
    un envoi (l'e-mail est cherché dans les messages envoyés ; l'appel a
    son journal : joint ou non, durée). On fait confiance à ces
    vérifications : pas de bouton dans Mission Control.
13. **L'appel de test** : le bouton d'essai enregistre l'accord de Clem
    pour son numéro ; un appel de test vers un numéro qui a donné son
    accord peut partir à toute heure ; un appel de prospection reste dans
    les heures légales.
14. **Se désinscrire par e-mail** : chaque e-mail finit par une phrase du
    type « Répondez STOP pour ne plus être contacté », réglable dans les
    textes de la page Pipeline ; cette réponse est une désinscription.
15. **Un message d'un inconnu** (aucun contact connu, aucun de nos fils)
    n'est pas traité : il apparaît dans Mission Control, dans les messages
    non rattachés (Q37, gardée).
16. **Une boîte à idées** dans le TODO, pour les fonctions marginales à
    faire une fois tout le reste fini.
Arguments de Clem : Serge est une IA qui travaille 24 heures sur 24, il ne
faut pas l'imiter avec des heures ouvrées ; une personne qui ne veut plus
être contactée par Serge ne le veut plus pour aucun business ; un canal par
machine virtuelle ouvrira n'importe quel site, mais plus tard ; l'e-mail et
la voix existent déjà en partie dans le code.

### Q80 — Le délai de réponse est une policy par canal, pas un réglage d'invocation (validé par Clem, 7 octobre 2026)
Constat : en relisant la PR 1 du lot 8, Clem a demandé si les réglages des
relances et le délai de réponse étaient bien des réglages d'invocation
affichés sur la page Policy.
Décidé :
1. **Un réglage d'invocation marqué « policy » en base s'affiche tout seul
   sur la page Policy.** C'est le cas des relances : 3 jours avant la
   première, 7 jours entre deux, deux au plus, réglages de l'invocation
   « Préparer les relances ».
2. **Le délai de réponse n'est qu'une policy, et elle dépend du canal**
   (famille « Canaux » de la page Policy). Exemple : l'e-mail répond entre
   5 et 20 minutes ; l'appel aura ses propres valeurs. Ce n'est pas un
   réglage d'invocation : c'est le temps qu'on attend avant de lancer
   l'envoi d'une réponse. Chaque canal branché reçoit ses deux réglages de
   délai dans la PR qui le branche.
Argument de Clem : le délai dépend du canal, et il ne règle pas ce que fait
une invocation mais le moment où on la lance.

### Q81 — Effacer les contacts des anciens essais quand l'e-mail se branche (demandé par Clem, 7 octobre 2026)
Constat : une fois le canal e-mail branché (lot 8, PR 2), Serge relève sa
boîte toutes les 2 minutes et répond tout seul à un message dont
l'expéditeur est un contact en base. Les tables des contacts ne changent
pas avec le lot 8 : une base existante garde ses contacts d'anciens essais.
Décidé :
1. **Les contacts et leurs adresses sont effacés une seule fois**, au
   déploiement de la PR 2, par la migration v36. Une migration ne tourne
   qu'une fois par base : les contacts créés ensuite ne sont jamais
   touchés.
2. **La liste de blocage et les accords sont gardés** : une personne qui
   s'est désinscrite le reste. L'historique (envois, messages reçus,
   journal) est gardé, et le journal note combien de contacts ont été
   effacés.

### Q82 — Les étapes où Serge n'écrit plus à un contact sont en base (validé par Clem, 7 octobre 2026)
Constat : la liste des étapes « finales » d'un contact (refus, client,
injoignable, désinscrit, bloqué, fiche invalide), où Serge n'envoie plus
ni premier message ni relance, était écrite dans le code. Claude l'a
signalée comme discutable.
Décidé : **cette liste se règle sur la page Policy** (famille
« Contacts », « Étapes où Serge n'écrit plus de lui-même »). Serge répond
encore à un contact à l'une de ces étapes s'il écrit ; une personne
désinscrite n'a jamais de réponse (Q79). Plus généralement, tout ce qui
reste en dur et qui est discutable passe en base ; le reste du lot 8 est
validé tel quel.
Argument de Clem : l'étape de chaque contact est déjà une valeur en base ;
la liste des étapes qui arrêtent Serge doit l'être aussi.

### Q83 — Lot 8, canal appel : la suite d'un appel et les heures légales (validé par Clem, 8 octobre 2026)
Constat : avant la PR 3 du lot 8 (le canal appel), Claude a demandé ce que
fait Serge après un appel, et quand un appel tombe hors des heures légales.
Décidé :
1. **La suite d'un appel** : « Traiter une réponse » lit la transcription.
   Si une suite est utile, elle part par e-mail si Serge a l'adresse
   e-mail du contact ; s'il n'a que son numéro, Serge rappelle, mais
   seulement une personne qui a demandé à être rappelée (Q133).
2. **L'agent vocal demande l'adresse e-mail** dès qu'un document doit être
   envoyé, et la note sur la fiche du contact.
3. **Un appel hors des heures légales attend le prochain créneau légal**
   (lundi au vendredi, 10 h – 13 h et 14 h – 20 h, jours fériés exclus),
   comme un e-mail attend le lendemain quand le plafond du jour est
   atteint. Il n'est pas refusé.

### Q84 — Lot 9 : la grille de points (validé par Clem, 9 octobre 2026)
Constat : avant le lot 9, Claude a demandé comment compter les points d'un
business. Les réactions existent depuis le lot 8 : « Traiter une réponse »
classe chaque e-mail reçu et chaque appel transcrit parmi huit réactions
(intéressé, question, objection, rendez-vous, refus, désinscription,
absence, hors sujet). Le coût d'un business n'était pas mesuré : le coût
des modèles est noté sans sa tâche, et les minutes d'appel ne sont notées
nulle part.
Décidé :
1. **Un prospect compte une fois, pour sa meilleure réaction** dans un
   business : on mesure jusqu'où chacun est allé. Un prospect qui écrit
   cinq fois ne gonfle pas le total. Précise Q16 (« chaque signal rapporte
   des points »).
2. **Le barème porte sur ces réactions, par canal**, de 0 à 10 points,
   modifiable dans Mission Control. Barème de départ, le même pour
   l'e-mail et l'appel : rendez-vous 10, intéressé 8, question 4,
   objection 3, refus 1, absence 0, hors sujet 0, désinscription 0. Les
   points sont recalculés avec le barème du moment : le changer recompte
   tous les business de la même façon.
3. **« Dépensé », pour les points par euro** : le coût réel des modèles
   des tâches du business, plus ses minutes d'appel au prix réglé sur la
   page Policy. Les achats (publicité, domaines) s'ajouteront quand ils
   existeront.
4. **Pas de suivi des ouvertures ni des clics des e-mails** : seules les
   réponses comptent. Remplace, pour l'e-mail, les signaux « a vu » et
   « a cliqué » de Q16.
5. **Pas de réaction « veut acheter »** : rendez-vous et intéressé
   couvrent l'intention d'achat ; l'argent encaissé reste un chiffre à
   part (Q16 bis, Q42).

### Q85 — Lot 8 bis : Julien dans la conversation (validé par Clem, 9 octobre 2026)
Constat : pendant le lot 9, Clem a voulu discuter du lot 8 bis, où un envoi
attend la réponse d'un humain. Les tickets existent (cycle de vie,
expiration et décision par défaut, réponse dans Mission Control ou sur
Discord), mais rien ne fait attendre un envoi ni ne relance la conversation
quand un ticket est tranché. Les types de tickets sont dans un fichier
(`config/ticket-types.yaml`), pas en base.
Décidé :
1. **Un ticket « Besoin de Julien » sans réponse** : à l'expiration (délai
   réglable dans Mission Control), Serge envoie une réponse d'attente
   prudente, sans s'engager (« je vérifie et je reviens vers vous ») ; le
   ticket reste ouvert. Le prospect n'est jamais laissé sans nouvelles.
2. **Valider les brouillons avant l'envoi** : un interrupteur par business,
   éteint par défaut. Allumé (business sensible, premiers jours), chaque
   brouillon ouvre un ticket.
3. **« Réécrire avec mes consignes »** : le nouveau brouillon revient dans
   le même ticket pour un dernier clic ; rien ne part sans avoir été vu.
4. **Les types de tickets passent en base** dans ce lot (boutons, délai,
   décision par défaut), réglables dans Mission Control.
5. **Les administrateurs Discord de Serge sont en base**, et on en ajoute
   depuis Mission Control. Chaque ticket est envoyé à tous les
   administrateurs, pour l'instant en message privé (remplacé par Q88 :
   un fil par ticket dans le forum « tickets », qui les mentionne).
6. **La première réponse ferme le ticket pour tous** : dès qu'un
   administrateur répond, le ticket est fermé instantanément chez tous les
   autres, et une ou plusieurs invocations sont réveillées pour réagir à
   la réponse.

### Q86 — Lot 8 bis : les tickets en message privé à tous les administrateurs (validé par Clem, 9 octobre 2026)
Constat : aujourd'hui, le bot Discord ne connaît qu'un administrateur
(Julien, dans le fichier d'instance), recopie les tickets dans un salon
forum (plus un salon des urgences et un salon du résumé), et seul Julien
peut répondre. Clem veut des administrateurs en base, qui reçoivent
chaque ticket en message privé (Q85, points 5 et 6).
Décidé :
1. **Un administrateur s'ajoute par son identifiant Discord**, collé dans
   Mission Control (mode développeur de Discord, « Copier l'identifiant »).
   Julien y entre d'office avec son identifiant actuel.
2. **Un texte s'écrit dans une fenêtre de saisie** : les boutons qui
   demandent du texte (« Ma réponse telle quelle », « Mes consignes »)
   ouvrent une fenêtre Discord, rattachée au ticket.
3. **Les messages privés remplacent les salons** : le forum, le salon des
   urgences et le salon du résumé ne reçoivent plus rien, et leur code est
   retiré. (Remplacé par Q88 : les tickets reviennent dans le forum
   « tickets », un fil par ticket ; plus de message privé.)
4. **La nuit, un ticket part tout de suite, avec notification** : aucune
   heure calme pour les messages privés (avec Q88, la notification vient
   de la mention des administrateurs).

### Q87 — L'essai peut naître en mode « Valider chaque brouillon » (validé par Clem, 12 octobre 2026)
Constat : Clem allume « Valider chaque brouillon » sur la fiche du
business d'essai, puis clique « Lancer un essai ». Le bouton efface le
business d'essai et en crée un neuf, interrupteur éteint : le premier
e-mail part sans passer par Discord. On lui a proposé un contournement
(allumer l'interrupteur après le lancement) ou une correction.
Décidé : **pas de contournement, on corrige.** Le formulaire « Lancer un
essai » a une case « Valider chaque brouillon ». Cochée, le business
d'essai naît en mode validation : le premier e-mail et le premier appel
attendent un administrateur sur Discord, comme chaque brouillon après.

### Q88 — Les tickets dans le forum « tickets » du serveur, plus en message privé (demandé par Julien, validé par Clem, 13 octobre 2026)
Constat : depuis Q86, chaque ticket part en message privé à chaque
administrateur. Julien préfère les voir sur le serveur de Serge, dans le
salon forum « tickets ».
Décidé :
1. **Un fil par ticket dans le forum « tickets »** : le premier message
   est la carte du ticket, avec ses boutons. Une fois le ticket tranché,
   la carte dit qui l'a tranché, les boutons sont morts et le fil est
   archivé. Plus de message privé.
2. **Chaque ticket mentionne les administrateurs en base** : ils reçoivent
   une notification, à toute heure, comme avec les messages privés.
3. **Seuls les administrateurs en base peuvent trancher** ; un autre
   membre du serveur reçoit un refus.
4. **Le forum se règle dans Mission Control** (page Décisions, par son
   identifiant), en base. Tant qu'il est vide, les tickets restent dans
   Mission Control ; seuls les tickets ouverts après le réglage ont un
   fil.

### Q89 — Toute erreur d'une interface qu'on ne contrôle pas remonte jusqu'à Mission Control (décidé par Clem, 13 octobre 2026)
Constat : un clic Discord échouait (« L'application n'a pas répondu à
temps ») sans qu'on puisse savoir pourquoi : le bot ne notait rien, et ni
Clem ni l'agent n'ont accès à la machine ni au portail Discord.
Décidé :
1. **Toute erreur d'une interface externe est notée au journal du
   service, avec la raison donnée en face**, et ce journal se lit dans
   Mission Control. Rien n'est avalé en silence. Clem : « tu devrais
   toujours te faire remonter les erreurs, surtout avec les interfaces que
   tu ne contrôles pas ».
2. **La règle entre dans la charte** (partie 2). Clem a autorisé l'agent à
   l'y écrire, cette fois, alors que la charte réserve ses changements à
   Julien : Julien la relira dans la PR.

### Q90 — Le bot vide lui-même l'« Interactions Endpoint URL » de son application (validé par Clem, 13 octobre 2026)
Constat : le bot est connecté à Discord, ouvre les fils et mentionne les
administrateurs, mais aucun clic ne lui arrive (aucune ligne « clic reçu »
dans son journal) et Discord affiche « L'application n'a pas répondu à
temps ». La cause la plus probable : le champ « Interactions Endpoint URL »
de l'application est rempli ; Discord envoie alors les clics à cette
adresse au lieu de la gateway. Seul Julien a accès au portail.
Décidé : **au démarrage, le bot lit ce champ avec son token ; s'il est
rempli, il le vide** et note au journal l'ancienne valeur (Julien peut la
remettre dans le portail). Vide, il ne touche à rien.

### Q91 — Lot 10 : construire des produits web, les essayer comme un humain, puis les faire essayer par un humain (validé par Clem, 13 octobre 2026)
Constat : avant le lot 10 (étapes 2 et 5), Clem a demandé comment donner
aux invocations de quoi coder un produit, le lancer, regarder son
interface et cliquer dedans, sans réinventer ce qui existe. Claude a
résumé les décisions déjà prises (Q34, Q35, Q39 à Q41, Q43, Q76), comparé
les outils libres (bacs à sable en conteneur, agents de code comme
OpenHands ou OpenCode, Playwright MCP) et posé ses questions. Le détail
est dans [`LOT10_CONCEPTION.md`](LOT10_CONCEPTION.md).
Décidé :
1. **Seulement des produits web au lot 10.** Les logiciels (application
   de bureau, extension de navigateur, bot) passent à un nouveau lot 14.
2. **Une seule façon de gagner de l'argent : l'accès payant.** Le client
   paie pour avoir un compte et utiliser le service. Pas de service gratuit
   financé par la publicité. Le constructeur code lui-même le blocage de
   l'accès : on lui fait confiance. Le POC reste gratuit pour les
   prospects : il mesure l'intérêt, et Stripe n'arrive qu'avec le produit
   fini.
3. **Les invocations restent dans l'interpréteur de Serge**, décrites en
   base comme les autres. Pas d'agent tout fait qui tournerait dans le
   conteneur avec sa propre boucle. On ajoute des capacités générales :
   créer un conteneur, y lancer des commandes, y lire et y écrire des
   fichiers, publier un produit en staging et en prod. L'interpréteur
   apprend à envoyer des images au modèle, à tenir de longues sessions et
   à ne renvoyer que les dernières captures d'écran.
4. **Aucune façon de coder imposée** : le constructeur choisit ses langages
   et ses outils. Seule règle, pour que Serge sache démarrer le produit :
   le dossier du produit contient un `Dockerfile`.
5. **Les produits sont hébergés à part** : leurs propres conteneurs et
   leurs propres données, sans accès à `serge.db`, à Mission Control ni
   aux secrets de Serge.
6. **Une interface web complète pour les invocations, construite dès ce
   lot** : lire une page comme un lecteur d'écran, cliquer, taper,
   choisir, faire défiler, prendre une capture, passer en taille ordinateur
   ou mobile, lire les erreurs de la page. Le lot 12 la réutilisera pour
   créer des comptes.
7. **Le relecteur se comporte en humain** : il ne voit pas le code, suit
   les scénarios d'un prospect ordinaire, clique comme tout le monde et
   garde ses captures comme preuves. Trois passages au plus (Q41).
8. **Un quatrième niveau de modèle, « code »**, pour le constructeur et le
   relecteur : le modèle le plus intelligent accessible, à un prix
   raisonnable, qui lit les images. Au 13 octobre 2026, c'est
   `anthropic/claude-opus-5.5` (note 57,6 ; 4 $ par million de jetons lus
   et 20 $ par million écrits), au-dessus de `anthropic/claude-sonnet-5.5`
   (note 56,0), recommandé au niveau intelligent.
9. **Deux tickets de test**, avec un lien qu'on ouvre depuis n'importe
   où : entre la construction du POC et la prospection légère, puis entre
   la construction du produit fini et la prospection lourde. Ils
   n'expirent jamais : rien ne part vers des prospects sans qu'un humain
   ait essayé le produit. Boutons : « Valider », « À corriger » (les
   consignes repartent au constructeur), « Arrêter le business ».
   Corrigé le 28 novembre 2026 (Q119) : la correction d'un produit déjà
   en vente part en ligne sans cet essai, dès que le relecteur la juge
   bonne ; une première mise en vente et une évolution le gardent.
10. **Staging et prod séparés**, tous deux sur le VPS, ouverts à tous sans
    mot de passe, le staging invisible des moteurs de recherche. Adresses :
    `staging-<business>.<domaine de Serge>` pour le staging,
    `<business>.<domaine de Serge>` pour la prod d'un POC, le domaine
    acheté pour le produit fini (Q39). Une version validée en staging
    passe telle quelle en prod.
11. **Pas de budget par construction** : tout compte dans le plafond du
    jour, comme les autres appels au modèle. Une construction qui
    l'atteint s'arrête et reprend le lendemain.
12. **Un seul chantier à la fois sur le VPS.** Le VPS a 4 processeurs,
    15 Go de mémoire et 155 Go de disque libre (relevé par Clem le 13
    octobre 2026) ; les valeurs de départ d'un chantier (2 processeurs,
    4 Go de mémoire, 20 Go de disque) y tiennent, et se règlent dans
    Mission Control.
13. **Le bac à sable et « Appeler une API » passent du lot 12 au lot 10.**
    Au lot 10, seuls Stripe et un bureau d'enregistrement de domaines sont
    décrits en base. Un outil « Créer un prix
    Stripe » inscrit l'identifiant du business sur le prix par un
    paramètre figé en base : le modèle ne peut pas l'oublier (Q76). Mission
    Control permet de supprimer de Stripe les produits d'un business, pour
    nettoyer après les essais.
14. **Serge est autonome avec sa carte.** Il fait lui-même le paiement test
    de 1 € (Q41), même si cela revient à donner sa carte à un LLM. Les
    tickets sont réservés aux achats importants et aux étapes importantes
    du pipeline.
15. **Les demandes des clients** : `customer_requests` reçoit son état
    (nouvelle, retenue, livrée dans la version N, refusée avec sa raison),
    et ces demandes sont données d'office aux invocations qui conçoivent et
    construisent le produit. Rien n'est recopié sur la fiche produit.
16. **Le domaine du produit fini** : Julien valide son nom dans le ticket du
    plan, avec le prix ; Serge l'achète ensuite seul, par l'API d'un bureau
    d'enregistrement, sur un compte créé une fois à l'installation.
17. **Le ticket du plan du produit fini n'expire jamais** : il fixe le prix
    définitif et le nom de domaine. Le plan d'un POC s'applique toujours
    après 48 heures sans réponse (Q34).
Arguments de Clem : un produit fini sera utilisé par des humains qui
cliquent et regardent l'écran, on ne peut pas se contenter d'une IA qui
écrit du code et dit « t'inquiète, ça marche ». Se limiter au web est un
peu limitant, mais acceptable pour commencer ; les logiciels viendront
plus tard. Le service gratuit financé par la publicité n'est pas l'esprit
du pipeline. Les invocations savent déjà recevoir des capacités : pas
besoin d'un service tiers pour coder un produit web. Ce seront de gros
modèles : on leur donne une machine et on les laisse coder comme ils
veulent ; ce qui est fixé, c'est le relecteur qui repasse plusieurs fois,
et l'essai par un humain avant de parler du produit à des prospects. Il
n'y a pas de notion de coût par projet pour l'instant. Pouvoir supprimer
les produits Stripe depuis Mission Control évite des galères pendant les
essais. La carte de Serge est faite pour être à sa disposition.

### Q92 — Lot 11 : de la prospection légère aux premières ventes (validé par Clem, 13 octobre 2026)
Constat : Clem a demandé d'imaginer, à partir des décisions passées, une
suite d'invocations cohérente qui mène un business de son POC en ligne
(fin de l'étape 2, lot 10) jusqu'à ses premières ventes en prospection
lourde, sans rien coder : les campagnes de prospection (leur début et
leur fin), des critères chiffrés pour garder ou non un business, le choix
du principal, la prospection lourde. L'étape 1 ne change pas. La vie d'un
produit qui a des clients (retours, nouvelles versions, livraisons,
impayés, maintenance) part dans un nouveau lot 15, tout à la fin. La
proposition est dans [`LOT12_CONCEPTION.md`](LOT12_CONCEPTION.md).
Décidé :
1. **Un test léger se termine au plus tôt** : quand toutes ses relances
   sont parties depuis 7 jours, ou à la durée de son plan (30 jours au
   plus).
2. **Un test sous les seuils est arrêté** (`KILLED`, avec une leçon) : il
   libère sa place et n'est pas comparé pour le choix du principal. Les
   seuils de départ (30 prospects contactés, 10 points) se règlent sur la
   page Policy.
   Corrigé le 13 octobre 2026 (Q93) : ce point disait « 80 % de la cible
   contactée » ; la cible ne se compte pas, les seuils sont en chiffres
   absolus.
3. **L'étape 1 repart toute seule** dès qu'une place de test se libère,
   dans le lot 11. Le bouton reste ; la coupure automatique d'un flux qui
   ne ramène que du bruit reste pour plus tard.
4. **Le rythme des relances est un réglage commun** à tous les business
   (page Policy), et non celui du plan de chaque business : Q37 est
   corrigée.
5. **Un nouveau lot 15, « Faire vivre les produits »**, tout à la fin,
   pour clarifier et imaginer le système complet d'entretien des produits
   qui existent.

### Q93 — Lot 11 : des chiffres absolus par canal, des contacts précis, et seulement la vente du produit fini (validé par Clem, 13 octobre 2026)
Constat : en relisant la conception du lot 11, Clem a précisé plusieurs
points.
Décidé :
1. **Tous les seuils et volumes sont des réglages en base**, comme
   d'habitude, et **le nombre de prospects se règle par canal**.
2. **Des chiffres absolus, jamais une part de la cible** : la cible d'un
   business ne se compte presque jamais. Exemple de Clem : « 200 prospects
   par semaine jusqu'à 1 000 ». Un test léger compte aussi en prospects
   contactés (30 au moins), pas en pourcentage.
3. **Jamais d'adresse générique** pour les invocations qui cherchent des
   contacts : un contact précis paie toujours, et beaucoup se trouvent en
   ligne.
4. **La prospection lourde, c'est seulement vendre en masse le produit
   tel qu'il sort du constructeur final.** Le point de la semaine et ce
   que fait chacune de ses décisions, le suivi et le raffinement pendant
   la vente, partent au lot 15. Le lot 15 imaginera aussi un service sur
   mesure : proposer aux clients d'ajouter des fonctionnalités à un
   produit existant, en rappelant le constructeur. Pas pour tout de suite.
5. **Un lot 10 bis pour les réponses automatiques** : une réponse
   automatique à un e-mail ne doit pas faire répondre Serge à l'infini ;
   il faut une porte de sortie, par exemple une décision « arrêter avec
   ce prospect », qui coupe la communication. Clem n'était plus sûr de ce
   qui existe déjà : « Traiter une réponse » classe une absence sans y
   répondre (Q79), mais rien n'arrête une conversation qui tourne en rond.

### Q94 — Un contact qui a refusé peut revenir (validé par Clem, 23 octobre 2026)
Constat : Clem avait refusé au téléphone, puis répondu par e-mail qu'il
était intéressé. Serge lui a bien répondu, mais son étape est restée
« Écarté ou refus » : aucun passage ne sortait de cette étape (passage de
`REJECTED` à `INTENT` refusé par le code d'écriture). Claude a demandé si
c'était voulu.
Décidé : **quelqu'un qui a refusé n'est plus démarché, mais il doit
pouvoir passer « intéressé » s'il revient.** « Refus » reste une étape où
Serge n'envoie plus de premier message ni de relance (page Policy) ; s'il
écrit, son étape suit sa réponse (engagé, intéressé, rendez-vous). Même
chose pour un contact qu'on croyait injoignable. Une étape ne redescend
jamais : une question après « intéressé » le laisse « intéressé ».

### Q95 — Un lot 11 pour les e-mails des produits ; les lots suivants prennent un cran (validé par Clem, 15 novembre 2026)
Constat : en parlant avec un agent, Clem a vu qu'un produit qui demande de
valider une inscription par e-mail ne peut pas être essayé : le relecteur
s'inscrit avec l'adresse de Serge, mais rien ne lit l'e-mail de
validation, et le produit lui-même n'a aucun moyen d'envoyer un e-mail.
Décidé : **un nouveau lot 11, « Les e-mails des produits », juste après le
lot 10.** Les lots suivants prennent un cran : « Jusqu'aux premières
ventes » devient le lot 12 (sa conception est dans
[`LOT12_CONCEPTION.md`](LOT12_CONCEPTION.md)), « Web » le lot 13,
« L'éditeur sans code » le lot 14, « Les logiciels » le lot 15 et « Faire
vivre les produits » le lot 16. Les décisions écrites avant celle-ci
gardent les numéros d'alors : y lire le lot 11 comme le lot 12, le 12
comme le 13, le 13 comme le 14, le 14 comme le 15 et le 15 comme le 16.
La charte (« un nouvel ordre avec un lot 13 ») parle de l'éditeur sans
code, devenu le lot 14 ; seul Julien peut la corriger. Le contenu du
lot 11 est dans [`TODO.md`](../TODO.md) ; ses choix (la boîte d'essai, le
service d'envoi) se feront avec Clem avant le code.

### Q96 — Lot 11 : les e-mails des produits, des tâches qui s'arrêtent, une construction moins chère (validé par Clem, 15 novembre 2026)
Constat : au premier essai du produit fini, la construction d'une
calculatrice a coûté 16,9 $ en 94 appels à Opus : le constructeur a écrit
le produit en 11 appels (1 $), puis l'a essayé lui-même dans le
navigateur, scénario par scénario, chaque clic renvoyant tout
l'historique ; 19 appels ont raté le cache (13,3 $). Le bouton rouge n'a
pas arrêté la tâche en cours. Le concepteur a demandé une adresse de
contact à Julien, puis a continué sans attendre ; le ticket du plan ne
montrait que la fin du plan, ni son prix ni son domaine.
Décidé :
1. **Le constructeur ne navigue plus** : il vérifie par des commandes.
   Seul le relecteur essaie le produit dans le navigateur, avec un niveau
   de modèle à lui, « web », moins cher que « code ». Le relecteur reçoit
   ce qu'il faut pour faire chaque scénario : sa boîte e-mail, et les
   outils Stripe du mode test pour finir un abonnement comme si le temps
   avait passé. On ne dit pas au concepteur que le relecteur n'a qu'un
   navigateur : on lui donne ce qui manque.
2. **Le cache** : un modèle d'Anthropic part d'abord chez Anthropic, et
   chaque appel note son fournisseur et ses jetons en cache.
3. **Un plafond de dépense par tâche** (page Policy) ; au-delà, elle
   échoue et un ticket prévient.
4. **Le bouton rouge arrête tout**, y compris la tâche en cours.
5. **Une demande gèle sa tâche** jusqu'à la réponse de Julien, sans
   limite de temps ; il répond par un texte libre, ou « Faire sans ».
6. **Des tickets lisibles** : un en-tête court (le nom, le domaine et le
   prix d'un plan ; ce qu'une demande veut, en une phrase), puis le
   texte entier, jamais coupé : la carte en montre le début, et « Voir en
   entier » poste tout dans le fil.
7. **Les e-mails des produits** : pas de Gmail dédié. En chantier et en
   staging, une boîte d'essai (Mailpit) garde tout, et Julien et Clem
   lisent ces e-mails dans Mission Control pour essayer eux-mêmes. En
   prod, Resend, gratuit pour un nombre d'inscrits limité ; le domaine
   d'envoi est toujours un sous-domaine de Serge, même pour un produit
   qui a son domaine. La boîte du relecteur est séparée de celle de
   Serge : la réception de Resend, une adresse par essai.
8. **L'adresse de contact d'un produit attend le lot 16** (Faire vivre
   les produits) : les e-mails des clients arriveront dans la boîte de
   Serge. D'ici là, aucun produit n'a d'adresse ni de formulaire de
   contact, et les prompts le disent.
   Corrigé le 28 novembre 2026 (Q119) : c'est fait pour les produits
   finis. Chaque produit reçoit son adresse de contact à sa publication
   (pas de formulaire) ; un POC n'en a toujours pas.
9. **L'éditeur des mentions légales est Julien Pesquet** : un humain
   répond de chaque produit, une IA ne peut rien porter légalement ; le
   service est tenu par Serge, un agent IA.

### Q97 — Le vrai Chrome pour payer, un humain au captcha, et Anthropic en direct pour les essais (validé par Clem, 16 novembre 2026)
Constat : le 16 novembre 2026, le paiement test de 1 € n'a pas pu payer :
sur la page de Stripe, le captcha ne se chargeait pas dans le navigateur
sans écran (Chromium « headless », que les pages reconnaissent), et
« Carte » restait impossible à choisir. Aucun paiement n'est parti.
Décidé :
1. **Un vrai Chrome** : un Chromium normal, sur un écran virtuel, dans son
   propre conteneur, inspiré de la console Chrome du VPS sans s'en servir
   ni y toucher. Il prend la forme d'outils qu'on donne ou non à une
   invocation (« Agir dans le vrai Chrome », « Lire la page du vrai
   Chrome », « Capture du vrai Chrome ») : on passe de l'un à l'autre en
   changeant ses outils. Pour l'instant, seul le paiement test l'a ; les
   autres gardent le navigateur sans écran.
2. **Un humain au captcha, en deux temps** (outil « Appeler un humain ») :
   une tâche ne dort pas en tenant un navigateur ouvert. Au captcha, elle
   s'arrête et un ticket demande si un humain est prêt ; « Je suis prêt »
   la fait repartir ; au même captcha, elle envoie le lien de l'écran et
   attend « C'est fait » 10 minutes (réglage), puis continue ; sans
   réponse, on revient au premier temps.
3. **L'écran se voit dans Mission Control, derrière sa connexion** : plus
   sûr qu'un lien ouvert à tous.
4. **On garde « taper un secret »** : le modèle ne voit jamais les numéros
   de la carte. Donner la carte dédiée de Serge au modèle qui paie reste
   permis si un jour il le faut.
5. **Appeler Anthropic directement, pour les essais** : la clé d'API liée
   à l'abonnement Claude Ultra donne 200 $ de crédit d'API. Un réglage oui
   ou non dans Mission Control envoie les modèles `anthropic/…` chez
   Anthropic au lieu d'OpenRouter ; la clé est posée sur le VPS par
   commande, jamais dans le dépôt ni dans une conversation.
6. **Le niveau « web » (les relecteurs, le paiement test) repasse à
   Sonnet**, avec ce crédit.
7. **Pas de Browserbase** : il est retiré de l'inventaire de l'instance.


Ce qui s'est passé ensuite, le même jour :
- la clé de l'abonnement vaut pour tous les workspaces du compte :
  Anthropic refuse un appel qui ne dit pas lequel sert. Un réglage
  « Anthropic, identifiant du workspace » l'envoie avec chaque appel ;
- le paiement test, relancé dans le vrai Chrome avec Sonnet appelé chez
  Anthropic, a payé 1 €, l'a vérifié dans Stripe et s'est remboursé, en
  12 appels et 0,08 $, sans captcha ni 3-D Secure. Le produit a ensuite
  été essayé à la main, inscription et paiement compris : le lot 11 est
  fini ;
- aucun captcha n'étant apparu, « Appeler un humain » n'a pas servi pour
  de vrai. Clem a demandé un essai du captcha seul sur la page Système :
  le bouton « Essayer le captcha avec un humain » ouvre une page d'essai
  dont seul un humain clique le bouton, envoie les deux tickets, puis
  rend le code que la page montre.

### Q98 — Lot 12 : une première version qu'on pourrait lancer, des canaux qui se branchent, des essais à part (validé par Clem, 16 novembre 2026)
Question : les trois points encore ouverts de la conception du lot 12, et
faut-il avancer le moteur de recherche du lot 13 pour trouver des
prospects ?
Décidé :
1. **Les chiffres de départ sont bons**, puisqu'ils se règlent dans
   Mission Control : 40 e-mails et 20 appels pour un test ; 200 e-mails et
   50 appels par semaine en prospection lourde, jusqu'à 1 000 et 250 ; un
   test retenu à partir de 30 prospects contactés et 10 points ; les
   intéressés du test prévenus les premiers quand le produit sort.
2. **Pas de lot 13 pour l'instant** : trouver des prospects se fait avec
   la recherche web d'aujourd'hui.
3. **Une première version entière** : le pipeline de A à Z, avec toutes
   ses invocations en base, par e-mail et par appel seulement. Elle doit
   pouvoir être lancée, même si on ne la lance pas tout de suite.
4. **Une approche par canal** : ajouter un canal, y compris un canal qui
   demande de naviguer sur le web, doit être un branchement, qui écrit
   dans les mêmes tables et ne demande ni de modifier ni de retester le
   reste (le contrat est dans la conception du lot 12, partie 17).
5. **Les essais sont à part** : un essai lancé pendant que le pipeline
   tourne ne doit rien casser. Ce qu'un essai écrit est séparé du vrai
   (partie 18). Le pipeline doit supporter des essais et des
   modifications pendant qu'il tourne. La décision Q99 remplace les
   essais de la page Système par un seul essai, de bout en bout.
6. Ensuite viendront le moteur de recherche (lot 13), d'autres canaux, et
   faire vivre les produits (lot 16).

### Q99 — Un seul essai, de bout en bout, et repartir d'une tâche (validé par Clem, 16 novembre 2026)
Question : comment essayer le lot 12, et que deviennent les essais de la
page Système (« Lancer un essai », « Essayer l'étape 2 », les deux « Bout
en bout », le captcha…) ?
Décidé :
1. **Un seul essai, « l'essai total »**, remplace tous les essais de la
   page Système. Il suit le même chemin que le vrai pipeline, de l'écoute
   du web à la vente, avec les mêmes invocations et les mêmes tables.
   Clem : « il y a actuellement 1 milliard de trucs dans les tests
   possibles ».
2. **Il n'interfère jamais avec ce qui tourne.** Tout ce qu'il écrit est
   marqué « essai » (une colonne `trial` là où il en faut) : son business,
   son cycle d'écoute, les pages qu'il lit sur le web, ses tickets, ses
   tâches. Il ne prend aucune place, n'est jamais compté ni comparé avec
   le vrai, et s'il casse au milieu, rien d'autre ne casse.
3. **Sa prospection n'a pas lieu.** Au lancement, on tape un nom, une
   adresse e-mail et un numéro : Serge envoie un e-mail et passe un appel
   à ces coordonnées, rien d'autre. La campagne d'essai se termine dès que
   l'e-mail est parti et l'appel passé, sans relance ni attente. Une
   réponse à l'e-mail est traitée comme d'habitude ; la suite ne l'attend
   pas.
4. **Ses résultats ne bloquent rien.** Quoi que donne la prospection, la
   suite part : le test est retenu, le business est choisi comme
   principal, la calculatrice est construite et mise en vente.
5. **Il est le plus complet possible.** L'écoute du web tourne pour de
   vrai, sur un petit volume ; le business (une calculatrice) et le plan
   de son POC sont tout faits, pour savoir à quoi s'attendre et dépenser
   peu. Le plan du produit fini est écrit par le modèle, comme
   aujourd'hui. Une étape fixe, après le paiement test, essaie le captcha
   avec un humain.
6. **Les tickets se valident comme en vrai** (plan, test du produit, choix
   du principal, domaine), avec la mention « Essai ».
7. **Il fait de vraies choses, comme l'étape 5 d'aujourd'hui** : produit
   et prix dans Stripe en vrai mode, paiement test de 1 € remboursé, site
   en ligne sur un sous-domaine. Jamais d'achat de domaine.
8. **On choisit l'étape de départ** (1, 2, 3, 5 ou 6) dans le formulaire
   du bouton : chercher un bug à l'étape 5 n'oblige pas à tout refaire
   depuis l'écoute.
9. **Un seul essai à la fois** : relancer l'essai arrête le précédent et
   le remplace.
10. **Repartir d'une tâche.** Un essai (ou le vrai pipeline) qui a bloqué
    doit pouvoir repartir d'une tâche précise, proprement, depuis Mission
    Control, quel que soit l'état de cette tâche. Clem : relancer en se
    basant sur le lien de la tâche, « c'était tout pourri ».
11. **Mission Control est nettoyé** : de la page Système, il ne reste que
    le bouton de l'essai total ; de la fiche d'un business, « Supprimer de
    Stripe ». « Lancer un essai », « Essayer le chantier », « Essayer
    l'interface web », « Essayer le captcha avec un humain », « Publier le
    chantier d'essai », « Essayer l'étape 2 », les deux « Bout en bout »,
    « Essayer Stripe » et « Construire le vrai produit » sont retirés.
12. **Le lot 12 se livre en une ou deux PR**, pas six : la CI est longue.
Le détail est dans la conception du lot 12, parties 18 et 19.

### Q100 — Le téléphone ne prospecte pas sans accord (validé par Clem, 16 novembre 2026)
Constat : la conception du lot 12 prévoit 20 appels par test léger, mais
le canal « voice » demande l'accord de la personne avant tout appel
(page Policy, « Accord des gens »), et un prospect jamais contacté ne l'a
pas donné.
Décidé :
1. **Le réglage « Accord des gens » décide.** Tant que le téléphone y
   figure (c'est le cas au départ), Serge n'appelle personne sans son
   accord : une campagne par téléphone ne démarre pas pour des inconnus,
   elle est annulée avec la raison. Si on retire le téléphone de ce
   réglage, les appels partent.
2. **Par défaut, Serge n'appelle pas.** « Et tant pis » : la voix sera
   reprise dans les lots suivants, avec d'autres changements. Corrigé par
   Q126 : depuis le 28 novembre 2026, le téléphone n'est plus dans ce
   réglage au départ, et Serge appelle aussi des inconnus.
3. Dans l'essai total, le contact tapé au lancement a donné son accord
   (« test ») : son appel part.

### Q101 — Un appel jamais refermé ne bloque plus les suivants (demandé par Clem, 17 novembre 2026)
Constat : dans l'essai total du 17 novembre 2026, l'appel ne partait pas.
Le pont le refusait (« un appel est déjà en cours vers ce numéro ») et
Serge réessayait toutes les 10 minutes, sans fin : un appel du 8 octobre
vers ce numéro était resté « en cours » au journal des appels, son issue
n'ayant jamais été écrite.
Décidé :
1. **Au bout d'une heure, un appel « en cours » est fermé** (issue
   « échec ») à la demande d'appel suivante. Un appel dure 30 minutes au
   plus (réglage de « Parler au téléphone »).
2. **Un bouton « Débloquer les appels »**, page Voix, ferme tout de suite
   les appels restés « en cours » au journal. Il ne raccroche pas un appel
   vraiment en cours : son issue sera écrite à la fin, comme d'habitude.

### Q102 — Les types de tickets que rien ne crée sont retirés (validé par Clem, 16 novembre 2026)
Constat : dix types de tickets venaient d'anciennes conceptions et
n'étaient ouverts par aucune invocation : « Idée de business »
(`HYPOTHESIS`), « Veto amont », « Publication », « Mémoire », « Policy »,
« Dépassement R1 », « Ordre owner », « Question » (`QNA`), « Alerte » et
`COLLECT_READINESS`. Ils encombraient la page Décisions (types, blocs
toujours vides) et le code (les lignes d'un ticket, le QCM).
Décidé :
1. **Ces dix types sont retirés** du fichier de départ et effacés de la
   base au démarrage (section `deleted` de `config/ticket-types.yaml`,
   comme pour un réglage). Un nom retiré n'est jamais redonné à un
   nouveau type. Un vieux ticket ouvert sous un de ces noms reste lisible,
   sans boutons.
2. **Ce qui ne servait qu'à eux part aussi** : les lignes d'un ticket
   (table `ticket_items`, version 54), le QCM, les boutons « Tout
   approuver », « Bien reçu », « Confirmer », « Annuler », « Ouvrir »,
   « Refuser » et « Approuver la version », le bloc « Propositions de
   leçons » de la page Décisions.
3. **« Approuver », « Rejeter » et « Éditer » restent** : ce sont les
   boutons neutres qu'on peut donner à un type dans Mission Control.
4. **Seul un guichet qui expire dans le quart d'heure est « urgent »**
   (page En direct, page Décisions). Les deux autres cas (un veto, une
   alerte) n'existent plus.
5. Quand un besoin reviendra (une question de Serge, une alerte), il sera
   décrit en base avec son invocation, comme les types du lot 8 bis.

### Q103 — Le navigateur de Serge sait faire ce que fait une personne (demandé par Clem, 17 novembre 2026)
Constat : dans l'essai total, le relecteur d'un produit a ouvert trois
demandes de suite. Il ne pouvait pas répondre à une boîte de saisie du
navigateur ; il ne voyait pas des boutons placés dans un titre (le
lecteur de page s'arrêtait au titre) ; il ne pouvait pas lire le fichier
qu'un lien faisait télécharger. Clem : « élargir la palette », avec
« quelque chose de largement général », pas seulement pour ce cas, et
pouvoir passer au vrai Chrome.
Décidé :
1. **Tout ce sur quoi on peut agir a un repère**, où qu'il soit, y compris
   ce qui se clique sans être un vrai bouton, le contenu d'un cadre
   intégré, d'un composant web, d'une fenêtre modale. Un repère reste le
   même d'une lecture à l'autre.
2. **Viser sans repère** : par un texte visible, ou par un point de
   l'écran lu sur une capture.
3. **Les gestes d'une souris et d'un clavier** : double clic, clic droit,
   survol, glisser et déposer, taper au clavier, recharger, déposer un
   fichier.
4. **Ce qui arrive hors de la page est dit au modèle** : une boîte de
   dialogue, un fichier téléchargé (gardé avec le livrable, lisible), un
   nouvel onglet (suivi).
5. **Passer au vrai Chrome en cours de tâche**, avec la même adresse et la
   même connexion. Le navigateur sans écran reste celui de départ d'un
   relecteur : une session neuve à chaque tâche, comme un nouveau
   visiteur.
Le détail est dans la conception du lot 10 (« L'interface web »).

### Q104 — Le lot 13 : des comptes web, les réseaux pour chercher et pour prospecter (demandé par Clem, 19 novembre 2026)
Constat : Serge sait naviguer comme une personne (Q97, Q103). Clem veut
mettre cette capacité au service de deux choses, et redéfinit le lot 13 :
la description d'avant (un moteur de recherche à installer, une lecture
de page à trois niveaux) n'est plus le but.
Décidé :
1. **Chercher sur les réseaux, en option.** Pendant l'écoute du web, une
   invocation peut en lancer une autre, qui navigue connectée sur Reddit,
   Instagram ou X, quand une recherche ordinaire ne suffit pas : au plus
   près de ce que disent des consommateurs.
2. **Trois canaux de prospection de plus** : LinkedIn, Instagram et X, par
   le navigateur, avec le même contrat de canal que l'e-mail et l'appel
   (Q98).
3. **Un compte de Serge par site**, le même pour tous les business, pas un
   compte par business. Tout est en base : l'identifiant, le mot de passe
   et les cookies de connexion. Le mot de passe et les cookies sont
   chiffrés ; Serge tape le mot de passe à la place du modèle, qui ne le
   voit jamais. Avec les cookies, ouvrir le site suffit pour être
   connecté.
4. **Devant un captcha, Serge appelle un humain**, avec l'outil qui existe
   (Q97). Il n'essaie jamais de le résoudre ni de le contourner.
5. **« Créer un compte web », depuis Mission Control.** Une invocation qui
   navigue, lit les e-mails et les SMS de vérification de Serge, et crée
   le compte ; à la fin, l'identifiant, le mot de passe et les cookies
   sont en base. Clem : « ça permettra d'ajouter des canaux de façon
   vraiment simple ». Un compte créé à la main s'enregistre aussi.
6. **Une garde par compte** : un plafond d'actions par jour, et le plafond
   de messages du canal. Clem : « pour éviter de se faire flaguer ». C'est
   le volume modéré de Q48 ; on ne construit toujours rien pour déguiser
   le navigateur.
7. **La validation des messages par un humain est une option par canal**,
   de la même forme que pour les e-mails, qu'on éteint quand on a
   confiance. Au départ, elle est allumée pour LinkedIn. Corrige Q48, qui
   la rendait obligatoire.
8. **Les conditions d'utilisation des sites.** Clem : certains sites
   interdisent les robots dans leurs conditions, ce que la loi n'interdit
   pas ; le compte est au nom de son frère, qui en répond, et Serge ne
   ment pas : il se présente comme une IA (Q48, Q96). Les consignes des
   invocations le disent, pour qu'un modèle ne refuse pas à tort.

### Q105 — Les essais des réseaux restent des boutons à part (validé par Clem, 20 novembre 2026)

Q99 dit qu'un seul essai, l'essai total, remplace les boutons d'essai de
la page Système. Le lot 13 a quand même ajouté trois boutons à part :
« Fouiller un réseau », « Envoyer un message d'essai sur un réseau » et
« Lire une conversation d'essai sur un réseau ». Clem : « laisse les tests
à part, c'est très bien ».

Pourquoi : un essai de réseau se fait avec un vrai compte, sur un vrai
site, vers un de ses propres profils ; il ne se rejoue pas à chaque essai
total. C'est une exception à Q99, pas un retour aux boutons d'avant.

### Q106 — Créer un compte web : le site, le pseudo, l'identité (validé par Clem, 20 novembre 2026)

Le 20 novembre 2026, la première création d'un compte a buté sur trois
choses. Clem a validé leur correction.

1. **Le nom d'un compte est le mot du site**, pas le pseudo : `reddit`,
   `linkedin`, `instagram`, `x`. C'est par ce nom que les outils et les
   canaux retrouvent le compte. Le bouton le dit, et demande à part le
   **pseudo voulu** sur ce site (vide : celui de l'identité).
2. **L'identité que Serge donne à un site se remplit dans Mission
   Control**, page Identité : adresse e-mail, prénom, nom, pseudo. Elle
   reste écrite dans le fichier d'instance, la seule source de
   l'identité. L'outil « L'identité de Serge » la lit sans les secrets
   de l'instance, qu'un service ne sait pas déchiffrer, et dit ce qui
   reste à remplir.
3. **Une ligne ouverte par erreur se retire** de la section « Comptes
   web », tant que le compte n'est pas en service.

### Q107 — Le téléphone seulement si le site l'exige, un pseudo pour les essais (validé par Clem, 20 novembre 2026)

Le 20 novembre 2026, l'inscription sur X a raté : Serge a donné son
numéro de téléphone alors que l'e-mail suffisait, le formulaire n'a plus
réagi, et il l'a rempli quatre fois. Aucun SMS n'était jamais arrivé sur
le serveur. Clem a décidé :

1. **Serge s'inscrit avec son adresse e-mail.** Il ne donne son numéro
   de téléphone que si le site l'exige, sans autre moyen de continuer.
2. **Un code reçu par SMS se tape, un lien reçu par SMS s'ouvre** dans
   le vrai Chrome : « Mes messages de vérification » rend le texte du
   SMS, son code et ses liens. Si le message attendu n'arrive pas, Serge
   s'arrête et le dit ; il ne redonne pas le numéro.
3. **Un formulaire qui ne réagit plus ne se remplit pas en boucle** : un
   second essai, une capture gardée, puis l'arrêt. Une capture est aussi
   gardée avant d'appeler un humain.
4. **Les SMS se voient dans Mission Control** : un SMS reçu et un envoi
   refusé sont au journal, avec la raison du refus.
5. **Pas d'inscription « avec Google »** : il faudrait connecter le
   compte Google de Serge dans le vrai Chrome, et un verrouillage par
   Google lui ferait perdre sa boîte e-mail.
6. **Un essai de message se donne un pseudo** : Serge trouve le profil
   par la recherche du site, vérifie que le pseudo est exactement
   celui-là, et n'écrit à personne dans le doute. L'adresse du profil
   reste acceptée, et reste nécessaire sur LinkedIn, où un nom ne désigne
   personne.

### Q108 — Une consigne se modifie depuis Mission Control (validé par Clem, 21 novembre 2026)

Le 21 novembre 2026, les SMS arrivent à Serge (le téléphone les transmet
par un flow Automate, RCS coupé sur sa carte SIM), et un nouvel essai sur
X s'est arrêté pour une raison de consigne : l'inscription n'offrait que
le téléphone, Serge a pris le champ de connexion pour une voie par
e-mail, puis s'est arrêté sur son bouton muet. Clem a décidé :

1. **La fiche d'une invocation a un bouton « Modifier la consigne ».**
   Julien et Clem corrigent une consigne sans attendre une PR. Elle vaut
   dès la prochaine tâche ; l'ancienne est gardée au journal ; une
   consigne vide est refusée. Les modifications suivantes du fichier ne
   remplacent que les passages restés intacts.
2. **Quand l'inscription n'offre que le téléphone, il est exigé** : Serge
   donne celui des SMS. Un champ « e-mail ou nom d'utilisateur » sert à
   se connecter, pas à s'inscrire. Un bouton muet ne l'arrête pas tant
   que le site propose une autre voie.
3. **Ce que le site répond est gardé.** Le même jour, X n'a rien fait du
   clic sur « Continuer » après le numéro, alors que le même clic avait
   marché la veille, et sa réponse n'était notée nulle part. Le journal
   garde maintenant, avec chaque appel d'outil, la raison d'un refus et
   ce que la page a signalé ; la fiche de la tâche le montre ; la
   consigne demande à Serge de le citer. On ne relance pas en boucle une
   inscription qu'un site refuse.

### Q109 — L'historique des tâches se lit (demandé par Clem, 21 novembre 2026)

Le 21 novembre 2026, le compte X de Serge est créé et sa première fouille
a rendu six discussions, que Clem n'a pas su retrouver dans Mission
Control : la ligne « Tâche terminée » de l'activité ne disait pas quelle
tâche, ouvrait la fiche du fait et pas celle de la tâche, et cette fiche
montrait la réponse en JSON. L'activité était noyée : ce jour-là, 634
relèves de messages, et une ligne par appel d'outil. Clem a demandé un
historique lisible. Ce qui est décidé :

1. **Une ligne de tâche dit de quelle tâche elle parle et ouvre sa
   fiche** : « Tâche terminée — Fouiller un réseau ». Un échec porte son
   erreur, un clic sur un bouton le nom du bouton.
2. **Ce qu'une tâche fait en tournant est sur sa fiche, pas dans
   l'activité** : ses appels d'outils, ses commandes, ses lignes écrites.
   La fiche les montre dans deux cadres, « Son journal » et « Ses appels
   d'outils ». Une écriture refusée reste dans l'activité.
3. **Les tâches de routine pareilles font une seule ligne**, dans
   l'activité (« 14 fois depuis 21:41 ») et dans l'historique (« Relever
   les messages · 634 fois »), à l'heure de la plus récente. Une tâche de
   routine est lancée par un déclencheur ou par une autre tâche, et aucun
   modèle n'y a rien rendu. Une tâche lancée par un bouton, ou qui a
   rendu une réponse, garde toujours sa ligne.
4. **Une fiche « Tâches finies »** garde l'historique : l'heure, l'état,
   la durée, ce qui a lancé la tâche, et ce qu'elle a rendu en une
   phrase.
5. **La réponse d'un modèle s'écrit pour être lue** : un champ par ligne,
   un bloc par élément d'une liste, les adresses en liens. Le JSON exact
   reste dans la « Preuve ». Le nom d'un champ est celui que le pipeline
   lui donne, sans ses tirets bas.
6. **Une date s'écrit à l'heure de celui qui lit**, sur toutes les
   fiches.

### Q110 — Demander le contact, puis attendre (demandé par Clem, 21 novembre 2026)

Sur un réseau, on ne peut pas toujours écrire à quelqu'un tout de suite :
X réserve souvent les messages privés aux abonnés, LinkedIn aux
relations, et un compte gratuit n'y a que quelques notes par mois. Avant,
l'invocation qui envoie rendait « non » et l'envoi échouait. Clem :
« il faut des appels conditionnels assez universels pour que les agents
fassent les choses intelligemment (ajouter une option de follow +
attente) ». Ce qui est décidé :

1. **L'invocation qui envoie a une quatrième réponse, « attente ».**
   Quand le réseau ne la laisse pas encore écrire à la personne, elle lui
   demande le contact comme le réseau le propose (la suivre, lui demander
   la connexion), une seule fois, et rend « attente » avec ce que la
   personne doit faire. La consigne ne dit pas la règle de chaque réseau :
   l'invocation regarde ce que la page lui permet. C'est le seul geste
   permis en plus du message : ni « j'aime », ni commentaire, et elle ne
   suit personne d'autre.
2. **Sur LinkedIn, une demande de connexion peut partir sans note**,
   quand le site refuse la note. Avant, Serge renonçait. Le texte part
   ensuite comme un message, une fois la demande acceptée.
3. **Le pipeline rappelle la même invocation plus tard**, avec le même
   texte, selon une liste d'attentes qui se suivent : 5 minutes, 1 heure,
   3 heures, 6 heures, 24 heures, 7 jours, puis arrêt (Clem, le 22
   novembre : « ils doivent être exponentiels »). Pour un vrai envoi,
   « Envoyer un message » le reprend, et l'envoi échoue avec sa raison au
   dernier rappel. Pour un message d'essai, deux liens et « Compter les
   rappels d'un message d'essai ». La liste est un seul réglage de la
   Policy, le même pour les deux : elle donne les attentes et le nombre
   de rappels. La première version, du 21 novembre, avait deux rythmes
   et quatre réglages ; elle n'a tourné qu'une nuit.
4. **Une demande de contact compte dans le plafond du jour du canal**,
   comme un message parti : dix demandes de connexion dans la journée
   pèsent autant sur un compte que dix messages.
5. **Serge ne retire rien.** Passé le délai, il ne se désabonne pas et ne
   retire pas sa demande : ce serait un geste de plus sur le compte.

Pas fait : réveiller l'envoi dès que la relève de la messagerie voit une
demande acceptée. Aujourd'hui, c'est le rappel suivant qui le découvre.

### Q111 — Une carte du pipeline remplace la page Cerveau (demandé par Clem, 22 novembre 2026)

Clem veut voir tout le pipeline d'un coup d'œil : « une carte interactive
de toute la pipeline où on voit les liens entre les invocations, où
est-ce qu'elles écrivent en base », qu'on tire à la souris, mise à jour
en direct depuis la base, avec un onglet pour le pipeline principal et un
pour les essais, et la dernière exécution de chaque invocation. Il laisse
choisir l'onglet à remplacer. Ce qui est décidé :

1. **La page Carte remplace la page Cerveau.** Son tableau d'invocations
   faisait doublon avec la carte ; ses décisions récentes sont sur la
   page Décisions, ses messages reçus dans l'activité et sur la page
   Économie.
2. **Rien n'est dessiné à la main.** La carte est lue dans les tables du
   pipeline (invocations, liens, déclencheurs, outils, règles
   d'écriture) et posée par le serveur : une bande par étape, les
   invocations de gauche à droite dans l'ordre de leurs liens.
3. **Une table est montrée près de chaque invocation qui la touche**, pas
   une seule fois au milieu de la carte : au-dessus de la carte si elle
   est lue, en dessous si elle est écrite. Un clic sur une table éclaire
   toutes les invocations qui la touchent. Une seule icône par table
   aurait fait des dizaines de traits vers « ventures ».
4. **Les deux onglets viennent des liens et des déclencheurs**, pas d'une
   liste : le pipeline principal est ce que les étapes, les horloges et
   les écritures lancent ; les essais et boutons, ce qu'un bouton lance à
   part, et le couloir d'essai.
5. **Les outils sont dans le détail d'une invocation**, pas sur la carte :
   227 traits de plus la rendraient illisible. Un service du dehors (les
   SMS reçus, Stripe, un réseau) se lit par l'outil qui y mène ; une
   mission confiée à une autre invocation est un trait.

Pas fait : les services qui écrivent en base sans passer par une
invocation (le récepteur de SMS, la relève des e-mails, Stripe) n'ont pas
leur case. La dernière exécution relit la table des tâches à chaque
passage (22 millisecondes pour 38 000 tâches le 22 novembre) : un index
sera à ajouter quand elle aura grossi.

### Q112 — Un mot de passe à la mesure du site (22 novembre 2026)

Le 22 novembre 2026, la création du compte TikTok s'est arrêtée sur le mot
de passe : Serge en choisit un de 24 caractères, TikTok en veut 8 à 20.
Le modèle ne voit jamais le mot de passe, donc il ne pouvait ni le
raccourcir ni en taper un autre : il a appelé un humain. Ce qui est
décidé :

1. **Serge choisit 20 caractères**, plus 24 : beaucoup de sites n'en
   acceptent pas plus, et 20 caractères au hasard restent bien assez.
2. **L'invocation qui crée un compte peut demander un autre mot de
   passe** quand le site refuse le premier : elle dit la longueur que le
   site accepte, et s'il refuse les signes. Serge en choisit un, le
   garde, et le tape à sa place : le modèle ne le voit toujours pas.
3. **Seulement tant que le compte n'existe pas sur le site.** Un compte en
   service garde son mot de passe : en changer ici le couperait du site,
   qui a l'ancien.

### Q113 — Un compte connecté avec Google vit dans le profil du vrai Chrome (validé par Clem, 26 novembre 2026)

LinkedIn a refusé le numéro de Serge à l'inscription. Clem a créé le
compte lui-même, avec « Continuer avec Google » et le compte Google de
Serge : ce compte n'a pas de mot de passe, et LinkedIn ne laisse pas en
ajouter un. Clem a ensuite connecté Google, puis LinkedIn, à la main dans
le vrai Chrome de Serge (`/owner/vrai-chrome`) ; Google a demandé un code
de sécurité, qu'il a pris sur un appareil déjà connecté. Ce qui est
décidé :

1. **Un compte web peut être « connecté avec Google ».** Il s'enregistre
   sans mot de passe. Ses tâches ouvrent leurs onglets dans le profil du
   vrai Chrome, qui garde ses connexions comme le navigateur d'une
   personne, au lieu d'un espace à part avec des cookies rangés en base.
   Rien de sa session n'est copié en base.
2. **C'est un humain qui connecte Google**, dans l'écran du vrai Chrome.
   Serge ne tape jamais le mot de passe de Google, qui n'est nulle part
   en base. Déconnecté d'un site, il clique « Continuer avec Google » et
   choisit le compte déjà connecté ; si Google redemande un mot de passe
   ou un code, il appelle un humain.
3. **Serge ne crée toujours pas de compte avec Google** (Q107, point 5,
   reste) : ces comptes sont créés par un humain.
4. **On ne déguise rien.** Si Google refuse ce navigateur un jour, on ne
   le contourne pas (Q48).

Ce qu'on accepte : le compte Google de Serge est aussi sa boîte e-mail ;
s'il est verrouillé, Serge perd ses e-mails. Toute personne qui a accès à
Mission Control voit cette session dans l'écran du vrai Chrome. Les
tâches sans compte qui passent par le vrai Chrome (le paiement test, le
captcha) naviguent dans le même profil.

### Q114 — Le premier lancement en B2B (demandé par Clem, 27 novembre 2026)

Serge a un compte LinkedIn. Avant de le lancer une première fois vers des
entreprises, Clem a demandé cinq choses. Ce qui est décidé :

1. **Une idée peut se vérifier sur X avant d'être écrite ou choisie.**
   Les deux invocations qui formulent les business, et celle qui les
   choisit, peuvent confier une recherche sur X à « Fouiller un réseau »,
   deux fois au plus. C'est facultatif ; la preuve d'une idée reste les
   pages citées.
2. **Toutes les invocations de décision savent ce que Serge vend.** Le
   texte « Qui est Serge », qu'elles reçoivent toutes, le dit : des
   produits web seulement ; Serge les construit et les tient lui-même,
   un programme, pas une équipe ; chaque service extérieur à brancher
   lui est long et fragile, donc au strict nécessaire ; ni objet à
   expédier, ni présence humaine. Ce qui lui manque, il le demande à
   Julien et Clem plutôt que de le promettre.
3. **Plus d'appels pour l'instant, et aucun appel promis.** Le même texte
   dit que le canal « voice » ne se choisit pas pour une campagne. Une
   campagne d'appels à des inconnus était déjà refusée (le téléphone
   demande l'accord de la personne, page Policy, « Accord des gens ») ;
   ce qui change, c'est que les modèles ne le proposent plus, et que
   « Traiter une réponse » ne confirme plus un rendez-vous : elle propose
   de tout régler par écrit, et passe la main à Julien si la personne
   tient à parler à quelqu'un. Le plafond d'appels du jour n'est pas mis
   à zéro : cela aurait aussi coupé l'appel de l'essai total. Corrigé par
   Q126 (28 novembre 2026) : le canal « voice » se choisit de nouveau pour
   une campagne, même vers des inconnus ; Serge ne promet toujours pas de
   rendez-vous téléphonique, faute de savoir le planifier.
4. **LinkedIn est un canal de prospection**, depuis que son compte est en
   service : un test léger se fait sur un canal (l'e-mail ou LinkedIn,
   celui que choisit le plan) ; la prospection lourde écrit une campagne
   par canal utile. Chaque message LinkedIn attend la validation d'un
   humain, comme au départ (Q104).
5. **Apollo pour trouver des contacts.** « Trouver des prospects »
   commence par « Chercher des contacts sur Apollo », une mission confiée
   à « Fouiller un réseau » avec le compte `apollo`. Tant que ce compte
   n'existe pas, l'outil le dit et elle cherche sur le web, comme avant.
   Une adresse qu'Apollo affiche en entier compte comme lue sur une
   page ; une adresse masquée ou « probable » ne compte pas.
6. **Trois cas d'entreprise ont leur règle dans « Traiter une réponse »** :
   la personne demande d'où vient son adresse (Serge le dit et propose de
   ne plus écrire) ; elle renvoie vers un collègue (Julien décide,
   écrire à une nouvelle personne ne se décide pas dans une réponse) ;
   elle demande du sur-mesure ou une intégration (Serge dit ce que le
   produit fait, note la demande, ne promet rien).

7. **X ne sert pas à prospecter** (ajouté le même jour). X reste pour
   l'écoute du web et pour vérifier une idée ; ce n'est plus un canal de
   campagne : le texte « Qui est Serge » le dit, « Démarrer une
   campagne » n'a plus de volume pour X (une campagne sur X ne démarre
   pas), et « Trouver des prospects » ne fouille plus X. Serge prospecte
   par e-mail, sur LinkedIn et sur Instagram.
8. **Une campagne sur Instagram cherche ses comptes sur Instagram**, avec
   « Fouiller Instagram », sans passer par Apollo, qui ne connaît que
   des contacts professionnels.

Pas fait : un test léger sur deux canaux à la fois ; écrire tout seul au
collègue vers qui un prospect renvoie.

### Q114 - Tout le trafic des Chrome sort par un VPN Télécom Paris (demandé par Clem, 26 novembre 2026)

LinkedIn et Reddit refusent l'adresse IP du VPS. Clem a fourni un accès
VPN Télécom Paris (config/vpn/telecom-paris.ovpn) et le compte
l’identifiant du compte. Ce qui est décidé :

1. **Le trafic web des deux Chrome de Serge sort par ce VPN, et lui
   seul.** Un sidecar serge-vpn (gluetun) porte le tunnel ; les deux
   Chrome partagent son réseau (--network container:). Rien d'autre du
   serveur ne change : les autres projets, les chantiers, la route de
   l'hôte ne voient pas le VPN.
2. **Une panne du VPN ne fuit pas.** Gluetun coupe la sortie du réseau
   partagé tant que le tunnel n'est pas établi : les pages échouent
   franchement, l'IP du VPS ne sert pas de repli.
3. **Un réglage unique, 
avigateur.vpn_off (page Policy).** « non » par
   défaut : le VPN sert partout. « oui » : les deux Chrome reprennent
   leur réseau et publient leurs ports eux-mêmes, comme avant. Le
   changement vaut au prochain lancement d'un des deux Chrome.
4. **L'écran du vrai Chrome (noVNC) n'est pas dévié.** Le sidecar publie
   ses ports sur 127.0.0.1, et Mission Control relaie l'écran par l'IP
   du VPS : un humain qui vient résoudre un captcha passe par le serveur,
   pas par le tunnel.
5. **Les secrets du VPN sont sur le serveur**, jamais dans le dépôt
   (	elecom-vpn-login, 	elecom-vpn-password). Sans eux, le lancement
   échoue clairement plutôt que de naviguer en direct sans le dire.

### Q115 — La recherche web passe par celle d'Anthropic, et plus de flux RSS de Reddit (demandé par Clem, 27 novembre 2026)
Constat : le premier vrai cycle lancé en B2B, le 27 novembre 2026, s'est
fermé vide en 20 secondes. Ses 11 recherches web n'ont rien rendu :
DuckDuckGo répondait au serveur par une page « prouvez que vous êtes
humain », que le code prenait pour une recherche réussie sans résultat.
L'essai total du 16 novembre avait déjà rendu zéro page, sans que rien ne
le signale. Les cinq flux RSS suivis, tous de Reddit, échouaient aussi
depuis le 17 novembre (210 lectures refusées). Clem ne veut pas payer un
service de recherche à part : les modèles ont une recherche intégrée.
Décidé :
1. **La recherche web est celle d'Anthropic.** L'outil « Chercher sur le
   web » fait un petit appel à un modèle d'Anthropic (Haiku 5.5, réglage
   « Recherche web, modèle d'Anthropic qui cherche ») avec l'outil de
   recherche web d'Anthropic. Les adresses et les titres rendus sont ceux
   de l'outil ; le modèle n'écrit que l'extrait de chaque résultat. La
   lecture de la page de DuckDuckGo est retirée. Serge ne passe pas le
   contrôle « êtes-vous humain » d'un moteur (Q48).
2. **Elle se paie avec la clé Anthropic de l'instance**, que les modèles
   soient appelés chez Anthropic ou par OpenRouter : 10 $ les 1 000
   recherches plus les jetons du petit appel, environ 1 centime par
   recherche, pris sur le crédit d'API de l'abonnement (Q97). La dépense
   est notée comme un appel au modèle, au nom de l'invocation qui
   cherche : les plafonds du jour et du mois la comptent.
3. **Une recherche qui échoue le dit.** Sans clé, si Anthropic refuse
   l'appel ou si son outil rend une erreur, l'outil rend « web
   indisponible » avec la raison, écrite au journal : jamais « aucun
   résultat ».
4. **Plus de flux RSS de Reddit.** Les cinq flux ont été coupés sur le
   serveur, et la consigne d'« Explorer le web » dit de ne plus en
   ajouter : Reddit les refuse au serveur. Reddit se lit par la fouille,
   avec un compte.

Limites connues : un autre fournisseur que Anthropic n'a pas de recherche
branchée (une instance sans clé Anthropic ne cherche pas) ; un cycle dont
toutes les recherches échouent se ferme encore vide, l'échec se lit dans
le journal de la tâche ; la dépense d'une recherche faite pendant une
mission n'est pas rattachée à une tâche.

### Q116 — Choisir où revenir depuis un ticket de test, et des critiques plus exigeants (demandé par Clem et Julien, 27 novembre 2026)
Constat : au premier vrai POC (RelanceFacture, 27 novembre 2026), le
ticket « Tester le produit » n'offrait qu'un retour, « À corriger », qui
relance la construction. Une fonctionnalité à changer partait donc chez le
constructeur sans repasser par la conception ni par le critique. Et le
critique avait laissé passer un plan jugé trop mince : sa consigne disait
« ne cherche pas la petite bête : un plan réaliste et clair est bon ».
Décidé :
1. **Deux retours depuis un ticket de test** (`TEST_POC`, `TEST_PRODUIT`).
   « À corriger » : un bug ou un détail, la construction reprend avec les
   consignes, comme avant. « Revoir le plan » (nouveau) : une
   fonctionnalité à changer, à ajouter ou à retirer ; les consignes
   partent à la conception, le nouveau plan passe chez le critique, puis
   revient au ticket « Plan ». Rien n'est reconstruit avant que ce plan
   soit validé ; le constructeur reprend alors le produit existant.
2. **La conception part du plan déjà construit.** Elle reçoit le dernier
   plan validé du business en plus des consignes : elle le corrige, elle
   ne repart pas de zéro.
3. **Les critiques se mettent à la place du client.** Celui du POC joue
   un prospect qui dirige une entreprise et n'a pas de temps à perdre ;
   celui du produit fini, un client qui paie chaque mois. Ils suivent le
   parcours du début à la fin, disent ce qui manque fonction par
   fonction, et ne rendent « bon » que s'ils se serviraient du produit
   tel que le plan le décrit. Ils ne demandent que ce que Serge sait
   construire. Le nombre de tours de critique ne change pas (3 au plus).
4. **Le ticket de test dit ce que fait chaque bouton**, et où lire les
   e-mails du staging : ils restent dans la boîte d'essai (Mission
   Control, fiche du business) et ne partent vraiment qu'en prod.
5. **Un changement peut modifier un paramètre d'invocation déjà en
   base** (`invocation_tool_params`) : c'est ainsi que le texte du ticket
   arrive sur une instance en service.

Limites connues : les consignes des critiques n'ont pas été essayées avec
un vrai modèle ; le retour à la conception depuis le test du produit fini
repasse par « Vendre en mode test », non essayé sur un vrai produit fini ;
un ticket déjà ouvert garde ses anciens boutons, les suivants ont le
nouveau. Les retours plus lointains (changer de business depuis un ticket,
renvoyer un POC en conception après son test léger) ne sont pas faits :
ils changent l'état d'un business et attendent une décision.

### Q117 — Un test sur plusieurs canaux, une personne sur un seul (demandé par Clem, 27 novembre 2026)
Constat : le premier vrai test (RelanceFacture, 27 novembre 2026) n'a
prospecté que par e-mail, alors que LinkedIn était branché. Le plan du
POC ne pouvait nommer qu'un canal, il a pris l'e-mail, et une campagne n'a
qu'un canal. Le suivi et la mesure savaient déjà mener plusieurs
campagnes par business ; rien n'en ouvrait plus d'une.
Décidé :
1. **Le plan peut nommer plusieurs canaux**, séparés par une virgule
   (« email, linkedin »). La consigne de la conception dit d'ajouter
   LinkedIn pour une cible de professionnels, quand il est branché.
2. **Une campagne par canal.** Au démarrage, la campagne du plan garde le
   premier canal et une campagne sœur, prête, s'ouvre pour chacun des
   autres : même business, même phase, son propre volume (les réglages du
   canal). Chacune cherche ses prospects et se suit seule ; le test est
   mesuré quand la dernière est close, comme avant.
3. **Une personne, un canal.** « Ajouter un prospect » refuse une
   personne du même nom déjà contactée pour ce business, par une autre
   adresse ou sur un autre canal. Le nom est comparé sans accents, sans
   titre, les mots triés : « Maître Élodie DUPONT » et « Dupont Elodie »
   sont la même personne. Un nom d'un seul mot ne suffit pas à refuser.

Limites connues : deux personnes différentes du même nom, pour le même
business, la seconde est refusée ; une personne connue sous deux noms
(« Maître Arock » par e-mail, « Xavier Arock » sur LinkedIn) n'est pas
reconnue ; la prospection lourde (le produit fini) garde ses campagnes
telles que « Préparer la prospection lourde » les écrit.

### Q118 — Un produit peut se brancher à un service gratuit d'un autre site (demandé par Julien et Clem, 27 novembre 2026)
Constat : un produit a souvent besoin d'un service d'un autre site (une
API de cartes, de conversion de fichiers, de météo), qui demande un compte
et une clé. Les consignes l'interdisaient (« pas de compte sur d'autres
sites »), et rien ne savait aller chercher une clé. Serge sait pourtant
créer ses comptes (Q104, Q107).
Décidé, sur proposition validée point par point :
1. **Gratuit seulement, et autorisé par un humain.** Le plan d'un POC ou
   d'un produit peut nommer des services, une ligne chacun à la fin du
   plan : « nom | adresse | pourquoi | ce que donne l'offre gratuite ».
   Valider le plan autorise ces comptes ; un plan qui s'applique tout
   seul, faute de réponse sous 48 heures (Q34), n'en autorise aucun, et
   ses services passent par le ticket « Service ». Le critique vérifie que le
   service est nécessaire, que son offre gratuite suffit, et qu'il ne
   demande ni carte bancaire ni connexion « avec Google ».
2. **Le constructeur demande le service** avec « Brancher un service
   gratuit » (son nom, son adresse, ce qu'il lui faut). Sa tâche attend.
   Un service que le plan validé ne nomme pas passe d'abord par un ticket
   « Service » : « Valider » lance le branchement, « Rejeter » fait
   repartir le constructeur sans lui.
3. **Le branchement réutilise les comptes web.** « Ouvrir le compte d'un
   service » reprend le compte de Serge sur ce site s'il existe (un seul
   compte par site, quel que soit le produit, jamais un second pour
   doubler un quota), sinon « Créer le compte d'un service » le crée comme
   « Créer un compte web » : le vrai Chrome, l'identité de Serge, un
   humain au captcha. « Obtenir la clé d'un service » va ensuite dans le
   tableau de bord créer une clé de l'offre gratuite. Ces invocations
   n'ont pas d'outil pour payer.
4. **La clé ne se montre pas.** Le modèle ne la recopie pas : le geste
   `garder_cle` la lit dans la page et la garde chiffrée (la clé du
   coffre), puis la masque dans ce qu'il lit. Le produit la reçoit dans
   une variable d'environnement, `SERVICE_<NOM>_KEY`, dans le chantier, en
   staging et en prod ; la sortie des commandes du chantier la masque.
   Un service dit branché sans clé gardée ne l'est pas.
5. **La tâche de construction repart avec le résultat** : le nom de la
   variable, ou la raison de l'échec (« fais sans lui »). Un ticket
   d'information prévient Julien et Clem dans les deux cas.
6. **Des plafonds** : le nombre de services par produit (page Policy,
   2 au départ, 0 pour tout interdire), et 3 demandes au plus par passage
   de construction.
7. **Google Cloud est hors de cette version** : un projet Google (« Se
   connecter avec Google ») se crée à la main. Envoyer des e-mails depuis
   le compte Google d'un utilisateur demande une vérification de
   l'application par Google, hors de portée d'un POC.
8. **Une tâche peut attendre autre chose qu'un ticket** : le gel d'une
   tâche porte sa raison (« en attente du service « mapbox » »).

Limites connues : aucun vrai service n'a encore été branché, les
tableaux de bord varient d'un site à l'autre ; le constructeur peut lire
la clé dans le chantier (elle n'est que masquée à l'affichage) ; un
service raté ne se redemande pas (il faut retirer sa ligne) ; une clé
créée à la main ne s'enregistre pas encore depuis Mission Control ; le
relecteur ne vérifie pas encore que la page de confidentialité nomme le
service.

### Q119 — Faire vivre un produit en vente : le point de la semaine, les nouvelles versions, les offres, l'adresse de contact (validé par Clem, 28 novembre 2026)
Constat : Serge venait d'être lancé, et Clem a demandé ce qui lui
manquait : « une boucle de maintien des produits », appelée à intervalle
régulier, seulement sur les produits finis, qui lit les chiffres du
produit, les résultats de la prospection et les e-mails reçus à son
sujet, puis décide quoi faire (corriger un bug, ajouter une
fonctionnalité, refaire de la prospection), en repassant par les boucles
de test et, au besoin, par Stripe. C'est le lot 16 ; Q42 à Q47 et Q96 en
avaient décidé des morceaux. Claude a proposé un plan et posé cinq
questions ; Clem a répondu point par point.
Décidé :
1. **Le rythme** : chaque lundi matin (l'heure et le jour se règlent sur
   la page Pipeline), pour chaque vrai business dont le produit fini est
   en vente, et tout de suite quand un client signale un bug. Un bouton,
   sur la fiche d'un business, lance le point à la demande : c'est par
   lui qu'on l'essaie sur le business d'un essai, que le lundi ne visite
   pas. Il porte une consigne facultative, qui décide alors du point :
   Clem voulait essayer la boucle sur la calculatrice de l'essai sans que
   le modèle juge l'idée du business. Clem : « en cas
   de signalement de bug, on corrige juste le bug, pas de nouvelles
   features ». Le tri d'un bug ne peut donc décider que « corriger » ou
   « rien » : il n'a pas d'autre choix dans sa réponse.
2. **Qui valide une nouvelle version** : une correction part en prod dès
   que le relecteur la juge bonne, avec un ticket d'information ; une
   évolution (une fonctionnalité, une offre, un prix) garde les tickets
   « Plan » et « Tester le produit ». Q43 disait qu'une correction se
   publie seule, Q91 que rien n'est mis en vente sans essai humain : Q91
   est corrigée pour ce cas. Une correction qu'un humain renvoie en
   conception devient une évolution.
3. **Les e-mails de support** : chaque produit fini a une adresse de
   contact, qui arrive dans la boîte de Serge : son adresse, avec le nom
   court du produit après un « + » (`serge+calcudevis@exemple.fr`). Le
   produit la reçoit à sa publication (`CONTACT_EMAIL`) et la montre ; un
   e-mail qu'un inconnu y écrit devient le message d'un contact
   « entrant » de ce business, et « Traiter une réponse » y répond comme
   aux autres. Pas de formulaire de contact, pas de nouvelle clé.
4. **Les chiffres d'usage** (visites, inscriptions) : pas dans cette
   version. Le point lit les ventes, les abonnements, les campagnes, les
   réponses des prospects et les demandes des clients. Les visites
   comptées depuis le serveur viendront ensuite.
5. **Les offres** : Clem : « on doit pouvoir ajouter des offres
   facilement ». Le plan d'un produit liste ses offres (code, nom, prix
   en centimes, période, ce qu'elle comprend, une seule principale),
   rangées en base. Stripe a un prix actif par offre : celui de l'offre
   principale garde la clé de recherche du business (son numéro), celui
   d'une autre porte `<numéro du business>_<code>`, et le connecteur
   refuse une clé qui ne commence pas par ce numéro. Ajouter une offre ou
   changer un prix est une évolution : le point de la semaine ou un
   humain la demande, le plan change, et Stripe suit quand il est validé.
   Les clients déjà abonnés à un prix archivé le gardent.
6. **Hors de cette version**, comme proposé : arrêter la prospection,
   mettre un business en maintenance ou le fermer (Q44, Q45), les
   livraisons, les impayés et les remboursements (Q47), accélérer et
   pivoter (Q42), prévenir un client que sa demande est livrée (Q43).

Comment c'est fait, pour qui lit le pipeline :
- **Un point est une ligne** (`product_reviews`) : ce qui est décidé, les
  consignes, le compte rendu, et l'état de la nouvelle version qu'il a
  lancée (`open`, puis `online` ou `dropped`). Une règle de doublon en
  base empêche deux versions `open` pour le même business : un second
  point qui veut en lancer une n'est pas écrit, et rien ne part. Le
  bouton « Abandonner la nouvelle version en cours », sur la fiche du
  business dans Mission Control, libère la place.
- **Une nouvelle version repasse par les invocations de l'étape 5** (la
  construction pour une correction, la conception pour une évolution).
  Deux aiguillages sans LLM choisissent la suite en lisant la base, par
  une capacité générale, « Lire une ligne pour décider » : après une
  relecture réussie (une correction part en prod, le reste attend l'essai
  d'un humain) et après un essai validé (un produit déjà en vente est mis
  à jour, sinon c'est la première mise en vente, qui commence par le
  domaine). La fin d'une nouvelle version est courte : Stripe en vrai
  mode pour une évolution, puis la prod à la même adresse. Ni domaine, ni
  paiement test de 1 €, ni nouvelle prospection lourde ; les données des
  clients sont gardées.
- **Une règle d'écriture s'ajoute à une invocation déjà en base** par une
  nouvelle sorte de modification (`add_writes`), appliquée avant la pose
  des liens.

Limites connues : aucun vrai produit fini n'était en vente ce jour-là, la
boucle n'a tourné que dans les tests ; l'adresse de contact suppose une
boîte qui accepte les adresses « + » (Gmail, et la plupart des autres) ;
tout e-mail d'un inconnu à cette adresse fait appeler un modèle, courrier
indésirable compris ; une nouvelle version dont une tâche échoue reste
`open` jusqu'à ce qu'un humain relance la tâche ou l'abandonne ;
abandonner une version n'arrête pas sa tâche en cours ; les paiements
sont donnés au point du plus ancien au plus récent, 300 au plus.

### Q120 — Serge prospecte depuis plusieurs boîtes e-mail (demandé par Julien, 28 novembre 2026)

Serge avait une seule boîte, un compte Gmail. Julien a créé deux adresses
Google Workspace à son domaine, `serge.chevalier@jpesquet.tech` et
`serge.casadel@jpesquet.tech`, et le compte Apollo de Serge est à la
première : le code de connexion qu'Apollo y envoyait n'arrivait jamais,
puisque Serge ne lisait pas cette boîte. Julien a répondu à trois
questions :

1. **Les deux adresses servent à prospecter**, pas seulement à recevoir des
   codes : Serge écrit depuis elles et y lit les réponses.
2. **Un premier message part de la boîte qui a le moins envoyé dans la
   journée** (l'alternance), pour répartir le volume sur un domaine neuf.
   Une conversation reste ensuite sur sa boîte : une réponse part de la
   boîte qui a reçu le message, une relance de celle du dernier envoi au
   contact. Une conversation d'avant reste sur la boîte du serveur.
3. **Les e-mails de toutes les boîtes sont signés par le même Serge**, et
   **la boîte Gmail du serveur prospecte aussi**, à égalité avec les deux
   adresses pro.

Julien a aussi demandé que tout ce qui peut l'être soit en base. La liste
des boîtes est donc un réglage de la page Policy (« E-mail, les boîtes de
Serge », `channels.email.mailboxes`) ; chaque envoi garde sa boîte
(`touches.sender`) et chaque message reçu la sienne
(`inbound_events.mailbox`, écrite par les règles d'écriture de « Relever
les messages »). Chaque boîte est un compte de `gog` sur le serveur
(`docs/installation/GMAIL_SETUP.md`, partie 4 bis).

Pas fait : un plafond du jour par boîte (le plafond compte toutes les
boîtes ensemble) ; une boîte SMTP/IMAP reste seule.

### Q121 — Une leçon n'est donnée aux invocations que si un humain l'a gardée (décidé par Clem, 28 novembre 2026)
Constat, à la revue du 28 novembre 2026 : « Tirer la leçon d'un business
arrêté » écrivait des leçons au statut « proposée », pour tout Serge, et
toute invocation les recevait aussitôt dans son prompt, sans qu'un humain
les ait lues. Aucun ticket n'était ouvert, alors que la doc disait qu'un
humain garde ou jette chaque leçon. Claude a posé la question ; Clem a
répondu.
Décidé :
1. **Une leçon n'est donnée que si son statut est « gardée »** (`active`).
   Une leçon proposée, jetée ou expirée n'est donnée à personne.
2. **Chaque leçon proposée ouvre un ticket « Leçon »**, sur Discord et
   dans Mission Control comme les autres : la leçon, le business d'où
   elle vient, et deux boutons. « Garder » la passe à « gardée » ;
   « Jeter » la passe à « dépassée ».
3. **Pas d'acceptation d'office.** Le ticket n'expire jamais : sans
   réponse, la leçon reste en attente. Q46 disait « acceptée après 48 h
   sans réponse » : ce point de Q46 est corrigé. Ce troisième point est
   proposé par Claude et reste à confirmer par Clem, qui n'a répondu que
   sur la validation par Discord : avec une acceptation d'office, un texte
   écrit par un inconnu deviendrait une consigne sans qu'un humain l'ait lu.

Comment c'est fait, pour qui lit le pipeline : tout est en base. Un
déclencheur ouvre le ticket pour toute leçon écrite au statut
« proposée », quelle que soit l'invocation qui l'écrit ; la réponse au
ticket réveille une invocation sans LLM qui change le statut. Les
changements de statut permis d'une leçon sont réglés sur la table : elle
naît proposée, et ne devient gardée ou dépassée que depuis « proposée ».
Une invocation réglée pour écrire une leçon déjà gardée est donc refusée.
Une leçon garde le business d'où elle vient (`lessons.venture_id`,
migration 62).

Limites connues : une leçon déjà proposée avant ce changement n'a pas de
ticket, et n'est plus donnée ; la page Mémoire permet de modifier ou de
supprimer une leçon, pas de la garder.

### Q122 — Le mot de passe d'un compte web : son site, ou une adresse de connexion validée par un humain (décidé par Clem, 28 novembre 2026)
Constat : depuis le durcissement du 28 novembre 2026, Serge ne tape le
mot de passe d'un compte web que sur le site du compte. Quelques sites
font pourtant leur connexion sur un autre domaine (un compte sur
`outlook.com` se connecte sur `login.live.com`) : la tâche était alors
bloquée, et l'humain appelé à l'aide n'a pas le mot de passe, que
personne ne voit. Claude a posé la question ; Clem a répondu.
Décidé :
1. **Un compte peut avoir des adresses de connexion validées**, en plus
   de son site. Son mot de passe se tape sur son site ou sur l'une
   d'elles, nulle part ailleurs.
2. **Un humain valide chaque adresse.** Quand le mot de passe est refusé
   sur un autre domaine, un ticket demande : « Le compte « X » se
   connecte sur `<hôte>`. Est-ce bien sa page de connexion ? », avec
   « Oui, c'est sa connexion » et « Non ». La tâche attend. Après un
   « oui », l'adresse est gardée pour ce compte, la tâche repart du
   début et Serge tape lui-même. Le ticket n'expire jamais.
3. **Le mot de passe n'apparaît jamais**, ni dans le ticket ni ailleurs.
4. **Un modèle ne choisit pas l'adresse** : c'est l'hôte du cadre où est
   le champ, lu par le code dans le navigateur. Aucune invocation n'écrit
   la liste des adresses validées.

Choix de réalisation, à confirmer par Julien ou Clem :
- une adresse validée est un hôte exact (`login.live.com` ne vaut pas
  pour `account.live.com`), alors que le site du compte vaut pour tout
  son domaine ;
- un « Non » vaut pour ce compte et cette adresse jusqu'à nouvel ordre :
  la question n'est plus posée, et rien dans Mission Control ne permet
  encore de revenir dessus ;
- tant qu'un ticket est ouvert pour un compte et une adresse, une autre
  tâche qui bute sur la même adresse est refusée sans ouvrir un second
  ticket, et n'attend pas ;
- un compte dont l'adresse du site change perd ses adresses validées.

Limite connue : dans une mission confiée à une autre invocation (la
fouille d'un réseau), le ticket s'ouvre mais la tâche n'attend pas : elle
continue sans ce réseau, et la tâche suivante profitera du « oui ».

### Q123 — Un paiement Stripe du mode test n'est pas une vente sur l'instance réelle (décidé par Clem, 28 novembre 2026)
Constat, à la revue du 28 novembre 2026 : le récepteur Stripe accepte les
événements du vrai mode et du mode test, et les traitait pareil. Le
staging d'un produit est public et encaisse en mode test : un paiement
fait avec une carte factice y était noté comme une vente (une transaction
payée, « Enregistrer une vente », le contact devenu client). Claude a posé
la question ; Clem a répondu : « Oui on ignore ».
Décidé : sur une instance qui encaisse en vrai mode (elle a le secret de
webhook du vrai mode), un événement du mode test est reçu, noté au journal
du récepteur (« événement du mode test ignoré ») et ignoré. Une instance
sans vrai mode, un poste de développement par exemple, traite le mode
test comme avant.

### Q124 — L'atelier vidéo : Serge monte des vidéos verticales, un humain les publie (demandé par Clem, 28 novembre 2026)

Clem veut ouvrir une branche B2C : des idées pour des particuliers, et à
la place de la prospection, des vidéos verticales sur TikTok et Instagram.
Serge s'y présente comme un entrepreneur IA, arrogant et drôle, qui vend
pas cher des services d'habitude hors de prix. Cette entrée dit ce qui est
décidé pour fabriquer les vidéos ; la branche B2C elle-même (ses étapes,
son test de trois jours) aura la sienne.

**Ce que Clem a décidé**, après un plan et un banc d'essai :

1. **La relecture se fait sur des images et sur le code.** Claude ne lit
   ni vidéo ni son : le relecteur regarde des images tirées de la vidéo
   (le début et le milieu de chaque scène, une bande autour de chaque
   coupe, une planche à la taille d'un téléphone) et lit le code des
   scènes. Pas de visionnage par un autre modèle.
2. **Un humain publie à la main**, sur des comptes de particulier, sur les
   deux applis. Serge ne publie rien et ne pilote pas ces sites : aucune
   API, aucun navigateur. C'est aussi l'humain qui coche l'étiquette
   « contenu généré par IA », obligatoire dès qu'une voix de synthèse
   parle.
3. **Un ticket par vidéo**, où un humain la regarde, la dit publiée, ou la
   renvoie au montage avec sa remarque.
4. **Le moteur est HyperFrames**, figé à la version 0.9.104 (licence
   Apache 2.0). Une vidéo y est une page HTML animée, rendue image par
   image par un Chrome sans écran. Il a été préféré à Remotion sur un
   essai : la même vidéo faite avec les deux donne la même image, mais
   HyperFrames a un contrôle automatique (textes qui se chevauchent,
   texte sous les boutons de l'appli, ligne affichée trop peu de temps)
   qui a trouvé 23 défauts dans le premier jet, et Remotion n'a rien de
   tel. Clem a jugé la version Remotion moins bonne.
5. **La voix est « brian »** (ElevenLabs, par OpenRouter, donc avec la clé
   que Serge a déjà), choisie par Clem sur trois essais.
6. **Le style de référence est la vidéo d'essai du 28 novembre** (« Serge
   se présente », 30 secondes), validée par Clem : des scènes denses
   (objets, émojis, compteur, mouvements secondaires), pas un texte seul
   sur un aplat. Elle est dans l'image de l'atelier, comme exemple à lire
   (`serge/sandbox/image_video/exemple/`).
7. **Une vidéo montre le produit** : l'atelier ouvre le site du produit,
   y tape et y clique comme un visiteur, et en garde des captures à la
   taille d'un téléphone.

**Ce que le banc d'essai a appris**, et que l'atelier applique :

- **Les temps des mots ne viennent pas d'une transcription.** Deux
  modèles de transcription se trompent de 0,05 à 0,25 s sur le début des
  mots, et Clem l'a vu tout de suite (« les animations sont mal
  timées »). Le texte étant connu, on aligne le son sur le texte
  (alignement forcé) : la commande `aligner` rend le début de chaque mot
  à quelques centièmes près. Son modèle est sous licence Apache 2.0 ;
  les modèles MMS de Meta, aussi précis, interdisent l'usage commercial.
- **Tout ce qui se lit tient dans la zone que les applis laissent
  libre** : de 120 à 780 px en largeur, de 288 à 1 248 px en hauteur, sur
  une image de 1 080 × 1 920. Le bas de l'image reste vide exprès.
- **Pas de sous-titres qui répètent un texte déjà à l'écran.**
- **Rien à payer pour les sons et les dessins** : des bruitages du
  domaine public (Kenney, CC0, dix-sept sont dans l'image) et les émojis
  Fluent de Microsoft (licence MIT). La musique des applis est interdite
  pour un contenu promotionnel : une vidéo de Serge n'a que sa voix et
  ses bruitages.

**Comment c'est fait.** Fabriquer une vidéo reprend le chantier du lot 10,
sans rien de propre à la vidéo dans le code de Serge :

- un profil de bac à sable de plus, « video » (page Policy), dont l'image
  est **une image maison** : Serge la construit au premier usage depuis
  `serge/sandbox/image_video/` (`serge/sandbox/images.py`). Elle contient
  le moteur, un Chrome sans écran, ffmpeg et six commandes : `aligner`,
  `controler` (le contrôle automatique et les planches de relecture),
  `capturer` (les captures du site d'un produit), `rendre`, `niveau`,
  `emoji` ;
- trois capacités générales de plus (`serge/sandbox/atelier.py`) :
  « Regarder une image du chantier » (elle revient au modèle comme une
  image), « Garder un fichier du chantier » (la vidéo rendue sort du
  conteneur, est rangée sous `files/` et a sa fiche ; Mission Control la
  sert) et « Dire un texte » (la voix réglée sur la page Policy, famille
  « Vidéo »). La clé d'OpenRouter ne sort pas de Serge : aucun secret
  n'entre dans le conteneur. OpenRouter ne dit pas le prix d'une voix
  dans sa réponse : Serge compte un tarif réglé (0,10 $ pour 1 000
  caractères au départ ; trois essais de 470 caractères ont coûté
  0,054 $), pour que la dépense entre dans le plafond du jour.

**Le pipeline d'une vidéo** (`config/pipeline.yaml`,
`docs/etapes/6-prospection-lourde.md`) reprend la boucle du produit fini
(Q41, Q91) : « Écrire une vidéo » (une ligne de `videos`), « Monter une
vidéo » dans l'atelier, « Contrôler et rendre » sans LLM, « Relire » sur
les planches et le code, trois passages au plus, puis le ticket
« Vidéo ». Trois choses générales s'ajoutent pour cela :

- une commande figée en base peut partir d'un dossier du chantier (le
  paramètre `dir` de « Lancer une commande » et de « Garder un
  fichier ») : c'est ainsi qu'une invocation sans LLM travaille dans le
  dossier de sa vidéo ;
- un type de ticket peut **joindre un fichier** (`joint` : la colonne de
  la ligne qui porte sa fiche) : Discord le reçoit dans le fil du ticket,
  Mission Control le montre dans la carte. Un fichier de plus de 9,5 Mo
  ne part pas sur Discord, et le fil le dit ;
- Clem regarde la vidéo dans Discord et répond par les boutons du
  ticket : « Valider » (il l'accepte et la publie lui-même), « À
  corriger » (elle repart au montage avec ses remarques), « Abandonner ».

L'atelier a 2 processeurs et 6 Go de mémoire (page Policy) : le serveur
est partagé avec d'autres projets.

**Pas encore fait** : une critique du script avant le montage ; les
chiffres d'une vidéo publiée ; les vidéos demandées par le pipeline
lui-même (la branche B2C) ; une vraie mascotte (l'essai a un émoji de
robot). L'image n'a pas encore été construite sur un serveur : ses
commandes ont été essayées une par une sur un poste, hors de Docker, et
le pipeline est testé avec un faux Docker et de fausses commandes.

Corrigé le 29 novembre 2026, au premier essai réel (Clem, sur la
Calculatrice) : l'image ne se construisait pas, parce que le pip de
Debian 12 (23.0.1) n'arrive pas à installer PyTorch ; l'image met pip à
jour d'abord. Le monteur l'a dit dans un ticket de demande, avec la
raison de Docker, sans dépenser la voix. Le bouton « Préparer l'atelier
vidéo » de la première version est retiré : rattaché à une étape, il
n'était affiché nulle part, et le premier montage construit l'image
lui-même. À sa place, Clem a demandé un bouton sur la page Système, là où
étaient les essais : « Essayer l'atelier vidéo » fait une vidéo de bout
en bout sur le business d'essai dont le produit est en vente (la
Calculatrice de l'essai total). C'est un second bouton à côté de
« Lancer l'essai total », que Q99 voulait seul.

Corrigé le 30 novembre 2026, au premier essai réel qui a rendu une vidéo
(45 minutes, 2,82 $, trois passages) : pendant une commande du chantier,
la base restait prise par la tâche, parce que le chantier y écrivait
« allumé » juste avant de lancer la commande, sans l'enregistrer. Une
commande courte ne le montrait pas ; le contrôle et le rendu d'une vidéo
durent cinq minutes. Mission Control, qui écrit à chaque demande,
restait figé sur son dernier état (« Rien en cours »), et l'autre file
échouait à créer ses tâches (« database is locked », 49 fois dans
Mission Control et 25 dans la file ce jour-là). Le chantier enregistre
maintenant ce qu'il écrit avant toute opération longue de Docker, comme
l'interpréteur le fait avant un appel au modèle.

### Q125 — La voix en direct passe par Phonic (demandé par Julien, 28 novembre 2026)

La voix en direct de Serge passait par xAI, puis OpenAI en secours. Julien
a pris une clé chez Phonic, qui fait la parole à parole par WebSocket avec
son propre format de messages. Julien a répondu à deux questions :

1. **Phonic d'abord** : l'ordre des fournisseurs de l'agent vocal devient
   `phonic,xai,openai`. Si Phonic ne répond pas ou refuse la
   configuration, l'appel passe chez xAI, puis OpenAI, puis le secours
   tour par tour, comme avant.
2. **La voix `henri`**, en français (`langue_phonic` : `fr` ; sans elle,
   Phonic écoute en anglais), avec le modèle `phonic-1.1`.

Ce sont des réglages de l'agent vocal en base, modifiables dans Mission
Control ; le code ajoute seulement le transport de Phonic
(`serge/voice/phonic.py`), qui traduit ses messages dans les actions que
le pont vocal connaissait déjà. Le son reste celui du téléphone (8 kHz),
sans conversion, et Phonic détecte lui-même la fin d'un tour de parole.

Julien a aussi décidé de rouvrir les appels dans la prospection (le point 3
de Q114) et de prendre des rendez-vous téléphoniques : décisions Q126 et
Q127.

Pas fait : la clé de Phonic n'est pas dans le fichier des secrets de
l'installation (`schemas/serge.secrets.manifest.yaml`) ; elle se pose à la
main (`docs/installation/PHONE_VOICE_SMS.md`).

### Q126 — Serge démarche au téléphone, même des inconnus (demandé par Julien, 28 novembre 2026)

Q114 avait arrêté les appels : le canal « voice » ne se choisissait plus
pour une campagne, et Q100 faisait demander l'accord de la personne avant
tout appel. Avec la voix de Phonic (Q125), Julien a demandé de rouvrir le
démarchage par téléphone, et la prise de rendez-vous téléphonique. Ce qui
est décidé :

1. **Le canal « voice » se choisit de nouveau pour une campagne.** Le
   texte « Qui est Serge » le dit, et dit aussi qu'au téléphone Serge
   annonce tout de suite qu'il est un agent IA.
2. **Serge appelle aussi des inconnus.** La voix sort des canaux où il
   faut un oui explicite (page Policy, « Accord des gens ») ; les SMS et
   WhatsApp y restent. Les pays et les heures d'appel, et la limite de
   contacts sur 30 jours, sont toujours appliqués par les garde-fous.
   Claude a signalé qu'en France, depuis le 11 août 2026, appeler un
   particulier sans son accord préalable serait interdit, alors qu'appeler
   un professionnel sur son activité reste permis ; Julien a choisi de ne
   pas mettre de limite dans le code : il vérifie la légalité de chaque
   campagne par téléphone. Corrigé le 30 novembre 2026 (demandé par
   Clem) : le registre des appels (`serge/voice/ledger.py`) exigeait
   encore un accord avant tout appel sortant, et refusait les appels de
   prospection (« no_consent_or_contract ») ; il suit maintenant ce
   réglage (`consent_required`, `serge/voice/policy.py`).
3. **Pas encore de rendez-vous promis.** Rien ne planifie un appel à une
   heure convenue : par écrit, Serge ne propose ni ne promet d'appel ni de
   rendez-vous, comme depuis Q114. La prise de rendez-vous téléphonique
   sera conçue à part, puis codée. Corrigé par Q127 (le même jour) :
   Serge prend des rendez-vous téléphoniques et appelle à l'heure dite.

Sur une instance neuve, toutes les modifications de `changes` sont
rejouées : les passages que Q114 ajoutait à « Qui est Serge » et à
« Traiter une réponse » ont été mis au texte d'aujourd'hui, sinon Q114
réinsérerait l'ancien paragraphe à côté du nouveau.

### Q127 — Serge prend des rendez-vous téléphoniques et appelle à l'heure dite (demandé par Julien, 28 novembre 2026)

Julien a validé cette conception, proposée par Claude, sans rappel la
veille ni nouvel essai quand la personne ne décroche pas (pour plus
tard) :

1. **« Traiter une réponse » note le rendez-vous**, par écrit comme
   après un appel (elle lit la transcription d'un appel comme un e-mail).
   Quand la personne accepte un créneau, elle rend la réaction
   « rendez-vous » et trois champs : `rendez_vous_le` (le jour et l'heure,
   heure de Paris), `rendez_vous_numero` et `rendez_vous_but`. Elle propose
   les créneaux de son réglage « creneaux_rendez_vous » (page Policy, au
   départ du lundi au vendredi, 10 h – 12 h 30 et 14 h – 18 h) ; sans
   numéro, elle le demande ; un numéro donné se note avec « Noter une
   adresse ». Sa réponse reprend le jour, l'heure et le numéro.
2. **Une règle d'écriture en base crée l'appel planifié** : un envoi sur
   le canal voix, de sorte `appointment`, avec son heure
   (`touches.scheduled_at`) et son but, que l'agent vocal lit comme « le
   but de l'appel ». Un lien le confie à « Envoyer un message ».
3. **Un envoi qui a une heure attend cette heure** (règle générale du
   code d'envoi). Une heure sans fuseau est une heure de Paris, comme les
   heures d'appel des garde-fous, qui restent appliquées.
4. **Un rendez-vous ne s'annule pas tout seul** : un « merci » de la
   personne entre-temps le laisse partir ; un rendez-vous pris ensuite le
   remplace ; un refus l'annule.
5. **Le type `datetime`** s'ajoute aux types d'un champ de réponse : une
   date et une heure vérifiées par le code ; une heure mal écrite
   (« mardi 10h ») est redemandée au modèle.

Le texte « Qui est Serge » dit qu'il prend des rendez-vous téléphoniques et
qu'il ne fait ni visioconférence ni rencontre. Comme pour Q126, les
passages que Q114 et Q126 ajoutent ont été mis au texte d'aujourd'hui,
pour qu'une instance neuve ne réinsère pas un ancien texte.

### Q128 — Une mise en prod plus courte : la suite en parallèle, un push léger, la fusion automatique (demandé par Julien, 28 novembre 2026)

Le 28 novembre, une mise en prod prenait trois quarts d'heure à une heure
et demie : le hook avant l'envoi faisait tourner toute la suite (un quart
d'heure), la CI la refaisait en série sur un seul processeur (29 minutes),
chaque fusion de quelqu'un d'autre obligeait à recommencer la CI, et
chaque fusion attendait qu'un humain la redemande. Julien a choisi trois
changements, proposés par Claude :

1. **La suite tourne en parallèle** (`scripts/run-tests-parallel.py`) :
   un processus par fichier de test, autant à la fois que de processeurs.
   Toute la suite passe ainsi en 8 minutes sur 12 processeurs ; les trois
   fichiers les plus longs (`test_navigateur`, `test_pipeline_changes`,
   `test_voice_broker`) fixent la durée minimale.
2. **Le hook avant l'envoi est léger** : les gates (ruff, ty, scan des
   secrets) et le test réel du LLM, plus la suite. La CI la lance avant
   de laisser fusionner : un push rouge ne coûte qu'un passage de CI.
3. **La fusion automatique de GitHub est activée** : une fois l'accord
   d'un humain donné (Q77), `gh pr merge --auto --merge` fusionne dès que
   la CI est verte, sans qu'il ait à la redemander.

Pas fait : la règle « la branche doit être à jour avec `main` » reste ; la
lever, en faisant attendre au déploiement la CI de `main`, éviterait de
repasser la CI quand quelqu'un fusionne en même temps. À décider avec
Clem.

### Q129 — Ajouter un canal à une prospection en cours, et des numéros lus sur Apollo (demandé par Julien, 29 novembre 2026)

RelanceFacture est en test léger depuis le 27 novembre, par e-mail
seulement : son plan a été écrit quand le téléphone était fermé (Q114),
et rien ne permettait d'ajouter un canal à un test déjà parti. Julien a
demandé une campagne d'appels pour ce test, avec Apollo pour trouver les
numéros. Ce qui est décidé :

1. **Un bouton sur la fiche du business, « Ouvrir une campagne sur un
   autre canal »** (un champ : le canal). Tout est en base, sans code
   propre : une invocation sans LLM lit la campagne en cours du business
   (« Lire une ligne pour décider ») et écrit une campagne prête sur le
   canal demandé, avec la même phase, la même cible et le même angle ;
   « Une campagne est prête » la fait démarrer comme les autres, avec le
   volume de son canal. Le bouton vaut pour tout business en prospection
   et tout canal branché. Sans campagne en cours, rien ne s'ouvre et un
   ticket d'information le dit.
2. **Une seule campagne en cours par canal et par business** : « Démarrer
   une campagne » annule, avec la raison, une campagne dont le canal en a
   déjà une en cours pour ce business et cette phase (un bouton cliqué
   deux fois).
3. **Pour une campagne d'appels, « Trouver des prospects » cherche le
   numéro professionnel de la personne** : sur Apollo d'abord (un numéro
   affiché en entier compte comme lu sur une page, la fiche Apollo pour
   source ; un numéro masqué ne compte pas), sinon sur le web.

Ce que Claude a signalé, et que Julien a accepté : les personnes déjà
contactées par e-mail ne sont pas appelées (une personne, un canal,
Q117) ; Apollo donnera sans doute peu de numéros pour des indépendants
solos, et son plan gratuit en limite l'affichage (pas vérifié sur le
compte de Serge) ; le test dure jusqu'à la fin de sa dernière campagne.

### Q130 — Un appel à la fois (demandé par Julien, 29 novembre 2026)

La première campagne d'appels (RelanceFacture, Q129) a programmé ses 10
premiers appels à la même seconde, à l'ouverture des heures légales. Le
pont refusait deux appels vers le même numéro, mais rien ne limitait les
appels en parallèle : ils seraient partis ensemble, sans qu'un seul appel
sortant ait encore été entendu avec Phonic. Décidé :

1. **Un réglage, « Appels en même temps, au plus »** (page Policy,
   famille « Canaux », `channels.voice.max_concurrent`, 1 au départ).
2. **La ligne est prise** par un appel sortant qui sonne (composé depuis
   moins de 90 secondes, la sonnerie en dure 60 au plus) ou qu'on a
   décroché et qui n'est pas fini. Un appel demandé à ce moment est
   refusé pour un temps (`line_busy`) et réessaie 2 minutes plus tard,
   comme pour les heures d'appel (Q83).

Limite connue : un appel décroché dont le pont s'arrête avant la fin
(un déploiement, par exemple) tient la ligne jusqu'à une heure ; le
bouton « Débloquer les appels » (page Voix) la libère.

### Q131 — La branche B2C : un second pipeline, pour des particuliers (demandé par Clem, 28 et 30 novembre 2026)

Clem veut une branche B2C : des idées pour des particuliers, vendues par
des vidéos verticales sur TikTok et Instagram à la place de la
prospection. L'atelier qui fabrique ces vidéos a sa décision (Q124) ;
celle-ci dit comment est fait le pipeline B2C lui-même. La proposition
complète, avec les étapes et ce que chacun fait, est la page « Le
pipeline B2C de Serge » (privée, version du 30 novembre).

**Ce que Clem a décidé le 28 novembre :**

1. **Une chaîne complète, sur le modèle du B2B** : chercher des idées
   pour des particuliers, un petit produit gratuit avec les fonctions
   principales, deux ou trois vidéos sur trois jours pour voir si des
   gens viennent et s'en servent, le choix de l'idée, le produit fini (on
   cherchera à le monétiser), puis des vidéos régulières sur ses
   nouveautés, dans la boucle de vie du produit.
2. **Les mêmes outils et la même façon de décrire les invocations** que
   le B2B, tout en base, mais dans des endroits distincts de la base.
3. **Le test** : il est mesuré par les visites pour 1 000 vues et la part
   des visiteurs qui utilisent le produit, et prolongé tant qu'on n'a pas
   environ 2 000 vues.
4. **Vendre par abonnement et à l'unité** ; mesurer l'usage du produit.
5. **Les garde-fous du personnage** : aucun concurrent nommé, aucun
   chiffre inventé ; les humains cochent l'étiquette « contenu généré par
   IA » en publiant.
6. **Suggérer une idée** à Serge, comme pour le B2B.
7. **Deux places de test et une place de produit** pour le B2C, à côté de
   celles du B2B.

**Ce que Clem a décidé le 30 novembre :**

8. **Les vues : Serge les lit lui-même**, sur ses deux comptes, dans son
   navigateur, en lecture seule (« Il peut accéder à son compte via le
   web, il peut donc aller lire les stats lui même »). Claude avait
   recommandé, pour TikTok, sa lecture officielle plutôt que le
   navigateur : les conditions de TikTok interdisent la navigation
   automatisée, et le compte LinkedIn de Serge a été bloqué le
   28 novembre. Clem a choisi le navigateur. La publication reste à la
   main, et rien n'est contourné : devant un captcha, Serge s'arrête et
   appelle un humain (Q48) ; si une appli bloque le compte, un ticket
   demande les vues aux humains.
9. **Un produit en vente** : le point du lundi décide des vidéos, trois
   par semaine au plus (réglable).
10. **Une liste d'attente dans le petit produit** : l'e-mail, donné avec
    l'accord de la personne ; à la mise en vente, Serge écrit aux
    inscrits.
11. **Serge n'arrête jamais une idée testée lui-même.** Il donne les
    résultats et sa recommandation dans un ticket sur Discord, et un
    humain décide ; il peut garder une idée à laquelle il croit, même si
    ses chiffres sont mauvais. Les chiffres du test (2 visites pour 1 000
    vues, 1 visiteur sur 3 qui utilise le produit, au départ) ne sont que
    des repères pour Serge. Le ticket du bilan et celui du choix de
    l'idée attendent la réponse d'un humain : rien ne s'applique tout
    seul.
12. **Le relecteur des vidéos reste sévère** : les vidéos du premier
    essai avaient encore des défauts après trois corrections ; mieux vaut
    peu de vidéos, chères et bonnes.
13. **Séparer aussi les tables du produit.** Le B2C a ses étapes, ses
    invocations, ses liens, ses déclencheurs, ses réglages, ses types de
    tickets et ses tables, y compris celles du produit (plans, critiques,
    constructions, fiches produit, offres). Restent communs : le registre
    des business (`ventures`, une ligne par business, marquée B2B ou B2C),
    les tickets, le chantier, les mises en ligne, les ventes, l'atelier
    vidéo. Les contacts, les campagnes, les e-mails et les appels restent
    au B2B. Claude avait recommandé de ne séparer que le pipeline, et a dit
    le prix de ce choix : deux fois plus de tables et de réglages, et une
    correction de la chaîne de construction à faire deux fois. Il a
    déconseillé une table des business à part : le moteur entier
    (chantier, tickets, couloir d'essai) s'accroche au numéro d'un
    business.
14. **Mission Control montre les deux pipelines à part** : une carte par
    pipeline, et l'étiquette B2B ou B2C partout où un business est nommé,
    pour savoir sur quoi Serge travaille.
15. **Une fiche par étape du B2C**, dans `docs/etapes/b2c-*.md` : six
    nouveaux fichiers, une exception accordée à la règle « pas de nouveau
    fichier Markdown ».
16. **Vérifier que le code est sain avant de construire le B2C.** Le
    relevé de Claude : la règle « le code n'est qu'un interpréteur » tient
    (aucun nom d'invocation, de lien ou de déclencheur dans le code) ;
    Mission Control et quelques capacités à usage unique du B2B s'en
    écartent. Clem a validé trois nettoyages dans la première partie : les
    étapes et les pipelines en base, le test de la charte étendu aux
    étapes, aux outils et aux types de tickets, et aucune capacité à usage
    unique pour le B2C.

**Ce qui est fait le 30 novembre (première partie, lot 17)** :

- les pipelines `b2b` et `b2c` et leurs étapes sont en base (version 66) ;
  le code ne nomme plus aucune étape, et chaque étape dit son icône ;
- une tâche d'une étape du B2C ne lit et n'écrit que des business du
  B2C, et inversement (`serge/trial.py`) ; un pipeline se coupe d'un
  coup ;
- la première étape du B2C : un cycle de recherche d'idées pour
  particuliers, lancé par « Lancer un cycle B2C » (page Écoute) avec
  l'idée qu'un humain suggère ; ses tables (`b2c_cycles`, `b2c_pages`,
  `b2c_ideas`, `b2c_idea_sources`) ; ses idées ont leurs propres statuts
  (`B2C_CANDIDATE`, `B2C_SELECTED`, `B2C_STOPPED`), pour ne jamais prendre
  une place du B2B ni réveiller ses déclencheurs (un business qui passe à
  `KILLED` relance le cycle et le choix du principal du B2B) ; un humain
  arrête une idée par « Arrêter cette idée B2C », sur sa fiche ;
- Mission Control : une carte par pipeline, un bloc par pipeline sur la
  page Écoute, un interrupteur par pipeline, l'étiquette B2B ou B2C sur la
  page En direct, la file, les fiches et la page Économie ; une idée du
  B2C a sa fiche à elle ; un ticket ouvert par une tâche du B2C le dit
  dans son titre (« B2C — ») ;
- `tests/test_regle_interpreteur.py` refuse aussi un nom d'étape, d'outil
  ou de type de ticket du pipeline dans le code, sauf ses exceptions
  listées.

Reste, dans l'ordre : les compteurs de visites et d'usages, le petit
produit gratuit, le test par les vidéos, le choix de l'idée, le produit
fini, la vie du produit. Chaque partie s'essaiera depuis la page Système
avant de servir pour de vrai.

### Q132 — Le pipeline B2C complet, jusqu'à la vie du produit (demandé par Clem, 30 novembre 2026)

Clem veut tout le pipeline B2C d'un coup, y compris la vie des produits
en vente : « on a tous les outils normalement : l'accès web, les comptes
etc. D'ailleurs les comptes web doivent être communs aux deux
pipelines. » Cette décision suit Q131 et en construit le reste.

**Ce que Clem a décidé le 30 novembre au soir :**

1. **L'adresse d'un produit B2C : un sous-domaine de Serge**, gratuit, au
   nom de l'idée (`<nom-de-l-idee>.<domaine de Serge>`). C'est la même du
   petit produit gratuit au produit payant : un seul livrable, `produit`,
   un seul chantier, et la version payante remplace la gratuite à la même
   adresse. Pas d'achat de domaine dans le B2C.
2. **Les vidéos du test : une par jour.** La suivante part un jour après
   la publication de la précédente ; trois jours après la première, Serge
   relève les vues.
3. **Un service client commun** : les e-mails des clients d'un produit
   B2C arrivent à la même boîte et sont traités par la même conversation
   que ceux du B2B (« Traiter une réponse », hors étape). La prospection
   reste au B2B.
4. **Les comptes web sont communs** aux deux pipelines (c'était déjà le
   cas : les comptes TikTok et Instagram de Serge servent au B2B comme au
   B2C). Serge n'a pas de compte Reddit : la recherche B2C fouille X à la
   place.

**Ce qui est fait le 30 novembre (deuxième partie, lot 17)** :

- **les étapes 2 à 6 du B2C sont en base** : 69 invocations, 104 liens,
  16 déclencheurs, 28 outils de plus, et la version 67 de la base (les
  tables du produit B2C, celles du test par les vidéos, et le rang et les
  vues d'une vidéo). Les étapes 2 (petit produit gratuit) et 5 (produit
  payant) reprennent la chaîne du B2B avec leurs propres tables et des
  consignes réécrites pour des particuliers (sur téléphone, sans compte,
  prix toutes taxes comprises, conditions de vente et droit de
  rétractation de 14 jours) ; les étapes 3 (test par les vidéos), 4 (choix
  de l'idée) et 6 (vie du produit) sont propres au B2C. Les fiches
  `docs/etapes/b2c-*.md` disent chaque étape ;
- **les statuts du B2C** : `B2C_CANDIDATE`, `B2C_SELECTED`,
  `B2C_TESTING`, `B2C_KEPT`, `B2C_PARKED`, `B2C_BUILDING`, `B2C_SELLING`,
  `B2C_STOPPED`. Deux places de test (choisie, en test, gardée) et une
  place de produit (en construction, en vente) ;
- **un humain décide à chaque étape où une idée peut s'arrêter** : le
  bilan du test (ticket « Bilan du test » : garder, prolonger, arrêter) et
  le choix de l'idée (ticket « Choix de l'idée » : valider, une autre,
  aucune) attendent sa réponse, sans échéance ;
- **le bouton « Publiée »** sur le ticket d'une vidéo : l'humain qui l'a
  publiée colle ses deux adresses, TikTok et Instagram ; Serge s'en sert
  pour relever les vues. Une vidéo du test pas publiée deux jours après
  sa demande est rappelée par un ticket ;
- **le contrat d'un produit B2C** : il tient ses compteurs
  (`/data/serge/compteurs.json` : visiteurs, usages, inscrits, jour par
  jour), sa liste d'attente avec l'accord de chaque inscrit, et, dans sa
  version payante, une commande qui écrit une fois aux inscrits à la mise
  en vente (`serge-annoncer`). Serge les lit par une capacité générale,
  « Lancer une commande dans un produit en ligne » ;
- **les changements** (`changes`) : une modification qui porte deux
  sortes d'opération (retirer un outil et en ajouter un) est refusée au
  chargement ; elle n'en appliquait qu'une, en silence ;
- **le moteur** : une ligne d'un pipeline ne lance jamais une invocation
  d'une étape de l'autre (une vente d'un produit B2C ne réveille que
  l'enregistrement de vente du B2C), et une table liée à un business ne
  montre à une tâche que les lignes des business de son pipeline
  (`serge/trial.py`) ; la carte d'un pipeline n'entre plus dans les
  étapes de l'autre ;
- Mission Control : la fiche d'une idée B2C montre son plan, ses passages
  de construction, ses vidéos et leurs vues, les compteurs de son
  produit, le bilan de son test et ce qui est en ligne.

**Reste ouvert** :

- **le médiateur de la consommation** : un vendeur à des particuliers
  doit en nommer un dans ses conditions de vente. Julien et Clem le
  choisissent ; les conditions des produits B2C ne le nomment pas tant
  qu'il n'est pas choisi ;
- **essayer le B2C depuis la page Système** avant qu'il serve pour de
  vrai, comme l'essai total du B2B : ce qu'un essai doit simuler (la
  publication des vidéos, leurs vues) est à décider avec Clem ;
- les idées mises de côté par un choix restent proposables sans limite
  de temps (le B2B oublie les siennes après 60 jours).

### Q133 — Des appels qui se passent bien : moins inquiétants, plus courts, sans rappel imposé (demandé par Julien, 1er décembre 2026)

Le 1er décembre 2026, la première campagne d'appels (RelanceFacture, Q129)
a passé 17 appels avec Phonic. Aucun n'a donné de conversation :

- sur un répondeur, Serge parlait par-dessus l'annonce, puis restait en
  ligne jusqu'à la durée maximale (3 minutes), ce qui bloquait les appels
  suivants (un appel à la fois, Q130) ;
- Serge parlait dès le décroché, par-dessus le « allô » de la personne,
  16 secondes d'un trait (« Bonjour Arnaud, je suis Serge, un agent IA, je
  vous appelle parce que je construis un petit service web gratuit… ») :
  les gens raccrochaient après 7 à 9 secondes ;
- un « Allô ? » suivi d'un raccrochage était classé « question » ; sans
  adresse e-mail, la suite était un nouvel appel (Q83) : Serge a rappelé,
  dix minutes plus tard, des gens qui lui avaient raccroché au nez.

Julien a demandé trois choses : plus de rappel après un raccrochage ;
« un raccrochage au nez au moment où il annonce que c'est une IA passe les
gens en liste noire » ; un script d'appel qui fait moins peur, « en
continuant d'annoncer qu'on est un agent bien sûr ». Décidé :

1. **Serge laisse dire « allô »**, 3 secondes au plus (réglage
   `attente_allo_secondes` de « Parler au téléphone »), puis se présente en
   une phrase courte qui finit par une question : « Bonjour monsieur
   Durand, c'est Serge, l'assistant IA de Julien Pesquet. Je vous
   dérange ? » Le nom de famille, jamais le prénom seul ; l'IA dite dès
   cette première phrase ; un humain nommé derrière lui.
2. **Une question avant le produit.** Serge dit pourquoi il appelle cette
   personne (son métier) et pose une seule question sur son quotidien
   (« ça vous arrive, des factures payées en retard ? »). Le produit vient
   ensuite, en une phrase ; ni prix, ni « gratuit », ni « offre » avant
   qu'elle ait montré un intérêt. Un non : il remercie, dit qu'il ne
   rappellera pas et raccroche. Ces textes sont en base : « Début d'un
   appel que Serge passe », la consigne de « Parler au téléphone » et
   celle de « Préparer le premier appel ».
3. **Serge raccroche lui-même.** Son outil « Raccrocher » coupe la ligne
   une fois sa phrase dite : après l'au revoir, ou après un message de
   deux phrases laissé sur un répondeur. Le pont raccroche aussi quand
   plus personne n'a dit un mot depuis 25 secondes (réglage
   `silence_max_secondes`).
4. **La transcription dit comment l'appel s'est fini.** Une ligne par tour
   de parole (Phonic donnait ce que dit la personne un mot par ligne), ce
   que Serge disait quand la ligne a été coupée, et une dernière ligne :
   « (Fin de l'appel après 9 secondes : la personne a raccroché pendant
   que Serge se présentait.) ».
5. **Raccrocher pendant que Serge se présente, c'est une désinscription.**
   Le pont le constate : un appel passé par Serge, coupé avant la fin de
   sa première phrase, par quelqu'un qui n'a pas dit plus de six mots
   (au-delà, c'est l'annonce d'un répondeur ou d'un standard). « Traiter
   une réponse » lit cette dernière ligne et rend « désinscription » : la
   personne est bloquée partout et Julien et Clem sont prévenus, comme
   pour un « STOP » par e-mail (Q79).
6. **Pas de rappel sans demande.** Après un appel, « Traiter une réponse »
   n'écrit une suite sans adresse e-mail que si la personne a demandé à
   être rappelée ; un répondeur est une « absence », sans suite. Cela
   précise Q83.

Un appel mené en voix directe s'écoute depuis la page Voix de Mission
Control : le plan d'appel donne à l'enregistrement le nom de l'appel
(l'UUID d'AudioSocket, qui porte l'heure, le sens et le numéro), et le
pont, qui reçoit cet UUID, note le chemin du fichier au journal des appels.
Pour la campagne du 1er décembre 2026, ce chemin n'était pas noté : Julien
a dû copier les .wav à la main.

Ce qui n'est pas fait : reconnaître un répondeur repose sur le modèle
vocal, à qui Phonic signale le bip.

### Q134 — Un humain peut arrêter une campagne en cours (demandé par Julien, 1er décembre 2026)

Après les appels du 1er décembre (Q133), Julien a demandé de relancer la
recherche de contacts sur Apollo et de « lancer une nouvelle campagne
entièrement avec le nouveau prompt et la nouvelle approche », en faisant
« attention aux conflits avec la campagne actuelle ». Trois conflits :

- une seule campagne en cours par canal et par business (Q129) : tant que
  la campagne d'appels de RelanceFacture tourne, une nouvelle est refusée
  au démarrage, et rien ne permettait de l'arrêter (elle se serait close
  seule vers le 9 décembre) ;
- ses 4 appels qui attendaient seraient partis quand même, avec leur
  ancien but : un premier message ne dépendait pas de l'état de sa
  campagne ;
- ses prospects restés sans réponse auraient été rappelés trois jours
  plus tard, en relance.

Décidé :

1. **Un bouton sur la fiche du business, « Arrêter une campagne »** (un
   champ : le canal). La campagne en cours de ce business sur ce canal
   passe à « annulée », avec la raison « arrêtée par un humain dans
   Mission Control ». Sans campagne en cours sur ce canal, rien ne
   change et un ticket d'information le dit.
2. **Une campagne arrêtée n'envoie plus rien** : ses premiers messages qui
   attendent sont annulés au moment de partir (« campagne arrêtée »), et
   ses prospects ne sont plus relancés. Les réponses à ce qu'une personne
   écrit, et un rendez-vous convenu avec elle, partent toujours. Une
   campagne finie d'elle-même (« terminée ») garde le comportement
   d'avant.
3. **Ce qui est déjà parti reste compté** dans le test du business. Les
   prospects de la campagne arrêtée restent des contacts du business : une
   nouvelle campagne ne les repropose pas (une personne, un canal, Q117).
4. **La dernière campagne de test arrêtée, le test est mesuré**, comme
   quand elle se termine seule.

Une nouvelle campagne s'ouvre ensuite par le bouton de Q129, qui copie la
phase, la cible et l'angle d'une campagne encore en cours du business
(celle par e-mail, pour RelanceFacture).

### Q135 — Le script d'appel après ses premiers appels : la question d'ouverture, la ligne muette, le message coupé (demandé par Julien, 1er décembre 2026)

La campagne d'appels relancée le 1er décembre à 12h30 avec le script de
Q133 a eu 18 appels décrochés en deux heures. Les répondeurs sont traités
en une vingtaine de secondes et plus personne n'est rappelé sans l'avoir
demandé ; une seule personne a répondu à la question de Serge (« Non. »,
puis un au revoir poli). Trois défauts sont apparus :

- « Je vous dérange ? » est une question piège. Deux personnes ont
  répondu « Oui » ; Serge a compris « allez-y » et a continué ;
- trois lignes sont restées muettes après la présentation de Serge (pas
  un mot, pas même « allô ») ; le pont a raccroché après 25 secondes, et
  « Traiter une réponse » a rendu « désinscription » : trois personnes
  mises en liste noire alors que rien ne dit qu'elles ont entendu Serge ;
- sur les six répondeurs où Serge a laissé un message, le message a été
  coupé au milieu d'une phrase (« vous pouvez me rappeler à… »). Phonic
  transmet la demande de raccrocher au début du message, et le pont
  coupait la ligne au plus tard 8 secondes après cette demande.

Décidé :

1. **La question d'ouverture devient « Vous avez une minute ? »** : un
   « oui » veut dire continuer, un « non » arrêter. Le reste de la
   première phrase ne change pas (le nom de famille, l'IA, Julien
   Pesquet).
2. **Seule une personne qui raccroche elle-même est désinscrite.** Un
   appel fini parce que plus personne ne parlait est une « absence »,
   même si Serge s'est présenté : la personne reste dans la prospection.
   La dernière ligne de la transcription dit qui a raccroché ; la consigne
   de « Traiter une réponse » s'y réfère.
3. **Après « Raccrocher », Serge finit toujours sa phrase.** La ligne est
   coupée quand plus personne n'a dit un mot depuis 2 secondes (réglage
   `silence_au_revoir_secondes` de « Parler au téléphone »), comptées
   depuis la demande si elle arrive avant l'au revoir. La limite de
   8 secondes disparaît : les bornes d'un appel restent le silence
   (`silence_max_secondes`) et la durée maximale.

Ce qui n'est pas fait : les trois personnes désinscrites à tort le
restent tant qu'un humain ne les a pas remises dans la prospection ; on ne
sait pas encore pourquoi ces lignes étaient muettes (les enregistrements
sont à écouter, page Voix) ; sur un répondeur dont l'annonce marque une
pause, Serge commence parfois avant le bip, puis reprend son message
après.

### Q136 — Un Serge qui ose : un produit gratuit complet, les demandes des humains gardées, la recherche web du constructeur (demandé par Clem, 1er décembre 2026)

Clem a essayé le B2C sur « Piano Une Fois » et a dû reprendre Serge
plusieurs fois : ses offres et ses produits restaient petits, et il ne
faisait ce qu'on lui demandait qu'après insistance. Trois causes :

- **les consignes poussaient à faire petit** : « fait une chose utile, la
  principale ; le reste attendra la version payante », « Il reste petit »
  (le critique), « un petit produit gratuit faisable vite » (le choix),
  « fais simple et solide » (le constructeur). Le critique coupait ce qui
  dépassait, et le concepteur suivait ;
- **les demandes des humains se perdaient** : une consigne (« revoir le
  plan » après un essai, « à corriger » sur un plan) n'arrivait qu'au
  tour suivant de la conception. Les tours de critique d'après ne
  l'avaient plus, et une nouvelle consigne remplaçait la précédente au
  lieu de s'y ajouter. Le B2B avait le même défaut ;
- **le constructeur ne cherchait pas sur le web** : son chantier est
  relié à internet (il télécharge, clone, installe), mais il n'avait
  aucun outil de recherche, seulement des adresses connues de mémoire.

Décidé :

1. **Le produit gratuit est complet**, au niveau des meilleurs produits
   du marché : ni version réduite ni démonstration. La version payante
   ajoute autre chose (un service en plus, du confort, du volume) sans
   rien retirer au gratuit. Le POC du B2B devient aussi un vrai produit,
   complet sur ce qu'il fait. Les consignes du choix, de la conception,
   de la critique, de la construction et de la relecture, en B2C comme en
   B2B, vont dans ce sens : la technique n'est jamais une raison de faire
   moins, et le critique ne propose jamais de retirer une fonction pour
   faire plus simple.
2. **Les demandes des humains sont toutes gardées.** Un outil de lecture
   général, « Ce que les humains ont demandé » (`consignes_des_humains`),
   rend chaque réponse écrite aux tickets d'un business, avec sa date :
   le concepteur, le critique, le constructeur et le relecteur du POC et
   du produit, dans les deux pipelines, le reçoivent d'office. Une demande
   tient jusqu'à ce qu'un humain dise le contraire ; la plus récente
   l'emporte.
3. **Les quatre constructeurs cherchent sur le web** : « Chercher sur le
   web public » (20 recherches par tâche) et « Lire l'aperçu d'une page »
   (300 lignes). Leurs consignes disent que le chantier est relié à
   internet, et qu'il faut tester avec de vraies données téléchargées,
   pas seulement des données simulées.
4. **L'alerte d'un plafond de dépense atteint nomme sa tâche et son
   business** (depuis la décision Q142, c'est le ticket « Tâche
   échouée : « Construire le petit produit B2C » pour Piano Une Fois »,
   avec le plafond dans son erreur). Le 1er décembre, la deuxième
   construction de Piano Une Fois a dépassé les 9 € permis par tâche, et
   son alerte a été avalée : une alerte du 15 novembre, du même titre,
   était encore « en discussion ». Le plafond d'une tâche passe à 25 €
   sur le serveur (réglage « Dépense maximale d'une tâche », page Policy).

Les modifications `q136_*` de `config/pipeline.yaml` portent ces
changements sur une instance existante, une seule fois ; un passage
changé dans Mission Control est gardé.

Ce qui n'est pas fait : les titres des invocations et de l'étape gardent
« petit produit » ; Kaggle et les services qui demandent un compte
passent toujours par « Brancher un service gratuit » (ni carte bancaire,
ni connexion « avec Google »).

### Q137 — Un faux micro pour essayer un produit qui écoute (demandé par le relecteur de Piano Une Fois, validé par Clem, 1er décembre 2026)

Le relecteur de « Piano Une Fois », un jeu de piano qui écoute les notes
au micro, ne pouvait pas jouer une partie : toucher « Jouer maintenant »
le ramenait à l'écran d'accueil. Il a demandé « un navigateur de test avec
un faux micro », le moyen de choisir le son entendu, et d'accorder ou de
refuser le micro. Essais sur le serveur, dans des conteneurs jetables :
le navigateur sans écran (« headless-shell ») n'a pas de micro du tout
(« Not supported ») ; un Chromium complet, lancé avec un faux micro qui
joue un fichier WAV, entend ce fichier (441 Hz mesurés pour un son de
440 Hz), et le relit chaque fois qu'une page ouvre le micro.

Décidé :

1. **Le vrai Chrome a un faux micro.** Il est lancé avec
   `--use-fake-device-for-media-stream` et
   `--use-file-for-fake-audio-capture=/tmp/serge-micro.wav` (au départ, un
   silence), et `--deny-permission-prompts` : une demande de permission
   est refusée d'office, au lieu d'attendre un clic que personne ne fera.
2. **« Brancher un faux micro »** (`navigateur_micro`, capacité
   `fake_microphone`, `serge/sandbox/micro.py`) fait passer la session au
   vrai Chrome, à la même adresse, y pose le fichier WAV voulu (un chemin
   du site ouvert, lu par la page elle-même, ou l'adresse d'un autre site
   public ; sans fichier, du silence), et accorde le micro au site de la
   page, ou le lui retire. Les quatre relecteurs l'ont, et leurs consignes
   disent de changer de son pour chaque cas et d'essayer le micro refusé.
3. **Les constructeurs laissent des sons de test** : un produit qui se
   sert du micro met sous `/test/` quelques fichiers WAV (un bon usage,
   des erreurs, du bruit ou une voix, du silence).

Les modifications `q137_*` de `config/pipeline.yaml` portent ces
changements sur une instance existante. L'image du vrai Chrome change :
elle est reconstruite au premier usage, et le conteneur refait (son
profil reste).

### Q138 — Des consignes et des fichiers à tout instant ; des constructeurs à 300 tours et aux commandes courtes (demandé par Clem, 2 décembre 2026)

Pendant les constructions de « Piano Une Fois », Clem voulait corriger
Serge sans attendre la fin d'un passage, et lui donner des fichiers (un
enregistrement de son piano, dont le Sol 4 est faux). Une construction
s'est aussi arrêtée à ses 200 tours d'outils, et des commandes de plus de
cinq minutes faisaient perdre le cache du modèle : tout l'historique,
environ 270 000 jetons, était relu au prix fort.

Décidé (choix de Clem du 2 décembre) :

1. **« Envoyer à Serge »**, sur la fiche de chaque business dans Mission
   Control : une consigne, avec des fichiers si on veut (100 Mo au plus
   chacun, tous types). Elle est notée dans `consignes` (version 68), les
   fichiers dans `files/<business>/fichiers-des-humains/`.
2. **La tâche en cours la reçoit tout de suite** : avant son prochain
   appel au modèle, à la fin de son historique, précédée d'un texte réglé
   en base (« Un humain vient de t'envoyer une consigne… »,
   `consigne_humaine` ; les fichiers, `consigne_fichiers`). Elle ne
   s'arrête pas, et le début de son historique reste en cache.
3. **Les tâches suivantes la lisent** : « Ce que les humains ont demandé »
   lit la vue `demandes_des_humains`, qui réunit les réponses aux tickets
   et les consignes. Une modification d'un genre nouveau,
   `retarget_read_tool`, fait changer de table un outil de lecture déjà en
   base.
4. **Les fichiers arrivent dans les chantiers** du business, dans
   `/work/fichiers-des-humains/`, copiés quand un chantier s'allume s'ils
   ont changé.
5. **Les quatre constructeurs** (POC et produit, B2B et B2C) ont 300 tours
   d'outils par passage, au lieu de 200, et une règle : chaque commande
   rend la main en moins de quatre minutes ; un calcul plus long tourne en
   arrière-plan, sa sortie dans un fichier, et se suit par des commandes
   courtes. Cette règle avait été ajoutée à la main sur le serveur au
   constructeur du B2C ; elle est maintenant dans le dépôt, pour les quatre.

Les constructeurs n'ont toujours pas de navigateur (lot 11), à la demande
de Clem : seulement la recherche web et la lecture d'une page par une
simple requête (Q136). Sur le serveur, « Dépense maximale d'une tâche » et
« Modèles, par jour » sont passés à 30 € (réglages, page Policy).

### Q139 — Serge apprend de ses corrections ; des vidéos drôles, réécrites par leur auteur (demandé par Clem, 4 décembre 2026)

Après un ou deux jours sur « Piano Une Fois » et ses vidéos, Clem
constatait que Serge refaisait les erreurs qu'on lui avait déjà
corrigées. Ce qu'on a trouvé :

- **Aucune leçon en base.** Seule « Tirer la leçon d'un business arrêté »
  en proposait, et aucun business ne s'était arrêté. Les neuf corrections
  écrites de Clem (le test, le plan et les vidéos de Piano, une vidéo de
  la Calculatrice) n'avaient rien appris à Serge.
- **Les vidéos.** « À corriger » allait au monteur, jamais à l'auteur :
  le texte dit restait le même, et chaque remarque écrasait la
  précédente. Le prompt de l'auteur donnait un ton de pub, pas celui de
  TikTok ; le relecteur ne jugeait que l'image. Le relecteur d'une vidéo
  avait d'ailleurs demandé, par un ticket de demande, de quoi modifier la
  fiche de la vidéo.
- **Les produits.** Rien dans les prompts ne demandait un produit beau
  ni agréable : Clem a dû le redemander (« le site fait très cheap »).

Décidé (choix de Clem du 4 décembre) :

1. **« Noter une leçon »**, un outil donné à toutes les invocations :
   elles notent elles-mêmes ce qu'elles ont appris, sans attendre d'être
   corrigées, pour elles seules, pour leur étape ou pour tout Serge. Le
   prompt de chacune l'invite à se poser la question presque à chaque
   tâche, sans noter ce qui ne vaut que pour ce produit (`serge_texts`,
   `lecons_a_noter`). Ses leçons gardées arrivent avec la consigne de les
   appliquer dès le premier jet (`lecons_entete`).
2. **Une leçon après chaque correction** : « À corriger » ou « Revoir le
   plan » avec un texte lance « Tirer une leçon d'une reprise », qui en
   propose toujours au moins une, sans trop généraliser.
3. **Le ticket « Leçon »** a trois boutons : « Garder », « Réécrire » (avec
   des précisions ; « Réécrire une leçon » en écrit une nouvelle, qui
   revient dans un ticket) et « Jeter ». Il n'arrête rien. Ses deux
   invocations sortent de l'étape « Retours » du B2B : une leçon d'un
   business B2C n'ouvrait pas son ticket.
4. **Les vidéos** : toute correction (d'un humain ou du relecteur) va à
   l'auteur, « Réécrire une vidéo », qui met à jour la fiche (le texte,
   les plans, la légende), puis au montage, qui fait dire le texte tel
   quel. L'auteur, le monteur et le relecteur lisent toutes les remarques
   des humains sur les vidéos du business. Le ton est celui de TikTok :
   Serge parle comme un pote, une IA qui a codé un truc pour que tu
   arrêtes de payer pour rien ; il clashe la catégorie et ses prix sans
   nommer aucune marque ni aucun concurrent (choix de Clem), drôle, et
   la vidéo se comprend tout de suite. Le relecteur juge aussi le ton.
   C'est la réponse au ticket de demande du relecteur.
5. **Les produits** : les quatre constructeurs font du premier coup un
   produit beau, agréable pour la personne visée à sa première
   utilisation, et solide sur de vraies données ; les quatre relecteurs
   le jugent ainsi ; les quatre concepteurs prévoient un produit qui
   convainc dès le premier essai.

Écarté, à la demande de Clem : des règles trop précises (pas de
métaphore à expliquer, la fluidité avant la précision, un seuil
technique), qui auraient généralisé ce qui ne valait que pour Piano.

Après la mise à jour, les neuf corrections passées sont rejouées : elles
proposent leurs leçons dans des tickets « Leçon ». La consolidation, qui
relira le journal, n'est toujours pas branchée.

### Q140 — Des notes à chaud, des leçons tirées à la fin de chaque épisode, adressées à ceux qu'elles concernent (demandé par Clem, 6 décembre 2026)

Après Q139, Clem a reçu onze leçons pour une seule vidéo : certaines se
répétaient, d'autres ne valaient que pour un détail de cette vidéo, et
garder tout ce flot risquait de noyer le contexte de chaque invocation.
Ce qu'on a trouvé : chaque invocation était poussée à noter une leçon
« presque à chaque tâche », au moment même où elle travaillait, sans voir
ce que les autres notaient ; chaque correction en proposait d'office ;
et toute leçon gardée allait à tout un pan de Serge, sans limite.

Décidé (choix de Clem du 6 décembre) :

1. **Des notes, pas des leçons, pendant le travail.** « Prendre une
   note », donné à toutes les invocations, remplace « Noter une leçon » :
   ce qui a fait galérer, une erreur corrigée, une astuce. Personne ne
   valide une note. Une invocation relit ses notes de l'épisode en cours
   à ses passages suivants.
2. **Des épisodes.** Chaque étape de la chaîne est un épisode, clos par
   sa validation, sinon par sa dernière invocation ; une vidéo est un
   épisode, jusqu'à sa validation ; l'arrêt d'un business clôt toutes
   ses notes ; le travail continu (les conversations, la vie des
   produits en vente) est relu chaque jour.
3. **À la fin d'un épisode**, « Tirer les leçons d'un épisode » relit
   toutes les notes avec du recul, et propose de 0 à 3 leçons, chacune
   à des invocations précises : une astuce technique au seul intéressé,
   dite avec un peu de recul ; une leçon plus large à toutes celles
   qu'elle concerne. Sa consigne : généraliser, rejeter ce qui est trop
   spécifique, ne rien répéter.
4. **Au plus 5 leçons par invocation** (réglage de la page Policy), pas
   de plafond pour tout Serge. Quand un humain en garde une de plus, la
   plus ancienne de chaque destinataire s'en va. « Tirer les leçons d'un
   épisode » le sait et voit les leçons de chaque invocation : il reprend
   dans la nouvelle l'essentiel de celle qui partirait, ou dit ce qu'elle
   remplace. Une même leçon peut aller à plusieurs invocations.
5. **Clem valide chaque leçon**, par le ticket « Leçon », qui montre à
   qui elle va et ce qui partirait ; les notes, non.
6. **Les anciennes leçons** sont reformulées par un premier « Tirer les
   leçons d'un épisode », lancé à la main après la mise à jour ; elles
   restent données jusqu'à ce que Clem garde leur reprise.

Retirés : « Noter une leçon », « Tirer une leçon d'une reprise » (une
correction ne propose plus de leçon à chaud ; ce que les humains ont
demandé est relu à la fin de l'épisode), « Tirer la leçon d'un business
arrêté » (remplacé par « Noter ce qu'apprend un business arrêté »,
dont les notes sont relues aussitôt) et l'ancienne « Réécrire une
leçon ».

### Q141 — Un humain valide l'idée B2C que Serge choisit ; l'idée suggérée passe en premier ; un site gratuit peut vivre de la publicité (demandé par Clem, 6 décembre 2026)

Clem a lancé un cycle B2C avec une idée détaillée : un site drôle de
mini-jeux sur l'élection présidentielle de 2027, financé par la
publicité. Serge a choisi Rythme Piano, une idée d'un cycle du
1er décembre qui n'avait pas été retenue, alors que Piano Une Fois était
déjà en test. Ce qu'on a trouvé : les deux formulateurs ne lisaient pas
le texte de guidage du cycle, et leur consigne ne connaissait que des
services payants ; voyant des sites gratuits et personne qui paie, ils
n'ont écrit aucune idée. Le choix, lui, voyait toutes les candidates en
base, de tous les cycles.

Décidé (choix de Clem du 6 décembre) :

1. **Un ticket « Idée B2C à valider »** (`B2C_IDEE`) après chaque choix,
   avant la conception du produit gratuit, sans échéance : il montre
   l'idée, ses preuves, l'idée suggérée et les autres idées du cycle.
   « Valider » lance la conception ; « Choisir un autre » prend l'idée du
   même cycle dont on écrit le nom (celle de Serge redevient candidate ;
   un nom introuvable prévient et rouvre le ticket) ; « Arrêter le
   business » arrête l'idée, et une recherche repart comme après tout
   arrêt.
2. **Le choix ne regarde que les candidates de son cycle.** Une idée
   qu'un cycle n'a pas choisie reste en base, visible, et sert à éviter
   les doublons, mais n'est jamais reprise.
3. **L'idée suggérée passe en premier.** Les formulateurs et le choix
   lisent le texte de guidage ; une idée suggérée s'écrit même sans
   preuve que des gens paient.
4. **Un site gratuit qui vivra plus tard de la publicité** est une idée
   B2C. La publicité n'est pas encore en place : la fiche le dit à la
   place du prix de Serge.
5. **Le monteur des vidéos passe au niveau smart** (Sonnet), pour son
   coût ; la vidéo de la Calculatrice avait été montée ainsi.

Pas fait : après le test, la suite du B2C (la version payante, ses
offres et Stripe) suppose toujours un produit payant. Pour un site
financé par la publicité, elle reste à décider quand la publicité
existera.

### Q142 — Toute tâche en échec prévient sur Discord, et se relance d'un clic (demandé par Clem, 10 décembre 2026)

Le 7 décembre, Clem a demandé des corrections sur Politidle (« À
corriger » : l'hémicycle du 4e jeu, des lois mieux détaillées, une
interface moins neutre). La reconstruction est partie le 8 décembre à
1 h 10, a travaillé 52 minutes (9,55 $), puis la connexion avec Anthropic
a été coupée au milieu d'une réponse (« Connection reset by peer ») : la
tâche est passée en échec, sans rien dire à personne, et la chaîne s'est
arrêtée là. Clem a demandé que ce soit systématique : une notification
sur Discord dès qu'une tâche échoue, et un journal des tâches échouées
dans Mission Control pour les relancer facilement, dans les pages qui
existent.

Décidé (choix de Clem du 10 décembre) :

1. **Chaque tâche en échec ouvre un ticket « Tâche échouée »** (`TACHE_ECHOUEE`),
   sur Discord et dans Mission Control, avec sa tâche, son business et
   son erreur, sans échéance. « Relancer » la fait repartir avec sa
   suite, comme « Repartir d'ici » (décision Q99) ; « Laisser » ferme le
   ticket et la tâche reste en échec. « Repartir d'ici » depuis la fiche
   de la tâche ferme aussi son ticket. Une relance refusée (son
   invocation est éteinte, par exemple) ouvre un ticket d'information
   avec la raison.
2. **Un seul message tant qu'il attend.** Un ticket par invocation et
   par business : tant qu'il attend, les échecs suivants le mettent à
   jour (la dernière erreur, combien de fois), sans nouveau message, et
   « Relancer » repart du dernier échec.
3. **« Échouées à relancer » sur la page En direct**, sous la file
   d'exécution, seulement s'il y en a : un clic ouvre la liste, avec
   les mêmes boutons que sur Discord.

Ce ticket remplace l'alerte « Plafond de dépense atteint » (décision
Q136, point 4) : une tâche qui dépasse son plafond échoue, et son ticket
« Tâche échouée » nomme la tâche, le business et le plafond. Les échecs
d'avant ce changement n'ont pas de ticket et ne sont pas dans la liste.

Pas fait : réessayer tout seul un appel au modèle coupé par le réseau ;
Clem n'en a pas voulu pour l'instant.

### Q143 — Les invocations qui font les vidéos cherchent sur le web (demandé par Clem, 14 décembre 2026)

Clem a demandé si l'IA qui fait les vidéos TikTok avait accès à
internet. Réponse : non pour l'auteur (« Écrire une vidéo », « Réécrire
une vidéo »), qui ne lisait que la base ; le monteur avait un atelier
relié à internet (polices, émojis, captures du site) mais aucun outil
de recherche ; le relecteur non plus ; seul « Relever les vues sur
TikTok » va sur TikTok, avec le vrai Chrome.

Décidé (Clem, 14 décembre) : l'auteur, le monteur et le relecteur
reçoivent « Chercher sur le web public », la recherche web d'Anthropic
(décision Q115), cinq recherches au plus par tâche ; pas de navigateur.
Leur consigne dit à quoi elle sert : l'auteur et le relecteur, voir ce
qui se fait en ce moment sur TikTok (le relecteur, aussi vérifier ce que
la vidéo affirme) ; le monteur, une référence technique ou une idée de
mise en scène. Une recherche coûte environ 0,012 $.

### Q144 — Un Serge plus ambitieux : son harnais réparé, des sites qui se regardent, des vidéos par scènes préfaites (demandé par Clem, 14 décembre 2026)

Clem trouvait Serge peu ambitieux, fade et cher à côté de Claude Code,
et a demandé une enquête sur l'état de l'art (harnais, consignes,
outils, environnement), puis une seule grosse PR pour que les sites
fassent professionnel et que les vidéos TikTok soient meilleures et moins
chères. L'enquête (un document partagé hors du dépôt) a trouvé surtout :
une boucle qui jetait la réflexion du modèle à chaque tour et rejouait
tout l'historique, des captures qui restaient dans le contexte jusqu'à
la fin, des constructeurs qui n'avaient jamais vu leur produit, aucune
direction artistique, et des vidéos écrites entièrement à la main à
chaque fois (cher et inégal).

Décidé (Clem, 14 décembre) :

1. **Le harnais, réparé** (la comparaison avec l'Agent SDK d'Anthropic
   viendra après) :
   - un appel direct à Anthropic garde sa réflexion d'un tour à l'autre :
     l'historique ne fait que s'allonger, et chaque réponse repart telle
     qu'elle est venue ;
   - Anthropic gère le contexte : au-delà de 100 000 jetons, les vieux
     résultats d'outils s'effacent (les 5 derniers restent) ; au-delà de
     180 000, l'historique est résumé. Réglages page Policy, « Appels
     LLM » ;
   - une capture reste dans le résultat de l'outil qui l'a prise, et s'en
     va avec lui ;
   - la réflexion se règle par invocation (page LLM, « Réflexion ») :
     moyenne pour le monteur et les relecteurs, sur qui Sonnet réfléchit
     de nouveau ; les autres gardent celle de leur modèle ;
   - lire, écrire et modifier un fichier deviennent un seul éditeur, au
     format de celui qu'Anthropic connaît (voir, créer, remplacer un
     passage, insérer) ; le relecteur d'une vidéo l'a en lecture seule.
2. **Les constructeurs se regardent** : le chantier part de l'image de
   l'atelier (un Chrome sans écran, « capturer », les guides). Le
   constructeur capture son produit sur téléphone et sur ordinateur,
   regarde chaque écran et chacun de ses états, et le critique comme un
   directeur artistique, d'après un guide de design
   (`/opt/atelier/guides/design.txt`, adapté du skill frontend-design
   d'Anthropic). Le concepteur écrit une direction artistique dans le
   plan, le constructeur la suit, le relecteur note le design de 1 à 5.
   Pas de navigateur qu'il pilote : Q136 tient sur ce point, et « n'essaie
   pas le produit dans un navigateur » devient « regarde-le par des
   captures ». Un chantier né sur une autre image est refait sur la
   bonne, ses fichiers gardés.
3. **Les vidéos, par scènes préfaites** (HyperFrames 0.10.44) :
   - quatorze scènes paramétrées et éprouvées sont dans l'atelier
     (`serge/sandbox/image_video/scenes/`) ; le monteur écrit
     `montage.json` (les scènes, leurs variables, le mot de la voix où
     chacune commence et où tombent ses temps forts) et « assembler »
     écrit le projet ;
   - une scène sur mesure seulement quand aucune ne convient, avec ce qui
     existe : les guides du moteur, son catalogue d'effets et de
     composants (licence Apache 2.0, jamais une vraie marque), le web ;
   - une scène sur mesure d'une vidéo relue « bon » rejoint la
     bibliothèque de Serge (`files/scenes/`, table `video_scenes`) : les
     vidéos suivantes s'en servent, et la page Système la montre et la
     retire ;
   - des mots-clés à l'écran, calés sur le mot de la voix qui les dit
     (revoit Q139 : pas de sous-titres, mais quelques mots qui comptent,
     jamais un texte déjà à l'écran) ;
   - deux passages de montage et de relecture au plus, au lieu de trois.
4. **Pas d'essai payant avant la fusion** ; seulement un essai de l'API
   depuis le serveur, pour moins de 0,50 $, dans un dossier temporaire.

Pas fait : la comparaison avec l'Agent SDK ; le coût de chaque livrable
par sorte de jeton dans Mission Control.
