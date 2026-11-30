# B2C, étape 4 — Choix de l'idée

Identifiant : `b2c_choice` (pipeline `b2c`).

**Rôle.** Parmi les idées testées et gardées, choisir celle qui devient
le produit principal du B2C.

**Entrée.** Les idées dont un humain a gardé le test, avec leurs vues,
leurs visites pour 1 000 vues, leur part d'usage et leurs inscrits à la
liste d'attente.

**Sortie.** Le produit principal du B2C ; les autres idées gardées sont
mises de côté 60 jours.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q132). Elle n'est pas encore essayée sur le serveur.

1. Quand une idée est gardée ou arrêtée, **Proposer l'idée B2C
   principale** (niveau intelligent) part si la place de produit B2C est
   libre, qu'aucun choix n'attend, qu'aucun test B2C ne tourne plus et
   qu'au moins une idée gardée attend. Elle lit les idées gardées (et
   celles mises de côté par un choix précédent) avec le bilan de leur
   test, et en propose une, avec une phrase par idée.
2. Un ticket **« Choix de l'idée B2C »** (`B2C_CHOIX`), sans échéance :
   **valider**, **en choisir une autre** (le nom écrit est lu par « Lire
   l'idée choisie par un humain », niveau moyen ; un nom introuvable
   prévient les humains), ou **aucune**.
3. **Appliquer le choix** (sans LLM) : l'idée choisie passe à
   `B2C_BUILDING` et sa version payante part en conception
   ([`b2c-5-produit-fini.md`](b2c-5-produit-fini.md)) ; les autres idées
   gardées passent à `B2C_PARKED`. « Aucune » les met toutes de côté.
   Une place de test libérée relance un cycle de recherche.

**Différence avec le Décidé** : les idées mises de côté restent
proposables sans limite de temps ; le B2B, lui, oublie les siennes après
60 jours.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Même mécanique que le choix
du principal du B2B ([`4-choix-venture.md`](4-choix-venture.md)), avec la
place de produit du B2C :

1. Quand plus aucun test B2C ne tourne et que la place de produit B2C est
   libre, Serge compare les idées gardées et en propose une, avec une
   phrase par idée.
2. **Un humain décide** dans le ticket « Choix du principal » : valider,
   en choisir une autre, ou aucune. Le ticket attend sa réponse : rien ne
   s'applique tout seul.
