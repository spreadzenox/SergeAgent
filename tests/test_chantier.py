#!/usr/bin/env python3
"""Le chantier de bout en bout (lot 10, PR 1, décision Q91).

Docker et le modèle sont des faux (``tests/fake_docker.py``) ; le pipeline
en base, l'interpréteur, les outils et le journal sont réels.

Scénarios :
- « Essayer le chantier » : le modèle écrit un programme, le lance, lit et
  modifie un fichier ; le chantier d'essai est créé avec les chiffres de
  son profil (page Policy), les sorties reviennent au modèle, chaque
  commande est au journal, le compte rendu est écrit ;
- un seul chantier tourne : en allumer un éteint l'autre, et il se
  rallume ensuite avec ses fichiers ;
- un chantier qui dépasse son disque permis est arrêté, avec la raison ;
- Docker qui refuse : l'outil le dit au modèle, et la raison de Docker est
  au journal du service ;
- une modification dont le passage manque, ou revient deux fois, ne
  change rien ;
- un chantier né sur une ancienne image de l'atelier est refait sur la
  nouvelle, et garde ses fichiers ;
- pendant une commande, qui peut durer vingt minutes, la base reste libre
  pour les autres (Mission Control, l'autre file).
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.store import default_canon_path, open_db  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tools import (  # noqa: E402
    RUNNERS,
    run_capability,
    run_tool,
    tool_schema,
)
from serge.interpreter.triggers import fire_button  # noqa: E402
from serge.llm.client import ChatResult, ToolCall  # noqa: E402
from serge.mc.proj_taches import fiche_tache  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402
from serge.sandbox import chantier  # noqa: E402
from serge.sandbox.docker import DockerError, secret_env  # noqa: E402
from tests.boutons_d_essai import poser  # noqa: E402

ESSAI = {
    'venture_id': 'essai',
    'deliverable': 'chantier',
    'profile': 'chantier',
}


def faux_docker(dossier: Path) -> dict[str, str]:
    """Met un faux ``docker`` en tête du PATH ; rend l'environnement."""
    bin_dir = dossier / 'bin'
    bin_dir.mkdir()
    script = bin_dir / 'docker'
    script.write_text(
        '#!/bin/sh\n'
        f'exec "{sys.executable}" "{ROOT / "tests/fake_docker.py"}" "$@"\n',
        encoding='utf-8',
    )
    script.chmod(0o755)
    return {
        'PATH': f'{bin_dir}{os.pathsep}{os.environ.get("PATH", "")}',
        'FAKE_DOCKER_ROOT': str(dossier / 'docker'),
        'DOCKER_HOST': 'unix:///faux.sock',
    }


def appel(ident: str, nom: str, **args: Any) -> ToolCall:
    return ToolCall(ident, nom, json.dumps(args))


class FauxModele:
    """Écrit un programme, le lance, le modifie, le relit, puis répond."""

    def __init__(self) -> None:
        self.messages: list[list[dict[str, Any]]] = []

    def __call__(self, _key, _model, messages, tools=None, **_kw):
        self.messages.append([dict(m) for m in messages])
        tour = len(self.messages)
        if tour == 1:
            calls = (
                appel(
                    'a',
                    'chantier_fichiers',
                    command='create',
                    path='app/hello.py',
                    file_text='print("bonjour")\n',
                ),
                appel(
                    'b', 'chantier_commande', command='python3 app/hello.py'
                ),
            )
            return ChatResult('', 10, 10, 'faux', 1, tool_calls=calls)
        if tour == 2:
            calls = (
                appel(
                    'c',
                    'chantier_fichiers',
                    command='str_replace',
                    path='app/hello.py',
                    old_str='bonjour',
                    new_str='bonsoir',
                ),
                appel(
                    'd',
                    'chantier_fichiers',
                    command='view',
                    path='app/hello.py',
                ),
            )
            return ChatResult('', 10, 10, 'faux', 1, tool_calls=calls)
        reponse = {
            'marche': 'oui',
            'compte_rendu': 'Le programme dit bonsoir.',
        }
        return ChatResult(json.dumps(reponse), 10, 10, 'faux', 1)


class ChantierTests(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        env = {
            'SERGE_SYSTEM_ROOT': str(self.dossier),
            **faux_docker(self.dossier),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.conn = open_db(default_canon_path())
        self.addCleanup(self.conn.close)
        poser(self.conn)
        set_heartbeat(self.conn, True)
        self.conn.commit()

    def _appels_docker(self) -> list[list[str]]:
        log = self.dossier / 'docker/calls.jsonl'
        return [json.loads(line) for line in log.read_text().splitlines()]

    def _outil(self, capacite: str, **args: Any) -> dict[str, Any]:
        return run_capability(
            self.conn, capacite, '', {**ESSAI, **args}, 'essai'
        )

    def _fichier(self, command: str, **args: Any) -> dict[str, Any]:
        return self._outil('sandbox_text_editor', command=command, **args)

    def test_essayer_le_chantier(self) -> None:
        modele = FauxModele()
        self.assertIsNotNone(
            fire_button(
                self.conn,
                'bouton_essayer_chantier',
                {'mission': 'Écris un programme qui dit bonjour.'},
            )
        )
        self.conn.commit()
        process_one(self.conn, 'works', caller=modele)
        statut, erreur = self.conn.execute(
            'SELECT status, last_error FROM tasks'
            " WHERE invocation_id='essayer_chantier'"
        ).fetchone()
        self.assertEqual((statut, erreur), ('done', ''))
        # Le programme a tourné et sa sortie est revenue au modèle.
        sorties = [
            json.loads(m['content'])
            for m in modele.messages[1]
            if m.get('role') == 'tool'
        ]
        self.assertEqual(sorties[0]['ok'], True)
        self.assertEqual(sorties[1]['exit_code'], 0)
        self.assertIn('bonjour', sorties[1]['output'])
        # Relu par l'éditeur : les lignes numérotées.
        relu = json.loads(modele.messages[2][-1]['content'])
        self.assertEqual(relu['content'], '     1→print("bonsoir")')
        self.assertEqual(relu['lignes'], '1 à 1 sur 1')
        # Le chantier d'essai, avec les chiffres de son profil.
        run = next(a for a in self._appels_docker() if a[0] == 'run')
        self.assertEqual(run[run.index('--memory') + 1], '4096m')
        self.assertEqual(run[run.index('--cpus') + 1], '2')
        # Le chantier part de l'image de l'atelier (Q144) : ses outils
        # (capturer, le guide de design) servent aux constructeurs.
        self.assertTrue(
            any(a.startswith('serge-atelier-video:') for a in run), run
        )
        # Le réseau des chantiers et du navigateur (PR 2).
        self.assertEqual(run[run.index('--network') + 1], 'serge-chantiers')
        self.assertEqual(
            tuple(
                self.conn.execute(
                    'SELECT id, status, container FROM sandboxes'
                ).fetchone()
            ),
            ('essai-chantier', 'running', 'serge-chantier-essai-chantier'),
        )
        commandes = self.conn.execute(
            "SELECT COUNT(*) FROM events WHERE type='sandbox.command'"
        ).fetchone()[0]
        self.assertEqual(commandes, 1)
        # Le compte rendu se lit sur la fiche de la tâche.
        tache = self.conn.execute(
            "SELECT id FROM tasks WHERE invocation_id='essayer_chantier'"
        ).fetchone()[0]
        fiche = fiche_tache(self.conn, tache)
        assert fiche is not None
        self.assertEqual(
            fiche['cadres'][0]['titre'], 'Ce que le modèle a rendu'
        )
        self.assertIn(
            'Le programme dit bonsoir.',
            [c['v'] for c in fiche['cadres'][0]['champs']],
        )

    def test_un_modele_ne_choisit_pas_les_secrets_du_chantier(self) -> None:
        """Les secrets d'un conteneur ne viennent que de la base : un
        modèle qui en nomme lui-même n'est pas écouté, et son outil ne lui
        propose pas ce paramètre. Vaut pour chaque outil du chantier de
        chaque invocation."""
        recus: list[dict[str, Any]] = []

        def note(_conn: Any, _tool: str, args: dict[str, Any], _inv: str):
            recus.append(args)
            return {'ok': True}

        liens = self.conn.execute(
            'SELECT it.id, it.invocation_id, it.tool_id, t.capability_id'
            ' FROM invocation_tools it JOIN tools t ON t.id=it.tool_id'
            " WHERE t.capability_id LIKE 'sandbox_%' ORDER BY it.id"
        ).fetchall()
        self.assertTrue(liens)
        for lien, invocation, outil, capacite in liens:
            schema = tool_schema(self.conn, str(outil), set())
            if schema is not None:
                montres = schema['function']['parameters']['properties']
                self.assertNotIn('env_secrets', montres, outil)
            with mock.patch.dict(RUNNERS, {str(capacite): note}):
                run_tool(
                    self.conn,
                    str(invocation),
                    int(lien),
                    str(outil),
                    {'command': 'env', 'env_secrets': 'A=stripe-live.key'},
                    {'task_id': 't1', 'venture_id': 'ven_t'},
                )
            self.assertNotEqual(
                recus[-1].get('env_secrets'), 'A=stripe-live.key', outil
            )

    def test_un_secret_de_conteneur_est_un_fichier_des_secrets(self) -> None:
        """« VARIABLE=fichier » : un fichier du dossier des secrets, jamais
        un chemin, et un nom de variable qui ne détourne pas la commande
        docker du serveur. Le refus est au journal."""
        config = self.dossier / 'config'
        (config / 'secrets').mkdir(parents=True)
        (config / 'secrets/stripe-test.key').write_text('sk_test_essai\n')
        (config / 'hors.txt').write_text('pas un secret de conteneur\n')
        instance = self.dossier / 'instance.toml'
        instance.write_text(f'[paths]\nconfig_root = "{config}"\n')
        patcher = mock.patch.dict(
            os.environ, {'SERGE_INSTANCE_FILE': str(instance)}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.assertEqual(
            secret_env('STRIPE_SECRET_KEY=stripe-test.key'),
            {'STRIPE_SECRET_KEY': 'sk_test_essai'},
        )
        for refuse in (
            'A=../hors.txt',
            'A=sous/stripe-test.key',
            'DOCKER_HOST=stripe-test.key',
            'LD_PRELOAD=stripe-test.key',
            'PATH=stripe-test.key',
            'a b=stripe-test.key',
        ):
            journal = io.StringIO()
            with redirect_stderr(journal), self.assertRaises(DockerError):
                secret_env(refuse)
            self.assertIn('secret refusé', journal.getvalue(), refuse)

    def test_un_seul_chantier_tourne(self) -> None:
        self._fichier('create', path='a.txt', file_text='A')
        autre = {'venture_id': 'ven_2', 'deliverable': 'poc'}
        self._outil('sandbox_command', command='true', **autre)
        etats = dict(
            self.conn.execute('SELECT id, status FROM sandboxes').fetchall()
        )
        self.assertEqual(
            etats, {'essai-chantier': 'stopped', 'ven_2-poc': 'running'}
        )
        # Rallumé, le chantier d'essai retrouve son fichier.
        relu = self._fichier('view', path='a.txt')
        self.assertEqual(relu['content'], '     1→A')
        self.assertIn(
            ['start', 'serge-chantier-essai-chantier'], self._appels_docker()
        )

    def test_la_base_reste_libre_pendant_une_commande(self) -> None:
        """Le 30 novembre 2026, un rendu de vidéo de cinq minutes a gardé
        la base pour lui : Mission Control restait figé et l'autre file
        échouait (« database is locked »)."""
        from serge.sandbox import chantier

        vrai_exec = chantier._exec
        libre: list[bool] = []

        def exec_surveille(name: str, argv: list[str], **options: Any) -> Any:
            if argv[:1] == ['timeout']:
                # Un autre programme veut écrire pendant la commande.
                autre = sqlite3.connect(default_canon_path(), timeout=0.2)
                try:
                    autre.execute('BEGIN IMMEDIATE')
                    autre.rollback()
                    libre.append(True)
                except sqlite3.OperationalError:
                    libre.append(False)
                finally:
                    autre.close()
            return vrai_exec(name, argv, **options)

        with mock.patch.object(chantier, '_exec', exec_surveille):
            self._outil('sandbox_command', command='true')
        self.assertEqual(libre, [True])

    def test_un_ancien_chantier_rejoint_le_reseau(self) -> None:
        """Un chantier créé sans le réseau des chantiers (avant la PR 2) y
        est branché : le navigateur doit pouvoir l'ouvrir."""
        self._outil('sandbox_command', command='true')
        etat = self.dossier / (
            'docker/containers/serge-chantier-essai-chantier/state.json'
        )
        data = json.loads(etat.read_text())
        data['networks'] = []
        etat.write_text(json.dumps(data))
        self._outil('sandbox_command', command='true')
        self.assertIn(
            [
                'network',
                'connect',
                'serge-chantiers',
                'serge-chantier-essai-chantier',
            ],
            self._appels_docker(),
        )

    def test_un_chantier_sur_une_ancienne_image_est_refait(self) -> None:
        """Une nouvelle version de l'atelier : le chantier est refait sur
        elle, et ses fichiers, sur son volume, restent."""
        self._fichier('create', path='garde.txt', file_text='gardé')
        etat = self.dossier / (
            'docker/containers/serge-chantier-essai-chantier/state.json'
        )
        data = json.loads(etat.read_text())
        data['image'] = 'serge-atelier-video:ancienne'
        etat.write_text(json.dumps(data))
        chantier._A_JOUR.clear()
        relu = self._fichier('view', path='garde.txt')
        self.assertIn('gardé', relu['content'])
        appels = self._appels_docker()
        self.assertIn(['rm', '-f', 'serge-chantier-essai-chantier'], appels)
        lances = [
            a
            for a in appels
            if a[0] == 'run' and 'serge-chantier-essai-chantier' in a
        ]
        self.assertEqual(len(lances), 2)
        nouvelle = json.loads(etat.read_text())['image']
        self.assertTrue(nouvelle.startswith('serge-atelier-video:'))
        self.assertNotEqual(nouvelle, 'serge-atelier-video:ancienne')

    def test_un_chantier_trop_gros_est_arrete(self) -> None:
        self.assertEqual(
            set_setting(self.conn, 'sandbox.chantier.disk_mb', 1024, 'test'),
            '',
        )
        with (
            mock.patch.dict(os.environ, {'FAKE_DOCKER_DU_MB': '5000'}),
            redirect_stderr(io.StringIO()) as journal,
        ):
            resultat = self._outil('sandbox_command', command='true')
        self.assertEqual(resultat['code'], 'disque_plein')
        self.assertIn('5000 Mo', resultat['detail'])
        statut, erreur = self.conn.execute(
            'SELECT status, last_error FROM sandboxes'
        ).fetchone()
        self.assertEqual(statut, 'stopped')
        self.assertIn('plus que les 1024 permis', erreur)
        self.assertIn('arrêté', journal.getvalue())

    def test_docker_qui_refuse_est_au_journal(self) -> None:
        modele = FauxModele()
        fire_button(self.conn, 'bouton_essayer_chantier', {'mission': 'x'})
        self.conn.commit()
        with (
            mock.patch.dict(os.environ, {'FAKE_DOCKER_FAIL': 'run'}),
            redirect_stderr(io.StringIO()) as journal,
        ):
            process_one(self.conn, 'works', caller=modele)
        sortie = json.loads(modele.messages[1][-1]['content'])
        self.assertEqual(sortie['code'], 'echec')
        self.assertIn('pull access denied', sortie['detail'])
        self.assertIn('bac à sable : docker run', journal.getvalue())
        self.assertIn('pull access denied', journal.getvalue())

    def test_une_modification_ambigue_ne_change_rien(self) -> None:
        self._fichier('create', path='b.txt', file_text='x x')
        for passage, code in (
            ('x', 'passage_multiple'),
            ('y', 'passage_introuvable'),
        ):
            resultat = self._fichier(
                'str_replace', path='b.txt', old_str=passage, new_str='z'
            )
            self.assertEqual(resultat['code'], code)
        self.assertEqual(
            self._fichier('view', path='b.txt')['content'], '     1→x x'
        )

    def test_l_editeur_insere_montre_et_decoupe(self) -> None:
        """L'éditeur de fichiers (Q144) : insérer après une ligne montre
        les lignes autour ; un long fichier s'arrête à la taille d'un
        résultat d'outil et dit quelle plage demander ensuite ; un dossier
        se liste sans ses dépendances ; un relecteur ne modifie rien."""
        self._fichier('create', path='c.txt', file_text='un\ndeux\n')
        insere = self._fichier(
            'insert', path='c.txt', insert_line=1, insert_text='entre'
        )
        self.assertEqual(
            insere['content'], '     1→un\n     2→entre\n     3→deux'
        )
        self.assertEqual(
            self._fichier('view', path='c.txt', view_range=[2, 2])['content'],
            '     2→entre',
        )
        self.assertEqual(
            set_setting(
                self.conn, 'llm_calls.tool_result_max_chars', 1000, 'test'
            ),
            '',
        )
        self._fichier(
            'create',
            path='long.txt',
            file_text=''.join(f'ligne {i}\n' for i in range(1, 501)),
        )
        long = self._fichier('view', path='long.txt')
        self.assertLess(len(long['content']), 1000)
        self.assertIn('view_range', long['suite'])
        self._fichier('create', path='node_modules/x/y.js', file_text='')
        liste = self._fichier('view', path='/work')['content']
        self.assertIn('c.txt', liste)
        self.assertNotIn('node_modules/x', liste)
        refus = self._fichier(
            'create', path='d.txt', file_text='non', lecture_seule='oui'
        )
        self.assertEqual(refus['code'], 'lecture_seule')


if __name__ == '__main__':
    unittest.main()
