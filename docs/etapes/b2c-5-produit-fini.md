# B2C, étape 5 — Produit fini

Identifiant : `b2c_product` (pipeline `b2c`).

**Rôle.** Construire la version payante du produit choisi, la mettre en
ligne et brancher le paiement.

**Entrée.** Le produit principal du B2C, avec son petit produit gratuit et
le bilan de son test.

**Sortie.** Le produit en vente, paiement vérifié.

---

## Aujourd'hui

Pas encore construite. L'étape existe en base, sans invocation.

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
