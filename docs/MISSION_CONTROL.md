# Mission Control

Mission Control est la console web de Julien. On y voit ce que fait Serge
en temps réel, et on y règle tout ce qui peut l'être. Elle lit et écrit la
même base que Serge (`state/serge.db`) : rien n'y est inventé.

Discord sert de second canal, surtout pour trancher les tickets (voir la
fin de ce document).

---

## Accès

- Adresse : `https://<domaine de Serge>/owner`, servie par Caddy sur le VPS.
  Localement : `http://127.0.0.1:8790/owner` (service
  `serge-public-dashboard`).
- Connexion avec le jeton owner (`owner-dashboard.token` dans les secrets
  de l'instance). Il donne un cookie valable 12 heures. Les sessions sont
  stockées hachées dans `mc_sessions`. 10 essais de connexion par minute
  au maximum par visiteur, que le jeton arrive par le formulaire ou par
  un en-tête ; derrière Caddy, le visiteur est celui que Caddy transmet.
- Sans jeton lisible, Mission Control ne démarre pas, et le dit au journal
  du service. Pour changer le jeton : écrire le nouveau dans le fichier en
  une fois, redémarrer `serge-public-dashboard`, puis vider `mc_sessions`
  (les sessions déjà ouvertes survivent sinon jusqu'à leurs 12 heures).
- Une requête par connexion : Mission Control ferme la connexion après
  chaque réponse. Une requête qui change quelque chose n'est acceptée que
  si elle vient d'une page de Mission Control elle-même : le navigateur le
  dit dans `Sec-Fetch-Site` (`same-origin`), à défaut dans `Origin`. La
  page d'un autre hôte, même un produit publié sur un sous-domaine, reçoit
  403. Un script sans navigateur n'envoie pas ces en-têtes : son jeton
  fait foi. La connexion n'est pas concernée : c'est le jeton tapé qui
  fait foi, et le formulaire part avec `Origin: null`, parce que les pages
  de Mission Control interdisent le référent.
- La page `/` est publique : elle montre seulement si Serge tourne, sans
  aucune donnée personnelle ni secret.
- `Ctrl+K` (ou `Cmd+K`) ouvre une palette pour aller vite à une page ou à
  un ticket.
- `/owner/vrai-chrome` montre l'écran du vrai Chrome, en direct (noVNC),
  après la connexion : on y voit la page et on y agit à la souris et au
  clavier, par exemple pour résoudre un captcha quand un ticket « À toi »
  (`GUICHET`) le demande (décision Q97). Mission Control relaie l'écran du
  conteneur sans le lire ; tant que le vrai Chrome ne tourne pas, la page
  le dit. Le flux de l'écran, comme les actions, ne s'ouvre que depuis la
  page de Mission Control.

La page se met à jour toute seule : le serveur envoie les changements au
navigateur au fil de l'eau.

---

## Les pages

| Page | Adresse | Ce qu'on y voit | Ce qu'on y fait |
|---|---|---|---|
| **En direct** | `#/live` | La chaîne des étapes du pipeline où Serge travaille (le B2B, ou le B2C quand la tâche en cours est d'une étape du B2C ; au repos, le B2B), leurs invocations dans l'ordre des liens, et le nombre de résultats passés d'une étape à l'autre ; chaque tâche dit son business et son pipeline (« En cours : Monter une vidéo (Calculatrice · B2C) », décision Q131) ; les tickets urgents, les deux files de tâches (avec la raison quand des tâches attendent, par exemple le plafond du jour ou du mois atteint ; et « Échouées à relancer », décision Q142), l'activité récente (les faits du journal, les tickets, les envois et les messages reçus ; une ligne de tâche dit de quelle tâche elle parle, « Tâche terminée — Fouiller un réseau », et un clic ouvre la fiche de cette tâche ; ce qu'une tâche fait en tournant, ses appels d'outils et ses lignes écrites, est sur sa fiche, pas ici ; les tâches de routine pareilles (lancées par un déclencheur ou par une autre tâche, sans réponse d'un modèle) font une seule ligne, « 14 fois depuis 21:41 », alors qu'une tâche lancée par un bouton ou qui a rendu une réponse garde la sienne ; pour le reste un clic ouvre la fiche, celle du contact pour un message reçu ; le bouton « Toutes les tâches finies » ouvre l'historique ; décision Q109), les budgets : le coût des modèles du jour et ce que Serge coûte ce mois-ci, face à leurs plafonds (le coût réel facturé par OpenRouter ; les jetons des appels dont le coût n'est pas connu sont signalés à part, jamais estimés), et les envois du jour face à leurs quotas (e-mails, appels ; un canal qui ne peut pas envoyer sur ce serveur le dit). | Démarrer ou arrêter Serge ; couper un pipeline, une étape, une file ou une invocation. |
| **Écoute** | `#/ecoute` | La première étape de chaque pipeline, un bloc pour le B2B (des idées pour des entreprises) puis un pour le B2C (des idées pour des particuliers, décision Q131) : ses boutons tels qu'ils sont déclarés en base (chacun avec ses champs et ses conditions, par exemple « Places de test occupées : 2 sur 3 », ou « Places de test B2C occupées : 1 sur 2 »), le dernier cycle (pages par étiquette, idées écrites, idée suggérée, note du choix), les idées candidates et choisies avec la raison du choix, les invocations de l'étape ; et les flux RSS suivis par le B2B (pages ramenées, pages utiles). | Remplir les champs d'un bouton et cliquer : il lance l'invocation de son déclencheur (grisé si un quota est plein ; une confirmation est demandée pour « Abandonner le cycle »). Suggérer une idée : l'écrire dans le champ de « Lancer un cycle d'écoute » (B2B) ou de « Lancer un cycle B2C » ; Serge part d'elle. Couper ou rallumer un flux. |
| **Pipeline** | `#/pipeline` | Tout le pipeline tel qu'il est en base : les liens (avec ce qui attend un clic), les déclencheurs, les outils, les capacités du code (et celles qui agissent hors de Serge, comme envoyer un message), ce que les invocations voient de chaque table, le modèle derrière chaque niveau, et tout ce qui touche au modèle : les familles de réglages « Appels au modèle » (dont « appeler Anthropic directement », oui ou non), « Outils, valeurs par défaut » et « Recommandation de modèle », et les textes de Serge (« Qui est Serge », outils épuisés, consigne de format, redemande, résultat coupé, phrase de fin de chaque e-mail, début d'un appel selon son sens, phrases du secours vocal). | Choisir le modèle de chaque niveau parmi ceux d'OpenRouter, avec leurs prix et une recommandation (vide : celui de l'installation) ; changer un réglage ou un texte et l'enregistrer seul, ou « Remettre » sa valeur précédente ; ouvrir la fiche d'un lien, d'un outil, d'une invocation ou d'une table. |
| **Système** | `#/system` | Ce qui tourne, un **îlot** par morceau de Serge, avec sa santé, un résumé et ses détails : les **files de tâches** (en cours, prêtes, en attente de leur heure, échouées en 24 h ; l'état des services des deux files ; des tâches prêtes qui ne partent pas), l'**e-mail** et la **voix** (ce qui est parti et arrivé en 24 h, les échecs, la dernière relève, ou « pas branché sur ce serveur » ; pour la voix, l'état du pont vocal), un îlot par **canal du navigateur** dont le compte est en service (LinkedIn, Instagram, X, lot 13), **Discord** (l'état du bot, le forum des tickets, les administrateurs, les tickets ouverts, les cartes envoyées ou mises à jour en 24 h et les fils qui n'ont pas pu s'ouvrir ; « pas branché » sans bot, ni forum, ni administrateur), l'**écoute** du web (pages lues en 24 h), les **garde-fous** (verdicts et refus en 24 h) les **chantiers** (lot 10 : chaque chantier allumé ou éteint, la place qu'il prend, les commandes lancées en 24 h, et pourquoi l'un a été arrêté) et les **produits en ligne** (chaque publication, staging ou prod : son adresse, sa version, et la raison d'une publication ratée). Un service arrêté met son îlot en erreur. Puis **les comptes web** (lot 13, décision Q104) : les comptes de Serge sur des sites, un par site, chacun avec son identifiant, son état, s'il a une session gardée et ses actions du jour sur le plafond ; un clic ouvre sa fiche, qui montre ses adresses de connexion validées par un humain (décision Q122) et jamais son mot de passe ni sa session. Cinq boutons, déclarés en base : « Créer un compte web » (le mot du site, `reddit` ou `linkedin`, qui sera le nom du compte ; l'adresse du site ; le pseudo voulu ; une date de naissance si le site la demande : Serge s'inscrit lui-même dans le vrai Chrome, avec son adresse e-mail (il ne donne son numéro de téléphone que si le site l'exige), choisit le mot de passe (20 caractères ; si le site le refuse, il en choisit un autre à la mesure du site, sans que le modèle le voie, décision Q112), lit le code ou le lien de confirmation reçu par e-mail ou par SMS, appelle un humain devant un captcha après avoir gardé une capture, et un ticket d'information dit comment ça s'est fini) « Vérifier un compte web » (Serge ouvre le site et s'y reconnecte s'il le faut) et « Fouiller un réseau » (un compte et un sujet : Serge cherche ce sujet sur le réseau et rend quelques discussions sur la fiche de la tâche ; pour essayer un compte sur un sujet sans enjeu), « Envoyer un message d'essai sur un réseau » et « Lire une conversation d'essai sur un réseau » (un compte, une personne, un texte : les deux invocations des vrais canaux, sans contact ni campagne ; la personne se donne par son pseudo, que Serge retrouve par la recherche du site, ou par l'adresse de son profil, la seule façon sur LinkedIn ; à faire vers un de ses propres comptes ; si le réseau demande d'abord un contact, Serge suit la personne ou lui demande la connexion, puis retourne voir après 5 minutes, 1 heure, 3 heures, 6 heures, 24 heures et 7 jours (une liste réglable, page Policy, « Comptes web »), et le message part au premier rappel où elle a accepté ou l'a suivi en retour, décision Q110). Un formulaire enregistre un compte créé à la main, avec son identifiant et son mot de passe, chiffré aussitôt. Un compte créé avec « Continuer avec Google » s'enregistre sans mot de passe, en choisissant « avec Google » : un humain connecte d'abord Google, puis le site, dans l'écran du vrai Chrome (`/owner/vrai-chrome`), et les tâches de ce compte s'ouvrent dans ce Chrome, qui garde ses connexions ; rien de sa session n'est en base (décision Q113). Un compte qui n'est pas en service (une ligne ouverte par erreur, une création ratée, un compte fermé) a un bouton « Retirer » : sa ligne, son mot de passe et sa session gardés sont effacés, pas le compte sur le site. Puis **les scènes des vidéos** (décision Q144) : combien l'atelier en a, et celles que Serge a gardées des vidéos relues « bon », chacune avec ce qu'elle montre et la vidéo d'où elle vient ; « Retirer » la sort de la bibliothèque (les vidéos déjà faites ne changent pas). Puis **l'essai total** (décision Q99) : un seul bouton, « Lancer l'essai total », remplace tous les essais d'avant ; où en est le dernier essai (en cours ou non, son étape de départ, son business et son statut), ses tickets qui attendent une réponse, ses tâches de la plus récente à la plus ancienne, chacune avec son état et, quand elle n'attend pas et ne tourne pas, « Repartir d'ici », et le fil de son contact (chaque envoi avec son statut et la raison d'un refus, chaque message reçu avec sa réaction), la population de prospects, et les **messages non rattachés** : les messages d'inconnus (ils ne répondent à aucun envoi de Serge et viennent d'une adresse qu'il ne connaît pas), que Serge ne traite pas (décisions Q37 et Q79). | « Lancer l'essai total » : taper un nom, un e-mail, un numéro (+33…, ou 06… en France) et l'étape de départ (1 si on ne met rien, sinon 2, 3, 5 ou 6). Serge arrête l'essai précédent, puis fait traverser tout le pipeline à un business d'essai « Calculatrice », dans un couloir à part de ce qui tourne : écoute du web (2 recherches, 5 pages au plus), plan tout fait du POC et ticket « Plan », construction, ticket « Tester le produit », un e-mail et un appel aux coordonnées tapées (l'appel d'essai part à toute heure), test mesuré et retenu quoi qu'il arrive, ticket « Choix du principal », produit fini (Stripe en vrai mode, sous-domaine, paiement test de 1 € remboursé, jamais d'achat de domaine), captcha avec un humain, prospection lourde. Les tickets, marqués « essai », se valident comme en vrai. Case « Valider chaque brouillon » cochée : l'e-mail et l'appel attendent un administrateur sur Discord (décision Q87). Partir du milieu met d'abord en base l'état d'où part l'étape demandée. « Arrêter l'essai » : ses tâches en attente sont annulées, ses tickets fermés, son business arrêté ; ce qui est en ligne reste. « Repartir d'ici », sur une tâche de l'essai : voir la fiche d'une tâche. Le détail : `LOT12_CONCEPTION.md`, parties 18 et 19. Dans la barre de gauche, en dernier, et par `Ctrl+K`. |
| **Carte** | `#/carte` | Tout le pipeline à plat, lu en base (décision Q111). Chaque invocation est une carte, posée dans la bande de son étape, de gauche à droite dans l'ordre de ses liens. Autour de la carte : ce qui la lance (un bouton, une horloge, une ligne écrite dans une table), au-dessus les tables qu'elle lit, en dessous celles où elle écrit, chacune avec son icône de base de données. Les traits sont les liens vers les invocations suivantes (en pointillé : une mission confiée, ou un lien qui attend un clic ; en orange : le couloir d'essai). Chaque carte porte l'état de sa dernière exécution (terminée, en échec, en cours, attend Julien, jamais lancée) et depuis quand. Un onglet par pipeline, « Pipeline B2B » puis « Pipeline B2C » (décision Q131 : ses étapes, puis « Hors étape » : les conversations et ce qui sert à plusieurs étapes ; une invocation hors étape que les deux pipelines atteignent est sur les deux cartes, mais une carte n'entre jamais dans les étapes de l'autre pipeline : l'atelier vidéo mène au test d'une idée B2C, qui n'est que sur la carte du B2C, décision Q132), puis « Essais et boutons » (une bande par chaîne lancée à part par un bouton : l'essai total, les essais des réseaux, les comptes web ; et le couloir d'essai ; une invocation d'un pipeline qu'ils rejoignent y est en fantôme). La carte suit la base sans recharger la page : une invocation, un lien, un outil ou une écriture ajoutés apparaissent au passage suivant du flux, et la dernière exécution toutes les 2 secondes. Ce que le code d'une capacité écrit de lui-même n'est pas décrit en base, donc pas sur la carte. Elle remplace la page Cerveau. | Tirer la carte pour se déplacer, même depuis une case ou une table (elle ne bouge qu'au-delà de 5 pixels : un clic reste un clic, et la lâcher sur une case n'ouvre rien), zoomer à la molette, d'autant plus qu'on la tourne (ou `+`, `−`, « Tout voir »), chercher une invocation ou une table. Un clic sur une carte ouvre son détail : son rôle, sa dernière exécution et ce qu'elle a rendu, ce qui la lance, les invocations d'avant et d'après, ce qu'elle lit, ce qu'elle écrit colonne par colonne, et ses outils par capacité (avec le service appelé ou la mission confiée). Un clic sur une table : ce que cette invocation y écrit, qui d'autre y écrit, qui la lit, qui est lancé quand une ligne y est écrite. Un clic sur un trait : la condition du lien, son délai, son couloir. De là, ouvrir la fiche de l'invocation, de la tâche, de la table ou du lien. Pour éteindre une invocation : les coupe-circuits de la page En direct. |
| **Décisions** | `#/tickets` | Les tickets à trancher, ce qui a changé, le rythme des décisions, Discord (le forum des tickets et les administrateurs) et les types de tickets. | Répondre à un ticket (ses boutons, y compris la réponse libre ; pour une conversation : envoyer le brouillon, ma réponse, réécrire avec des consignes, ne rien envoyer), discuter plusieurs fois et lire les messages : une réponse ici tranche aussi le ticket sur Discord (sa carte est mise à jour et son fil archivé), et réveille les invocations réglées en base pour ce bouton. Les tickets actifs sont tous présents ; les 50 derniers clos complètent la liste. Régler le forum des tickets (son identifiant) ; ajouter ou retirer un administrateur Discord (par son identifiant) ; pour chaque type de ticket, changer son délai avant expiration, la décision annoncée à l'expiration et ses boutons (décisions Q85 et Q86). |
| **Mémoire** | `#/memory` | Épisodes archivés, procédures, pièges, leçons, demandes de nouvelles capacités. | Chercher dans la mémoire ; ouvrir une leçon pour la modifier ou la jeter. Chaque leçon dit son état (proposée, gardée, écartée) et à qui elle va (décision Q140). Une leçon proposée a son ticket « Leçon » dans Décisions : « Garder » la donne à ses invocations, « Jeter » l'écarte ; sans réponse, personne ne la reçoit (décision Q121). |
| **Policy** | `#/policy` | Les réglages généraux, par famille : les limites de Serge face au monde (argent, plafonds des SMS reçus, pays et heures d'appel, accord des gens, lecture du web, bac à sable, e-mails des produits, canaux : le délai de réponse, la relève récente et le plafond du jour de chaque canal ; contacts : les étapes où Serge n'écrit plus de lui-même, celles où il ne répond plus du tout et les messages au plus par contact sur 24 heures ; grille de points : ce que vaut chaque réaction d'un prospect, par canal), tels qu'ils sont en base avec leur titre, leur aide et leurs bornes ; puis les réglages des invocations et les quotas des tables marqués « policy », rangés par étape et par invocation. Chaque réglage affiché est lu par un programme : un test le vérifie, et les familles que plus rien ne lisait ont été retirées (nettoyage du 16 novembre 2026). | Changer un réglage et l'enregistrer, seul ; « Remettre » sa valeur précédente (le bouton dit laquelle, et son titre qui l'a remplacée et quand). Chaque changement est noté au journal. |
| **Économie** | `#/economy` | De l'envoi au paiement : messages partis, réponses, intéressés (réaction « intéressé » ou « rendez-vous »), points (grille de points) et points par euro dépensé (modèles et minutes d'appel), paiements ; les derniers envois (canal, contact, sorte, statut et raison d'un refus) ; abonnements, coût des invocations LLM (le coût réel facturé par OpenRouter, avec les jetons sans coût connu à part). | Lecture. |
| **Voix** | `#/voice` | L'état du pont téléphonique, le journal des appels, et les journaux du serveur : les dernières lignes du pont vocal et d'Asterisk (le secours tour par tour compris) et la fin du fichier `messages` d'Asterisk, lues sur le serveur toutes les 30 secondes. Un appel qui échoue y laisse son erreur, sans accès à la machine. | « Écouter » l'enregistrement d'un appel : l'appel entier, les deux voix, quand il a été mené en voix directe ; le message laissé après le bip quand le secours tour par tour l'a mené. Un appel en voix directe dont le fichier n'est pas sur le serveur n'a pas ce lien, et le journal du pont dit « enregistrement introuvable ». « Débloquer les appels » : fermer au journal les appels restés « en cours », qui empêchent d'appeler ces numéros (un appel vraiment en cours n'est pas raccroché). Pour couper les appels : page En direct. |
| **Health** | `#/health` | Taille du code, versions, piste d'audit, et les journaux du serveur : les dernières lignes du bot Discord (chaque clic reçu, la réponse envoyée ou refusée, un fil ou une carte qui n'a pas pu partir, les fermetures de connexion, toujours avec la raison donnée par Discord) et des deux files de tâches, lues sur le serveur toutes les 30 secondes. L'état des services est dans les îlots de la page Système ; les journaux de la voix sont sur la page Voix. | Lecture. |
| **Identité** | `#/identite` | Qui est Serge sur cette instance : nom, e-mail, SIRET, IBAN… La source est le fichier d'instance, pas la base. | Un formulaire écrit ce que Serge donne à un site pour s'y inscrire : adresse e-mail, prénom, nom, pseudo (décision Q106). Il écrit dans le fichier d'instance, qui n'est remplacé que s'il reste valide. L'adresse e-mail d'une boîte SMTP/IMAP est l'identifiant de cette boîte : elle ne se change pas ici. Le reste (SIRET, IBAN, numéros) se lit seulement. |

### Les fiches

Presque tout est cliquable et ouvre une fiche : `#/objet/<type>/<id>`.
Exemples : `#/objet/etape/pre_prospection`, `#/objet/llm/<id>` (une
invocation), `#/objet/outil/memory_search`, `#/objet/task/<id>` (une
tâche), `#/objet/canal/email`, `#/objet/ecoute/pages` (les pages vraiment
lues).

Le texte d'une fiche vient des colonnes de la base (exemple : `doc_md`),
pas du code JavaScript. La fiche d'une invocation montre tout ce que la
base dit d'elle : son rôle, sa sorte (avec ou sans LLM), son étape, sa
file, sa priorité, son niveau de modèle, son prompt, ce qu'elle lit
d'office (ce qu'elle doit traiter), ce qu'elle voit pour comparer (la
version courte des tables, avec un bouton pour retirer, remettre ou
ajouter une table), ses leçons, ce qu'elle peut appeler, le format de sa
réponse, où sa réponse est écrite, ce qui la lance, ce qu'elle lance
ensuite, et ses derniers appels au modèle (tours d'outils, réponses, appels ratés, avec les jetons et le coût réel). La fiche d'une tâche dit
d'abord l'essentiel : son état, son erreur, ce qui l'a lancée (« le bouton
« Fouiller un réseau » », un déclencheur, la tâche d'avant), quand, et sa
durée ; puis ses paramètres et ce qu'elle a reçu (par exemple « Pour
comparer : Les business — 20 lignes, 230 laissées de côté »). Elle montre
ensuite ce que le modèle a rendu (la réponse d'une tâche LLM, gardée en
base, lot 10), écrit pour être lu : un champ par ligne, un cadre par liste
avec un bloc par élément (les discussions d'une fouille), les adresses en
liens ; le JSON exact reste dans la « Preuve » (décision Q109). Puis son
journal (ce qu'elle a écrit, ce qu'on lui a refusé, comment elle a fini),
ses appels d'outils dans
l'ordre (l'outil, ses paramètres en court, s'il a marché, la raison d'un
refus, et sous l'appel ce que la page a signalé : une réponse refusée par
le site, une erreur ; décision Q108), la tâche qui l'a créée et
celles qu'elle a créées ; si elle n'attend pas et ne tourne pas (finie,
en échec, annulée, gelée), un bouton « Repartir d'ici » fait repartir sa
chaîne : une tâche neuve, copie de celle-ci, part avec toute sa suite, et
ce que l'ancienne avait laissé en attente (des tâches, des tickets) est
annulé (décision Q99) ; si elle attend, un bouton « Annuler la tâche » la
retire. La fiche « Tâches finies » (`#/objet/file/finies`, ouverte par
« Toutes les tâches finies » sous l'activité, depuis la fiche des
files, ou par `Ctrl+K`) est l'historique : une ligne par tâche finie, la plus récente
d'abord, avec son heure, son état, sa durée, ce qui l'a lancée et ce
qu'elle a rendu en une phrase (ou son erreur) ; les tâches de routine
pareilles font une seule ligne, « Relever les messages · 634 fois », à
l'heure de la plus récente ; un clic ouvre la fiche de la tâche. La fiche
« Tâches échouées à relancer » (`#/objet/file/echouees`, ouverte par
« Échouées à relancer : 2 » sous la file d'exécution de la page En
direct, visible seulement s'il y en a, ou par `Ctrl+K`) montre chaque
tâche dont le ticket « Tâche échouée » attend (décision Q142), la plus
récente d'abord : son business, son dernier échec, combien de fois elle a
échoué, son erreur, et les boutons « Relancer » (elle repart avec sa
suite, comme « Repartir d'ici ») et « Laisser » (elle reste en échec) ;
les mêmes que sur Discord. Une tâche relancée ou laissée sort de la
liste. La fiche d'un fait du journal qui parle d'une tâche
mène à la fiche de cette tâche. Sur toutes les fiches, une date
s'écrit à l'heure de celui qui lit (la date exacte reste au survol). La fiche d'un lien
(`#/objet/lien/<id>`, ouverte depuis la fiche d'une invocation) montre ce
qui est déjà passé et ce qui attend un clic, avec un bouton « Passer à la
suite » par passage et l'interrupteur « passage automatique ». La fiche
d'un business donne son total de points, ce qu'il a dépensé (modèles et
minutes d'appel) et ses points par euro, et ses prospects avec leurs
points ; son dernier plan et les remarques du critique, ses passages de construction avec le verdict du relecteur, les dernières captures, ses publications (staging et prod : version, adresse, état) et ses versions (lot 10) ; son bouton « Valider chaque brouillon » fait attendre chaque
brouillon de ce business jusqu'à ce qu'un humain le valide (Q85) ;
son bouton « Envoyer à Serge » (décision Q138) envoie une consigne, avec
des fichiers si on veut (100 Mo au plus chacun) : la tâche qui travaille
sur ce business la reçoit avant son prochain appel au modèle, sans
s'arrêter, les tâches suivantes la lisent dans « Ce que les humains ont
demandé », et les fichiers sont copiés dans chaque chantier du business
(`/work/fichiers-des-humains/`). Chaque fichier part seul, brut, par
`POST /owner/api/business/fichier`, puis la consigne les nomme par
`POST /owner/api/business/consigne` ;
ses boutons « Supprimer de Stripe (mode test) » et « Supprimer de Stripe
(vrai mode) », qui archivent ses prix et ses produits, après confirmation,
« Faire le point sur ce produit maintenant », qui lance sans attendre
lundi le point d'un produit en vente, avec une consigne si on veut
décider soi-même de ce qu'il fait (un bouton qui attend d'autres champs
que le business les demande au clic, dans sa fenêtre de confirmation), et « Abandonner la nouvelle
version en cours d'un produit », qui libère la place pour une autre
version sans toucher au produit en ligne (Q119)
(un bouton déclaré en base qui attend un business est sur sa fiche, pas
sur la page Système ; sur un business d'essai, sa tâche est du couloir
d'essai) ; le compte rendu de son test léger (ses chiffres, son verdict,
son bilan), ses campagnes, et s'il est un business d'essai (lot 12) ; le
domaine du plan d'un produit fini, et un cadre « Les demandes des
clients » : chacune, son état (nouvelle, retenue, refusée, livrée) et sa
raison ; la fiche d'une campagne donne sa phase, son canal, son état,
ses prospects trouvés et contactés sur son volume, sa cible, son angle,
sa fin prévue ou la raison de sa fin ;
la fiche d'un prospect donne ses points et sa meilleure réaction (grille
de points, décision Q84).

---

**Le ticket « Vidéo » (décision Q124).** La carte d'un ticket qui a un
fichier joint le montre : une vidéo se regarde dans un lecteur, au-dessus
des boutons (« Publiée », « Valider », « À corriger », « Abandonner »,
« Discuter ») ; un autre fichier s'ouvre par un lien. « Publiée »
(décision Q132) demande les adresses de la vidéo sur TikTok et
Instagram, une fois publiée par un humain : Serge les range et s'en sert
pour relever ses vues ; pour une vidéo du test d'une idée B2C, la vidéo
suivante part un jour après. Le fichier est servi par
`/owner/api/fichier`, réservé à une session owner. La fiche d'un business
a le bouton « Faire une vidéo pour ce business », qui demande une
consigne facultative, et le bouton « Ouvrir une campagne sur un autre
canal », qui demande le canal (`voice`, `email`, `linkedin` ou
`instagram`) et ajoute ce canal à la prospection en cours du business
(décision Q129). La page Système a « Essayer l'atelier vidéo », avec
« Lancer l'essai total » : il fait une vidéo de bout en bout sur le
business d'essai dont le produit est en vente.

**Le ticket « Leçon » (décisions Q121, Q139 et Q140).** Il montre la
leçon, chacune des invocations qui la recevront, avec le nombre de
leçons qu'elle a déjà et celle qui partirait (au plus le plafond de la
page Policy, « Leçons par invocation »), ce qu'elle remplace et qui la
propose, avec « Garder », « Réécrire » et « Jeter ». « Réécrire » demande
ce qui ne va pas (l'énoncé, ou à qui elle va) : Serge écarte la leçon et
en propose une nouvelle d'après ces précisions, qui revient dans son
propre ticket.

## Couper quelque chose

Tout passe par la même route, `POST /owner/api/coupe`, et est enregistré en
base. Cinq niveaux, tous en bas de la page En direct (sauf le premier) :

1. **Serge entier** : le gros bouton en haut de En direct. **Serge est
   arrêté par défaut**, même sur une instance neuve et après chaque
   déploiement : il ne tourne qu'après un clic sur « Démarrer Serge »
   (avec une confirmation). Arrêté, les files ne créent ni ne prennent de
   tâche, et la voix ne décroche pas et n'appelle pas (`runtime_flags`,
   `scheduler.heartbeat` à `on`). Une tâche en cours s'arrête aussi,
   avant son appel au modèle ou son outil suivant, sans rien écrire ; elle
   repart du début au redémarrage. Si elle ne s'arrête pas d'elle-même en
   45 secondes (un appel ou une commande longs), la file s'arrête et
   systemd la relance (lot 10, correctifs du 15 novembre 2026).
2. **Un pipeline** : `pipelines.enabled` (décision Q131). Couper le B2C
   coupe toutes ses étapes ; le B2B continue.
3. **Une étape** : `pipeline_steps.enabled`. Les tâches des invocations de
   l'étape attendent. Chaque bouton dit le pipeline de son étape
   (« Couper B2C · Idées pour particuliers »).
4. **Une file** : `queues.enabled`. Exemple : couper `works` arrête les
   travaux longs, les conversations continuent.
5. **Une invocation** : `invocations.enabled`. Ses tâches attendent, et
   aucune nouvelle tâche n'est créée pour elle. C'est aussi le bouton
   « Éteindre » des coupe-circuits de la page En direct.

L'ancien fichier `KILL_SWITCH` et les « kinds » ont été supprimés.

---

## Décidé : ce qui va changer

Julien et Clem ont décidé que le code n'est qu'un interpréteur de la base
(voir [`PIPELINE.md`](PIPELINE.md)). Mission Control devient donc l'endroit
où l'on voit et règle tout le pipeline, et pas seulement les prompts.

**Chaque invocation se règle entièrement depuis sa fiche.** Aujourd'hui,
sa fiche montre tout ce qui la décrit, et son bouton « Modifier la
consigne » ouvre le prompt, tel que le modèle le reçoit : enregistré, il
vaut dès la prochaine tâche, et l'ancien est gardé au journal (« Consigne
d'une invocation changée », décision Q108). L'API
`POST /owner/api/invocation` modifie aussi son niveau de modèle, sa
file, sa priorité, son interrupteur et sa réflexion (`effort` : « Régler
la réflexion » sur sa fiche, de « celle du modèle » à « maximale » ;
décision Q144). Demain, la fiche permettra de
modifier tout le reste (ce qu'elle reçoit, ses outils, le format de sa
réponse, où elle écrit) : c'est l'éditeur sans code, plus bas.

**La fiche d'un business dit son pipeline**, B2B ou B2C (décision Q131).
Une idée du B2C a sa fiche à elle, sans contacts ni campagnes : pour qui,
le prix habituel du service et celui de Serge, ce qu'une vidéo de trente
secondes montrerait, l'action qui compte comme « utiliser le produit »,
pourquoi elle a été choisie, et les pages qui prouvent le besoin ; puis,
au fil du pipeline (décision Q132), son plan (petit produit gratuit, puis
produit payant), ses passages de construction, ses vidéos avec leur rang
dans le test et leurs vues, les compteurs de son produit (visiteurs,
usages, inscrits), le bilan de son test avec la recommandation de Serge
et la décision d'un humain, et ce qui est en ligne. Son bouton « Arrêter
cette idée B2C » libère sa place de test ; « Faire le point sur ce
produit B2C maintenant » et « Abandonner la nouvelle version en cours
d'un produit (B2C) » servent à un produit en vente. Les tickets du B2C
ont leurs types : « Plan » et « Tester le produit » (le petit produit,
puis le produit payant), « Bilan du test » (garder, prolonger le test,
arrêter) et « Choix de l'idée B2C » (valider, une autre, aucune) ; les
deux derniers attendent un humain, sans échéance. Un bouton dont
l'invocation est dans une étape ne s'affiche que sur les business du
pipeline de cette étape ; un bouton hors étape (« Supprimer de Stripe »)
est sur toutes les fiches. Un ticket ouvert par une tâche du B2C le dit
dans son titre (« B2C — Une vidéo attend ton avis ») ; ceux du B2B
gardent leur titre. La page Économie dit le pipeline de chaque business.

**La fiche d'un prospect montre son fil de discussion**, tous canaux
confondus : ce que Serge a envoyé, avec le texte, et ce que la personne a
répondu.

**La fiche d'un business montre sa fiche produit**, avec ses questions
fréquentes, que Julien peut compléter. Quand le business a un staging,
elle montre aussi ses **e-mails d'essai** : les derniers e-mails que le
staging a envoyés, gardés par la boîte d'essai (le destinataire, l'objet,
le texte et ses liens). On essaie ainsi le produit soi-même, avec
n'importe quelle adresse, et on y lit le lien de validation (lot 11,
Q96).

**Plus tard, un éditeur sans code.** C'est le dernier lot du TODO : une
page qui montre le pipeline comme un schéma et permet de le modifier en
direct, sans écrire de code. On y crée une invocation de toutes pièces
(rôle, modèle, prompt, ce qu'elle reçoit, ce qu'elle peut appeler, où elle
écrit et avec quelles protections), on trace un lien, on ajoute un
déclencheur. Tout ce que la page permet n'est que de l'écriture en base :
elle ne demande jamais de code nouveau.
Chaque changement est écrit au journal avec la date et l'auteur, pour
pouvoir revenir en arrière.

---

## Choisir le modèle d'un niveau

Sur la page Pipeline, chaque niveau (rapide, moyen, intelligent, code) a un champ
pour le modèle qu'il utilise. Il prend effet au prochain appel au modèle,
sans redémarrage ; une tâche en cours finit avec l'ancien.

**Chercher.** Quelques lettres dans le champ (« deepseek », « gpt mini »)
filtrent les modèles d'OpenRouter. Chaque proposition montre les vrais
tarifs, en dollars par million de jetons, tels qu'OpenRouter les donne
(entrée, lecture et écriture de cache quand le modèle en a, sortie) et, entre
parenthèses, le prix au mélange de jetons de Serge ; puis la taille du
contexte, la prise en charge des outils et la note d'intelligence quand elle
existe. Les modèles sans outils et les variantes `:batch` passent après les
autres. Le catalogue est lu sur OpenRouter à chaque ouverture de la page
(environ une demi-seconde) : il est toujours à jour. Si OpenRouter ne répond
pas, la page garde le dernier catalogue lu, ou laisse la saisie libre sans
vérification.

**Recommander.** Sous chaque champ, la page propose le modèle au meilleur
rapport note / prix du niveau :

1. seuls comptent les modèles qui savent appeler des outils, lisent au moins
   128 000 jetons, ne sont pas gratuits (les gratuits sont limités et
   échouent souvent), ne sont pas une variante `:batch` (le Batch API
   d'OpenRouter répond sous 24 h, alors que Serge fait des appels directs),
   sont sortis depuis moins d'un an et ne sont pas retirés ;
2. ils doivent coûter au plus le **prix maximum** du niveau (en dollars par
   million de jetons, au mélange de jetons de Serge) ;
3. parmi eux, la meilleure note donne la référence ; on garde les modèles
   qui en ont au moins la **tolérance** du niveau (en %) ;
4. on recommande celui dont le rapport note / prix est le meilleur.

Le prix maximum et la tolérance de chaque niveau se règlent sur la page, à
côté du modèle, avec le même bouton « Enregistrer » : ils vivent en base
(`llm_models`), et le changement est noté au journal avec l'ancienne valeur.
Au départ : rapide 0,30 $/M et 85 % (il cherche la valeur : un peu moins
d'intelligence pour un prix plus bas), moyen 1,50 $/M et 95 %, intelligent
8 $/M et 95 % (les deux visent presque la meilleure note sous leur maximum).
Un prix maximum à 0 veut dire « pas réglé » : rien n'est recommandé.

**Le mélange de jetons.** Le prix d'un modèle dépend de ce que Serge lui fait
lire et écrire : ses boucles d'outils relisent tout l'historique à chaque
tour, donc il lit bien plus qu'il n'écrit, et un modèle à sortie chère lui
coûte moins qu'il n'y paraît. Le mélange est mesuré dans `llm_usage` sur les
30 derniers jours (appels qui ont eu une réponse) ; la page dit la part de
jetons lus et sur combien de jetons elle est mesurée. Sous 100 000 jetons
enregistrés, elle suppose 75 % de jetons lus (trois pour un écrit) et le dit.
Le prix compte toute la lecture au tarif normal : la remise du cache n'est
pas déduite, c'est donc le prix sans remise, le plus prudent. Le coût réel de
chaque appel, lui, est celui qu'OpenRouter a facturé (`usage.cost`), cache
compris.

La note d'intelligence est l'indice d'Artificial Analysis (plus haut = mieux),
que `/models` donne avec chaque modèle : pas de clé d'API ni d'appel de plus.
OpenRouter n'en a pas pour tous les modèles (le 30 septembre 2026 : 146 sur
464, soit 31 % ; 98 des 355 modèles hors variantes et alias), et **un modèle
sans note n'est jamais recommandé**, même s'il est bon ; on peut toujours le
choisir à la main. La page dit combien de modèles sont notés. Choisir à la
main une variante `:batch` ou un modèle sans outils est accepté, avec un
avertissement. Le bouton « Utiliser » recopie la recommandation dans le champ
du modèle ; rien n'est enregistré avant « Enregistrer ».

---

## Navigation, saisies et sessions

La carte des étapes garde des cases distinctes sur ordinateur et téléphone.
Les lignes de Pipeline et des fiches s’ouvrent aussi avec Entrée ou Espace.
La palette propose toutes les pages, dont Écoute, Pipeline et Système, et
les tickets ouverts.

Les champs modifiés restent en place quand le flux actualise Pipeline,
Policy ou les conditions d’un bouton d’Écoute. Enregistrer un réglage ne
supprime pas les brouillons des autres réglages. Une erreur réseau garde
la saisie et affiche un message visible.

Un réglage général est vérifié avant d’être enregistré : sa sorte (un
entier, un montant, un choix…), ses bornes, les relations avec les autres
réglages (une recherche ne demande pas plus de résultats que le moteur
n'en rend). Les réglages numériques des invocations désignent
des nombres d’éléments : ils refusent les décimales et les valeurs non
finies. Un réglage « texte » (un nom de domaine, par exemple) fait 200
caractères au plus.

« Se déconnecter » révoque la session. Le flux déjà ouvert vérifie sa
session à chaque tour (toutes les deux secondes) puis se ferme si elle
est révoquée ou expirée. L’audio exige la même session ; aucun lien public
signé ne permet de contourner cette vérification. La pastille de connexion
suit les réponses du flux ou du polling, et signale une interruption.

La page publique dit seulement si Serge est arrêté, démarré au repos ou
occupé. Elle n’affirme pas que tous les services sont opérationnels.

## Les routes de l'API

Toutes demandent le jeton owner ou une session valide. Les corps JSON sont limités à 64 Kio (413 au-delà), assez pour les champs de 4 000 caractères, y compris accentués.

| Route | Rôle |
|---|---|
| `GET /owner/api/state?page=…` | L'état d'une page. |
| `GET /owner/api/stream` | Les mises à jour en temps réel. |
| `GET /owner/api/objet?type=…&id=…` | Une fiche. |
| `GET /owner/api/trace` | Le fil d'une tâche. |
| `GET /owner/api/ticket/carte` | La carte d'un ticket. |
| `GET /owner/api/memory/search` | Chercher dans la mémoire. |
| `GET /owner/api/voice/audio` | Un enregistrement d’appel, réservé à une session owner valide. |
| `POST /owner/api/coupe` | Couper ou relancer (Serge, étape, file, invocation). |
| `POST /owner/api/invocation` | Modifier une invocation : prompt (bouton « Modifier la consigne » de sa fiche ; vide ou de plus de 20 000 caractères, il est refusé ; l'ancien est gardé au journal), niveau de modèle, file, priorité, allumée, réflexion (`effort` : `low` à `max`, vide pour celle du modèle). |
| `POST /owner/api/scene/retirer` | Retirer une scène de la bibliothèque des vidéos : `{scene}` (décision Q144). Les ateliers vidéo ne la reçoivent plus ; son dossier est gardé à part. |
| `POST /owner/api/etape` | Allumer ou éteindre une étape. |
| `POST /owner/api/ticket/acte`, `/ticket/discuter` | Répondre à un ticket. |
| `POST /owner/api/voice/debloquer` | « Débloquer les appels » (page Voix) : fermer au journal des appels ceux qui sont restés « en cours » ; rend leur nombre (décision Q101). |
| `POST /owner/api/compte/enregistrer` | « Enregistrer un compte qui existe déjà » (page Système) : `{compte, url, identifiant, mot_de_passe}`. Le mot de passe est chiffré en base aussitôt ; il n'est écrit ni au journal ni dans la réponse (décision Q104). Refusé sans la clé du coffre de l'instance. |
| `POST /owner/api/memory/lesson` | Garder, modifier ou jeter une leçon. |
| `POST /owner/api/reglage` | Changer un réglage : général (`{cible: 'policy', id, value}`), d'invocation, un quota marqué « policy », ou un texte envoyé au modèle (`{cible: 'texte', id, value}`, au plus 4000 caractères ; vide, il n'est pas envoyé). La valeur est vérifiée, l'ancienne devient la valeur précédente, le changement est noté au journal. |
| `POST /owner/api/reglage/precedent` | Remettre la valeur précédente d'un réglage (même corps, sans `value`) ; l'actuelle devient la précédente. |
| `POST /owner/api/bouton` | Un déclencheur « bouton » : crée la tâche de son invocation, avec les champs du formulaire. Refusé, avec la raison, si l'un de ses quotas est plein. |
| `POST /owner/api/flux` | Couper ou rallumer un flux RSS suivi (page Écoute). |
| `POST /owner/api/tache/repartir` | Faire repartir une chaîne d'une tâche (bouton « Repartir d'ici ») : une tâche neuve, copie de celle-ci, et toute sa suite ; refusé pour une tâche en cours, ou d'un essai remplacé. |
| `POST /owner/api/essai/arreter` | Arrêter l'essai total : ses tâches en attente, ses tickets, son cycle d'écoute, ses campagnes, et son business s'il n'était pas arrivé au bout. |
| `POST /owner/api/tache/annuler` | Annuler une tâche en attente (bouton « Annuler la tâche » de sa fiche) : ce qu'elle aurait lancé ensuite ne part pas non plus. |
| `POST /owner/api/lien/passer` | « Passer à la suite » : lance un passage qui attendait un clic, avec ses paramètres gardés (fiche du lien). |
| `POST /owner/api/lien/auto` | L'interrupteur « passage automatique » d'un lien (pour les passages suivants). |
| `GET /owner/api/pipeline/modeles` | Les modèles d'OpenRouter (prix, contexte, outils, note d'intelligence), leurs recommandations par niveau et l'état du catalogue. Lu sur OpenRouter à chaque appel. |
| `POST /owner/api/pipeline/modele` | Un niveau (rapide, moyen, intelligent, code) : son modèle (vide pour celui de l'installation), et facultativement son prix maximum (`max_price`, $/M) et sa tolérance (`tolerance`, entier de 1 à 100 %) (page Pipeline). Un identifiant qu'OpenRouter ne connaît pas est refusé (409) ; un modèle sans outils ou une variante `:batch` est accepté avec un avertissement ; si OpenRouter ne répond pas, la saisie n'est pas bloquée. L'événement `pipeline.model` garde l'ancien modèle. |
| `POST /owner/api/discord/admin` | Ajouter un administrateur Discord (`{"acte": "ajouter", "user_id": "…", "name": "…"}`, identifiant de 17 à 20 chiffres) ou le retirer (`{"acte": "retirer", "user_id": "…"}`) (page Décisions). |
| `POST /owner/api/business/validation` | Chaque brouillon d'un business attend, ou non, la validation d'un humain (`{"venture_id": "…", "actif": true}`, bouton de la fiche du business, Q85). |
| `POST /owner/api/ticket/type` | Un type de ticket : son délai avant expiration (`expiry_minutes`, de 1 à 43 200, `null` pour jamais), la décision annoncée à l'expiration (`default_detail`) et ses boutons (`buttons`, parmi les boutons connus). Tout est vérifié avant d'écrire (page Décisions). |
| `POST /owner/api/invocation/comparer` | Retirer, remettre ou ajouter une table que l'invocation voit pour comparer (boutons de sa fiche). Seule une table décrite en base (`table_views`) peut être vue. |

---

## Discord

Un ticket qui a un fichier joint (la vidéo d'un ticket « Vidéo ») le
reçoit dans son fil, juste après sa carte. Un fichier de plus de 9,5 Mo
ne part pas (Discord refuse 10 Mo à un robot) : le fil dit de le regarder
dans Mission Control. Un envoi refusé est noté au journal, avec la raison.

Le bot (`serge/discord/`) ouvre un fil par ticket dans le forum
« tickets » du serveur de Serge (réglé sur la page Décisions), tout de
suite, à toute heure. Le premier message du fil est la carte du ticket,
avec ses boutons, et mentionne les administrateurs de Serge (table
`discord_admins`, gérée sur la même page) : ils reçoivent une
notification. Seuls eux peuvent cliquer ; un autre membre du serveur
reçoit un refus. Les boutons ont le même effet que dans Mission Control ;
un bouton qui demande un texte ouvre une fenêtre de saisie. Dès qu'un
administrateur répond, ou qu'on répond dans Mission Control, le ticket
est tranché : sa carte est mise à jour, boutons morts, avec qui l'a
tranché (« Approuvé par Clem »), et le fil est archivé. « Ma réponse »
s'ouvre avec le brouillon et son objet, à modifier (sur Discord comme dans
Mission Control). Après « Réécrire », le nouveau brouillon revient dans le
même fil, en bas, avec une nouvelle mention ; l'ancienne carte perd ses
boutons. Sans forum réglé,
les tickets restent dans Mission Control ; seuls les tickets ouverts
après le réglage ont un fil. Le ticket est recopié tel qu'il est en base,
sans résumé par un modèle. Un message libre n'est pas lu (décisions Q85,
Q86 et Q88).

Une carte commence par l'essentiel : « En bref » (pour un plan de
produit, le nom, le domaine et le prix ; pour une demande, ce qui est
demandé en une phrase). Chaque bloc est lisible, une colonne par ligne
(« prix : 2 € par mois »). Un bloc trop long pour la carte montre son
début, sauf le fil d'une conversation qui montre ses derniers messages ;
le bouton **« Voir en entier »** poste alors tout le ticket dans son fil,
sans rien couper (lot 11, Q96). Une demande d'une invocation (ticket
« Demande ») gèle sa tâche : « Répondre » (un texte libre) ou « Faire
sans » la fait repartir avec la réponse ; sans réponse, elle attend.

Discord attend la réponse à un clic en moins de 3 secondes. Le bot répond
donc d'abord (la fenêtre de saisie à ouvrir, un refus, ou un simple
accusé de réception), puis tranche le ticket : une base occupée quelques
secondes ne fait plus échouer le clic. Si l'acte est refusé ensuite (par
exemple, un ticket déjà tranché par quelqu'un d'autre), un message que
seul celui qui a cliqué voit le dit. Les envois et les mises à jour de
cartes tournent à part : un envoi lent ne retarde jamais un clic.

Toute erreur de Discord est notée au journal du service, avec la raison
que Discord donne (exemple : « 50013 Missing Permissions »), lisible sur
la page Health : chaque clic reçu et la réponse envoyée ou refusée, un fil
qui ne s'ouvre pas, une carte pas mise à jour, et chaque fermeture de la
connexion temps réel par Discord, avec son code (exemple : « 4014 »), puis
la reconnexion. Un clic en erreur n'arrête pas le bot. À chaque démarrage,
le bot vérifie que les clics lui arrivent : si l'application Discord a une
« Interactions Endpoint URL », Discord envoie les clics à cette adresse et
pas au bot ; le bot la vide et note l'ancienne valeur au journal (décision
Q90).

Installation : [`installation/DISCORD_SETUP.md`](installation/DISCORD_SETUP.md).
