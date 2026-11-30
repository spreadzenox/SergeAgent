#!/usr/bin/env python3
"""Les pipelines et leurs étapes : l'ordre, les interrupteurs."""

from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.db.boot import init_schema  # noqa: E402
from serge.etapes import (  # noqa: E402
    EtapeError,
    etapes_coupees,
    etats_etapes,
    fiche_etape,
    pipelines,
    precedente,
    set_etape_marche,
    set_pipeline_marche,
)

B2B = [
    'pre_prospection',
    'conception_poc',
    'prospection_light',
    'choix_venture',
    'build_venture',
    'prospection_lourde',
    'collect_feedback',
    'caisse',
]
B2C = [
    'b2c_research',
    'b2c_free_product',
    'b2c_video_test',
    'b2c_choice',
    'b2c_product',
    'b2c_product_life',
]


class EtapesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        init_schema(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_deux_pipelines_et_leurs_etapes_en_marche(self) -> None:
        self.assertEqual(
            [(p['id'], p['marche']) for p in pipelines(self.conn)],
            [('b2b', True), ('b2c', True)],
        )
        etats = etats_etapes(self.conn)
        # Le B2B d'abord, puis le B2C, chacun dans l'ordre de sa chaîne.
        self.assertEqual(list(etats), B2B + B2C)
        self.assertTrue(all(e['marche'] for e in etats.values()))
        self.assertEqual(
            [e['rang'] for e in etats.values()],
            [*range(len(B2B)), *range(len(B2C))],
        )
        self.assertEqual(
            {e['pipeline'] for i, e in etats.items() if i in B2C}, {'b2c'}
        )
        self.assertEqual(etapes_coupees(self.conn), frozenset())

    def test_chaque_etape_a_sa_fiche(self) -> None:
        for ident in B2B + B2C:
            fiche = fiche_etape(self.conn, ident) or {}
            for texte in ('titre', 'pourquoi', 'argent', 'comment'):
                self.assertTrue(fiche.get(texte), f'{ident} sans {texte}')
        self.assertEqual(
            fiche_etape(self.conn, 'pre_prospection')['titre'],
            'Pré-prospection',
        )

    def test_l_etape_d_avant_est_de_son_pipeline(self) -> None:
        self.assertEqual(
            precedente(self.conn, 'conception_poc'), 'pre_prospection'
        )
        self.assertEqual(
            precedente(self.conn, 'b2c_free_product'), 'b2c_research'
        )
        # La première étape du B2C ne suit pas la dernière du B2B.
        self.assertEqual(precedente(self.conn, 'b2c_research'), '')

    def test_couper_un_pipeline_coupe_ses_etapes(self) -> None:
        set_pipeline_marche(self.conn, 'b2c', False)
        self.assertEqual(etapes_coupees(self.conn), frozenset(B2C))
        set_pipeline_marche(self.conn, 'b2c', True)
        self.assertEqual(etapes_coupees(self.conn), frozenset())
        with self.assertRaises(EtapeError):
            set_pipeline_marche(self.conn, 'nexistepas', False)

    def test_couper_pre_prospection(self) -> None:
        set_etape_marche(self.conn, 'pre_prospection', False)
        self.assertFalse(etats_etapes(self.conn)['pre_prospection']['marche'])
        self.assertEqual(
            etapes_coupees(self.conn), frozenset({'pre_prospection'})
        )
        set_etape_marche(self.conn, 'pre_prospection', True)
        self.assertEqual(etapes_coupees(self.conn), frozenset())

    def test_inconnue_refuse(self) -> None:
        with self.assertRaises(EtapeError):
            set_etape_marche(self.conn, 'nexistepas', False)

    def test_redemarrer_ne_touche_pas_l_interrupteur(self) -> None:
        set_etape_marche(self.conn, 'prospection_light', False)
        init_schema(self.conn)
        self.assertFalse(
            etats_etapes(self.conn)['prospection_light']['marche']
        )


if __name__ == '__main__':
    unittest.main()
