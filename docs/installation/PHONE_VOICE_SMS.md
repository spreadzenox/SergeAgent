# Option B — SMS + voix commerciale (tuto installateur)

Objectif : Serge **appelle et décroche** pour du commercial, tout en
gardant une SIM réelle pour les OTP et le relationnel. C'est l'Option A
**plus** un tronc SIP VoIP — pas un remplacement.

Vue d'ensemble : [`PHONE_OPTIONS.md`](PHONE_OPTIONS.md).
Prérequis : [`PHONE_SMS_ONLY.md`](PHONE_SMS_ONLY.md) installé et vérifié.

- Durée : ~1 h de SIP/Asterisk après l'Option A.
- Coût : Option A (2 €/mois) + DID ~2–6 €/mois + minutes
  (~0,01–0,04 €/min FR). Mois calme ≈ 5–15 € tout compris.
- Compétences : compte SIP + KYC, éditer deux fichiers Asterisk,
  ouvrir les ports SIP/RTP sur le VPS.

## Architecture cible

```
                         ┌── SIM 06/07 (Option A) ── OTP + relationnel humain
                         │
Serge (voix temps réel speech-to-speech, repli tour-par-tour)
    ↕ SIP/RTP local
Asterisk minimal sur le VPS (pjsip + dialplan + enregistrement)
    ↕ trunk SIP (TLS/SRTP si possible)
Opérateur VoIP ── DID NPV/géo ──↕ RTC ── prospects / clients
```

Deux numéros, deux rôles, zéro ambiguïté :

| Numéro | Rôle | Jamais |
| --- | --- | --- |
| 06/07 SIM (Option A) | OTP/2FA, rappels clients connus, inbound humain | Prospection automatisée (illégal + suspension SIM) |
| DID VoIP NPV (0162…) | Prospection automatisée conforme, voix agent sortante | OTP/2FA (rejet `nonFixedVoip`), urgence |

Si l'installateur ne retient qu'une phrase : **la SIM prouve que
Serge est quelqu'un, le SIP prouve que Serge est une entreprise.**

## Pourquoi VoIP-only ne suffit pas (limites dans le cadre Serge)

Cette section est le cœur du choix B = A + SIP. Chaque limite est
évaluée pour un Serge commercial.

### 1. OTP / création de comptes : rédhibitoire

Voir [`PHONE_OPTIONS.md`](PHONE_OPTIONS.md) : les plateformes
filtrent `nonFixedVoip` avant d'envoyer le code. Pour Serge, qui crée
des comptes (Google, WhatsApp Business, banques, marketplaces),
un VoIP-only = des créations qui échouent en silence ou des comptes
suspendus après coup. Aucun fournisseur SIP « FR » ne change le
`line_type`. **Mitigation : la SIM de l'Option A.** Non négociable.

### 2. Prospection : le VoIP est obligatoire, mais pas n'importe lequel

Le 06 est interdit en prospection ; le NPV est imposé pour les appels
automatisés. Donc pour la voix sortante commerciale, le VoIP n'est pas
une limitation — c'est **la seule forme légale**. La limitation, c'est
de croire qu'un DID « FR » quelconque suffit : il faut un numéro dont
l'opérateur garantit la présentation CLI autorisée (délégation
explicite du titulaire, exigée par l'ARCEP pour les NPV) et qui
survit à la certification 2026 (blocage de l'usurpation).

Concrètement : commander explicitement un NPV (ou un géo affecté à
l'entreprise avec délégation propre), pas « le premier 09 dispo ».

### 3. Taux de décroché : le prix de la légalité

Les Français ont appris les tranches NPV/09-démarchage : le taux de
décroché est structurellement plus bas qu'un 06. C'est un coût
commercial réel, pas un bug technique. L'inverse (prospecter en 06
ou en CLI usurpé) décroche mieux pendant quelques jours puis fait
couper la ligne et expose à la DGCCRF. Le kit ne documente pas de
contournement : horaires, quotas (4/30j), consentement/contrat,
Bloctel.

### 4. Réputation et certification CLI

Depuis janvier 2026, les opérateurs FR certifient l'identité de
l'appelant et bloquent les CLI non autorisés ; les signalements
« J'alerte l'ARCEP » ont doublé en 2025. Un trunk qui permet de
présenter n'importe quel CLI est un trunk à fuir : c'est le pattern
fraude. Exiger : CLI = le DID affecté, pas de rotation de numéros,
pas de spoofing « pour tester ».

### 5. SMS du trunk : ne pas compter dessus

En FR, le SMS d'un DID VoIP est souvent in-only, alphanumérique
(OACP), ou absent. Le P2P 06/07 n'existe pas en SIP. Tous les flux
SMS de Serge restent sur la SIM (Option A). Le trunk fait la voix,
point.

### 6. Souveraineté et support

- Zadarma : prix imbattables, SIP simple, mais siège hors FR,
  support variable.
- OVH Telecom : FR, conforme, intégration propre, tarifs corrects,
  API moins sexy.
- Twilio : meilleures API voix/IA (Media Streams), mais DID FR
  mobile = parcours dossier + semaines, prix US, données US.

Pour un kit FR commercial : **Zadarma ou OVH d'abord**, Twilio si on
veut la voix programmable la plus riche et qu'on accepte le coût et
le KYC. Aircall/Diabolocom = étape « centre d'appels », hors kit.

### 7. Qualité audio et urgence

Qualité SIP sur VPS correct : G.711/G.722, jitter maîtrisé, largement
assez pour un agent (le RTC est de toute façon en 8–16 kHz). Prévoir
quand même : pas d'appels d'urgence fiables en nomade, pas de garantie
RTC sur coupure internet, monitoring du trunk (OPTIONS ping,
alerte si registration perdue).

## Fournisseur : commander le bon numéro

1. Créer le compte au **nom légal de l'entreprise/owner** (KYC :
   pièce + justificatif, parfois KBIS). Le titulaire du numéro doit
   être le donneur d'ordre des campagnes.
2. Commander un DID **NPV** (tranches listées dans
   [`PHONE_OPTIONS.md`](PHONE_OPTIONS.md)) si l'usage est la
   prospection automatisée. Un géo 01–05 affecté à l'entreprise
   convient pour du relationnel sortant non automatisé.
3. Noter : serveur SIP, transport (TLS préféré), username,
   password, DID au format E.164. Serveur/username/DID partent dans
   le TOML (`[phone_voice]` + `[identity]`, non secrets) ; le password
   part dans le sidecar age (`sip_trunk_password`), **jamais** dans
   le TOML.
4. Vérifier le contrat : présentation CLI garantie ? TLS/SRTP ?
   Combien de canaux simultanés ? CDR et enregistrement légaux ?
   Conditions d'usage automatisé (certains CGV interdisent les
   robots d'appel — les lire avant de payer).

## Installation pas à pas

### 1. Asterisk sur le VPS (paquet + configs builder)

Le builder rend les configs (`config_root/asterisk/`) et les units
(`serge-asterisk`, `serge-voice-bridge`). Seul prérequis hôte :

```sh
sudo apt update && sudo apt install -y asterisk
```

Asterisk tourne en user-space (`asterisk -f -C ...`, pas de root,
pas de `/etc/asterisk`). `[directories]` dans `asterisk.conf` est
une section active (sans `(!)` template), sinon le binaire retombe
sur `/var/run/asterisk` et `/var/lib/asterisk` et refuse de démarrer.
`astdatadir` reste le paquet (`/var/lib/asterisk`) : la doc XML
Stasis n’existe pas dans le varlib user-space. Spool et cache
restent sous `config_root` / `XDG_RUNTIME_DIR`.
Le transport trunk PJSIP bind `0.0.0.0` (TLS `:5061`, sinon `:5060`) :
un bind loopback n’envoie jamais le REGISTER. Le softphone de test
reste joignable en local (`127.0.0.1:5061`, même socket). Zadarma
sert un certificat wildcard : `verify_server=no` +
`allow_wildcard_certs=yes` (RFC 5922 / pjproject). TLS
impose SRTP (`media_encryption=sdes`), sinon **488 SRTP
required**. RTP
`10000-10100/udp` à ouvrir en entrée (restreindre aux IP du trunk
si possible). Le CLI est posé **avant** l’INVITE (`Local/…@serge-dial`
+ `callerid` / `send_pai` / `P-Asserted-Identity` = DID du couple).
Sans PAI, Zadarma présente son numéro par défaut (souvent UK).

Chaque appel est enregistré (`state/voice/records/`, les deux voix dans un
seul fichier). Le plan d'appel donne un nom à l'appel et s'en sert deux
fois : c'est le nom du fichier, et c'est l'UUID qu'il donne à AudioSocket.
Le pont reçoit donc le nom du fichier avec l'appel : à la fin, il note son
chemin dans le journal des appels, et l'appel s'écoute depuis la page Voix
de Mission Control. Le nom porte « 5e7e », l'heure du serveur
(AAMMJJHHMMSS), le sens (1 : entrant, 2 : sortant) et les 15 derniers
chiffres du numéro, complétés de zéros. Exemple :
`5e7e2612-0114-3055-2000-033612345678.wav` est un appel passé au
+33612345678 le 1er décembre 2026 à 14 h 30 min 55 s. Si le fichier n'est
pas là à la fin de l'appel, le journal du pont le dit (« enregistrement
introuvable (5e7e….wav) ») et la page Voix ne propose pas d'écoute. Les
appels passés à la main depuis le softphone gardent l'ancien nom
(`<AAAAMMJJ-HHMMSS>-<UNIQUEID>-<numéro>.wav`) : ils ne passent pas par le
pont et ne sont pas au journal des appels.

Les appels entrants (28 novembre 2026) : chez Zadarma, le numéro (DID)
doit être dirigé vers le compte SIP de Serge (« Direct to SIP » = son
identifiant), pas vers un serveur extérieur (« External server »). Zadarma
envoie alors l'appel par la connexion TLS que Serge a ouverte vers
l'adresse directe de `sip.zadarma.com` (enregistrement A), et sous
l'identifiant SIP (`INVITE sip:22354@…`). Le kit en tient compte : une
deuxième section `identify` (`trunk-direct`, `srv_lookups = no`) reconnaît
cette adresse, que les SRV ne donnent pas, et le plan d'appel renvoie
l'identifiant SIP vers l'entrée de Serge. Sans elles, Asterisk répond
`401 Unauthorized` et l'appel raccroche aussitôt. `pjsip.conf` n'est écrit
qu'à l'installation (il porte le mot de passe du trunk) ; le plan d'appel
est réécrit à chaque déploiement.

Tester sans Serge d'abord : softphone (Linphone, sur le VPS)
enregistré comme `serge-agent` (même secret que le trunk, loopback
uniquement), appel entrant vers le DID (ça sonne ?), appel sortant
vers son propre mobile (le CLI affiché est bien le NPV ?).

### 2. L’agent Serge (speech-to-speech ; repli tour-par-tour)

La voix principale est **en temps réel** (speech-to-speech)
via AudioSocket : Phonic d'abord (modèle `phonic-1.1`, voix `henri`, en
français, décision Q125), puis xAI Realtime et OpenAI Realtime en secours.
L'ordre, les modèles, les voix et la langue de Phonic sont des réglages de
l'agent vocal (« Parler au téléphone ») : `fournisseurs`, `modele_phonic`,
`voix_phonic`, `langue_phonic`…
L'agent est réglé en base comme une invocation, « Parler au téléphone »
(page Pipeline) : son prompt, ses fournisseurs, modèles et voix, sa durée
maximale, ce qu'il reçoit au décrochage (la fiche du contact, son e-mail,
son fil, la fiche produit, le but de l'appel) et ses outils (chercher un
contact, noter une adresse une fois confirmée, raccrocher). Le plan d'appel
écrit l'heure, le sens et le numéro de l'appel dans l'UUID d'AudioSocket
(c'est aussi le nom de l'enregistrement, voir plus haut) : l'agent
sait à qui il parle, et commence selon le sens (« Début d'un appel que
Serge passe » ou « … reçoit », page Pipeline) ; quand il appelle, il laisse
d'abord la personne dire « allô ». Il raccroche lui-même après l'au revoir
ou son message sur un répondeur, et quand plus personne ne parle (décision
Q133). À la fin, la transcription des deux voix entre dans le fil du
contact, avec la façon dont l'appel s'est fini ; le journal du pont la dit
aussi (« fin après 9 s (la personne a raccroché) »). Pour comprendre un
appel raté sans
accès à la machine : page Voix de Mission Control, « Journaux du serveur »
(le pont vocal, Asterisk et le secours tour par tour).

```
appel → Asterisk → AudioSocket 127.0.0.1:8792
  (entrant : canal PJSIP ; sortant : U() sur le trunk, pas Local)
  → voice-bridge / s2s.py → Phonic (sinon xAI, puis OpenAI)
  → PCM 8 kHz (Phonic, xAI) / 24 kHz (OpenAI), lecture 20 ms
  → micro : Phonic l'a en continu (il détecte les tours et envoie du
    son sans arrêt) ; xAI et OpenAI après le bonjour, quand le son de
    Serge est joué (VAD + commit 1,2 s)
si socket/session HS → AGI turn.py (Record 6 s → Whisper →
  OpenRouter → TTS, tours réglés en base) → menu DTMF « 1 = rappel »
  → répondeur
```

- Clés sidecar : `openai_api_key`, `xai_api_key`,
  `openrouter_api_key`. La clé de Phonic (tableau de bord de Phonic, « API
  Keys ») se pose à la main sur le serveur, sans passer par le chat :

  ```bash
  install -m 600 /dev/null ~/.config/serge/secrets/phonic.key && nano ~/.config/serge/secrets/phonic.key
  ```

  Sans elle, Phonic est passé et l'appel part chez xAI.
- Sans clé temps réel / échec mid-call : AudioSocket rend la main,
  l’AGI enchaîne. Jamais de crash d’appel, jamais de raccrochage sec.
- Enregistrement + CDR + transcriptions + métadonnées par appel
  (`state/voice/`) : preuve, coaching, litiges, écoute owner via
  Mission Control (page Voix, « Écouter ») : l'appel entier en voix
  directe, le message laissé après le bip pour un appel mené par le
  secours tour par tour. Rétention à fixer au mandat.
- Le tour-par-tour reste le plancher NPV-compatible : si le temps
  réel est indisponible, l’appel dégrade, il ne meurt pas.

### 3. Garde-fous commerciaux (livrés dans `serge/voice/`)

La voix sortante est une mutation externe, refus par défaut :

- [x] `sandbox` : **aucun** appel sortant (mandat + broker).
- [x] Live : lun–ven 10h–13h / 14h–20h heure de Paris hors fériés FR,
  max 4 tentatives / 30 j / destinataire, base consentement/contrat
  obligatoire (`serge/voice/bridge.py consent-grant`), révocation immédiate.
- [x] Blocklist (Bloctel, « ne plus appeler ») : refus avant
  composition (`serge/voice/bridge.py block-add`).
- [x] CLI verrouillé au NPV (broker + dialplan). Aucun paramètre
  d'appel ne peut le changer.
- [x] Coupe-circuit `voice.send` (Mission Control, page En direct) +
  `external_actions_enabled` : stoppe tout sortant. Idempotence par `request_id`.
- [ ] Enregistrement annoncé (« cet appel peut être enregistré… »)
  selon les obligations applicables + rétention bornée — **à écrire
  dans le message d'accueil par l'owner**.
- [ ] Plafond €/jour chez le fournisseur — **à configurer côté trunk**,
  en plus du réglage « Appels par jour » côté Serge (page Policy, famille
  « Plafonds par canal »).

### 4. Et la SIM dans tout ça ? (5 min)

Rien ne change à l'Option A : elle continue de recevoir les OTP et
porte le relationnel humain. Deux règles de routage à écrire et à
afficher dans le kit :

1. **Prospect inconnu → NPV.** Jamais le 06.
2. **Client connu qui rappelle / conversation en cours → 06.**
   Le 06 rappelle un humain, le NPV appelle un fichier.

Les deux numéros sont dans le TOML `[identity]` (champs non
secrets `phone_sms_number`, `phone_voice_number`, schématisés) pour
que les logs, le broker et le dialplan sachent qui est qui.

## Vérification de fin

1. Inbound DID → agent décroche, parle, transcrit, enregistre.
2. Outbound vers son propre mobile → CLI = NPV, audio propre dans
   les deux sens, MixMonitor présent : l'appel a son lien « Écouter »
   sur la page Voix de Mission Control.
3. OTP vers la SIM → toujours reçu (non-régression Option A).
4. Hors plage horaire → sortant refusé avec log explicite.
5. Kill-switch → file sortante vidée en < 60 s.
6. Facture trunk du mois test : conforme au plafond, CDR cohérents
   avec les logs Serge.

## Dépannage

| Symptôme | Cause probable | Fix |
| --- | --- | --- |
| Registration trunk perdue | Bind loopback, mot de passe, IP allowlistée, wildcard TLS | `pjsip show registrations` ; le transport trunk doit être `0.0.0.0`, pas `127.0.0.1`. Fallback UDP temporaire pour isoler TLS. |
| Audio un seul sens | NAT/RTP, ports 10000+ fermés | `rtp.conf` + firewall, `external_media_address` / `external_signaling_address` sur le VPS. |
| CLI affiché ≠ DID (ex. numéro UK Zadarma) | INVITE sans PAI / originate direct trunk | `Local/…@serge-dial` + PAI = DID du couple. Vérifier le 09/NPV rattaché au SIP chez Zadarma. |
| Appel entrant qui raccroche aussitôt | Le DID pointe vers un « External server » chez Zadarma, ou Asterisk ne reconnaît pas l'adresse de l'opérateur (`401 Unauthorized`) | DID → « Direct to SIP » ; `pjsip show identifies` doit contenir l'adresse de `sip.zadarma.com` (section `trunk-direct`). Historique SIP : `pjsip set history on`, puis `pjsip show history`. |
| Serge parle mais n'entend rien (journal `mic 0`) | Le micro attend la fin du son de Serge, et le fournisseur en envoie sans arrêt | Un fournisseur en duplex intégral (Phonic) déclare `full_duplex` : le micro reste ouvert. |
| Décroché silencieux | RTP / bruit de ligne envoyé au VAD avant le bonjour | Le pont coupe le micro jusqu’à `response.done` (ou 4 s) et n’envoie que le slin au-dessus du RMS. Journal : `voice-s2s: session` puis `audio N`. |
| Correspondants « je n'ai rien compris » | TTS trop rapide / pas de tour de parole | Ralentir, phrases courtes, barge-in, proposer le DTMF. |
| Des appels attendent (« appel reporté : line_busy ») | La ligne est prise : « Appels en même temps, au plus » (page Policy, 1 au départ, Q130) | Normal : l'appel réessaie 2 minutes plus tard. Un appel resté « en cours » après un arrêt du pont tient la ligne une heure au plus : bouton « Débloquer les appels » (page Voix). |
| Facture anormale | Boucle de composition / retry agressif | Plafonds, backoff, alerte €/jour. Couper le trunk avant de debugger. |

## Coûts et limites assumées

- DID + minutes : prévoir 5–15 €/mois en usage calme, plus en
  campagne. Le poste qui explose, c'est les minutes, pas le DID.
- Taux de décroché NPV < 06 : assumé, légal, non contourné.
- Pas d'OTP sur le DID, pas d'urgence fiable, pas de « un seul
  numéro qui fait tout ».
- La SIM reste un point de fragilité physique (voir Option A).
  Le trunk est un point de fragilité contractuelle (CGV, KYC,
  suspension). Les deux sont monitorés, aucun n'est critique seul :
  sans trunk, Serge reçoit encore les OTP ; sans SIM, Serge appelle
  encore (mais ne crée plus de comptes).

## Encore à faire (hors kit)

- Monitoring runtime : heartbeat SMS (« silence radio »), alerte
  registration trunk perdue, €/jour vs CDR.
- Annonce légale d'enregistrement dans les messages d'accueil.
- Annonce barge-in / DTMF pendant le S2S (aujourd’hui : DTMF après
  repli AGI).
- `request_voice_call` dans l'ActionBroker central (aujourd'hui :
  broker voix dédié, même pattern que `SmsInbox`).
