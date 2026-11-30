# B2C, étape 3 — Test par les vidéos

Identifiant : `b2c_video_test` (pipeline `b2c`).

**Rôle.** Montrer le petit produit dans trois vidéos verticales, publiées
par un humain sur TikTok et Instagram, puis mesurer qui vient et qui s'en
sert. Elle remplace la prospection légère du B2B.

**Entrée.** Le petit produit gratuit en ligne.

**Sortie.** Un bilan chiffré, et la décision d'un humain : garder l'idée,
prolonger le test, ou l'arrêter.

---

## Aujourd'hui

**L'étape est en base depuis le lot 17** (30 novembre 2026, décision
Q132), sans aucune invocation propre au B2B. Elle n'est pas encore
essayée sur le serveur.

1. **Lire l'angle d'une vidéo du test** (sans LLM) lit l'angle du rang
   demandé dans le plan, et le donne à l'atelier vidéo, commun aux deux
   pipelines (hors étape, décision Q124, voir
   [`6-prospection-lourde.md`](6-prospection-lourde.md), « L'atelier
   vidéo »). La vidéo garde son rang (`videos.number`) et son but
   (`test`).
2. Le ticket « Vidéo » a un bouton de plus, **« Publiée »** : l'humain qui
   l'a publiée sur TikTok et Instagram colle ses deux adresses. **Une
   vidéo du test est publiée** (sans LLM) lit son rang : la vidéo
   suivante part un jour après (réglage `b2c.attente_video_suivante_minutes`,
   1 440 minutes), trois au plus ; la première lance le premier relevé
   trois jours après (`b2c.attente_premier_releve_minutes`, 4 320).
3. Une vidéo pas publiée deux jours après sa demande
   (`b2c.attente_rappel_video_minutes`, 2 880) : si l'idée est encore en
   test, un ticket d'information le rappelle aux humains. Le test n'est
   jamais jugé sans vidéo publiée.
4. **Le relevé** : si l'idée est encore en test, **Relever les vues sur
   TikTok**, puis **sur Instagram** (niveau web), dans le vrai Chrome,
   connecté aux comptes de Serge (les mêmes pour le B2B et le B2C), en
   lecture seule. Devant une connexion, un captcha ou une vérification,
   la tâche s'arrête et un ticket prévient les humains, qui lisent les
   vues eux-mêmes. Puis **Relever les compteurs du produit** (sans LLM) :
   `cat /data/serge/compteurs.json` dans le conteneur de prod, rangé dans
   `b2c_metrics`.
5. **Faire le bilan du test B2C** (niveau intelligent) : les vues, les
   visites pour 1 000 vues, la part des visiteurs qui utilisent le
   produit, les inscrits, face aux repères (réglages de l'invocation :
   2 000 vues, 2 visites pour 1 000 vues, 1 visiteur sur 3) ; sous
   2 000 vues, il attend deux jours de plus
   (`b2c.attente_releve_suivant_minutes`, 2 880) et relève à nouveau,
   4 relevés au plus. Puis un ticket **« Bilan du test »** (`B2C_BILAN`),
   avec les chiffres et sa recommandation : **garder**, **prolonger le
   test** (un relevé de plus) ou **arrêter le business**. Il n'expire
   pas : rien ne s'applique sans un humain.
6. Gardée, l'idée passe à `B2C_KEPT` et attend le choix
   ([`b2c-4-choix.md`](b2c-4-choix.md)) ; arrêtée, `B2C_STOPPED`, et sa
   place relance un cycle de recherche.

La fiche de l'idée, dans Mission Control, montre ses vidéos et leurs
vues, les compteurs de son produit et le bilan.

---

## Décidé

Décision Q131 (Clem, 28 et 30 novembre 2026).

1. **Trois vidéos, une par jour**, chacune sur un angle du plan. Chaque
   vidéo passe par l'atelier et son ticket : un humain la valide ou la
   fait corriger, la publie sur les deux applis, puis clique « Publiée »
   en collant les deux liens. La première publication lance le compte des
   trois jours.
2. **Les vues** : Serge les relève lui-même, une fois par jour, sur ses
   deux comptes, dans son navigateur, en lecture seule. Devant un captcha,
   il s'arrête et appelle un humain ; si une appli bloque le compte, un
   ticket demande les vues aux humains.
3. **Les repères** : les visites pour 1 000 vues, et la part des
   visiteurs qui utilisent le produit. Au départ, 2 visites pour 1 000 vues
   et 1 visiteur sur 3 qui s'en sert. Sous 2 000 vues au total, Serge
   attend deux jours de plus et relève à nouveau, dix jours au plus.
4. **Le bilan** : Serge écrit les chiffres et sa recommandation (garder,
   prolonger ou arrêter) dans un ticket « Bilan du test », sur Discord.
   **Un humain décide**, et peut garder une idée à laquelle il croit même
   si ses chiffres sont mauvais. Sans réponse, rien n'est arrêté : le
   ticket attend.
5. Un test où aucune vidéo n'est publiée sous 48 heures relance les
   humains par un ticket ; il n'est jamais jugé sans vidéo publiée.
