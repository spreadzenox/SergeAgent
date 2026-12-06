#!/usr/bin/env python3
"""Ce que la page SQLite de Mission Control dit de chaque table."""

from __future__ import annotations

# role court, remplie par, sort vers, détail
CATALOGUE: dict[str, tuple[str, str, str, str]] = {
    'capabilities': (
        'Ce que le code sait faire : lire la base, chercher sur le web…',
        'Le code, au démarrage.',
        'Les outils et les invocations sans LLM.',
        'available = 0 : la capacité a été retirée du code.',
    ),
    'invocations': (
        'Chaque invocation, avec ou sans LLM, et tous ses réglages.',
        'pipeline.yaml au départ, puis Mission Control.',
        'Le runner, qui lit ces réglages pour chaque tâche.',
        'deleted_at rempli : supprimée, jamais recréée au démarrage.',
    ),
    'invocation_settings': (
        'Les réglages d’une invocation : nombre d’idées, nombre à choisir…',
        'pipeline.yaml au départ, puis la page Policy de MC.',
        'Le prompt ({nom}), le format de la réponse, l’écriture, les outils.',
        'policy = 1 : modifiable en direct sur la page Policy ; garde la'
        ' valeur précédente.',
    ),
    'table_quotas': (
        'Les quotas d’une table : au plus N lignes dans tel état.',
        'pipeline.yaml au départ, puis la page Policy de MC.',
        'Le code d’écriture générique (refus au-delà du quota).',
        'Exemple : au plus 3 business choisis pour un POC. Garde la'
        ' valeur précédente.',
    ),
    'table_views': (
        'Ce qu’une invocation peut voir de chaque table : titre, ordre.',
        'pipeline.yaml au départ.',
        'L’interpréteur : version courte donnée d’office, outils de lecture.',
        'order_column : la colonne des plus récentes (données en premier).',
    ),
    'table_view_columns': (
        'Les colonnes lisibles de chaque table, et sa version courte.',
        'pipeline.yaml au départ.',
        '« Lire les tables que je vois » ; la version courte (short = 1).',
        'Une colonne absente n’est jamais lue par une invocation.',
    ),
    'invocation_compare_tables': (
        'Les tables à comparer ajoutées ou retirées pour une invocation.',
        'pipeline.yaml au départ, puis la fiche de l’invocation dans MC.',
        'L’interpréteur (par défaut : les tables où elle écrit).',
        'included = 1 ajoute la table, 0 la retire.',
    ),
    'event_rows': (
        'Quel événement du journal concerne quelle ligne.',
        'Chaque écriture d’invocation, et les événements d’un business.',
        '« Lire l’historique » d’une ligne.',
        'Les anciens événements ont été repris à la migration v27.',
    ),
    'task_seen_tables': (
        'Ce qu’une tâche a reçu pour comparer : lignes données, laissées.',
        'L’interpréteur, avant l’appel au modèle.',
        'Fiche d’une tâche.',
        'table_name = lessons pour ses leçons.',
    ),
    'invocation_tools': (
        'Les outils de chaque invocation : lus d’office ou appelables.',
        'pipeline.yaml au départ, puis Mission Control.',
        'Le prompt de l’invocation et ses appels d’outils.',
        'mode = given : lu avant l’appel ; callable : le modèle décide.',
    ),
    'invocation_writes': (
        'Où chaque invocation écrit sa réponse, et comment.',
        'pipeline.yaml au départ, puis Mission Control.',
        'Le code d’écriture générique.',
        'Une ligne par table visée ; les colonnes sont dans'
        ' invocation_write_values.',
    ),
    'links': (
        'Les liens entre invocations : qui passe la main à qui.',
        'pipeline.yaml au départ, puis Mission Control.',
        'Le runner, à la fin de chaque tâche.',
        'mode = per_row : une tâche par ligne écrite.',
    ),
    'triggers': (
        'Ce qui lance une invocation : une ligne écrite, une heure, un bouton.',
        'pipeline.yaml au départ, puis Mission Control.',
        'Le runner.',
        'event = every, at, row_written ou button.',
    ),
    'tasks': (
        'La file des tâches : une tâche lance une invocation.',
        'Les liens, les déclencheurs et les boutons.',
        'Le runner, deux files en parallèle.',
        'Les paramètres de chaque tâche sont dans task_params.',
    ),
    'task_inputs': (
        'Ce qu’une tâche a lu d’office : lignes données, lignes laissées.',
        'L’interpréteur, avant l’appel au modèle.',
        'Fiche d’une tâche.',
        'Une ligne par lecture donnée d’office.',
    ),
    'writable_tables': (
        'Les tables qu’une invocation a le droit d’écrire.',
        'pipeline.yaml au départ.',
        'Le code d’écriture générique (refus sinon).',
        'Colonnes permises dans writable_columns.',
    ),
    'status_transitions': (
        'Les changements de statut permis, par table et colonne.',
        'pipeline.yaml au départ.',
        'Le code d’écriture générique.',
        'Exemple : CANDIDATE → POC_SELECTED ; tout autre passage est refusé.',
    ),
    'dedup_rules': (
        'Comment repérer un doublon dans une table.',
        'pipeline.yaml au départ.',
        'Le code d’écriture générique (ligne écartée, notée au journal).',
        'method exact ou shared_words (un seuil en %).',
    ),
    'queues': (
        'Les deux files : conversations et travaux.',
        'pipeline.yaml au départ ; le coupe-circuit de MC.',
        'Les deux programmes serge-queue.',
        'enabled = 0 : la file ne prend plus de tâche.',
    ),
    'schema_version': (
        'Version du schéma. Si ça dérive, Health le dit.',
        'Migration au boot.',
        'Health (alerte schéma).',
        'Une ligne : le numéro appliqué. Pas de métier ici.',
    ),
    'ventures': (
        'Les business, de leur découverte à leur fermeture. Une ligne par business.',
        'Étape 1 (découverte, choix), puis le cycle de vie.',
        'campaigns, contacts, transactions, venture_sources.',
        'lifecycle = le statut : CANDIDATE, POC_SELECTED, SMOKE_…, FULL_…',
    ),
    'contacts': (
        'Une fiche par personne, dans un business : où elle en est.',
        '« Ajouter un prospect », « Créer un contact », réponses reçues.',
        'contact_addresses, touches, inbound_events, campagnes.',
        'funnel_state = l’étape du prospect, regime = qui a écrit en premier.',
    ),
    'contact_addresses': (
        'Les adresses d’une personne : une ligne par adresse, jamais écrasée.',
        '« Ajouter un prospect », « Noter une adresse ».',
        'Envois (e-mail, appel), relève de la boîte mail.',
        'channel = email, phone ou un réseau. active = 0 : ne plus écrire là.',
    ),
    'campaigns': (
        'Une campagne : un business, une phase et un canal.',
        'La conception du POC, « Préparer la prospection lourde ».',
        'touches, « Suivre une campagne », le compte rendu du test.',
        'phase : smoke ou full. n_target : les prospects visés.',
    ),
    'touches': (
        'Chaque geste sortant : un e-mail, un SMS, un appel.',
        'Workers send / voice.',
        'events, inbound (si réponse), jauges quota.',
        'idempotency_key empêche le double envoi.',
    ),
    'inbound_events': (
        'Ce qui revient : réponse, bounce, « stop ».',
        'Collecte boîte, Discord, voix.',
        'classify_reply, tickets, funnel_state.',
        'signal + classe. C’est l’entrée de la conversation.',
    ),
    'consents': (
        'Droit d’écrire / d’appeler. Hashé, révocable.',
        'Opt-in, base légale.',
        'Garde-fous canal (blocage si révoqué).',
        'Jamais le contact en clair : subject_hash.',
    ),
    'blocklist': (
        'Interdits : ne plus toucher ce sujet sur ce canal.',
        'Opt-out, owner, garde.',
        'Workers send (refus).',
        'Raison + date. Fail-closed.',
    ),
    'transactions': (
        'L’argent : draft → payé. Une intent Stripe = une ligne.',
        'Collect, Stripe, dunning.',
        'Économie, lignée euro, caisse.',
        'amount_eur + status. La preuve d’encaissement.',
    ),
    'events': (
        'Le journal append-only. Rien ne s’écrase.',
        'Tous les acteurs (tâches, écritures, gardes, MC).',
        'Feed, preuves, mémoire.',
        'type + payload_json. Chaque écriture et chaque refus y sont notés.',
    ),
    'tickets': (
        'Ce que toi seul peux trancher (un plan, un brouillon, un guichet).',
        'Gardes, LLM hors bornes, owner.',
        'Discord, page Décisions, actes MC.',
        'state OPEN/APPROVED… expiry_at pour l’urgence.',
    ),
    'ticket_events': (
        'Fil d’un ticket : qui a dit quoi, quand.',
        'MC, Discord, système.',
        'Carte ticket, parité Discord.',
        'Append-only comme events, mais scopé ticket.',
    ),
    'ticket_types': (
        'Les types de tickets : boutons, délai, décision par défaut.',
        'config/ticket-types.yaml (types nouveaux), Mission Control.',
        'Création des tickets, cartes Discord, page Décisions.',
        'expiry_minutes vide : pas d’expiration. Le reste est dans spec_json.',
    ),
    'discord_admins': (
        'Les administrateurs Discord de Serge (décision Q86).',
        'Mission Control (page Décisions), Julien au premier démarrage.',
        'Le bot Discord : chaque ticket les mentionne ; eux seuls tranchent.',
        'user_id : l’identifiant Discord, copié en mode développeur.',
    ),
    'ticket_posts': (
        'Le fil de chaque ticket dans le forum Discord « tickets ».',
        'Le bot Discord, à l’ouverture du fil.',
        'Le bot Discord : la carte suit le ticket ; tranché, le fil est'
        ' archivé.',
        'shown_state : l’état du ticket que montre la carte.',
    ),
    'ticket_answers': (
        'Chaque réponse à un ticket : le bouton, le texte, qui a répondu.',
        'Discord, Mission Control, l’expiration (décision par défaut).',
        'Les déclencheurs « une ligne est écrite » réveillent le pipeline.',
        'acte : le bouton. Recopie ce dont parle le ticket (ref_id…).',
    ),
    'sandboxes': (
        'Les chantiers : un conteneur par business et par livrable.',
        'Les outils du chantier, à chaque commande.',
        'Mission Control (îlot « Chantiers » de la page Système).',
        'status stopped : éteint (un seul tourne à la fois) ou arrêté pour'
        ' disque plein (last_error dit pourquoi).',
    ),
    'deployments': (
        'Ce qui tourne : un produit publié en staging ou en prod.',
        'La capacité « Publier », à chaque publication.',
        'Mission Control (îlot « Produits en ligne », fiche du business).',
        'host_port : le port fixe sur 127.0.0.1, que vise la route de'
        ' Caddy. status failed : last_error dit pourquoi.',
    ),
    'product_plans': (
        'Les plans d’un POC ou d’un produit fini, une ligne par version.',
        '« Concevoir », « Challenger », le ticket « Plan » (lot 10).',
        'La construction, le relecteur, le ticket « Tester le produit ».',
        'status : draft, challenged, validated, to_fix, refused.',
    ),
    'plan_critiques': (
        'Les remarques « à corriger » du critique, par plan et par tour.',
        '« Challenger » (lot 10).',
        'La conception, au tour suivant ; le ticket « Plan ».',
        'Un manque passe par « Demander une nouvelle capacité ».',
    ),
    'builds': (
        'Les passages de construction, avec le verdict du relecteur.',
        '« Construire » puis « Relire » (lot 10).',
        'La construction suivante ; le ticket « Tester le produit ».',
        'status : built, unfinished, reviewed ; verdict : bon, a_corriger.',
    ),
    'api_services': (
        'Les services qu’on sait appeler : Stripe (test, vrai mode)…',
        'pipeline.yaml au départ.',
        'La capacité « Appeler une API ».',
        'secret_file : le nom du fichier de secret, jamais sa valeur.',
    ),
    'api_endpoints': (
        'Un point d’entrée d’un service : un outil, sa méthode, son chemin.',
        'pipeline.yaml au départ.',
        'La capacité « Appeler une API ».',
        'Le service se choisit par un paramètre figé (service).',
    ),
    'api_endpoint_params': (
        'Les paramètres permis d’un point d’entrée.',
        'pipeline.yaml au départ.',
        'Le schéma de l’outil montré au modèle.',
        'Un paramètre figé sur l’invocation n’est pas montré au modèle.',
    ),
    'lessons': (
        'Ce que Serge a appris : proposée, puis gardée ou écartée.',
        '« Tirer les leçons d’un épisode », « Réécrire une leçon ».',
        'Le prompt des invocations à qui elle va, une fois gardée.',
        'replaces : les leçons qu’elle remplace ; task_id : la tâche qui'
        ' l’a proposée (décision Q140).',
    ),
    'lesson_recipients': (
        'Les invocations à qui va une leçon (décision Q140).',
        '« Proposer une leçon » ; kept_at, quand un humain la garde.',
        'Le prompt de chaque invocation : ses leçons gardées.',
        'Au plus le plafond de la page Policy par invocation ; au-delà, la'
        ' plus ancienne s’en va.',
    ),
    'notes': (
        'Ce qu’une invocation note à chaud pendant son travail (Q140).',
        '« Prendre une note », sans validation.',
        'Son prompt aux passages suivants, puis « Tirer les leçons d’un'
        ' épisode ».',
        'concluded_by : la tâche qui en a tiré les leçons (vide d’ici là).',
    ),
    'episodes': (
        'Les grandes étapes du travail, dont la fin fait relire les notes.',
        'pipeline.yaml au départ.',
        '« Un épisode se termine », « Tirer les leçons d’un épisode ».',
        'is_default = 1 : le travail de tous les jours, relu chaque jour.',
    ),
    'episode_members': (
        'Qui est dans un épisode : une étape entière ou une invocation.',
        'pipeline.yaml au départ.',
        'L’épisode d’une note.',
        'Une invocation nommée passe avant son étape.',
    ),
    'playbooks': (
        'Recettes : si conditions, alors étapes.',
        'Mémoire, owner.',
        'Scale, pivot, workers.',
        'steps_json. Scope global ou venture.',
    ),
    'pitfalls': (
        'Pièges déjà payés. À ne pas reproduire.',
        'Revue de test, owner.',
        'plan_scale, options_pivot.',
        'cost_observed : ce que ça a coûté.',
    ),
    'summaries': (
        'Résumés versionnés (fils, tests). Le brut reste dans events.',
        'summarize_thread, resume_test.',
        'UI, runs LLM suivants.',
        'version + previous : on peut remonter.',
    ),
    'artifacts': (
        'Livrables (page, PDF) hashés.',
        'build_artifact.',
        'review_build, envoi.',
        'path_or_url + hash. Une version = une ligne.',
    ),
    'subscriptions': (
        'MRR : abonnements récurrents.',
        'Stripe / collect.',
        'Économie (MRR).',
        'period + renews_at + status.',
    ),
    'product_services': (
        'Les services externes gratuits des produits : un par business et'
        ' par site.',
        '« Brancher un service gratuit », puis les invocations du service.',
        'Le chantier et la publication : la clé part au produit.',
        'key_enc : la clé d’API, chiffrée par la clé du coffre.',
    ),
    'product_reviews': (
        'Les points sur les produits en vente : un par semaine et un par'
        ' bug signalé, avec ce qui est décidé.',
        '« Faire le point sur un produit » et « Trier un bug signalé ».',
        'Les mêmes, pour ne pas se répéter, et les aiguillages d’une'
        ' nouvelle version.',
        'version_status : open tant qu’une nouvelle version se construit.',
    ),
    'product_offers': (
        'Les offres payantes d’un produit : une par prix dans Stripe.',
        '« Concevoir le produit », avec son plan.',
        'Les invocations de Stripe, le constructeur et le ticket « Plan ».',
        'main : l’offre principale, dont le prix porte la clé du business.',
    ),
    'videos': (
        'Les vidéos verticales que Serge monte pour un business.',
        '« Écrire une vidéo », puis le montage, la relecture et le ticket.',
        'Le monteur, le relecteur et le ticket « Vidéo ».',
        'artifact : la fiche du fichier rendu, joint au ticket.',
    ),
    'web_accounts': (
        'Les comptes de Serge sur des sites : un par site (reddit…).',
        '« Créer un compte », ou la page Système de Mission Control.',
        'Les outils de navigateur d’une invocation à qui la base le donne.',
        'password_enc et session_enc : chiffrés par la clé du coffre.',
    ),
    'web_account_days': (
        'Les actions faites avec un compte web, jour par jour (UTC).',
        'La garde des comptes, à chaque action du navigateur.',
        'La même garde : refus au-delà du plafond du jour.',
        'Le plafond : page Policy, « Comptes web ».',
    ),
    'policy_sections': (
        'Les familles de réglages généraux de la page Policy (Argent…).',
        'policy.yaml au départ.',
        'La page Policy.',
        'Les colonnes lock_* ne servent plus (le verrou d’une famille a été retiré).',
    ),
    'policy_settings': (
        'Les réglages généraux : une ligne par réglage, avec sa valeur.',
        'policy.yaml au départ, puis la page Policy de MC.',
        'Tout Serge : plafonds, quotas, horaires, taille des essais…',
        'Garde la valeur précédente (qui, quand) pour la remettre.',
    ),
    'policy_relations': (
        'Les relations entre réglages : tel réglage ≤ tel autre.',
        'policy.yaml.',
        'La page Policy, avant d’enregistrer un réglage.',
        'Exemple : le plancher du capital ≤ son plafond.',
    ),
    'llm_usage': (
        'Compteur de chaque appel au modèle : jetons, durée, verdict.',
        'L’interpréteur, à chaque appel.',
        'Économie (coût des invocations), jauges €, fiches invocation.',
        'point = l’invocation. Pas le prompt : juste le mètre.',
    ),
    'episode_archives': (
        'Archives de vieux épisodes (fichiers + empreinte).',
        'Job d’archivage.',
        'Mémoire froide.',
        'path + sha256 + count.',
    ),
    'listen_docs': (
        'Pages ramassées sur le web (écoute).',
        'L’écoute du web (étape 1).',
        'Cycles d’écoute, preuves des business.',
        'excerpt borné.',
    ),
    'mc_sessions': (
        'Sessions owner (cookie). Pas du métier.',
        'Login MC.',
        'Auth des API.',
        'token_hash + expires_at.',
    ),
    'runtime_flags': (
        'Interrupteurs à chaud. Aujourd’hui : Serge arrêté en entier.',
        'Coupe-circuit « Serge » de la page En direct.',
        'Les deux files (elles ne prennent plus de tâche).',
        'name + expires_at + reason.',
    ),
    'pipeline_steps': (
        'Les 8 étapes de la chaîne : en marche ou coupée.',
        'Semence au boot ; toi via la carte Live.',
        'Les files : une étape coupée laisse ses tâches attendre.',
        'enabled + rang (l’ordre de la chaîne).',
    ),
    'tools': (
        'Les outils : une capacité réglée pour un usage précis.',
        'pipeline.yaml au départ.',
        'invocation_tools, fiches outil.',
        'capability_id ; montre_partout = donné à toutes les invocations.',
    ),
    'tool_db_tables': (
        'Tables accessibles par un tool db_read.',
        'Catalogue DB, sans SQL libre.',
        'Query builder et schémas OpenAI.',
        'Une ligne par table autorisée.',
    ),
    'tool_db_columns': (
        'Colonnes retournables par un tool db_read.',
        'Catalogue DB, sans SQL libre.',
        'Query builder et schémas OpenAI.',
        'Le LLM ne peut choisir que ces colonnes.',
    ),
    'tool_db_filters': (
        'Filtres de lignes structurés d’un tool db_read.',
        'Catalogue DB.',
        'Query builder.',
        'Valeur fixe, paramètre déclaré ou enum persistée.',
    ),
    'tool_db_filter_values': (
        'Valeurs autorisées des filtres enum.',
        'Catalogue DB.',
        'Query builder.',
        'Aucun WHERE libre.',
    ),
    'tool_db_joins': (
        'Jointures toujours faites par un outil de lecture.',
        'pipeline.yaml au départ.',
        'Query builder.',
        'Exemple : les pages d’un cycle avec leur titre et leur texte.',
    ),
    'tool_db_params': (
        'Paramètres dynamiques déclarés par un tool db_read.',
        'Catalogue DB.',
        'Query builder et schémas OpenAI.',
        'Type, obligation et défaut sont scalaires.',
    ),
    'tool_db_param_enums': (
        'Enums des paramètres dynamiques DB.',
        'Catalogue DB.',
        'Query builder et schémas OpenAI.',
        'Valeurs et libellés séparés, sans JSON.',
    ),
    'listen_cycles': (
        'Cycles de recherche business avec cibles explicites et guide owner.',
        'L’invocation qui ouvre un cycle.',
        'Invocations de l’étape 1 et onglet Écoute.',
        'Le guide et les paramètres sont historisés.',
    ),
    'venture_sources': (
        'Pages qui prouvent le besoin derrière un business.',
        'Étape 1, à l’écriture des business trouvés.',
        'Fiche business, Mission Control.',
        'Une ligne par business, page et cycle.',
    ),
    'canaux': (
        'Moyens d’écrire vers l’extérieur (e-mail, voix).',
        'Semence git + SHA du fichier d’envoi.',
        'Fiches MC.',
        'etat branche/prevu. doc_md = texte de la fiche.',
    ),
}
