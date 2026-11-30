#!/usr/bin/env python3
"""Le B2C, du petit produit en ligne au produit payant (décision Q132).

La base, l'interpréteur et les règles sont réels ; le modèle est un faux,
et la commande lancée dans la prod du produit rend des compteurs écrits à
l'avance. Les délais du test (un jour, trois jours, deux jours) sont mis à
zéro.

Scénario : « Mon bail en clair » a son petit produit en ligne. Serge fait
la vidéo 1 du test, sur le premier angle du plan. Clem la publie et clique
« Publiée » avec ses deux adresses : Serge les range, fait la vidéo 2, et
fait le premier relevé : les vues sur TikTok puis Instagram, les compteurs
du produit, puis le bilan, qui recommande de garder l'idée. Clem la garde :
Serge propose l'idée comme produit principal ; Clem valide ; l'idée entre
en construction de sa version payante.

Vérifié aussi : rien ne se décide sans un humain (pas de choix tant que
Clem n'a pas gardé l'idée), et le relevé ne touche à rien du B2B ; arrêter
l'idée libère sa place et relance un cycle de recherche ; une vidéo du
test pas publiée deux jours après sa demande est rappelée, sauf si l'idée
est arrêtée ; mis en vente, le produit annonce sa version payante à sa
liste d'attente et Serge fait un premier point, qui décide des vidéos
(rang 0, hors du test) ; chaque lundi, l'annonce reprend, Serge relève les
vues et les compteurs, puis refait le point.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.interpreter.triggers import fire_due_triggers  # noqa: E402
from serge.llm.client import ChatResult  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402
from serge.tickets.lifecycle import create_ticket, publish  # noqa: E402
from serge.tickets.reponses import noter_reponse  # noqa: E402
from serge.tickets.types import ticket_types  # noqa: E402

NOW = '2026-12-01T10:00:00+00:00'
COMPTEURS = {'visiteurs': 31, 'usages': 12, 'inscrits': 4, 'jours': {}}


def _bloc(texte: str, debut: str) -> Any:
    suite = texte.split(f'## {debut}', 1)[1].split('\n', 1)[1]
    return json.loads(suite.split('\n', 1)[0])


def _reponse(data: dict) -> ChatResult:
    return ChatResult(json.dumps(data), 10, 10, 'faux', 1)


class FauxModele:
    """Joue chaque invocation ; note ce que chacune a reçu."""

    def __init__(self) -> None:
        self.recu: dict[str, list[str]] = {}

    def __call__(self, _key, _model, messages, tools=None, **_kw):
        system, user = messages[0]['content'], messages[1]['content']
        for nom, marque in (
            ('ecrire', 'Tu écris une vidéo verticale'),
            ('noter', 'Un humain vient de publier une vidéo'),
            ('vues', 'Tu relèves les vues des vidéos'),
            ('bilan', 'Tu fais le bilan du test'),
            ('choisir', "Tu proposes l'idée B2C"),
            ('point', 'Tu fais le point sur un produit B2C'),
        ):
            if marque in system:
                self.recu.setdefault(nom, []).append(user)
                return getattr(self, nom)(user)
        raise AssertionError('invocation inattendue : ' + system[:200])

    def ecrire(self, _user: str) -> ChatResult:
        return _reponse(
            {
                'angle': 'Ton bail cache des clauses illégales',
                'accroche': 'Ton propriétaire te ment.',
                'script': 'Ton propriétaire te ment. Colle ton bail.',
                'plans': 'Un bail ; des clauses en rouge.',
                'legende': 'Ton bail en clair pour 9 euros.',
                'mots_diese': '#bail #location',
            }
        )

    def noter(self, _user: str) -> ChatResult:
        return _reponse(
            {
                'tiktok': 'https://www.tiktok.com/@serge/video/1',
                'instagram': 'https://www.instagram.com/reel/abc',
            }
        )

    def vues(self, user: str) -> ChatResult:
        videos = _bloc(user, 'Les vidéos du produit')
        return _reponse(
            {
                'releves': [
                    {'video': v['id'], 'vues': 1500}
                    for v in videos
                    if v['tiktok_url']
                ],
                'bloque': 'non',
            }
        )

    def bilan(self, _user: str) -> ChatResult:
        return _reponse(
            {
                'suite': 'bilan',
                'vues': 3000,
                'visiteurs': 31,
                'usages': 12,
                'inscrits': 4,
                'chiffres': '3 000 vues, 10 visites pour 1 000 vues.',
                'recommandation': 'garder',
                'bilan': 'Des gens viennent et s’en servent.',
            }
        )

    def point(self, _user: str) -> ChatResult:
        return _reponse(
            {
                'produit': 'rien',
                'videos': [
                    {'angle': 'La version complète : tout le bail'},
                    {'angle': 'Le prix : 9 €'},
                ],
                'compte_rendu_videos': 'Le lancement.',
                'compte_rendu': '31 visiteurs, 4 inscrits.',
            }
        )

    def choisir(self, user: str) -> ChatResult:
        idees = _bloc(user, 'Les idées gardées qui attendent')
        return _reponse({'idee': idees[0]['id'], 'notes': 'La seule gardée.'})


class TestEtChoixB2CTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        set_heartbeat(self.conn, True)
        for nom in (
            'attente_video_suivante_minutes',
            'attente_premier_releve_minutes',
            'attente_releve_suivant_minutes',
        ):
            set_setting(self.conn, f'b2c.{nom}', 0, by='test')
        self.conn.executescript(
            "UPDATE triggers SET enabled=0 WHERE event IN ('every', 'at');"
            # Le montage d'une vidéo a son test (tests/test_video.py) : ici,
            # l'atelier écrit la vidéo et s'arrête.
            "UPDATE links SET enabled=0 WHERE from_invocation_id='ecrire_video';"
            # Le produit payant a son test : sa conception attend ici.
            "UPDATE invocations SET enabled=0 WHERE id='b2c_concevoir_produit';"
            # Une place de test libérée relance un cycle de recherche B2C (son
            # test : tests/test_b2c_cycle.py) : son exploration attend ici.
            "UPDATE invocations SET enabled=0 WHERE id='b2c_explorer_web';"
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_bail', 'Mon bail en clair',"
            " 'B2C_SELECTED', 'b2c', 't', 't');"
            'INSERT INTO ventures(id, name, lifecycle, created_at,'
            " updated_at) VALUES('v_b2b', 'Relances', 'FULL_RUNNING', 't', 't');"
            'INSERT INTO b2c_ideas(id, venture_id, audience, usage_action,'
            " created_at, updated_at) VALUES('i1', 'v_bail', 'des locataires',"
            " 'une analyse de bail lancée', 't', 't');"
            'INSERT INTO b2c_video_angles(id, venture_id, purpose, number,'
            ' angle, created_at) VALUES'
            " ('a1', 'v_bail', 'test', 1, 'Les clauses illégales', 't'),"
            " ('a2', 'v_bail', 'test', 2, 'Le prix d’un avocat', 't'),"
            " ('a3', 'v_bail', 'test', 3, 'En dix secondes', 't');"
            'INSERT INTO deployments(id, venture_id, deliverable, target,'
            ' version, container, hostname, status, created_at, updated_at)'
            " VALUES('dep1', 'v_bail', 'produit', 'prod', 1, 'serge-dep1',"
            " 'mon-bail.exemple.fr', 'running', 't', 't');"
        )
        self.conn.commit()
        self.commandes: list[list[str]] = []

        def faux_docker(args: list[str], **_kw: Any) -> SimpleNamespace:
            self.commandes.append(args)
            sortie = (
                'envoyés : 3'
                if args[-1] == 'serge-annoncer'
                else json.dumps(COMPTEURS)
            )
            return SimpleNamespace(stdout=sortie, stderr='', returncode=0)

        patcher = mock.patch(
            'serge.sandbox.produit_en_ligne.docker', faux_docker
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.modele = FauxModele()

    def _vider(self) -> None:
        for _ in range(60):
            fait = [
                process_one(self.conn, file, now=NOW, caller=self.modele)
                for file in ('works', 'conversations')
            ]
            if not any(fait):
                break
        echecs = self.conn.execute(
            "SELECT invocation_id, last_error FROM tasks WHERE status='failed'"
        ).fetchall()
        self.assertEqual(echecs, [])

    def _ticket(self, sorte: str) -> str:
        row = self.conn.execute(
            'SELECT id FROM tickets WHERE type=? ORDER BY created_at DESC',
            (sorte,),
        ).fetchone()
        self.assertIsNotNone(row, sorte)
        return str(row[0])

    def _video(self, numero: int) -> str:
        row = self.conn.execute(
            "SELECT id FROM videos WHERE venture_id='v_bail' AND number=?",
            (numero,),
        ).fetchone()
        self.assertIsNotNone(row, f'vidéo {numero}')
        return str(row[0])

    def _publier(self, video: str) -> None:
        """Clem publie la vidéo et clique « Publiée » avec ses adresses."""
        self.conn.execute(
            "UPDATE videos SET status='to_validate' WHERE id=?", (video,)
        )
        ticket = create_ticket(
            self.conn, ticket_types(self.conn), 'VIDEO', 'Une vidéo', {}
        )
        self.conn.execute(
            "UPDATE tickets SET ref_table='videos', ref_id=?,"
            " venture_id='v_bail' WHERE id=?",
            (video, ticket),
        )
        publish(self.conn, ticket)
        noter_reponse(
            self.conn,
            ticket,
            'publiee',
            'TikTok : https://www.tiktok.com/@serge/video/1 et Instagram :'
            ' https://www.instagram.com/reel/abc',
            'owner',
        )
        self.conn.commit()

    def test_du_petit_produit_au_produit_payant(self) -> None:
        enqueue_task(self.conn, 'b2c_poc_pret', {'venture_id': 'v_bail'})
        self._vider()
        # La vidéo 1, sur le premier angle du plan.
        premiere = self._video(1)
        self.assertEqual(
            self.conn.execute(
                'SELECT purpose, brief FROM videos WHERE id=?', (premiere,)
            ).fetchone(),
            ('test', 'Les clauses illégales'),
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_bail'"
            ).fetchone(),
            ('B2C_TESTING',),
        )
        # Clem la publie : ses adresses rangées, la vidéo 2, le relevé.
        self._publier(premiere)
        self._vider()
        self.assertEqual(
            self.conn.execute(
                'SELECT status, tiktok_url, tiktok_views, instagram_views'
                ' FROM videos WHERE id=?',
                (premiere,),
            ).fetchone(),
            ('published', 'https://www.tiktok.com/@serge/video/1', 1500, 1500),
        )
        self.assertEqual(
            self.conn.execute(
                'SELECT brief FROM videos WHERE id=?', (self._video(2),)
            ).fetchone(),
            ('Le prix d’un avocat',),
        )
        self.assertEqual(
            self.conn.execute(
                'SELECT visitors, usages, signups FROM b2c_metrics'
            ).fetchall(),
            [(31, 12, 4)],
        )
        self.assertEqual(
            self.commandes,
            [
                [
                    'exec',
                    'serge-dep1',
                    'sh',
                    '-c',
                    'cat /data/serge/compteurs.json',
                ]
            ],
        )
        # Le bilan attend un humain : rien n'est choisi avant.
        self.assertEqual(
            self.conn.execute(
                'SELECT recommendation, views FROM b2c_test_reports'
            ).fetchall(),
            [('garder', 3000)],
        )
        self.assertEqual(
            self.conn.execute('SELECT COUNT(*) FROM b2c_choices').fetchone(),
            (0,),
        )
        # Clem garde l'idée ; Serge propose ; Clem valide.
        noter_reponse(
            self.conn, self._ticket('B2C_BILAN'), 'garder', '', 'owner'
        )
        self.conn.commit()
        self._vider()
        self.assertEqual(
            self.conn.execute(
                'SELECT proposed_venture_id, status FROM b2c_choices'
            ).fetchall(),
            [('v_bail', 'PROPOSED')],
        )
        noter_reponse(
            self.conn, self._ticket('B2C_CHOIX'), 'valider', '', 'owner'
        )
        self.conn.commit()
        self._vider()
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_bail'"
            ).fetchone(),
            ('B2C_BUILDING',),
        )
        # Sa conception est lancée (elle attend ici : son test est celui du
        # produit payant).
        self.assertEqual(
            self.conn.execute(
                'SELECT source_ref FROM link_passages'
                " WHERE link_id='b2c_choix_vers_conception_produit'"
            ).fetchall(),
            [('ventures:v_bail',)],
        )
        # Sa place de test libérée, un cycle de recherche B2C repart.
        self.assertEqual(
            self.conn.execute('SELECT status FROM b2c_cycles').fetchall(),
            [('OPEN',)],
        )
        # Le B2B n'a rien vu passer.
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_b2b'"
            ).fetchone(),
            ('FULL_RUNNING',),
        )

    def test_un_humain_arrete_l_idee(self) -> None:
        """« Arrêter le business » sur le bilan : l'idée s'arrête, sa place
        se libère, rien n'est proposé, et un cycle de recherche B2C repart
        seul."""
        self.conn.execute(
            "UPDATE ventures SET lifecycle='B2C_TESTING' WHERE id='v_bail'"
        )
        enqueue_task(
            self.conn,
            'b2c_test_en_cours',
            {'venture_id': 'v_bail', 'releve': '1'},
        )
        self._vider()
        noter_reponse(
            self.conn,
            self._ticket('B2C_BILAN'),
            'arreter_business',
            '',
            'owner',
        )
        self.conn.commit()
        self._vider()
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_bail'"
            ).fetchone(),
            ('B2C_STOPPED',),
        )
        self.assertEqual(
            self.conn.execute(
                'SELECT decision FROM b2c_test_reports'
            ).fetchall(),
            [('arreter_business',)],
        )
        self.assertEqual(
            self.conn.execute('SELECT COUNT(*) FROM b2c_choices').fetchone(),
            (0,),
        )
        self.assertEqual(
            self.conn.execute('SELECT status FROM b2c_cycles').fetchall(),
            [('OPEN',)],
        )

    def test_la_vie_d_un_produit_en_vente(self) -> None:
        """Mis en vente, le produit annonce sa version payante à sa liste
        d'attente, et Serge fait un premier point, qui décide des vidéos.
        Chaque lundi, l'annonce reprend si elle s'était arrêtée, Serge
        relève les vues et les compteurs, puis refait le point."""
        self.conn.execute(
            "UPDATE ventures SET lifecycle='B2C_BUILDING' WHERE id='v_bail'"
        )
        enqueue_task(self.conn, 'b2c_produit_pret', {'venture_id': 'v_bail'})
        self._vider()
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_bail'"
            ).fetchone(),
            ('B2C_SELLING',),
        )
        self.assertEqual([c[-1] for c in self.commandes], ['serge-annoncer'])
        self.assertEqual(
            self.conn.execute('SELECT COUNT(*) FROM b2c_reviews').fetchone(),
            (1,),
        )
        # Une vidéo par angle du point, hors du test : rang 0.
        self.assertEqual(
            sorted(
                tuple(r)
                for r in self.conn.execute(
                    'SELECT purpose, number, brief FROM videos'
                    " WHERE venture_id='v_bail'"
                )
            ),
            [
                ('vie', 0, 'La version complète : tout le bail'),
                ('vie', 0, 'Le prix : 9 €'),
            ],
        )
        # Le lundi suivant, à 8 h 30.
        self.conn.execute(
            "UPDATE triggers SET enabled=1 WHERE id='b2c_point_de_la_semaine'"
        )
        fire_due_triggers(self.conn, '2026-12-07T07:31:00+00:00')
        self._vider()
        self.assertEqual(
            [c[-1] for c in self.commandes],
            [
                'serge-annoncer',
                'serge-annoncer',
                'cat /data/serge/compteurs.json',
            ],
        )
        self.assertEqual(len(self.modele.recu['vues']), 2)
        self.assertEqual(
            self.conn.execute(
                "SELECT visitors, signups FROM b2c_metrics WHERE venture_id='v_bail'"
            ).fetchall(),
            [(31, 4)],
        )
        self.assertEqual(len(self.modele.recu['point']), 2)

    def test_une_video_pas_publiee_est_rappelee(self) -> None:
        """Deux jours après sa demande, une vidéo du test pas publiée est
        rappelée aux humains ; une vidéo publiée, ou celle d'une idée
        arrêtée, ne l'est pas."""
        set_setting(
            self.conn, 'b2c.attente_rappel_video_minutes', 0, by='test'
        )
        self.conn.execute(
            "UPDATE ventures SET lifecycle='B2C_TESTING' WHERE id='v_bail'"
        )
        enqueue_task(
            self.conn,
            'b2c_angle_de_la_video',
            {'venture_id': 'v_bail', 'numero': '1'},
        )
        self._vider()

        def rappels() -> list[tuple]:
            return [
                (titre, json.loads(charge)['contenu'])
                for titre, charge in self.conn.execute(
                    "SELECT title, payload_json FROM tickets WHERE type='FYI'"
                )
            ]

        self.assertEqual(len(rappels()), 1)
        self.assertIn('attend sa publication', rappels()[0][0])
        self.assertEqual(rappels()[0][1], 'Mon bail en clair')
        # Publiée : plus de rappel.
        self.conn.execute(
            "UPDATE videos SET status='published' WHERE venture_id='v_bail'"
        )
        enqueue_task(
            self.conn,
            'b2c_video_attendue',
            {'venture_id': 'v_bail', 'numero': '1'},
            key='rappel-publiee',
        )
        # Une idée arrêtée : pas de rappel pour sa vidéo suivante.
        self.conn.execute(
            "UPDATE ventures SET lifecycle='B2C_STOPPED' WHERE id='v_bail'"
        )
        enqueue_task(
            self.conn,
            'b2c_video_attendue',
            {'venture_id': 'v_bail', 'numero': '2'},
        )
        self._vider()
        self.assertEqual(len(rappels()), 1)


if __name__ == '__main__':
    unittest.main()
