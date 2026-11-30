# B2C, étape 2 — Petit produit gratuit

Identifiant : `b2c_free_product` (pipeline `b2c`).

**Rôle.** Construire et mettre en ligne un petit produit gratuit, avec les
fonctions principales de l'idée choisie, qui s'utilise sur un téléphone
sans créer de compte.

**Entrée.** Une idée choisie pour un test (`B2C_SELECTED`), avec sa fiche.

**Sortie.** Le produit gratuit en ligne, qui compte ses visites, ses
usages et les inscrits à sa liste d'attente.

---

## Aujourd'hui

Pas encore construite. L'étape existe en base, sans invocation.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Même chaîne que la
conception du POC du B2B ([`2-conception-poc.md`](2-conception-poc.md)),
avec ses propres tables et ses propres consignes :

1. **Le plan** : un produit petit et gratuit, avec les fonctions
   principales, utilisable dès la première page, sur un téléphone, sans
   compte. Le plan écrit aussi les trois angles des vidéos du test (ce que
   chacune montre et promet) et l'adresse du produit, courte, pour se dire
   en trois secondes.
2. **La critique** se met à la place d'un particulier qui arrive de
   TikTok : il comprend en cinq secondes, ou il repart.
3. **Un humain** valide le plan (ticket « Plan »), puis essaie le produit
   avant qu'il soit public (ticket « Tester le produit »).
4. **La construction** et la relecture, sur un écran de téléphone.
5. **Les compteurs** : le serveur compte les visiteurs du produit (un par
   jour et par appareil, sans cookie, sans les robots ni le relecteur de
   Serge) et les usages (l'action que le plan désigne, signalée par le
   produit).
6. **Une liste d'attente** : un champ « préviens-moi quand la version
   complète sort » ; l'e-mail est donné avec l'accord de la personne.
