#!/usr/bin/env python3
"""Une tâche en échec prévient Julien et Clem (décision Q142).

Le modèle est un faux ; la file, l'interpréteur, les tickets, le rendu
Discord et Mission Control sont réels.

Scénarios :
- une tâche échoue : un ticket « Tâche échouée » s'ouvre, avec l'erreur,
  ses boutons « Relancer » et « Laisser » sur Discord, et la tâche est
  dans « Échouées à relancer » sur la page En direct ;
- la même invocation échoue encore pour le même business : pas de nouveau
  ticket, le premier compte les échecs ; un autre business a le sien ;
- « Relancer » sur Discord : la tâche repart, le ticket sort de la liste ;
- « Laisser » : la tâche reste en échec, le ticket sort de la liste ;
- « Repartir d'ici » sur la fiche de la tâche ferme aussi son ticket ;
- une relance refusée (invocation éteinte) prévient, avec la raison ;
- dans Mission Control, les boutons de la liste relancent vraiment.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.db.store import open_db  # noqa: E402
from serge.discord.interactions import route_interaction  # noqa: E402
from serge.discord.render import render_card  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.restart import restart_from  # noqa: E402
from serge.interpreter.run import fail_task  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.mc.proj_echecs import project_echecs  # noqa: E402
from serge.mc.projectors import project_file_et_echecs  # noqa: E402
from serge.pipeline_seed import seed_pipeline  # noqa: E402
from serge.policy_store import policy_en_vigueur  # noqa: E402
from serge.tickets.admins import add_admin  # noqa: E402
from serge.tickets.types import ticket_types  # noqa: E402
from tests.mc_server_case import McServerCase  # noqa: E402
from tests.test_discord_interactions import CLEM, _interaction  # noqa: E402

MAINTENANT = '2026-12-08T01:02:00+00:00'
COUPURE = 'ReadError: [Errno 104] Connection reset by peer'


class TacheEchoueeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        seed_pipeline(
            self.conn,
            {
                'schema_version': 1,
                'invocations': [
                    {
                        'id': 'constructeur',
                        'title': 'Construire le produit',
                        'type': 'llm',
                        'prompt': 'Construis.',
                    }
                ],
            },
        )
        self.conn.executescript(
            'INSERT INTO ventures(id, name, created_at, updated_at) VALUES'
            " ('v_politidle', 'Politidle', 't', 't'),"
            " ('v_piano', 'Piano Une Fois', 't', 't');"
        )
        self.conn.execute('UPDATE triggers SET enabled=0')
        set_heartbeat(self.conn, True)
        add_admin(self.conn, CLEM, 'Clem', 'test')
        self.conn.commit()

    def _echoue(self, venture: str = 'v_politidle') -> str:
        """Une tâche dont l'appel au modèle est coupé en pleine réponse."""
        # Des paramètres différents : une tâche pareille ne se refait pas.
        self.n = getattr(self, 'n', 0) + 1
        task_id = str(
            enqueue_task(
                self.conn,
                'constructeur',
                {'venture_id': venture, 'essai': str(self.n)},
            )
        )
        self.conn.commit()

        def model(*_args, **_kw):
            raise OSError('[Errno 104] Connection reset by peer')

        process_one(self.conn, 'works', now=MAINTENANT, caller=model)
        return task_id

    def _tickets(self, kind: str = 'TACHE_ECHOUEE') -> list[tuple]:
        return self.conn.execute(
            'SELECT id, title, state, ref_id, payload_json FROM tickets'
            ' WHERE type=? ORDER BY rowid',
            (kind,),
        ).fetchall()

    def _clic(self, ticket_id: str, acte: str) -> None:
        resultat = route_interaction(
            self.conn, _interaction(f't:{ticket_id}:{acte}', user_id=CLEM)
        )
        self.assertEqual(resultat['status'], 'applied', resultat)
        self.conn.commit()

    def _relancees(self, task_id: str) -> list[tuple]:
        return self.conn.execute(
            'SELECT status FROM tasks WHERE origin_ref=?',
            (f'reparti:{task_id}',),
        ).fetchall()

    def _a_relancer(self) -> int:
        file = project_file_et_echecs(
            self.conn, policy_en_vigueur(self.conn), MAINTENANT
        )
        return int(file['echecs'])

    def test_un_echec_ouvre_un_ticket_et_une_ligne_a_relancer(self) -> None:
        task_id = self._echoue()
        self.assertEqual(
            self.conn.execute(
                'SELECT status, last_error FROM tasks WHERE id=?', (task_id,)
            ).fetchone(),
            ('failed', 'OSError: [Errno 104] Connection reset by peer'),
        )
        [(ticket_id, titre, etat, ref, charge)] = self._tickets()
        self.assertEqual(
            (titre, etat, ref),
            (
                'Tâche échouée : « Construire le produit » pour Politidle',
                'OPEN',
                task_id,
            ),
        )
        self.assertEqual(json.loads(charge)['Combien de fois'], 1)
        # La carte Discord : l'erreur, et les deux boutons.
        ticket = {
            'id': ticket_id,
            'type': 'TACHE_ECHOUEE',
            'title': titre,
            'state': etat,
            'payload_json': charge,
        }
        carte = render_card(ticket, ticket_types(self.conn)['TACHE_ECHOUEE'])
        champs = {f['name']: f['value'] for f in carte['embeds'][0]['fields']}
        self.assertIn('Connection reset by peer', champs['L’erreur'])
        boutons = [
            c['label']
            for rang in carte['components']
            for c in rang['components']
        ]
        self.assertEqual(boutons, ['Relancer', 'Laisser'])
        # Mission Control : une tâche à relancer, avec ses deux boutons.
        self.assertEqual(self._a_relancer(), 1)
        [cadre] = project_echecs(self.conn)['cadres']
        self.assertEqual(cadre['titre'], 'Construire le produit · Politidle')
        self.assertEqual(
            [a['charge'] for a in cadre['actions']],
            [
                {'ticket_id': ticket_id, 'acte': 'relancer'},
                {'ticket_id': ticket_id, 'acte': 'laisser'},
            ],
        )

    def test_les_echecs_suivants_ne_renvoient_pas_de_message(self) -> None:
        self._echoue()
        self._echoue()
        dernier = self._echoue()
        autre = self._echoue('v_piano')
        tickets = self._tickets()
        self.assertEqual(len(tickets), 2)
        politidle, piano = tickets
        self.assertEqual(json.loads(politidle[4])['Combien de fois'], 3)
        self.assertEqual(politidle[3], dernier, 'Relancer repart du dernier')
        self.assertEqual(piano[3], autre)
        self.assertEqual(self._a_relancer(), 2)

    def test_relancer_depuis_discord(self) -> None:
        task_id = self._echoue()
        [(ticket_id, *_)] = self._tickets()
        self._clic(ticket_id, 'relancer')
        self.assertEqual(self._relancees(task_id), [('ready',)])
        self.assertEqual(self._tickets()[0][2], 'APPROVED')
        self.assertEqual(self._a_relancer(), 0)
        # Elle échoue encore : un nouveau ticket prévient.
        process_one(
            self.conn,
            'works',
            now=MAINTENANT,
            caller=lambda *_a, **_k: (_ for _ in ()).throw(OSError('coupé')),
        )
        self.assertEqual([t[2] for t in self._tickets()], ['APPROVED', 'OPEN'])

    def test_laisser_garde_la_tache_en_echec(self) -> None:
        task_id = self._echoue()
        [(ticket_id, *_)] = self._tickets()
        self._clic(ticket_id, 'laisser')
        self.assertEqual(self._relancees(task_id), [])
        self.assertEqual(self._tickets()[0][2], 'REJECTED')
        self.assertEqual(self._a_relancer(), 0)
        self.assertEqual(
            project_echecs(self.conn)['cadres'][0]['titre'], 'Rien à relancer'
        )

    def test_repartir_d_ici_ferme_le_ticket(self) -> None:
        task_id = self._echoue()
        restart_from(self.conn, task_id)
        self.assertEqual(self._tickets()[0][2], 'CANCELLED')
        self.assertEqual(self._a_relancer(), 0)

    def test_une_relance_refusee_previent(self) -> None:
        task_id = self._echoue()
        [(ticket_id, *_)] = self._tickets()
        self.conn.execute(
            "UPDATE invocations SET enabled=0 WHERE id='constructeur'"
        )
        self._clic(ticket_id, 'relancer')
        self.assertEqual(self._relancees(task_id), [])
        [(_, titre, _, _, charge)] = self._tickets('FYI')
        self.assertEqual(titre, 'Une tâche échouée n’a pas pu repartir')
        self.assertIn('invocation est éteinte', json.loads(charge)['contenu'])


class EchoueesMissionControlTests(McServerCase):
    def test_relancer_depuis_la_liste(self) -> None:
        conn = open_db(self.db_path)
        try:
            invocation = conn.execute(
                "SELECT id FROM invocations WHERE enabled=1 AND deleted_at=''"
                " AND type='llm' ORDER BY id LIMIT 1"
            ).fetchone()[0]
            task_id = str(enqueue_task(conn, invocation, {}))
            fail_task(conn, task_id, COUPURE)
            conn.commit()
        finally:
            conn.close()
        cookie = self._auth_cookie()

        def liste() -> dict:
            status, _, corps = self._request(
                'GET',
                '/owner/api/objet?type=file&id=echouees',
                headers={'Cookie': cookie},
            )
            self.assertEqual(status, 200)
            return json.loads(corps.decode('utf-8'))

        [cadre] = liste()['cadres']
        self.assertIn(COUPURE, [c['v'] for c in cadre['champs']])
        relancer = cadre['actions'][0]
        self.assertEqual(relancer['libelle'], 'Relancer')
        status, _, _ = self._api_post(
            relancer['route'], relancer['charge'], cookie
        )
        self.assertEqual(status, 200)
        self.assertEqual(liste()['cadres'][0]['titre'], 'Rien à relancer')
        conn = open_db(self.db_path)
        try:
            self.assertEqual(
                [
                    tuple(r)
                    for r in conn.execute(
                        'SELECT status FROM tasks WHERE origin_ref=?',
                        (f'reparti:{task_id}',),
                    )
                ],
                [('ready',)],
            )
        finally:
            conn.close()


if __name__ == '__main__':
    unittest.main()
