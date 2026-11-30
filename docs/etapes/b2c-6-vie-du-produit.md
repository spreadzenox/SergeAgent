# B2C, étape 6 — Vie du produit

Identifiant : `b2c_product_life` (pipeline `b2c`).

**Rôle.** Faire vivre le produit en vente : des vidéos régulières sur
l'offre payante et les nouveautés, des corrections et des évolutions.
Elle remplace la prospection lourde du B2B.

**Entrée.** Le produit en vente.

**Sortie.** Des clients, et un produit qui évolue avec ce qu'ils
demandent.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q132). Elle n'est pas encore essayée sur le serveur.

1. **À la mise en vente**, **Annoncer la version payante à la liste
   d'attente** (sans LLM) lance `serge-annoncer` dans la prod du produit :
   il écrit une fois à chaque inscrit, et reprend où il s'était arrêté
   (le plafond d'e-mails du jour) ; une annonce ratée prévient les
   humains. En même temps, un premier point décide des vidéos du
   lancement.
2. **Chaque lundi à 8 h 30**, pour chaque produit B2C en vente : l'annonce
   est relancée (finie, elle n'envoie plus rien), Serge relève les vues
   de ses vidéos sur TikTok et Instagram et les compteurs du produit,
   puis **Faire le point sur un produit B2C** (niveau intelligent) : ses
   ventes, ses abonnements, ses compteurs, ses vidéos et leurs vues, les
   demandes des clients. Il décide ce qu'on fait du produit (rien,
   corriger, faire évoluer : une nouvelle version, comme au B2B,
   [`b2c-5-produit-fini.md`](b2c-5-produit-fini.md)) et les vidéos de la
   semaine, **trois au plus** (réglage de l'invocation, `videos_max`).
   Le bouton « Faire le point sur ce produit B2C maintenant », sur la
   fiche, fait de même à la demande.
3. Chaque vidéo décidée passe par l'atelier et son ticket « Vidéo » : un
   humain la valide, la publie et clique « Publiée » ; ses vues sont
   relevées au point suivant.
4. **Les ventes et les bugs** : un paiement arrivé dans Stripe pour un
   produit B2C lance « Enregistrer une vente B2C », et seulement elle ;
   un bug signalé lance « Trier un bug signalé (B2C) ». Les e-mails des
   clients arrivent à la boîte commune et sont traités par la
   conversation du B2B (« Traiter une réponse »), hors étape.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Elle reprend le point du
lundi du B2B ([`6-prospection-lourde.md`](6-prospection-lourde.md), « Faire
vivre le produit en vente ») :

1. **À la mise en vente**, Serge écrit aux inscrits de la liste d'attente
   et prépare une première série de vidéos sur l'offre payante.
2. **Chaque lundi**, Serge fait le point avec les vues, les visites, les
   usages et les ventes de la semaine, et décide : corriger ou faire
   évoluer le produit, comme pour le B2B, et quelles vidéos faire (une
   nouveauté, le prix, une question reçue par e-mail), **trois par semaine
   au plus** (réglable).
3. Un humain valide et publie chaque vidéo ; Serge relève ses vues, une
   fois par semaine.
4. Les ventes de Stripe et les e-mails reçus à l'adresse de contact du
   produit sont traités comme pour le B2B.
