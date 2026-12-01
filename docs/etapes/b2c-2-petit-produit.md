# B2C, étape 2 — Petit produit gratuit

Identifiant : `b2c_free_product` (pipeline `b2c`).

**Rôle.** Construire et mettre en ligne un produit gratuit complet, au
niveau des meilleurs produits du marché (décision Q136), qui s'utilise sur
un téléphone sans créer de compte.

**Entrée.** Une idée choisie pour un test (`B2C_SELECTED`), avec sa fiche.

**Sortie.** Le produit gratuit en ligne, qui compte ses visites, ses
usages et les inscrits à sa liste d'attente.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q132). Elle reprend la chaîne de la conception du POC du B2B, invocation
par invocation, avec ses tables (`b2c_plans`, `b2c_critiques`,
`b2c_builds`, `b2c_sheets`, `b2c_faq`) et des consignes réécrites pour des
particuliers. Elle n'est pas encore essayée sur le serveur.

1. Une idée qui passe à `B2C_SELECTED` lance **Concevoir le petit produit
   B2C** (niveau intelligent) : un produit complet, sur téléphone, sans
   compte ; le prix de la future version payante, toutes taxes
   comprises ; les **trois angles des vidéos du test** (table
   `b2c_video_angles` : ce que chacune montre et promet) ; un nom court
   pour l'adresse.
2. **Challenger le petit produit B2C** se met à la place d'un particulier
   qui arrive d'une vidéo ; les tours de critique sont comptés, puis un
   ticket « Plan » (type `B2C_PLAN`) attend un humain, 48 heures.
3. **Construire le petit produit B2C** (niveau code), dans le chantier du
   business, livrable `produit` ; **Relire** l'essaie en ligne sur un
   écran de téléphone puis d'ordinateur, sans voir son code, et vérifie la
   liste d'attente. Les reprises et les passages sont comptés, comme au
   B2B.
4. Un ticket « Tester le produit » (`B2C_TEST`) : un humain l'essaie en
   staging, puis il passe en prod, à **l'adresse que gardera la version
   payante** : un sous-domaine de Serge au nom de l'idée
   (`mon-bail-en-clair.<domaine de Serge>`). Rien n'est acheté.
5. **Petit produit B2C prêt pour les vidéos** : l'idée passe à
   `B2C_TESTING`, et la première vidéo du test part
   ([`b2c-3-test-videos.md`](b2c-3-test-videos.md)). Une mise en prod
   ratée prévient Julien et Clem.

Le concepteur, le critique, le constructeur et le relecteur reçoivent
d'office « Ce que les humains ont demandé » : chaque réponse écrite aux
tickets de l'idée, de tous les tours et de toutes les reprises (décision
Q136). Le constructeur cherche sur le web (« Chercher sur le web
public », « Lire l'aperçu d'une page ») et teste avec de vraies données
téléchargées.

**Le contrat du produit** (écrit dans les consignes du constructeur) :
le produit tient ses compteurs dans `/data/serge/compteurs.json` (les
visiteurs, un par jour et par appareil, mélangés par un hachage, sans
cookie, sans les robots ni le relecteur de Serge ; les usages : l'action
de la fiche de l'idée ; les inscrits à la liste d'attente ; les totaux
puis jour par jour), et sa liste d'attente dans
`/data/serge/liste-attente.json`, avec l'accord de chaque inscrit. Serge
lit les compteurs par « Lancer une commande dans un produit en ligne ».

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Même chaîne que la
conception du POC du B2B ([`2-conception-poc.md`](2-conception-poc.md)),
avec ses propres tables et ses propres consignes :

1. **Le plan** : un produit gratuit et complet, utilisable dès la
   première page, sur un téléphone, sans compte. Le plan écrit aussi les trois angles des vidéos du test (ce que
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
