#!/usr/bin/env python3
"""Appeler les modèles d'Anthropic directement (décision Q97).

Anthropic est un faux client, qui répond des messages écrits à l'avance ;
la file, l'interpréteur, la policy et la base sont réels.

Scénarios :
- le réglage à « oui » : une tâche dont le modèle est ``anthropic/…`` part
  chez Anthropic, avec la clé de l'instance ; ses outils, ses résultats,
  le cache et la réflexion coupée sont au format d'Anthropic ; le coût est
  calculé avec les prix du catalogue ;
- le réglage à « non » (au départ) : tout passe par OpenRouter ;
- plus de crédit chez Anthropic : la tâche attend, un ticket le dit ;
- la traduction de l'historique : captures, résultats d'outils, messages
  réunis (logique piégeuse, testée seule) ;
- l'historique ne s'écrit qu'à la fin (Q144) : la réponse d'Anthropic,
  réflexion comprise, repart telle quelle ; une invocation avec un effort
  fait réfléchir Sonnet, et Anthropic vide lui-même les vieux résultats
  d'outils ;
- l'éditeur de fichiers part sous le type qu'Anthropic connaît, et son nom
  revient au nôtre.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import anthropic
import httpx2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.llm import anthropic_direct, anthropic_format  # noqa: E402
from serge.llm.client import chat as openrouter_chat  # noqa: E402
from serge.pipeline_seed import seed_pipeline  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402

MAINTENANT = '2026-11-16T15:00:00+00:00'
PRIX = {
    'prompt_usd': 2.0,
    'completion_usd': 10.0,
    'cache_read_usd': 0.1,
    'cache_write_usd': 2.5,
}


class _Final:
    def __init__(self, message: dict[str, Any]) -> None:
        self.message = message

    def __enter__(self) -> _Final:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def get_final_message(self) -> _Final:
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.message


class FakeAnthropic:
    """Le client d'Anthropic : note chaque requête, rend la réponse
    suivante (ou lève l'erreur suivante)."""

    instances: list[FakeAnthropic] = []
    replies: list[Any] = []

    def __init__(self, *, api_key: str, timeout: float) -> None:
        self.api_key = api_key
        self.requests: list[dict[str, Any]] = []
        self.beta = self
        self.messages = self
        FakeAnthropic.instances.append(self)

    def stream(self, **params: Any) -> _Final:
        self.requests.append(json.loads(json.dumps(params)))
        reply = FakeAnthropic.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return _Final(reply)


def _message(content: list[dict[str, Any]], **usage: int) -> dict[str, Any]:
    return {
        'model': 'claude-sonnet-5-5',
        'stop_reason': 'tool_use'
        if content[-1]['type'] == 'tool_use'
        else 'end_turn',
        'content': content,
        'usage': {
            'input_tokens': usage.get('fresh', 100),
            'cache_read_input_tokens': usage.get('read', 0),
            'cache_creation_input_tokens': usage.get('written', 0),
            'output_tokens': usage.get('out', 10),
        },
    }


class DirectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        seed_pipeline(
            self.conn,
            {
                'schema_version': 1,
                'invocations': [
                    {'id': 'redacteur', 'type': 'llm', 'prompt': 'Écris.'}
                ],
            },
        )
        self.conn.execute('UPDATE triggers SET enabled=0')
        self.conn.execute(
            "UPDATE llm_models SET model='anthropic/claude-sonnet-5.5'"
        )
        set_heartbeat(self.conn, True)
        self.conn.commit()
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.root = Path(dossier.name)
        (self.root / 'secrets').mkdir()
        (self.root / 'secrets/anthropic-api-key').write_text('cle-de-test\n')
        FakeAnthropic.instances, FakeAnthropic.replies = [], []
        for patch in (
            mock.patch.object(anthropic, 'Anthropic', FakeAnthropic),
            mock.patch.object(
                anthropic_direct, '_catalog_prices', lambda _m: dict(PRIX)
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def _tache(self, cle: str = 'a') -> str:
        task_id = str(enqueue_task(self.conn, 'redacteur', {'cle': cle}))
        self.conn.commit()
        return task_id

    def _direct(self, valeur: str) -> None:
        self.assertEqual(
            set_setting(self.conn, 'llm_calls.anthropic_direct', valeur, 't'),
            '',
        )
        self.conn.commit()

    def test_oui_la_tache_part_chez_anthropic(self) -> None:
        self._direct('oui')
        task_id = self._tache()
        outil = {
            'type': 'tool_use',
            'id': 'toolu_1',
            'name': 'lire_historique',
            'input': {'table': 'x'},
        }
        FakeAnthropic.replies = [
            _message(
                [{'type': 'thinking', 'thinking': 'je lis'}, outil],
                fresh=1000,
                written=0,
            ),
            _message(
                [{'type': 'text', 'text': '{"text": "fini"}'}],
                fresh=50,
                read=1000,
                written=200,
                out=20,
            ),
        ]
        process_one(
            self.conn, 'works', now=MAINTENANT, caller=None, root=self.root
        )
        statut = self.conn.execute(
            'SELECT status FROM tasks WHERE id=?', (task_id,)
        ).fetchone()[0]
        self.assertEqual(statut, 'done')
        self.assertEqual(
            {c.api_key for c in FakeAnthropic.instances}, {'cle-de-test'}
        )
        premier, second = [
            r for c in FakeAnthropic.instances for r in c.requests
        ]
        self.assertEqual(premier['model'], 'claude-sonnet-5-5')
        self.assertEqual(premier['thinking'], {'type': 'between_tools'})
        self.assertEqual(premier['fallbacks'], 'default')
        self.assertNotIn(
            'workspace_id', premier, 'une clé liée à un workspace'
        )
        self.assertIn('Écris.', premier['system'])
        self.assertEqual(premier['messages'][0]['role'], 'user')
        self.assertNotIn('cache_control', premier, 'pas encore d’outil')
        self.assertTrue(
            all('input_schema' in outil for outil in premier['tools'])
        )
        # Anthropic vide lui-même les vieux résultats d'outils et résume un
        # trop long historique, aux tailles de la Policy.
        vider, resumer = premier['context_management']['edits']
        self.assertEqual(vider['type'], 'clear_tool_uses_20250919')
        self.assertEqual(
            vider['trigger'], {'type': 'input_tokens', 'value': 100000}
        )
        self.assertEqual(vider['keep'], {'type': 'tool_uses', 'value': 5})
        self.assertEqual(resumer['type'], 'compact_20260112')
        self.assertIn('context-management-2025-06-27', premier['betas'])
        self.assertIn('compact-2026-01-12', premier['betas'])
        # Le second appel renvoie la réponse d'Anthropic telle quelle,
        # réflexion comprise, puis le résultat, et demande le cache.
        self.assertEqual(second['cache_control'], {'type': 'ephemeral'})
        modele, resultat = second['messages'][1], second['messages'][2]
        self.assertEqual(modele['role'], 'assistant')
        self.assertEqual(
            modele['content'],
            [{'type': 'thinking', 'thinking': 'je lis'}, outil],
        )
        self.assertEqual(resultat['content'][0]['type'], 'tool_result')
        self.assertEqual(resultat['content'][0]['tool_use_id'], 'toolu_1')
        usages = self.conn.execute(
            'SELECT tokens_in, cached_tokens, cache_write_tokens, cost_usd,'
            ' provider, model FROM llm_usage ORDER BY rowid'
        ).fetchall()
        dernier = usages[-1]
        self.assertEqual(dernier[:3], (1250, 1000, 200))
        # 50 × 2 + 1000 × 0,1 + 200 × 2,5 + 20 × 10, par million.
        self.assertAlmostEqual(dernier[3], 900 / 1_000_000)
        self.assertEqual(dernier[4], 'Anthropic (direct)')
        self.assertEqual(dernier[5], 'anthropic/claude-sonnet-5.5')

    def test_avec_un_effort_sonnet_reflechit_et_rien_ne_change(self) -> None:
        """Une invocation réglée à « moyenne » : Sonnet réfléchit avant
        chaque outil ; chaque appel renvoie tout l'historique d'avant, mot
        pour mot (sinon Anthropic jette la réflexion)."""
        self._direct('oui')
        self.conn.execute(
            "UPDATE invocations SET effort='medium' WHERE id='redacteur'"
        )
        self.conn.commit()
        self._tache()
        signe = {'type': 'thinking', 'thinking': '', 'signature': 'sig-1'}
        outil = {
            'type': 'tool_use',
            'id': 'toolu_1',
            'name': 'lire_historique',
            'input': {'table': 'x'},
        }
        FakeAnthropic.replies = [
            _message([signe, {'type': 'text', 'text': 'Je lis.'}, outil]),
            _message([{'type': 'text', 'text': '{"text": "fini"}'}]),
        ]
        process_one(
            self.conn, 'works', now=MAINTENANT, caller=None, root=self.root
        )
        premier, second = [
            r for c in FakeAnthropic.instances for r in c.requests
        ]
        self.assertEqual(
            premier['thinking'],
            {
                'type': 'adaptive',
                'block_binding': {'prefix_mismatch_behavior': 'drop_block'},
            },
        )
        self.assertEqual(premier['output_config'], {'effort': 'medium'})
        self.assertIn('thinking-binding-controls-2026-08-01', premier['betas'])
        self.assertEqual(
            second['messages'][: len(premier['messages'])], premier['messages']
        )
        self.assertEqual(
            second['messages'][1]['content'],
            [signe, {'type': 'text', 'text': 'Je lis.'}, outil],
        )

    def test_une_cle_de_tout_le_compte_dit_son_workspace(self) -> None:
        """La clé d'un abonnement vaut pour tous les workspaces : sans
        l'identifiant de l'un d'eux, Anthropic refuse chaque appel, et
        l'erreur dit quel réglage remplir (16 novembre 2026)."""
        self._direct('oui')
        requete = httpx2.Request('POST', 'https://api.anthropic.com/v1')
        refus = anthropic.BadRequestError(
            'This API key is not scoped to a workspace, so this request must'
            ' include the anthropic-workspace-id header',
            response=httpx2.Response(400, request=requete),
            body=None,
        )
        FakeAnthropic.replies = [refus]
        task_id = self._tache()
        process_one(
            self.conn, 'works', now=MAINTENANT, caller=None, root=self.root
        )
        raison = self.conn.execute(
            'SELECT last_error FROM tasks WHERE id=?', (task_id,)
        ).fetchone()[0]
        self.assertIn('identifiant du workspace', raison)

        self.assertEqual(
            set_setting(
                self.conn, 'llm_calls.anthropic_workspace', 'wrkspc_01A', 't'
            ),
            '',
        )
        self.conn.commit()
        FakeAnthropic.instances = []
        FakeAnthropic.replies = [
            _message([{'type': 'text', 'text': '{"text": "fini"}'}])
        ]
        self._tache('b')
        process_one(
            self.conn, 'works', now=MAINTENANT, caller=None, root=self.root
        )
        (requete_partie,) = [
            r for c in FakeAnthropic.instances for r in c.requests
        ]
        self.assertEqual(requete_partie['workspace_id'], 'wrkspc_01A')

    def test_non_tout_passe_par_openrouter(self) -> None:
        appel, cle = anthropic_direct.caller_for(
            self.conn, 'anthropic/claude-sonnet-5.5', self.root
        )
        self.assertIs(appel, openrouter_chat)
        self._direct('oui')
        appel, _cle = anthropic_direct.caller_for(
            self.conn, 'deepseek/deepseek-v4', self.root
        )
        self.assertIs(appel, openrouter_chat, 'un modèle d’un autre')

    def test_sans_credit_la_tache_attend_et_le_dit(self) -> None:
        self._direct('oui')
        task_id = self._tache()
        requete = httpx2.Request('POST', 'https://api.anthropic.com/v1')
        FakeAnthropic.replies = [
            anthropic.BadRequestError(
                'Your credit balance is too low to access the Anthropic API.',
                response=httpx2.Response(400, request=requete),
                body=None,
            )
        ]
        process_one(
            self.conn, 'works', now=MAINTENANT, caller=None, root=self.root
        )
        statut = self.conn.execute(
            'SELECT status FROM tasks WHERE id=?', (task_id,)
        ).fetchone()[0]
        self.assertEqual(statut, 'ready')
        titres = [
            r[0]
            for r in self.conn.execute(
                "SELECT title FROM tickets WHERE type='FYI'"
            )
        ]
        self.assertEqual(titres, ['Anthropic n’a plus de crédit'])

    def test_sans_cle_l_appel_echoue_et_le_dit(self) -> None:
        with self.assertRaisesRegex(Exception, 'AUTH: pas de clé Anthropic'):
            anthropic_direct.chat('', 'anthropic/claude-haiku-5.5', [])


class TraductionTests(unittest.TestCase):
    def test_un_tour_d_outils_avec_une_capture(self) -> None:
        historique = [
            {'role': 'system', 'content': 'Tu es Serge.'},
            {'role': 'user', 'content': 'Paie.'},
            {
                'role': 'assistant',
                'content': None,
                'tool_calls': [
                    {
                        'id': 'a',
                        'type': 'function',
                        'function': {
                            'name': 'navigateur_agir',
                            'arguments': '{"action": "capture"}',
                        },
                    },
                    {
                        'id': 'b',
                        'type': 'function',
                        'function': {'name': 'x', 'arguments': '{coupé'},
                    },
                ],
            },
            {'role': 'tool', 'tool_call_id': 'a', 'content': '{"ok": true}'},
            {'role': 'tool', 'tool_call_id': 'b', 'content': '{"ok": false}'},
            {
                'role': 'user',
                'content': [
                    {'type': 'text', 'text': 'Voici la capture.'},
                    {
                        'type': 'image_url',
                        'image_url': {'url': 'data:image/png;base64,QUJD'},
                    },
                ],
            },
        ]
        system, messages = anthropic_format.translate(historique)
        self.assertEqual(system, 'Tu es Serge.')
        self.assertEqual(
            [m['role'] for m in messages], ['user', 'assistant', 'user']
        )
        appels = messages[1]['content']
        self.assertEqual(appels[0]['input'], {'action': 'capture'})
        self.assertEqual(appels[1]['input'], {}, 'paramètres illisibles')
        dernier = messages[2]['content']
        self.assertEqual(
            [b['type'] for b in dernier],
            ['tool_result', 'tool_result', 'text', 'image'],
        )
        self.assertEqual(
            dernier[3]['source'],
            {'type': 'base64', 'media_type': 'image/png', 'data': 'QUJD'},
        )

    def test_une_capture_reste_dans_le_resultat_de_son_outil(self) -> None:
        """Chez Anthropic, une capture va dans le résultat de l'outil qui
        l'a prise : rien ne s'ajoute après, l'historique ne bouge pas."""
        historique = [
            {'role': 'user', 'content': 'Regarde.'},
            {
                'role': 'assistant',
                'content': None,
                'tool_calls': [
                    {
                        'id': 'a',
                        'type': 'function',
                        'function': {
                            'name': 'chantier_image',
                            'arguments': '{}',
                        },
                    }
                ],
            },
            {
                'role': 'tool',
                'tool_call_id': 'a',
                'content': '{"ok": true}',
                'images': ['data:image/png;base64,QUJD'],
            },
        ]
        _system, messages = anthropic_format.translate(historique)
        (resultat,) = messages[2]['content']
        self.assertEqual(resultat['type'], 'tool_result')
        self.assertEqual(
            [b['type'] for b in resultat['content']], ['text', 'image']
        )

    def test_l_editeur_part_sous_le_type_d_anthropic(self) -> None:
        schema = {
            'type': 'function',
            'function': {'name': 'chantier_fichiers', 'parameters': {}},
            'anthropic': 'text_editor_20250728',
        }
        self.assertEqual(
            anthropic_format.tool(schema),
            {
                'type': 'text_editor_20250728',
                'name': 'str_replace_based_edit_tool',
            },
        )
        historique = [
            {'role': 'user', 'content': 'Lis.'},
            {
                'role': 'assistant',
                'content': None,
                'tool_calls': [
                    {
                        'id': 'a',
                        'type': 'function',
                        'function': {
                            'name': 'chantier_fichiers',
                            'arguments': '{"command": "view", "path": "/work"}',
                        },
                    }
                ],
            },
        ]
        _system, messages = anthropic_format.translate(
            historique, {'chantier_fichiers': 'str_replace_based_edit_tool'}
        )
        self.assertEqual(
            messages[1]['content'][0]['name'], 'str_replace_based_edit_tool'
        )
        reponse = _message(
            [
                {
                    'type': 'tool_use',
                    'id': 't',
                    'name': 'str_replace_based_edit_tool',
                    'input': {'command': 'view', 'path': '/work'},
                }
            ]
        )
        resultat = anthropic_direct._result(
            reponse,
            'anthropic/claude-opus-5.5',
            10,
            lambda _m: dict(PRIX),
            {'str_replace_based_edit_tool': 'chantier_fichiers'},
        )
        self.assertEqual(resultat.tool_calls[0].name, 'chantier_fichiers')

    def test_le_nom_et_la_reflexion_de_chaque_modele(self) -> None:
        relie = {
            'type': 'adaptive',
            'block_binding': {'prefix_mismatch_behavior': 'drop_block'},
        }
        for modele, effort, nom, reflexion in (
            (
                'anthropic/claude-sonnet-5.5',
                '',
                'claude-sonnet-5-5',
                {'type': 'between_tools'},
            ),
            (
                'anthropic/claude-sonnet-5.5',
                'high',
                'claude-sonnet-5-5',
                relie,
            ),
            (
                'anthropic/claude-haiku-5.5',
                '',
                'claude-haiku-5-5',
                {'type': 'disabled'},
            ),
            ('anthropic/claude-opus-5.5', '', 'claude-opus-5-5', relie),
        ):
            requete = anthropic_format.request(
                modele, '', [], None, None, effort
            )
            self.assertEqual(requete['model'], nom)
            self.assertEqual(requete.get('thinking'), reflexion)
            self.assertEqual(
                requete.get('output_config'),
                {'effort': effort} if effort else None,
            )
            self.assertEqual(
                'fallbacks' in requete, not nom.startswith('claude-haiku')
            )


if __name__ == '__main__':
    unittest.main()
