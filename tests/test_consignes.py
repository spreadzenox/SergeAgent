#!/usr/bin/env python3
"""Envoyer une consigne à Serge, à tout instant, avec des fichiers (Q138).

Scénario (Piano Une Fois, le 2 décembre 2026) : pendant que Serge
construit, Clem envoie depuis la fiche du business « sois plus laxiste
sur les fausses notes », avec l'enregistrement de son Sol 4. La tâche en
cours la reçoit au tour suivant, à la fin de son historique ; les tâches
suivantes la lisent dans « Ce que les humains ont demandé » ; le fichier
arrive dans le chantier du business. Et ce qui est refusé : un business
inconnu, une consigne vide, un fichier trop gros, coupé, ou qui n'a pas
été envoyé, une requête sans connexion.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge import consignes  # noqa: E402
from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.db.query_builder import execute_db_read  # noqa: E402
from serge.db.store import open_db  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.llm.client import ChatResult, ToolCall  # noqa: E402
from serge.pipeline_seed import seed_pipeline  # noqa: E402
from tests.mc_server_case import McBrowserCase, McServerCase  # noqa: E402

SON = b'RIFF' + b'\0' * 60


class _Dossier(unittest.TestCase):
    """Les fichiers de Serge dans un dossier temporaire."""

    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory(prefix='serge-consignes-')
        self.addCleanup(dossier.cleanup)
        self.racine = Path(dossier.name)
        patcher = mock.patch.dict(
            os.environ, {'SERGE_SYSTEM_ROOT': str(self.racine)}
        )
        patcher.start()
        self.addCleanup(patcher.stop)


class ConsignesTests(_Dossier):
    def setUp(self) -> None:
        super().setUp()
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        self.conn.execute(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_piano', 'Piano Une Fois',"
            " 'B2C_SELECTED', 'b2c', 't', 't')"
        )

    def _fichier(self, nom: str, octets: bytes = SON) -> str:
        return consignes.recevoir_fichier(
            self.conn, 'v_piano', nom, io.BytesIO(octets), len(octets)
        )

    def test_la_consigne_et_ses_fichiers_dans_les_demandes(self) -> None:
        nom = self._fichier('../Mon Sol 4.wav')
        self.assertEqual(nom, 'Mon-Sol-4.wav')
        self.assertEqual(self._fichier('Mon Sol 4.wav'), '2-Mon-Sol-4.wav')
        dossier = self.racine / 'files/v_piano/fichiers-des-humains'
        self.assertEqual(
            sorted(f.name for f in dossier.iterdir()),
            ['2-Mon-Sol-4.wav', 'Mon-Sol-4.wav'],
        )
        consignes.noter_consigne(
            self.conn, 'v_piano', 'sois plus laxiste', [nom], 'owner'
        )
        lignes = execute_db_read(
            self.conn, 'consignes_des_humains', {'venture_id': 'v_piano'}
        )['data']
        self.assertEqual(
            [(r['ticket'], r['demande']) for r in lignes],
            [
                (
                    'consigne',
                    'sois plus laxiste\nFichiers joints : Mon-Sol-4.wav (dans'
                    ' un chantier : /work/fichiers-des-humains/).',
                )
            ],
        )

    def test_ce_qui_est_refuse(self) -> None:
        with self.assertRaisesRegex(consignes.ConsigneError, 'inconnu'):
            consignes.noter_consigne(self.conn, 'v_x', 'a', [], 'owner')
        with self.assertRaisesRegex(consignes.ConsigneError, 'écris'):
            consignes.noter_consigne(self.conn, 'v_piano', '  ', [], 'owner')
        with self.assertRaisesRegex(
            consignes.ConsigneError, 'fichier inconnu'
        ):
            consignes.noter_consigne(
                self.conn, 'v_piano', 'a', ['absent.wav'], 'owner'
            )
        with self.assertRaisesRegex(
            consignes.ConsigneError, 'fichier inconnu'
        ):
            consignes.noter_consigne(
                self.conn, 'v_piano', 'a', ['../../secrets'], 'owner'
            )
        with self.assertRaisesRegex(consignes.ConsigneError, 'trop gros'):
            consignes.recevoir_fichier(
                self.conn, 'v_piano', 'gros.wav', io.BytesIO(b''), 10**9
            )
        # Un envoi coupé ne laisse rien dans le dossier.
        with self.assertRaisesRegex(consignes.ConsigneError, 'incomplet'):
            consignes.recevoir_fichier(
                self.conn, 'v_piano', 'coupe.wav', io.BytesIO(b'abc'), 10
            )
        dossier = self.racine / 'files/v_piano/fichiers-des-humains'
        self.assertEqual(list(dossier.iterdir()), [])

    def test_les_fichiers_vont_dans_le_chantier_une_fois(self) -> None:
        appels: list[list[str]] = []

        def docker(args, timeout=0):
            appels.append(args)
            return mock.Mock(stdout='')

        with mock.patch.object(consignes, 'docker', docker):
            consignes.deposer_dans_le_chantier('c1', 'v_piano')
            self.assertEqual(appels, [], 'rien à copier')
            self._fichier('sol4.wav')
            consignes.deposer_dans_le_chantier('c1', 'v_piano')
            consignes.deposer_dans_le_chantier('c1', 'v_piano')
            self.assertEqual(
                [a[0] for a in appels], ['exec', 'cp'], 'copié une fois'
            )
            self.assertEqual(
                appels[1][2], 'c1:/work/fichiers-des-humains/sol4.wav'
            )
            self._fichier('accords.mid', b'MThd')
            consignes.deposer_dans_le_chantier('c1', 'v_piano')
            self.assertEqual(len(appels), 5, 'recopié après un fichier neuf')


class TacheEnCoursTests(_Dossier):
    """La consigne arrive dans une tâche qui travaille déjà."""

    def setUp(self) -> None:
        super().setUp()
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
                        'title': 'Construire',
                        'type': 'llm',
                        'prompt': 'Construis.',
                        'tools': [
                            {'tool': 'memory_search', 'mode': 'callable'}
                        ],
                    }
                ],
            },
        )
        self.conn.execute('UPDATE triggers SET enabled=0')
        self.conn.execute(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_piano', 'Piano Une Fois',"
            " 'B2C_SELECTED', 'b2c', 't', 't')"
        )
        set_heartbeat(self.conn, True)
        self.conn.commit()

    def test_la_tache_en_cours_recoit_la_consigne(self) -> None:
        task_id = enqueue_task(
            self.conn, 'constructeur', {'venture_id': 'v_piano'}
        )
        self.conn.commit()
        recus: list[list[dict]] = []

        def modele(_key, nom, messages, **_kw):
            recus.append([dict(m) for m in messages])
            if len(recus) == 1:
                # Pendant ce premier tour, Clem envoie une consigne.
                fichier = consignes.recevoir_fichier(
                    self.conn, 'v_piano', 'sol4.wav', io.BytesIO(SON), len(SON)
                )
                consignes.noter_consigne(
                    self.conn,
                    'v_piano',
                    'sois plus laxiste',
                    [fichier],
                    'owner',
                )
                appel = ToolCall(
                    'c1', 'memory_search', json.dumps({'query': 'x'})
                )
                return ChatResult('', 10, 10, nom, 1, (appel,))
            return ChatResult('fini', 10, 10, nom, 1)

        process_one(self.conn, 'works', caller=modele)
        self.assertEqual(len(recus), 2)
        dernier = recus[1][-1]
        self.assertEqual(dernier['role'], 'user')
        self.assertIn(
            'Un humain vient de t’envoyer une consigne'.replace('’', "'"),
            dernier['content'],
        )
        self.assertIn('sois plus laxiste', dernier['content'])
        self.assertIn(
            'Fichiers joints : sol4.wav. Dans un chantier, ils sont dans'
            ' /work/fichiers-des-humains/.',
            dernier['content'],
        )
        # Le début de l'historique est le même : le cache du modèle sert.
        self.assertEqual(recus[1][: len(recus[0])], recus[0])
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM events WHERE type='consigne.recue'"
                ' AND payload_json LIKE ?',
                (f'%{task_id}%',),
            ).fetchone()[0],
            1,
        )


class EnvoyerDepuisMissionControlTests(McServerCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory(prefix='serge-consignes-')
        self.addCleanup(dossier.cleanup)
        patcher = mock.patch.dict(
            os.environ, {'SERGE_SYSTEM_ROOT': dossier.name}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        conn = open_db(self.db_path)
        conn.execute(
            'INSERT INTO ventures(id, name, lifecycle, created_at,'
            " updated_at) VALUES('v_relance', 'Relances', 'SMOKE_RUNNING',"
            " 't', 't')"
        )
        conn.commit()
        conn.close()

    def _envoyer(self, nom: str, octets: bytes, cookie: str = '') -> tuple:
        headers = {'Content-Type': 'application/octet-stream'}
        if cookie:
            headers['Cookie'] = cookie
        return self._request(
            'POST',
            f'/owner/api/business/fichier?venture_id=v_relance&nom={nom}',
            octets,
            headers,
        )

    def test_un_fichier_puis_la_consigne(self) -> None:
        cookie = self._auth_cookie()
        statut, _, corps = self._envoyer('liste.csv', b'a;b\n1;2\n', cookie)
        self.assertEqual(statut, 200, corps)
        nom = json.loads(corps)['nom']
        statut, _, corps = self._api_post(
            '/owner/api/business/consigne',
            {
                'venture_id': 'v_relance',
                'texte': 'appelle-les',
                'fichiers': [nom],
            },
            cookie,
        )
        self.assertEqual(statut, 200, corps)
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(
            conn.execute(
                'SELECT text, fichiers, answered_by FROM consignes'
            ).fetchall(),
            [('appelle-les', 'liste.csv', 'owner')],
        )

    def test_ce_qui_est_refuse(self) -> None:
        statut, _, _ = self._envoyer('x.wav', SON)
        self.assertIn(statut, (401, 403), 'sans connexion')
        cookie = self._auth_cookie()
        with mock.patch('serge.mc.consigne_actions.MAX_OCTETS', 10):
            statut, _, _ = self._envoyer('gros.wav', SON, cookie)
        self.assertEqual(statut, 413)
        statut, _, _ = self._api_post(
            '/owner/api/business/consigne',
            {'venture_id': 'v_relance', 'texte': '', 'fichiers': []},
            cookie,
        )
        self.assertEqual(statut, 400)

    def test_la_fiche_du_business_a_envoyer_a_serge(self) -> None:
        from serge.mc.proj_objet import project_objet

        conn = open_db(self.db_path)
        self.addCleanup(conn.close)
        fiche = project_objet(conn, 'venture', 'v_relance')
        action = fiche['actions'][1]
        self.assertEqual(action['libelle'], 'Envoyer à Serge')
        self.assertEqual(action['route'], '/owner/api/business/consigne')


class EnvoyerDansLeNavigateurTests(McBrowserCase):
    """Clem envoie une consigne et un fichier depuis la fiche, dans un vrai
    navigateur."""

    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory(prefix='serge-consignes-')
        self.addCleanup(dossier.cleanup)
        self.racine = Path(dossier.name)
        patcher = mock.patch.dict(
            os.environ, {'SERGE_SYSTEM_ROOT': dossier.name}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        conn = open_db(self.db_path)
        conn.execute(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_piano', 'Piano Une Fois',"
            " 'B2C_SELECTED', 'b2c', 't', 't')"
        )
        conn.commit()
        conn.close()

    def test_envoyer_a_serge(self) -> None:
        import time

        from playwright.sync_api import expect

        son = self.racine / 'sol4.wav'
        son.write_bytes(SON)
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner#/objet/venture/v_piano')
        page.get_by_role('button', name='Envoyer à Serge').click()
        modale = page.locator('.modale')
        expect(modale).to_contain_text('/work/fichiers-des-humains/')
        modale.locator('textarea').fill('sois plus laxiste')
        modale.locator('input[type=file]').set_input_files(str(son))
        modale.get_by_role('button', name='Envoyer').click()
        expect(page.locator('body')).to_contain_text(
            'Consigne envoyée à Serge.'
        )
        fin = time.monotonic() + 10
        lignes: list = []
        while not lignes and time.monotonic() < fin:
            conn = sqlite3.connect(self.db_path)
            lignes = conn.execute(
                'SELECT text, fichiers FROM consignes'
            ).fetchall()
            conn.close()
            time.sleep(0.2)
        self.assertEqual(lignes, [('sois plus laxiste', 'sol4.wav')])
        self.assertEqual(
            (
                self.racine / 'files/v_piano/fichiers-des-humains/sol4.wav'
            ).read_bytes(),
            SON,
        )


if __name__ == '__main__':
    unittest.main()
