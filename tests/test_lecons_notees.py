#!/usr/bin/env python3
"""Les leçons que Serge note lui-même, et le ticket « Leçon » qui peut les
faire réécrire (décision Q139).

Les modèles sont des faux ; le pipeline en base, l'interpréteur, les
écritures, les tickets et le journal sont réels.

Scénarios :
- une invocation note une leçon avec « Noter une leçon », sans qu'un
  humain l'ait corrigée : elle naît proposée, pour elle ou pour son étape,
  avec le business de la tâche, et son ticket « Leçon » s'ouvre, avec ses
  trois boutons et à qui elle va ; la même leçon n'est pas notée deux
  fois ; pendant un essai, rien n'est noté ;
- chaque invocation qui peut appeler des outils est invitée à noter ce
  qu'elle apprend, même sans leçon ; ses leçons gardées arrivent avec la
  consigne de les appliquer ;
- « À corriger » sur un ticket propose une leçon, avec la remarque et tout
  ce que les humains ont demandé sur le business ;
- « Réécrire » sur un ticket « Leçon » écarte la leçon ; Serge en écrit une
  nouvelle d'après les précisions, et son propre ticket s'ouvre.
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
from serge.llm.client import ChatResult  # noqa: E402
from serge.memory.lessons import add_lesson, set_lesson_status  # noqa: E402
from serge.tickets.lifecycle import decide  # noqa: E402
from serge.tickets.reponses import noter_reponse  # noqa: E402

LECON = 'Le relecteur fait entendre un faux micro par le vrai Chrome.'


class FauxModeles:
    """Les deux invocations qui écrivent des leçons, reconnues au prompt."""

    def __init__(self) -> None:
        self.vus: dict[str, list[str]] = {}

    def __call__(self, _key, _model, messages, tools=None, **_kw):
        system = messages[0]['content']
        texte = '\n'.join(str(m.get('content') or '') for m in messages)
        if 'vient de corriger Serge' in system:
            self.vus.setdefault('correction', []).append(texte)
            return self._json(
                {
                    'lecons': [
                        {
                            'lecon': 'Un produit gratuit est beau dès sa première version.',
                            'pour': 'etape:b2c_free_product',
                        }
                    ]
                }
            )
        if 'te demande de la\nréécrire' in system:
            self.vus.setdefault('reecrire', []).append(texte)
            return self._json(
                {
                    'lecon': 'Pour tout produit qui écoute, le relecteur passe par le faux micro du vrai Chrome.',
                    'pour': 'etape:b2c_free_product',
                }
            )
        raise AssertionError(f'prompt inattendu : {system[:80]}')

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
        self.conn.execute(
            'INSERT INTO ventures(id, name, created_at, updated_at,'
            " pipeline_id) VALUES('ven_piano', 'Piano Une Fois', ?, ?, 'b2c')",
            (now, now),
        )
        self.conn.commit()
        self.modeles = FauxModeles()

    def _vider(self) -> None:
        for _ in range(40):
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

    def _noter(self, enonce: str, pour: str, trial: str = '') -> dict:
        tache = enqueue_task(
            self.conn,
            'b2c_construire_poc',
            {'venture_id': 'ven_piano'},
            origin='button',
            trial_run=trial,
        )
        self.assertIsNotNone(tache)
        return run_tool(
            self.conn,
            'b2c_construire_poc',
            None,
            'noter_lecon',
            {'lesson': enonce, 'for': pour},
            {'task_id': str(tache)},
        )

    def _ticket_lecon(self) -> str:
        return str(
            self._un(
                "SELECT id FROM tickets WHERE type='LECON'"
                ' ORDER BY created_at DESC, rowid DESC'
            )[0]
        )

    def test_une_invocation_note_une_lecon(self) -> None:
        resultat = self._noter(LECON, 'mon_etape')
        self.assertTrue(resultat['ok'])
        self.assertEqual(resultat['pour'], 'etape:b2c_free_product')
        self.assertEqual(
            self._un(
                'SELECT statement, scope, status, created_by, venture_id'
                ' FROM lessons'
            ),
            (
                LECON,
                'etape:b2c_free_product',
                'candidate',
                'b2c_construire_poc',
                'ven_piano',
            ),
        )
        # La même leçon n'est pas notée deux fois.
        self.assertTrue(self._noter(LECON, 'moi')['deja'])
        self.assertEqual(self._un('SELECT COUNT(*) FROM lessons'), (1,))
        # Pour elle seule : la portée est l'invocation.
        self.assertEqual(
            self._noter('Une autre leçon.', 'moi')['pour'],
            'invocation:b2c_construire_poc',
        )
        self.conn.commit()
        self._vider()
        # Son ticket : la leçon, à qui elle va, et trois boutons.
        ticket = self._un(
            "SELECT payload_json, state FROM tickets WHERE type='LECON'"
            ' AND ref_id=(SELECT id FROM lessons WHERE statement=?)',
            LECON,
        )
        charge = json.loads(ticket[0])
        self.assertEqual(ticket[1], 'OPEN')
        self.assertIn(LECON, charge['La leçon'])
        self.assertIn('etape:b2c_free_product', charge['La leçon'])
        self.assertEqual(
            self._un("SELECT buttons_json FROM ticket_types WHERE id='LECON'"),
            ('["garder", "reecrire_lecon", "jeter"]',),
        )

    def test_pendant_un_essai_rien_n_est_note(self) -> None:
        self.assertTrue(self._noter(LECON, 'moi', trial='SELF')['essai'])
        self.assertEqual(self._un('SELECT COUNT(*) FROM lessons'), (0,))

    def test_chaque_invocation_est_invitee_a_noter(self) -> None:
        noter = serge_text(self.conn, 'lecons_a_noter')
        self.assertIn('Noter une leçon', noter)
        bloc = lessons_block(
            self.conn,
            'b2c_construire_poc',
            'b2c_free_product',
            't_1',
            50,
            peut_noter=True,
        )
        self.assertIn(noter, bloc)
        # Sans outils, ni invitation ni bloc vide.
        self.assertEqual(
            lessons_block(
                self.conn,
                'b2c_construire_poc',
                'b2c_free_product',
                't_1',
                50,
            ),
            '',
        )
        # Une leçon gardée arrive avec la consigne de l'appliquer.
        lecon = add_lesson(self.conn, LECON, scope='etape:b2c_free_product')
        set_lesson_status(self.conn, lecon, 'active')
        bloc = lessons_block(
            self.conn,
            'b2c_construire_poc',
            'b2c_free_product',
            't_1',
            50,
            peut_noter=True,
        )
        self.assertIn(serge_text(self.conn, 'lecons_entete'), bloc)
        self.assertIn(f'- {LECON} (pour ton étape', bloc)
        # L'outil est proposé à toutes les invocations.
        inv = load_invocation(self.conn, 'ecrire_video')
        schemas, _liens = callable_tools(self.conn, inv, {'task_id': ''})
        self.assertIn('noter_lecon', [s['function']['name'] for s in schemas])

    def test_une_correction_propose_une_lecon(self) -> None:
        maintenant = utcnow()
        self.conn.execute(
            'INSERT INTO tickets(id, type, title, state, created_at,'
            " updated_at, venture_id) VALUES('tk_essai', 'FYI', 'Essai',"
            " 'OPEN', ?, ?, 'ven_piano')",
            (maintenant, maintenant),
        )
        noter_reponse(
            self.conn,
            'tk_essai',
            'a_corriger',
            'Le site fait très cheap : fais une vraie interface.',
            'discord:1',
        )
        self.conn.commit()
        self._vider()
        vu = self.modeles.vus['correction'][0]
        self.assertIn('Le site fait très cheap', vu)
        self.assertIn('Ce que les humains ont demandé sur ce business', vu)
        self.assertIn('Les leçons de Serge', vu)
        self.assertEqual(
            self._un('SELECT scope, status, created_by FROM lessons'),
            (
                'etape:b2c_free_product',
                'candidate',
                'tirer_lecon_d_une_reprise',
            ),
        )
        self.assertEqual(
            self._un("SELECT COUNT(*) FROM tickets WHERE type='LECON'"),
            (1,),
        )

    def test_reecrire_une_lecon(self) -> None:
        self._noter(LECON, 'mon_etape')
        self.conn.commit()
        self._vider()
        ancienne = str(self._un('SELECT id FROM lessons')[0])
        ticket = self._ticket_lecon()
        precisions = 'Trop précis : vise tous les produits qui écoutent.'
        decide(self.conn, ticket, 'EDITED', actor='owner', note=precisions)
        noter_reponse(self.conn, ticket, 'reecrire_lecon', precisions, 'owner')
        self.conn.commit()
        self._vider()
        vu = self.modeles.vus['reecrire'][0]
        self.assertIn(precisions, vu)
        self.assertIn(LECON, vu)
        self.assertEqual(
            self._un('SELECT status FROM lessons WHERE id=?', ancienne),
            ('deprecated',),
        )
        self.assertEqual(
            self._un(
                'SELECT scope, status, created_by, venture_id FROM lessons'
                ' WHERE id!=?',
                ancienne,
            ),
            (
                'etape:b2c_free_product',
                'candidate',
                'reecrire_une_lecon',
                'ven_piano',
            ),
        )
        # La nouvelle leçon a son propre ticket, ouvert.
        self.assertNotEqual(self._ticket_lecon(), ticket)
        self.assertEqual(
            self._un(
                "SELECT COUNT(*) FROM tickets WHERE type='LECON' AND state='OPEN'"
            ),
            (1,),
        )


if __name__ == '__main__':
    unittest.main()
