# B2C, étape 5 — Produit fini

Identifiant : `b2c_product` (pipeline `b2c`).

**Rôle.** Construire la version payante du produit choisi, la mettre en
ligne et brancher le paiement.

**Entrée.** Le produit principal du B2C, avec son petit produit gratuit et
le bilan de son test.

**Sortie.** Le produit en vente, paiement vérifié.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q132). Elle reprend la chaîne de la construction du B2B, invocation par
invocation, avec ses tables (`b2c_plans`, `b2c_critiques`, `b2c_builds`,
`b2c_sheets`, `b2c_faq`, `b2c_offers`, `b2c_reviews`) ; les mises en
ligne (`deployments`) et les ventes (`transactions`) sont communes. Elle
n'est pas encore essayée sur le serveur.

1. L'idée choisie (`B2C_BUILDING`) lance **Concevoir le produit payant
   B2C** (niveau intelligent), qui lit le petit produit, le bilan de son
   test, ses vidéos et leurs vues : ce qui reste gratuit (ce que montrent
   les vidéos), ce qui devient payant, et les offres, **par mois, par an
   ou à l'unité** (`b2c_offers.interval` : `month`, `year`, `once`),
   prix toutes taxes comprises. **Challenger**, puis un ticket « Plan »
   (`B2C_PLAN_PRODUIT`).
2. **Créer le produit B2C dans Stripe, en mode test**, puis **Construire
   le produit payant B2C** (niveau code) dans le même chantier que le
   petit produit : il garde ses compteurs, sa liste d'attente et son
   adresse. Les pages qu'exige la vente à des particuliers sont dans la
   consigne : prix toutes taxes comprises, conditions générales de vente,
   droit de rétractation de 14 jours et son exception (une case à cocher
   avant un service fourni tout de suite), mentions légales, page de
   confidentialité. **Relire** l'essaie sur téléphone puis sur ordinateur,
   jusqu'au paiement par la carte de test de Stripe.
3. Un ticket « Tester le produit » (`B2C_TEST_PRODUIT`), puis **Mettre le
   produit B2C en vente dans Stripe**, **Publier en prod** à la même
   adresse que le petit produit (`same_address`), avec l'adresse e-mail de
   contact du produit (le service client est celui du B2B), et **le
   paiement test de 1 €** (niveau web, la carte de Serge).
4. **Produit B2C en vente** : l'idée passe à `B2C_SELLING`, un ticket
   d'information prévient Julien et Clem, et la vie du produit commence
   ([`b2c-6-vie-du-produit.md`](b2c-6-vie-du-produit.md)).

Une nouvelle version décidée par le point du lundi suit la même chaîne
que celle du B2B (conception, construction, essai d'un humain, prod à la
même adresse) ; « Abandonner la nouvelle version en cours d'un produit
(B2C) », sur la fiche, l'arrête.

**Reste ouvert** : le médiateur de la consommation, qu'un vendeur à des
particuliers doit nommer dans ses conditions de vente. Julien et Clem le
choisissent ; d'ici là, les conditions ne le nomment pas.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Même chaîne que la
construction du B2B ([`5-construction.md`](5-construction.md)) : plan,
critique, Stripe en mode test, construction, relecture jusqu'au paiement,
l'essai d'un humain, domaine, mise en vente, paiement test de 1 €. Ses
tables (plans, critiques, constructions, fiches produit, offres) sont
celles du B2C ; les mises en ligne et les ventes sont communes.

En plus du B2B :

- **ce qui reste gratuit** (ce que montrent les vidéos) et ce qui devient
  payant ;
- **la vente à l'unité**, en plus de l'abonnement ;
- **les pages qu'exige la vente à des particuliers** : conditions de
  vente, droit de rétractation de 14 jours, prix toutes taxes comprises.
  Les pages types sont à faire relire une fois par celui qui vend
  légalement les produits.
