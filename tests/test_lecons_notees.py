#!/usr/bin/env python3
"""Les notes prises à chaud, les leçons tirées à la fin d'un épisode, et à
qui elles vont (décision Q140).

Les modèles sont des faux ; le pipeline en base, l'interpréteur, les
écritures, les tickets et le journal sont réels.

Scénarios :
- une invocation prend une note : elle va à son épisode (celui qui la
  nomme, sinon celui de son étape, sinon le travail de tous les jours) et à
  son business ; elle la relit aux passages suivants ; pendant un essai,
  rien n'est noté ;
- la fin d'un épisode sans note ne réveille aucun modèle ; avec des notes,
  « Tirer les leçons d'un épisode » les relit, propose des leçons à des
  invocations, et les notes relues sont closes (une note prise pendant ce
  temps reste ouverte) ; au-delà du nombre permis, une leçon est refusée ;
- « Garder » donne la leçon à ses invocations : chacune garde au plus le
  plafond de la Policy, la plus ancienne s'en va ; ce qu'une leçon remplace
  est écarté ; une leçon que plus personne ne reçoit est écartée ;
- « Réécrire » écarte la leçon ; Serge en propose une nouvelle d'après les
  précisions, à ses destinataires, et son propre ticket s'ouvre.
"""

from __future__ import annotations

import json
import os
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
from serge.interpreter.intro import lessons_block, serge_text  # noqa: E402
from serge.interpreter.prompt import (  # noqa: E402
    callable_tools,
    load_invocation,
)
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.interpreter.tools import run_tool  # noqa: E402
from serge.llm.client import ChatResult, ToolCall  # noqa: E402
from serge.memory.lessons import add_lesson, set_lesson_status  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402
from serge.tickets.lifecycle import decide  # noqa: E402
from serge.tickets.reponses import noter_reponse  # noqa: E402

NOTE = 'Les débuts de scène écrits à la main se décalent quand la voix change.'


def _appel(ident: str, nom: str, **args: Any) -> ToolCall:
    return ToolCall(ident, nom, json.dumps(args))


class FauxModeles:
    """« Tirer les leçons d'un épisode » et « Réécrire une leçon »,
    reconnues au prompt. ``propositions`` : les leçons proposées au premier
    tour, ``(leçon, destinataires, remplacées)``."""

    def __init__(self, test: LeconsTests) -> None:
        self.test = test
        self.vus: dict[str, list[str]] = {}
        self.propositions: list[tuple[str, list[str], list[str]]] = []
        self.resultats: list[dict] = []

    def __call__(self, _key, _model, messages, tools=None, **_kw):
        system = messages[0]['content']
        texte = '\n'.join(str(m.get('content') or '') for m in messages)
        outils = [m for m in messages if m.get('role') == 'tool']
        if 'Un épisode du travail de Serge vient de se terminer' in system:
            role = 'tirer'
        elif 'te demande de la\nréécrire' in system:
            role = 'reecrire'
        else:
            raise AssertionError(f'prompt inattendu : {system[:80]}')
        if outils:
            self.resultats += [json.loads(m['content']) for m in outils]
            return self._json({'bilan': 'Fait.', 'changement': 'Fait.'})
        self.vus.setdefault(role, []).append(texte)
        if role == 'tirer':
            # Une note prise pendant que Serge relit l'épisode.
            self.test.noter('monter_video', 'Prise pendant la relecture.')
        return ChatResult(
            '',
            10,
            10,
            'faux',
            1,
            tool_calls=tuple(
                _appel(
                    f'p{n}',
                    'proposer_une_lecon',
                    lesson=lecon,
                    replaces=remplacees,
                    **{'for': pour},
                )
                for n, (lecon, pour, remplacees) in enumerate(
                    self.propositions
                )
            ),
        )

    @staticmethod
    def _json(data: dict[str, Any]) -> ChatResult:
        return ChatResult(json.dumps(data), 10, 10, 'faux', 1)


class LeconsTests(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        patch = mock.patch.dict(
            os.environ, {'SERGE_SYSTEM_ROOT': dossier.name}
        )
        patch.start()
        self.addCleanup(patch.stop)
        self.conn = open_db(default_canon_path())
        self.addCleanup(self.conn.close)
        set_heartbeat(self.conn, True)
        now = utcnow()
        for ident, nom in (('ven_piano', 'Piano Une Fois'), ('ven_b', 'B')):
            self.conn.execute(
                'INSERT INTO ventures(id, name, created_at, updated_at,'
                " pipeline_id) VALUES(?, ?, ?, ?, 'b2c')",
                (ident, nom, now, now),
            )
        self.conn.commit()
        self.modeles = FauxModeles(self)

    def _vider(self) -> None:
        self.conn.commit()
        for _ in range(60):
            travaux = process_one(self.conn, 'works', caller=self.modeles)
            echanges = process_one(
                self.conn, 'conversations', caller=self.modeles
            )
            if travaux is None and echanges is None:
                return
        raise AssertionError('les files ne se vident pas')

    def _un(self, sql: str, *args: Any) -> tuple:
        row = self.conn.execute(sql, args).fetchone()
        return tuple(row) if row is not None else ()

    def _tache(self, invocation: str, venture: str, trial: str = '') -> str:
        tache = enqueue_task(
            self.conn,
            invocation,
            {'venture_id': venture},
            origin='button',
            origin_ref=f'{invocation}:{utcnow()}',
            trial_run=trial,
        )
        self.assertIsNotNone(tache)
        return str(tache)

    def noter(
        self,
        invocation: str,
        note: str,
        venture: str = 'ven_piano',
        trial: str = '',
    ) -> dict:
        return run_tool(
            self.conn,
            invocation,
            None,
            'prendre_une_note',
            {'note': note},
            {'task_id': self._tache(invocation, venture, trial)},
        )

    def _proposer(self, lecon: str, pour: list[str], **autres: Any) -> str:
        resultat = run_tool(
            self.conn,
            'tirer_les_lecons',
            None,
            'proposer_une_lecon',
            {'lesson': lecon, 'for': pour, **autres},
            {'task_id': self._tache('tirer_les_lecons', 'ven_piano')},
        )
        self.assertTrue(resultat['ok'], resultat)
        return str(resultat['lesson_id'])

    def _repondre(self, lecon: str, acte: str, texte: str = '') -> None:
        ticket = str(
            self._un(
                "SELECT id FROM tickets WHERE type='LECON' AND ref_id=?", lecon
            )[0]
        )
        statut = {'garder': 'APPROVED', 'jeter': 'REJECTED'}
        decide(
            self.conn,
            ticket,
            statut.get(acte, 'EDITED'),
            actor='owner',
            note=texte,
        )
        noter_reponse(self.conn, ticket, acte, texte, 'owner')
        self._vider()

    def _garder(self, lecon: str, pour: list[str], **autres: Any) -> str:
        ident = self._proposer(lecon, pour, **autres)
        self._vider()
        self._repondre(ident, 'garder')
        return ident

    def _gardees(self, invocation: str) -> list[str]:
        return [
            str(r[0])
            for r in self.conn.execute(
                'SELECT l.statement FROM lesson_recipients r JOIN lessons l'
                ' ON l.id=r.lesson_id WHERE r.invocation_id=? AND'
                " r.kept_at<>'' AND l.status='active'"
                ' ORDER BY r.kept_at, r.rowid',
                (invocation,),
            )
        ]

    def test_une_note_va_a_son_episode(self) -> None:
        resultat = self.noter('monter_video', NOTE)
        self.assertEqual(resultat['episode'], 'une_video')
        self.assertEqual(
            self.noter('b2c_construire_poc', 'Une autre.')['episode'],
            'b2c_free_product',
        )
        self.assertEqual(
            self.noter('traiter_reponse', 'Au quotidien.', venture='')[
                'episode'
            ],
            'au_quotidien',
        )
        self.assertEqual(self.noter('monter_video', '  ')['code'], 'note_vide')
        self.assertTrue(
            self.noter('monter_video', 'Essai', trial='SELF')['essai']
        )
        self.assertEqual(
            self._un(
                'SELECT invocation_id, venture_id, episode_id FROM notes'
                ' WHERE text=?',
                NOTE,
            ),
            ('monter_video', 'ven_piano', 'une_video'),
        )
        self.assertEqual(self._un('SELECT COUNT(*) FROM notes'), (3,))
        # Il relit sa note aux passages suivants, sur ce business seulement,
        # avec l'invitation à en prendre.
        bloc = lessons_block(
            self.conn, 'monter_video', '', 't_1', 50, peut_noter=True
        )
        self.assertNotIn(NOTE, bloc)
        tache = self._tache('monter_video', 'ven_piano')
        bloc = lessons_block(
            self.conn, 'monter_video', '', tache, 50, peut_noter=True
        )
        self.assertIn(serge_text(self.conn, 'notes_entete'), bloc)
        self.assertIn(f'- {NOTE}', bloc)
        self.assertIn(serge_text(self.conn, 'lecons_a_noter'), bloc)
        self.assertIn(
            'Prendre une note', serge_text(self.conn, 'lecons_a_noter')
        )
        # Sans outils, ni notes ni invitation.
        self.assertEqual(
            lessons_block(self.conn, 'monter_video', '', tache, 50), ''
        )
        # L'outil est proposé à toutes les invocations.
        inv = load_invocation(self.conn, 'ecrire_video')
        schemas, _liens = callable_tools(self.conn, inv, {'task_id': ''})
        self.assertIn(
            'prendre_une_note', [s['function']['name'] for s in schemas]
        )

    def test_la_fin_d_un_episode_tire_les_lecons(self) -> None:
        # Sans note, la fin d'un épisode ne réveille aucun modèle.
        enqueue_task(
            self.conn,
            'episode_termine',
            {'episode_id': 'une_video', 'venture_id': 'ven_piano'},
            origin='button',
        )
        self._vider()
        self.assertEqual(self.modeles.vus, {})
        self.noter('monter_video', NOTE)
        self.noter('relire_video', 'Les planches ne montrent pas le son.')
        self.noter('monter_video', 'Un autre business.', venture='ven_b')
        self.modeles.propositions = [
            (
                'Le monteur cale chaque scène sur les temps de la voix.',
                ['monter_video'],
                [],
            ),
            (
                'Une vidéo se juge sur son rendu, son compris.',
                ['monter_video', 'relire_video'],
                [],
            ),
        ]
        enqueue_task(
            self.conn,
            'episode_termine',
            {'episode_id': 'une_video', 'venture_id': 'ven_piano'},
            origin='button',
            origin_ref='2',
        )
        self._vider()
        vu = self.modeles.vus['tirer'][0]
        self.assertIn(NOTE, vu)
        self.assertIn('Les planches ne montrent pas le son.', vu)
        self.assertNotIn('Un autre business.', vu)
        self.assertIn('plafond_par_invocation', vu)
        self.assertIn('"invocation": "monter_video"', vu)
        self.assertEqual(
            [
                tuple(r)
                for r in self.conn.execute(
                    'SELECT l.status, l.created_by, l.venture_id,'
                    " group_concat(r.invocation_id, ',') FROM lessons l"
                    ' JOIN lesson_recipients r ON r.lesson_id=l.id'
                    ' GROUP BY l.id ORDER BY l.rowid'
                )
            ],
            [
                ('candidate', 'tirer_les_lecons', 'ven_piano', 'monter_video'),
                (
                    'candidate',
                    'tirer_les_lecons',
                    'ven_piano',
                    'monter_video,relire_video',
                ),
            ],
        )
        # Chaque leçon a son ticket : à qui elle va, et ce qu'ils ont déjà.
        cartes = [
            json.loads(r[0])['La leçon']
            for r in self.conn.execute(
                "SELECT payload_json FROM tickets WHERE type='LECON'"
                ' ORDER BY created_at, rowid'
            )
        ]
        self.assertEqual(len(cartes), 2)
        self.assertIn('monter_video (a déjà 0 leçon(s) sur 5)', cartes[1])
        self.assertIn('relire_video (a déjà 0 leçon(s) sur 5)', cartes[1])
        # Les notes relues sont closes ; celle prise pendant la relecture et
        # celle d'un autre business restent ouvertes.
        self.assertEqual(
            sorted(
                str(r[0])
                for r in self.conn.execute(
                    "SELECT text FROM notes WHERE concluded_by=''"
                )
            ),
            ['Prise pendant la relecture.', 'Un autre business.'],
        )

    def test_au_dela_du_nombre_permis_une_lecon_est_refusee(self) -> None:
        tache = self._tache('tirer_les_lecons', 'ven_piano')
        resultats = [
            run_tool(
                self.conn,
                'tirer_les_lecons',
                None,
                'proposer_une_lecon',
                {'lesson': f'Leçon {n}.', 'for': ['monter_video']},
                {'task_id': tache},
            )
            for n in range(4)
        ]
        self.assertEqual(
            [r.get('code', '') for r in resultats],
            ['', '', '', 'trop_de_lecons'],
        )
        self.assertEqual(
            run_tool(
                self.conn,
                'tirer_les_lecons',
                None,
                'proposer_une_lecon',
                {'lesson': 'Pour personne.', 'for': ['inconnue']},
                {'task_id': tache},
            )['code'],
            'destinataire_inconnu',
        )

    def test_garder_respecte_le_plafond(self) -> None:
        set_setting(self.conn, 'lecons.par_invocation', 2, 'test')
        l1 = self._garder('L1.', ['monter_video', 'relire_video'])
        self._garder('L2.', ['monter_video'])
        self.assertEqual(self._gardees('monter_video'), ['L1.', 'L2.'])
        # Le ticket de la troisième dit laquelle partirait.
        l3 = self._proposer('L3.', ['monter_video'])
        self._vider()
        carte = json.loads(
            self._un(
                "SELECT payload_json FROM tickets WHERE type='LECON'"
                ' AND ref_id=?',
                l3,
            )[0]
        )['La leçon']
        self.assertIn(
            'monter_video (a déjà 2 leçon(s) sur 2) ; partirait : « L1. »',
            carte,
        )
        self._repondre(l3, 'garder')
        self.assertEqual(self._gardees('monter_video'), ['L2.', 'L3.'])
        # L1 reste au relecteur : elle n'est pas écartée.
        self.assertEqual(self._gardees('relire_video'), ['L1.'])
        self.assertEqual(
            self._un('SELECT status FROM lessons WHERE id=?', l1), ('active',)
        )
        # L4 remplace L1 : L1 est écartée pour tout le monde.
        self._garder('L4.', ['relire_video'], replaces=[l1])
        self.assertEqual(self._gardees('relire_video'), ['L4.'])
        self.assertEqual(
            self._un('SELECT status FROM lessons WHERE id=?', l1),
            ('deprecated',),
        )
        # L5 fait partir L2, que plus personne ne reçoit : elle est écartée.
        self._garder('L5.', ['monter_video'])
        self.assertEqual(self._gardees('monter_video'), ['L3.', 'L5.'])
        self.assertEqual(
            self._un("SELECT status FROM lessons WHERE statement='L2.'"),
            ('deprecated',),
        )
        # Ce que le monteur reçoit : ses leçons, les plus récentes d'abord,
        # puis une ancienne leçon de son étape.
        ancienne = add_lesson(self.conn, 'Ancienne.', scope='global')
        set_lesson_status(self.conn, ancienne, 'active')
        bloc = lessons_block(self.conn, 'monter_video', '', 't_1', 50)
        self.assertEqual(
            bloc.splitlines(),
            [
                '## Tes leçons',
                serge_text(self.conn, 'lecons_entete'),
                '- L5.',
                '- L3.',
                '- Ancienne. (pour tout Serge)',
            ],
        )

    def test_reecrire_une_lecon(self) -> None:
        ancienne = self._proposer('Trop précise.', ['monter_video'])
        self._vider()
        self.modeles.propositions = [
            ('Plus générale.', ['monter_video', 'relire_video'], [])
        ]
        precisions = 'Trop précis : vise aussi le relecteur.'
        self._repondre(ancienne, 'reecrire_lecon', precisions)
        vu = self.modeles.vus['reecrire'][0]
        self.assertIn(precisions, vu)
        self.assertIn('Trop précise.', vu)
        self.assertIn('monter_video (a déjà 0 leçon(s)', vu)
        self.assertEqual(
            self._un('SELECT status FROM lessons WHERE id=?', ancienne),
            ('deprecated',),
        )
        nouvelle = self._un(
            'SELECT id, status, created_by FROM lessons WHERE id!=?', ancienne
        )
        self.assertEqual(nouvelle[1:], ('candidate', 'reecrire_la_lecon'))
        self.assertEqual(
            self._un(
                "SELECT state FROM tickets WHERE type='LECON' AND ref_id=?",
                nouvelle[0],
            ),
            ('OPEN',),
        )


if __name__ == '__main__':
    unittest.main()
