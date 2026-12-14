#!/usr/bin/env python3
"""L'atelier vidéo de bout en bout (décision Q124).

Docker, les modèles, OpenRouter et Discord sont des faux ; le pipeline en
base, l'interpréteur, les écritures, les tickets et le journal sont réels.
Les commandes de l'image (``controler``, ``rendre``) sont deux faux
programmes : le vrai moteur vidéo ne tourne pas dans les tests.

Scénarios :
- le bouton « Faire une vidéo pour ce business » : la vidéo est écrite,
  montée (la voix est dite une fois, dans l'atelier du business),
  contrôlée et rendue, relue ; le relecteur demande une correction, le
  montage reprend pour un second passage, puis la vidéo est gardée et un
  ticket « Vidéo » s'ouvre, avec le fichier joint ;
- Discord reçoit le fichier dans le fil du ticket, Mission Control le
  montre dans la carte ;
- « À corriger » garde les remarques d'un humain : l'auteur réécrit la
  fiche d'après toutes ses remarques (Q139), puis le montage reprend ;
  le monteur relit la note qu'il a prise au premier passage ; « Valider »
  note la vidéo acceptée, et Serge tire la leçon des notes de l'épisode
  (Q140) ; « Abandonner » la laisse de côté ;
- les passages de montage sont comptés : au-delà, la vidéo va telle
  qu'elle est à un humain ;
- un envoi de fichier à Discord part en plusieurs parties, avec son nom ;
- « Essayer l'atelier vidéo », sur la page Système : la vidéo part sur le
  business d'essai dont le produit est en vente ; sans ce business, un
  ticket d'information le dit et rien n'est écrit.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.store import default_canon_path, open_db, utcnow  # noqa: E402
from serge.discord import forum, rest  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.triggers import fire_button  # noqa: E402
from serge.llm.client import ChatResult, ToolCall  # noqa: E402
from serge.mc.proj_tickets import project_carte  # noqa: E402
from serge.sandbox import atelier  # noqa: E402
from serge.tickets.acts import APPROVE, REJECT  # noqa: E402
from serge.tickets.lifecycle import decide  # noqa: E402
from serge.tickets.reponses import noter_reponse  # noqa: E402
from tests.test_chantier import faux_docker  # noqa: E402

SCRIPT = 'Une calculette à dix euros ? Moi, je te la fais gratuite. Va sur calc.exemple.fr.'
SCRIPT_REECRIT = 'Dix euros pour une calculette ? Sérieux ? Moi, je la code en cinq minutes. calc.exemple.fr.'
SON = b'ID3' + b'\x07' * 3000
MP4 = b'\x00\x00\x00\x18ftypmp42' + b'\x01' * 5000
NOTE_DU_MONTEUR = (
    'Les débuts de scène écrits à la main se décalent quand la voix change.'
)
LECON_DU_MONTEUR = 'Le monteur cale chaque scène sur les temps de la voix.'


class _Reponse:
    def __init__(self, corps: bytes) -> None:
        self._corps = corps
        self.status = 200

    def read(self) -> bytes:
        return self._corps

    def __enter__(self) -> _Reponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def appel(ident: str, nom: str, **args: Any) -> ToolCall:
    return ToolCall(ident, nom, json.dumps(args))


class FauxModeles:
    """Chaque invocation LLM de l'atelier, reconnue à son prompt."""

    MARQUES = (
        ('Tu écris une vidéo verticale', 'ecrire'),
        ('Tu montes une vidéo verticale', 'monter'),
        ('Tu relis une vidéo verticale', 'relire'),
        ('Un épisode du travail de Serge vient de se terminer', 'lecon'),
    )

    def __init__(self, verdicts: list[str]) -> None:
        self.verdicts = list(verdicts)
        self.par_role: dict[str, list[list[dict]]] = {}

    def __call__(self, _key, _model, messages, tools=None, **_kw):
        system = messages[0]['content']
        role = next((r for m, r in self.MARQUES if m in system), None)
        assert role, f'prompt inattendu : {system[:80]}'
        outils = sum(1 for m in messages if m.get('role') == 'tool')
        if not outils:
            self.par_role.setdefault(role, []).append(messages)
        return getattr(self, f'_{role}')(messages, outils)

    @staticmethod
    def _json(data: dict[str, Any]) -> ChatResult:
        return ChatResult(json.dumps(data), 10, 10, 'faux', 1)

    @staticmethod
    def _video(messages: list[dict]) -> str:
        return re.search(
            r'vid_[0-9a-f]{12}', json.dumps(messages, ensure_ascii=False)
        ).group(0)

    def _lecon(self, _messages, outils) -> ChatResult:
        if not outils:
            return ChatResult(
                '',
                10,
                10,
                'faux',
                1,
                tool_calls=(
                    appel(
                        'l',
                        'proposer_une_lecon',
                        lesson=LECON_DU_MONTEUR,
                        **{'for': ['monter_video']},
                    ),
                ),
            )
        return self._json({'bilan': 'Une leçon pour le monteur.'})

    def _ecrire(self, messages, _outils) -> ChatResult:
        # Réécrite après la remarque d'un humain, le texte change ; après
        # celles du relecteur seul, l'auteur le recopie.
        vu = '\n'.join(str(m.get('content') or '') for m in messages)
        reecrire = (
            'La vidéo à réécrire' in vu
            and '"remarques_d_un_humain": ""' not in vu
        )
        return self._json(
            {
                'angle': 'Une calculette gratuite contre celles à dix euros',
                'accroche': 'Une calculette à dix euros ?',
                'script': SCRIPT_REECRIT if reecrire else SCRIPT,
                'plans': 'Phrase 1 : une étiquette de prix.\nPhrase 2 : la capture du site.',
                'legende': 'Gratuit, et mieux. calc.exemple.fr',
                'mots_diese': '#calculatrice #gratuit',
            }
        )

    def _monter(self, messages, outils) -> ChatResult:
        video = self._video(messages)
        premier = len(self.par_role['monter']) == 1
        if not outils and premier:
            return ChatResult(
                '',
                10,
                10,
                'faux',
                1,
                tool_calls=(
                    appel(
                        'a',
                        'dire_texte',
                        text=SCRIPT,
                        path=f'{video}/assets/voix.mp3',
                    ),
                    appel(
                        'b',
                        'chantier_fichiers',
                        command='create',
                        path=f'{video}/index.html',
                        file_text='<html>v1</html>',
                    ),
                    appel('n', 'prendre_une_note', note=NOTE_DU_MONTEUR),
                ),
            )
        if not outils:
            return ChatResult(
                '',
                10,
                10,
                'faux',
                1,
                tool_calls=(
                    appel(
                        'c',
                        'chantier_fichiers',
                        command='str_replace',
                        path=f'{video}/index.html',
                        old_str='v1',
                        new_str='v2',
                    ),
                ),
            )
        return self._json(
            {'fini': 'oui', 'compte_rendu': 'Montée et contrôlée.'}
        )

    def _relire(self, messages, outils) -> ChatResult:
        video = self._video(messages)
        if not outils:
            return ChatResult(
                '',
                10,
                10,
                'faux',
                1,
                tool_calls=(
                    appel(
                        'd',
                        'chantier_image',
                        path=f'{video}/revue/review-beats.jpg',
                    ),
                    appel(
                        'e',
                        'chantier_fichiers',
                        command='view',
                        path=f'{video}/index.html',
                    ),
                ),
            )
        verdict = self.verdicts.pop(0) if self.verdicts else 'bon'
        remarques = (
            't=2,0 s · scène 1 · le prix sort de la zone lisible → le remonter de 60 px'
            if verdict != 'bon'
            else ''
        )
        return self._json(
            {
                'verdict': verdict,
                'remarques': remarques,
                'compte_rendu': 'Planches et code relus.',
            }
        )


class VideoTests(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        # Les deux commandes de l'image dont le pipeline se sert sans LLM.
        outils = self.dossier / 'outils'
        outils.mkdir()
        (outils / 'controler').write_text(
            '#!/bin/sh\nmkdir -p revue && printf "\\377\\330\\377planche" > revue/review-beats.jpg\n'
            'echo \'{"ok": true, "erreurs": [], "avertissements": []}\'\n'
        )
        (outils / 'rendre').write_text(
            '#!/bin/sh\nmkdir -p sortie && cp "$FAUX_MP4" sortie/video.mp4\n'
            'echo \'{"ok": true, "fichier": "sortie/video.mp4", "duree": 30.5}\'\n'
        )
        for script in outils.iterdir():
            script.chmod(0o755)
        (self.dossier / 'faux.mp4').write_bytes(MP4)
        env = {
            'SERGE_SYSTEM_ROOT': str(self.dossier),
            'FAKE_DOCKER_OUTILS': str(outils),
            'FAUX_MP4': str(self.dossier / 'faux.mp4'),
            **faux_docker(self.dossier),
        }
        for patch in (
            mock.patch.dict(os.environ, env),
            mock.patch.object(
                atelier, 'read_api_key', return_value='cle-essai'
            ),
            mock.patch.object(atelier.urllib.request, 'urlopen', self._voix),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.voix: list[dict[str, Any]] = []
        self.conn = open_db(default_canon_path())
        self.addCleanup(self.conn.close)
        set_heartbeat(self.conn, True)
        now = utcnow()
        self.conn.execute(
            "INSERT INTO ventures(id, name, created_at, updated_at) VALUES('ven_calc', 'Calculatrice', ?, ?)",
            (now, now),
        )
        self.conn.commit()

    def _voix(self, requete: Any, timeout: float = 0) -> _Reponse:
        self.voix.append(json.loads(requete.data))
        return _Reponse(SON)

    def _vider(self, modeles: FauxModeles) -> None:
        for _ in range(80):
            travaux = process_one(self.conn, 'works', caller=modeles)
            echanges = process_one(self.conn, 'conversations', caller=modeles)
            if travaux is None and echanges is None:
                return
        raise AssertionError('les files ne se vident pas')

    def _echecs(self) -> list[tuple]:
        return [
            tuple(r)
            for r in self.conn.execute(
                "SELECT invocation_id, last_error FROM tasks WHERE status='failed'"
            )
        ]

    def _un(self, sql: str, *args: Any) -> tuple:
        row = self.conn.execute(sql, args).fetchone()
        return tuple(row) if row is not None else ()

    def _repondre(self, acte: str, texte: str = '') -> None:
        ticket = self._un(
            "SELECT id FROM tickets WHERE type='VIDEO' ORDER BY created_at DESC, rowid DESC"
        )
        self.assertTrue(ticket, 'pas de ticket Vidéo')
        issue = (
            'APPROVED'
            if acte in APPROVE
            else 'REJECTED'
            if acte in REJECT
            else 'EDITED'
        )
        decide(self.conn, str(ticket[0]), issue, actor='owner', note=texte)
        noter_reponse(self.conn, str(ticket[0]), acte, texte, 'owner')
        self.conn.commit()

    def _lancer(self, modeles: FauxModeles, consigne: str = '') -> str:
        form = {
            'venture_id': 'ven_calc',
            "consigne pour cette vidéo, facultative : l'angle, ce qu'il faut montrer du produit…": consigne,
        }
        self.assertIsNotNone(
            fire_button(self.conn, 'bouton_faire_une_video', form)
        )
        self.conn.commit()
        self._vider(modeles)
        self.assertEqual(self._echecs(), [])
        return str(self._un('SELECT id FROM videos ORDER BY rowid DESC')[0])

    def test_une_video_de_son_script_a_son_ticket(self) -> None:
        modeles = FauxModeles(['a_corriger', 'bon'])
        video = self._lancer(modeles, 'montre le calcul de TVA')
        ligne = self._un(
            'SELECT venture_id, purpose, brief, hook, script, caption, status, pass, verdict, control, artifact'
            ' FROM videos WHERE id=?',
            video,
        )
        self.assertEqual(
            ligne[:6],
            (
                'ven_calc',
                'demande',
                'montre le calcul de TVA',
                'Une calculette à dix euros ?',
                SCRIPT,
                'Gratuit, et mieux. calc.exemple.fr',
            ),
        )
        # Deux passages : le relecteur a demandé une correction, puis l'a jugée bonne.
        self.assertEqual(ligne[6:9], ('to_validate', 2, 'bon'))
        self.assertIn('"ok": true', ligne[9])
        self.assertEqual(len(modeles.par_role['monter']), 2)
        self.assertEqual(len(modeles.par_role['relire']), 2)
        # Le second passage reçoit les remarques du relecteur, d'abord
        # chez l'auteur, qui réécrit la fiche (Q139), puis au montage.
        self.assertEqual(len(modeles.par_role['ecrire']), 2)
        self.assertIn(
            'le remonter de 60 px',
            json.dumps(modeles.par_role['ecrire'][1], ensure_ascii=False),
        )
        self.assertIn(
            'le remonter de 60 px',
            json.dumps(modeles.par_role['monter'][1], ensure_ascii=False),
        )
        # La voix : dite une fois, avec la voix réglée, dans l'atelier du business.
        self.assertEqual(
            [(v['voice'], v['input']) for v in self.voix], [('brian', SCRIPT)]
        )
        volume = self.dossier / 'docker/volumes/serge-chantier-ven_calc-videos'
        self.assertEqual(
            (volume / video / 'assets/voix.mp3').read_bytes(), SON
        )
        self.assertEqual(
            (volume / video / 'index.html').read_text(), '<html>v2</html>'
        )
        # La vidéo rendue est sortie de l'atelier, avec sa fiche.
        fiche = self._un(
            'SELECT kind, path_or_url, size_bytes FROM artifacts WHERE id=?',
            ligne[10],
        )
        self.assertEqual((fiche[0], fiche[2]), ('video', len(MP4)))
        self.assertEqual(Path(fiche[1]).read_bytes(), MP4)
        # Le ticket « Vidéo » : le texte, la légende à copier, le relecteur, le fichier joint.
        ticket = self._un(
            "SELECT id, payload_json, state FROM tickets WHERE type='VIDEO'"
        )
        charge = json.loads(ticket[1])
        self.assertEqual(ticket[2], 'OPEN')
        self.assertIn('Gratuit, et mieux. calc.exemple.fr', charge['La vidéo'])
        self.assertIn('bon', charge['Le relecteur'])
        self.assertEqual(charge['_joint'], ligne[10])
        carte = project_carte(self.conn, str(ticket[0]))
        self.assertEqual(
            carte['joint'],
            {'src': f'/owner/api/fichier?id={ligne[10]}', 'video': True},
        )
        self.assertNotIn('_joint', [c['titre'] for c in carte['champs']])
        self.assertEqual(
            carte['boutons'],
            ['publiee', 'valider', 'a_corriger', 'abandonner', 'discuter'],
        )
        # Discord : le fichier part dans le fil du ticket.
        envois: list[tuple] = []
        with mock.patch.object(
            forum, 'send_file', lambda *a, **k: envois.append((a, k)) or {}
        ):
            forum._joindre(self.conn, 'jeton', 'fil_1', str(ticket[0]))
        self.assertEqual(envois[0][0][1:], ('fil_1', 'video.mp4', MP4))

    def test_un_humain_renvoie_la_video_puis_la_valide(self) -> None:
        modeles = FauxModeles(['bon', 'bon', 'bon'])
        video = self._lancer(modeles)
        self.assertEqual(
            self._un('SELECT status, pass FROM videos WHERE id=?', video),
            ('to_validate', 1),
        )
        self._repondre(
            'a_corriger', 'La fin est trop longue, coupe la dernière phrase.'
        )
        self._vider(modeles)
        self.assertEqual(self._echecs(), [])
        self.assertEqual(
            self._un(
                'SELECT status, owner_notes, script FROM videos WHERE id=?',
                video,
            ),
            (
                'to_validate',
                'La fin est trop longue, coupe la dernière phrase.',
                SCRIPT_REECRIT,
            ),
        )
        # L'auteur a réécrit la fiche d'après la remarque, avant le monteur
        # (Q139) ; le monteur a repris avec le texte réécrit et la remarque.
        reecriture = json.dumps(
            modeles.par_role['ecrire'][1], ensure_ascii=False
        )
        self.assertIn('La vidéo à réécrire', reecriture)
        self.assertIn('coupe la dernière phrase', reecriture)
        montage = json.dumps(modeles.par_role['monter'][1], ensure_ascii=False)
        self.assertIn('coupe la dernière phrase', montage)
        self.assertIn(SCRIPT_REECRIT, montage)
        self.assertEqual(
            self._un("SELECT COUNT(*) FROM tickets WHERE type='VIDEO'"), (2,)
        )
        self.assertEqual(
            self._un(
                "SELECT COUNT(*) FROM tickets WHERE type='VIDEO' AND state='OPEN'"
            ),
            (1,),
        )
        # Une correction ne propose plus de leçon à chaud (Q140) : le
        # monteur relit au second passage la note prise au premier.
        self.assertEqual(self._un('SELECT COUNT(*) FROM lessons'), (0,))
        self.assertIn(NOTE_DU_MONTEUR, montage)
        # Une seconde remarque : l'auteur reçoit aussi la première.
        self._repondre('a_corriger', 'Sois plus drôle, ose.')
        self._vider(modeles)
        self.assertEqual(self._echecs(), [])
        reecriture = json.dumps(
            modeles.par_role['ecrire'][2], ensure_ascii=False
        )
        self.assertIn('coupe la dernière phrase', reecriture)
        self.assertIn('Sois plus drôle', reecriture)
        self._repondre('valider')
        self._vider(modeles)
        self.assertEqual(
            self._un('SELECT status FROM videos WHERE id=?', video),
            ('published',),
        )
        # La vidéo validée termine l'épisode : Serge relit la note du
        # monteur et propose une leçon pour lui seul ; la note est close.
        conclusion = json.dumps(
            modeles.par_role['lecon'][0], ensure_ascii=False
        )
        self.assertIn(NOTE_DU_MONTEUR, conclusion)
        self.assertEqual(
            self._un(
                'SELECT l.statement, l.status, r.invocation_id FROM lessons l'
                ' JOIN lesson_recipients r ON r.lesson_id=l.id'
            ),
            (LECON_DU_MONTEUR, 'candidate', 'monter_video'),
        )
        self.assertEqual(
            self._un("SELECT COUNT(*) FROM tickets WHERE type='LECON'"), (1,)
        )
        self.assertEqual(
            self._un("SELECT COUNT(*) FROM notes WHERE concluded_by=''"), (0,)
        )

    def test_une_video_abandonnee(self) -> None:
        modeles = FauxModeles(['bon'])
        video = self._lancer(modeles)
        self._repondre('abandonner')
        self._vider(modeles)
        self.assertEqual(
            self._un('SELECT status FROM videos WHERE id=?', video),
            ('dropped',),
        )
        self.assertEqual(len(modeles.par_role['monter']), 1)

    def test_les_passages_sont_comptes(self) -> None:
        self.conn.execute(
            "UPDATE invocation_settings SET value='2' WHERE invocation_id='compter_passages_video'"
        )
        self.conn.commit()
        modeles = FauxModeles(['a_corriger', 'a_corriger', 'a_corriger'])
        video = self._lancer(modeles)
        # Deux passages au plus : la vidéo va telle qu'elle est à un humain.
        self.assertEqual(len(modeles.par_role['monter']), 2)
        self.assertEqual(
            self._un('SELECT status, verdict FROM videos WHERE id=?', video),
            ('to_validate', 'a_corriger'),
        )
        self.assertEqual(
            self._un(
                "SELECT COUNT(*) FROM tickets WHERE type='VIDEO' AND state='OPEN'"
            ),
            (1,),
        )

    def test_l_essai_depuis_la_page_systeme(self) -> None:
        champ = (
            "consigne, facultative : l'angle, ce qu'il faut montrer du produit"
        )
        modeles = FauxModeles(['bon'])
        # Sans business d'essai en vente : rien n'est écrit, un ticket le dit.
        self.assertIsNotNone(
            fire_button(self.conn, 'bouton_essayer_atelier_video', {champ: ''})
        )
        self.conn.commit()
        self._vider(modeles)
        self.assertEqual(self._echecs(), [])
        self.assertEqual(self._un('SELECT COUNT(*) FROM videos'), (0,))
        alerte = self._un("SELECT title FROM tickets WHERE type='FYI'")
        self.assertIn("n'a pas de business", alerte[0])
        # Avec la Calculatrice de l'essai total, en vente : la vidéo part sur elle.
        now = utcnow()
        self.conn.execute(
            'INSERT INTO ventures(id, name, lifecycle, trial, created_at, updated_at)'
            " VALUES('ven_essai', 'Calculatrice', 'FULL_RUNNING', 1, ?, ?)",
            (now, now),
        )
        self.conn.commit()
        self.assertIsNotNone(
            fire_button(
                self.conn,
                'bouton_essayer_atelier_video',
                {champ: 'montre la TVA'},
            )
        )
        self.conn.commit()
        self._vider(modeles)
        self.assertEqual(self._echecs(), [])
        self.assertEqual(
            self._un('SELECT venture_id, purpose, brief, status FROM videos'),
            ('ven_essai', 'essai', 'montre la TVA', 'to_validate'),
        )
        # Son bouton est sur la page Système, avec « Lancer l'essai total ».
        from serge.mc.proj_systeme import project_essais

        titres = [
            b['titre'] for b in project_essais(self.conn, {}, '')['boutons']
        ]
        self.assertEqual(
            titres, ["Lancer l'essai total", "Essayer l'atelier vidéo"]
        )

    def test_un_fichier_part_a_discord_en_plusieurs_parties(self) -> None:
        vus: list[Any] = []

        def faux(requete: Any, timeout: float = 0) -> _Reponse:
            vus.append(requete)
            return _Reponse(b'{"id": "42"}')

        with mock.patch.object(rest.urllib.request, 'urlopen', faux):
            rendu = rest.send_file(
                'jeton', 'fil_1', 'video.mp4', MP4, content='La vidéo :'
            )
        self.assertEqual(rendu, {'id': '42'})
        requete = vus[0]
        self.assertTrue(requete.full_url.endswith('/channels/fil_1/messages'))
        self.assertIn(
            'multipart/form-data; boundary=',
            requete.get_header('Content-type'),
        )
        self.assertIn(b'name="files[0]"; filename="video.mp4"', requete.data)
        self.assertIn(b'Content-Type: video/mp4', requete.data)
        self.assertIn(MP4, requete.data)
        self.assertIn(b'"filename": "video.mp4"', requete.data)


if __name__ == '__main__':
    unittest.main()
