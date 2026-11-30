#!/usr/bin/env python3
"""Deux pipelines qui ne se voient pas (décision Q131).

La base et l'interpréteur sont réels. Un petit pipeline de test (des
invocations sans LLM, les unes dans une étape du B2B, les autres dans une
étape du B2C) s'ajoute au pipeline de départ, dont les déclencheurs sont
éteints ; aucun modèle n'est appelé.

Scénarios :
- un business écrit par une tâche d'une étape du B2C est marqué B2C, celui
  d'une étape du B2B est marqué B2B ;
- chacun ne lit que les business de son pipeline, et, dans une table liée
  à un business (les demandes des clients…), que les lignes des business
  de son pipeline ; une invocation hors étape les voit tous ;
- une idée du B2C n'est pas le doublon d'un business du B2B, mais elle
  l'est d'une autre idée du B2C ;
- une tâche du B2B ne modifie pas un business du B2C ;
- couper le pipeline B2C arrête ses tâches, pas celles du B2B ;
- un ticket ouvert par une tâche du B2C le dit dans son titre ; celui
  d'une tâche du B2B garde son titre d'avant ;
- une vente payée d'un produit du B2C ne réveille que l'enregistrement de
  vente du B2C, et celle d'un produit du B2B que celui du B2B (Q132).
"""

from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import appliquer_coupe, set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.db.query_builder import execute_db_read  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.interpreter.triggers import notify_rows_written  # noqa: E402
from serge.pipeline_seed import seed_pipeline  # noqa: E402
from serge.trial import lane  # noqa: E402

MAINTENANT = '2026-11-30T18:00:00+00:00'


def _v(source: str, value: str = '') -> dict[str, str]:
    return {'source': source, 'value': value}


def _creer(ident: str, etape: str, statut: str) -> dict:
    """Une invocation qui écrit le business qu'on lui nomme."""
    return {
        'id': ident,
        'step': etape,
        'type': 'capability',
        'capability': 'echo',
        'params': {'nom': _v('task', 'nom')},
        'writes': [
            {
                'table': 'ventures',
                'operation': 'insert',
                'values': {
                    'name': _v('field', 'nom'),
                    'description': _v('fixed', 'des devis en deux minutes'),
                    'lifecycle': _v('fixed', statut),
                },
            }
        ],
    }


PIPELINE = {
    'schema_version': 1,
    'status_transitions': [
        {
            'table': 'ventures',
            'column': 'lifecycle',
            'from': '',
            'to': 'T_IDEE_B2C',
        },
        {
            'table': 'ventures',
            'column': 'lifecycle',
            'from': 'T_IDEE_B2C',
            'to': 'T_CHOISIE',
        },
    ],
    'tools': [
        {
            'id': 't_demandes',
            'title': 'Les demandes',
            'capability': 'db_read',
            'read': {
                'tables': ['customer_requests'],
                'columns': [{'table': 'customer_requests', 'name': 'text'}],
            },
        },
        {
            'id': 't_business',
            'title': 'Les business',
            'capability': 'db_read',
            'read': {
                'tables': ['ventures'],
                'columns': [{'table': 'ventures', 'name': 'name'}],
            },
        },
    ],
    'invocations': [
        *(
            {
                'id': f't_prevenir_{pipeline}',
                'step': etape,
                'type': 'capability',
                'capability': 'inform_owners',
                'params': {
                    'title': _v('fixed', 'Une idée attend'),
                    'text': _v('fixed', 'Regarde-la.'),
                },
            }
            for pipeline, etape in (
                ('b2b', 'pre_prospection'),
                ('b2c', 'b2c_research'),
            )
        ),
        _creer('t_creer_b2b', 'pre_prospection', 'CANDIDATE'),
        _creer('t_creer_b2c', 'b2c_research', 'T_IDEE_B2C'),
        # Une tâche du B2B qui voudrait toucher au business qu'on lui passe.
        {
            'id': 't_choisir_b2b',
            'step': 'pre_prospection',
            'type': 'capability',
            'capability': 'echo',
            'writes': [
                {
                    'table': 'ventures',
                    'operation': 'update',
                    'key': {
                        'column': 'id',
                        'source': 'task',
                        'value': 'venture_id',
                    },
                    'values': {'lifecycle': _v('fixed', 'T_CHOISIE')},
                }
            ],
        },
    ],
}


class PipelinesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        self.conn.execute('UPDATE triggers SET enabled=0')
        seed_pipeline(self.conn, PIPELINE)
        set_heartbeat(self.conn, True)
        self.conn.commit()

    def _vider(self) -> None:
        while process_one(self.conn, 'works', now=MAINTENANT):
            pass

    def _creer(self, invocation: str, nom: str) -> None:
        enqueue_task(self.conn, invocation, {'nom': nom})
        self._vider()

    def _business(self) -> list[tuple]:
        return [
            tuple(r)
            for r in self.conn.execute(
                'SELECT name, pipeline_id, lifecycle FROM ventures'
                ' ORDER BY created_at, name'
            )
        ]

    def _lus(self, pipeline: str) -> list[str]:
        with lane('', '', pipeline):
            lignes = execute_db_read(self.conn, 't_business', {})['data']
        return sorted(str(ligne['name']) for ligne in lignes)

    def test_un_business_est_du_pipeline_de_la_tache_qui_l_ecrit(self) -> None:
        self._creer('t_creer_b2b', 'Devis artisans')
        self._creer('t_creer_b2c', 'Mon bail en clair')
        self.assertEqual(
            self._business(),
            [
                ('Devis artisans', 'b2b', 'CANDIDATE'),
                ('Mon bail en clair', 'b2c', 'T_IDEE_B2C'),
            ],
        )

    def test_chacun_ne_lit_que_son_pipeline(self) -> None:
        self._creer('t_creer_b2b', 'Devis artisans')
        self._creer('t_creer_b2c', 'Mon bail en clair')
        self.assertEqual(self._lus('b2b'), ['Devis artisans'])
        self.assertEqual(self._lus('b2c'), ['Mon bail en clair'])
        # Hors étape (un ticket, un compte web) : aucun pipeline, tout.
        self.assertEqual(
            self._lus(''), ['Devis artisans', 'Mon bail en clair']
        )

    def test_une_table_liee_a_un_business_suit_son_pipeline(self) -> None:
        self._creer('t_creer_b2b', 'Devis artisans')
        self._creer('t_creer_b2c', 'Mon bail en clair')
        business = dict(
            self.conn.execute('SELECT pipeline_id, id FROM ventures')
        )
        for texte, venture in (
            ('demande B2B', business['b2b']),
            ('demande B2C', business['b2c']),
            ('demande sans business', ''),
        ):
            self.conn.execute(
                'INSERT INTO customer_requests(id, venture_id, kind, text,'
                " status, created_at, updated_at) VALUES(?, ?, 'bug', ?,"
                " 'new', 't', 't')",
                (texte, venture, texte),
            )

        def lues(pipeline: str) -> list[str]:
            with lane('', '', pipeline):
                rows = execute_db_read(self.conn, 't_demandes', {})['data']
            return sorted(str(r['text']) for r in rows)

        self.assertEqual(lues('b2b'), ['demande B2B', 'demande sans business'])
        self.assertEqual(lues('b2c'), ['demande B2C', 'demande sans business'])
        self.assertEqual(len(lues('')), 3)

    def test_un_doublon_se_cherche_dans_son_pipeline(self) -> None:
        """La règle de doublon des business (72 % de mots en commun) ne
        compare pas une idée du B2C à un business du B2B."""
        self._creer('t_creer_b2b', 'Devis facile')
        self._creer('t_creer_b2c', 'Devis facile')
        self._creer('t_creer_b2c', 'Devis facile')
        self.assertEqual(
            [(nom, pipeline) for nom, pipeline, _statut in self._business()],
            [('Devis facile', 'b2b'), ('Devis facile', 'b2c')],
        )

    def test_une_tache_du_b2b_ne_modifie_pas_un_business_du_b2c(self) -> None:
        self._creer('t_creer_b2c', 'Mon bail en clair')
        ident = self.conn.execute('SELECT id FROM ventures').fetchone()[0]
        enqueue_task(self.conn, 't_choisir_b2b', {'venture_id': ident})
        self._vider()
        self.assertEqual(
            self._business(), [('Mon bail en clair', 'b2c', 'T_IDEE_B2C')]
        )

    def test_couper_le_b2c_n_arrete_que_lui(self) -> None:
        appliquer_coupe(self.conn, 'pipeline', 'b2c', False)
        enqueue_task(self.conn, 't_creer_b2c', {'nom': 'Mon bail en clair'})
        enqueue_task(self.conn, 't_creer_b2b', {'nom': 'Devis artisans'})
        self._vider()
        self.assertEqual(
            [nom for nom, _pipeline, _statut in self._business()],
            ['Devis artisans'],
        )
        appliquer_coupe(self.conn, 'pipeline', 'b2c', True)
        self._vider()
        self.assertEqual(len(self._business()), 2)

    def test_le_titre_d_un_ticket_dit_son_pipeline(self) -> None:
        enqueue_task(self.conn, 't_prevenir_b2b', {})
        enqueue_task(self.conn, 't_prevenir_b2c', {})
        for file in ('works', 'conversations'):
            while process_one(self.conn, file, now=MAINTENANT):
                pass
        self.assertEqual(
            sorted(
                r[0] for r in self.conn.execute('SELECT title FROM tickets')
            ),
            ['B2C — Une idée attend', 'Une idée attend'],
        )

    def test_une_vente_ne_reveille_que_son_pipeline(self) -> None:
        self.conn.execute(
            "UPDATE triggers SET enabled=1 WHERE table_name='transactions'"
        )
        self._creer('t_creer_b2b', 'Devis artisans')
        self._creer('t_creer_b2c', 'Mon bail en clair')
        for pipeline, venture in self.conn.execute(
            'SELECT pipeline_id, id FROM ventures'
        ).fetchall():
            self.conn.execute(
                'INSERT INTO transactions(id, venture_id, kind, amount_eur,'
                ' intent_id, status, created_at, updated_at) VALUES(?, ?,'
                " 'sale', 9, ?, 'paid', 't', 't')",
                (f'vente_{pipeline}', venture, f'pi_{pipeline}'),
            )
            notify_rows_written(
                self.conn, 'transactions', [f'vente_{pipeline}']
            )
        self.assertEqual(
            sorted(
                tuple(r)
                for r in self.conn.execute(
                    'SELECT invocation_id, origin_ref FROM tasks'
                    " WHERE origin='trigger'"
                )
            ),
            [
                (
                    'b2c_enregistrer_vente',
                    'b2c_vente_arrivee:transactions:vente_b2c',
                ),
                ('enregistrer_vente', 'vente_arrivee:transactions:vente_b2b'),
            ],
        )


if __name__ == '__main__':
    unittest.main()
