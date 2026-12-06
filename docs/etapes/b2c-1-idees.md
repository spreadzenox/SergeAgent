# B2C, étape 1 — Idées pour particuliers

Identifiant : `b2c_research` (pipeline `b2c`).

**Rôle.** Trouver ce dont des particuliers se plaignent (un service trop
cher, trop lent, ou réservé à ceux qui en ont les moyens), ou ce qui leur
plairait assez pour y revenir (un site gratuit qui vivra plus tard de la
publicité, décision Q141), en tirer des idées de produits web, et choisir
celles à tester, avec l'accord d'un humain.

**Entrée.** L'idée qu'un humain suggère (facultative). Les idées B2C déjà
connues.

**Sortie.** Des idées choisies pour un test (statut `B2C_SELECTED`), avec
leur fiche et les pages qui prouvent le besoin, validées par un humain.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q131). Elle reprend la chaîne de l'étape 1 du B2B
([`1-pre-prospection.md`](1-pre-prospection.md)), avec ses propres tables
(`b2c_cycles`, `b2c_pages`, `b2c_ideas`, `b2c_idea_sources`) et ses propres
consignes. Elle n'est pas encore essayée sur le serveur.

1. **Ouvrir un cycle de recherche B2C** (sans LLM) part du bouton
   « Lancer un cycle B2C », sur la page Écoute. Le champ du bouton reçoit
   l'idée qu'un humain suggère à Serge ; Serge part d'elle. Exemple :
   « relire un bail ». Le bouton est grisé si un cycle B2C est déjà ouvert,
   ou si les deux places de test B2C sont prises.
2. **Explorer le web pour des particuliers** (niveau moyen) cherche des
   besoins concrets de particuliers, en France d'abord : des plaintes, des
   questions sur des forums, des avis négatifs sur un service, les tarifs
   d'un professionnel. Elle préfère les besoins dont la solution se montre
   sur un écran de téléphone. Elle ne lit qu'un aperçu des pages, en garde
   30 au plus, et peut confier une fouille d'Instagram ou de X (Serge n'a
   pas de compte Reddit).
3. **Trier les pages B2C** (niveau rapide, par paquets de 20) : une page
   enrichit une idée connue, montre un besoin nouveau, ou c'est du bruit.
4. **Formuler des idées B2C A**, puis **B** (niveau intelligent) : chacune
   lit les pages « besoin nouveau » et le texte de guidage du cycle, et
   écrit au plus 3 idées. L'idée qu'un humain suggère passe en premier :
   elle s'écrit même sans preuve que des gens paient (Q141). Une fiche
   d'idée dit : ce que fait le produit, pour qui, le prix habituel du
   service et celui de Serge, ce qu'une vidéo de trente secondes
   montrerait à l'écran, l'action qui compte comme « utiliser le
   produit », et les pages qui prouvent le besoin. Exemple : « Mon bail en
   clair », pour des locataires, 150 € chez un avocat contre 9 €, « on
   colle son bail, les clauses illégales s'allument en rouge », « une
   analyse de bail lancée ». Pour un site gratuit qui vivra plus tard de
   la publicité, la fiche le dit à la place du prix de Serge : la
   publicité n'est pas encore en place.
5. **Choisir les idées B2C à tester** (niveau moyen) en prend au plus
   autant qu'il reste de places, parmi les candidates de ce cycle
   seulement : une idée qu'un cycle n'a pas choisie n'est jamais reprise
   par un autre (Q141). Une candidate qui reprend l'idée suggérée passe
   en premier ; puis la force des preuves, ce qui se montre en vidéo, un
   produit gratuit complet que Serge construit lui-même (décision Q136),
   ce qui le fera vivre (l'écart de prix, ou l'envie d'y revenir pour un
   site financé par la publicité) et la légalité. Le cycle est fermé.
6. **Faire valider l'idée B2C choisie** (sans LLM) : pour chaque idée
   choisie, un ticket « Idée B2C à valider » (`B2C_IDEE`, sans échéance)
   montre l'idée, ses preuves, l'idée suggérée et les autres idées du
   cycle (Q141). « Valider » lance la conception de son produit gratuit.
   « Choisir un autre » : l'humain écrit le nom d'une autre idée du même
   cycle, qui part en conception à sa place ; celle de Serge redevient
   candidate ; un nom introuvable le prévient et rouvre le ticket.
   « Arrêter le business » arrête l'idée et libère sa place.

Deux boutons de plus : « Abandonner le cycle B2C en cours » (page Écoute),
et « Arrêter cette idée B2C », sur la fiche d'une idée : elle passe à
`B2C_STOPPED` et libère sa place. Serge n'arrête jamais une idée lui-même.

**Ce qui la sépare du B2B.** Ses tâches ne voient et n'écrivent que des
business du B2C : « Choisir » ne voit jamais un business du B2B, et une
idée du B2C n'est pas le doublon d'un business du B2B. Ses statuts sont à
part : une idée n'occupe jamais une place du B2B, et ne passe jamais par
`KILLED`, qui relancerait le cycle et le choix du principal du B2B.

**La suite** (décision Q132) : une idée validée part au petit produit
gratuit ([`b2c-2-petit-produit.md`](b2c-2-petit-produit.md)). Une place
de test qui se libère (une idée arrêtée, mise de côté, ou choisie pour
devenir le produit payant) relance un cycle B2C tout seul, s'il reste une
place et qu'aucun cycle B2C n'est ouvert.

### Ce qui manque

- Pas de flux RSS, ni d'oubli des vieilles pages, comme le fait le B2B.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026). Un humain peut suggérer une
idée, comme pour le B2B. Deux places de test B2C, à côté de celles du B2B.
