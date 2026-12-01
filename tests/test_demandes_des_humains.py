#!/usr/bin/env python3
"""Les demandes des humains ne se perdent plus d'un tour à l'autre, et les
constructeurs cherchent sur le web (décision Q136).

Scénario (celui de Piano Une Fois, le 1er décembre 2026) : Clem essaie le
produit gratuit et demande de revoir le plan (« tout le clavier »), puis
corrige le plan suivant (« l'import de partitions »). Au tour 2 de la
conception suivante, la tâche n'a plus de consignes dans ses paramètres :
elle doit quand même recevoir les deux demandes, et pas celles d'une
autre idée ni les réponses sans texte (un simple « valider »).
"""

from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.db.boot import init_schema  # noqa: E402
from serge.db.query_builder import execute_db_read  # noqa: E402
from serge.interpreter.prompt import (  # noqa: E402
    given_blocks,
    load_invocation,
)

CONCEPTION = (
    'concevoir_poc',
    'challenger_poc',
    'construire_poc',
    'relire_poc',
    'concevoir_produit',
    'challenger_produit',
    'construire_produit',
    'relire_produit',
)
CONSTRUCTEURS = (
    'construire_poc',
    'construire_produit',
    'b2c_construire_poc',
    'b2c_construire_produit',
)


class DemandesDesHumainsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        self.conn.executescript(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_piano', 'Piano Une Fois',"
            " 'B2C_SELECTED', 'b2c', 't', 't'), ('v_autre', 'Autre idée',"
            " 'B2C_SELECTED', 'b2c', 't', 't');"
        )
        for ident, venture, kind, acte, texte, quand in (
            ('a1', 'v_piano', 'B2C_PLAN', 'valider', '', '2026-12-01T12:56'),
            (
                'a2',
                'v_piano',
                'B2C_TEST',
                'revoir_plan',
                'tout le clavier, et les deux mains',
                '2026-12-01T14:14',
            ),
            (
                'a3',
                'v_piano',
                'B2C_PLAN',
                'a_corriger',
                'je veux l’import de partitions',
                '2026-12-01T14:26',
            ),
            ('a4', 'v_autre', 'B2C_PLAN', 'a_corriger', 'autre chose', 't'),
        ):
            self.conn.execute(
                'INSERT INTO ticket_answers(id, ticket_id, ticket_type, acte,'
                ' text, venture_id, created_at) VALUES(?,?,?,?,?,?,?)',
                (ident, f't_{ident}', kind, acte, texte, venture, quand),
            )
        self.conn.commit()

    def test_toutes_les_demandes_ecrites_d_un_business(self) -> None:
        lignes = execute_db_read(
            self.conn, 'consignes_des_humains', {'venture_id': 'v_piano'}
        )['data']
        self.assertEqual(
            sorted((r['ticket'], r['bouton'], r['demande']) for r in lignes),
            [
                ('B2C_PLAN', 'a_corriger', 'je veux l’import de partitions'),
                (
                    'B2C_TEST',
                    'revoir_plan',
                    'tout le clavier, et les deux mains',
                ),
            ],
        )

    def test_le_tour_2_recoit_les_demandes_des_tours_d_avant(self) -> None:
        inv = load_invocation(self.conn, 'b2c_concevoir_poc')
        message = given_blocks(
            self.conn, inv, 't_tour2', {'venture_id': 'v_piano', 'tour': '2'}
        )[0]
        bloc = message.split('## Ce que les humains ont demandé\n', 1)[1]
        demandes = json.loads(bloc.split('\n', 1)[0])
        self.assertEqual(
            sorted(d['demande'] for d in demandes),
            [
                'je veux l’import de partitions',
                'tout le clavier, et les deux mains',
            ],
        )

    def test_qui_recoit_les_demandes_et_la_recherche_web(self) -> None:
        def outils(inv: str) -> set[tuple[str, str]]:
            return set(
                self.conn.execute(
                    'SELECT tool_id, mode FROM invocation_tools'
                    ' WHERE invocation_id=?',
                    (inv,),
                ).fetchall()
            )

        for inv in (*CONCEPTION, *(f'b2c_{i}' for i in CONCEPTION)):
            self.assertIn(('consignes_des_humains', 'given'), outils(inv), inv)
        for inv in CONSTRUCTEURS:
            self.assertLessEqual(
                {('web_search', 'callable'), ('apercu_page', 'callable')},
                outils(inv),
                inv,
            )


if __name__ == '__main__':
    unittest.main()
