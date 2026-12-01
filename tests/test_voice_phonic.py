#!/usr/bin/env python3
"""La voix en direct chez Phonic (décision Q125), sans réseau.

Un faux Phonic rend des messages écrits à l'avance ; le reste est réel :
le message de configuration, la traduction des messages en actions du
pont, et le choix du fournisseur dans l'ordre réglé en base.

- l'ouverture envoie le modèle, la voix, la langue, le son du téléphone
  (8 kHz) et les outils de l'agent, puis attend que Phonic accepte ;
- un refus de Phonic fait passer au fournisseur suivant (xAI) ;
- pendant l'appel : le son et le texte de Serge, ce qu'a dit la personne,
  une réplique coupée, un outil demandé puis son résultat.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.voice.phonic import PhonicCall  # noqa: E402
from serge.voice.realtime import RealtimeError  # noqa: E402
from serge.voice.s2s import open_session  # noqa: E402
from serge.voice.ws import WsClient  # noqa: E402

REGLAGES = {
    'fournisseurs': 'phonic,xai,openai',
    'modele_phonic': 'phonic-1.1',
    'voix_phonic': 'henri',
    'langue_phonic': 'fr',
    'modele_xai': 'grok-voice',
}
OUTIL = {
    'type': 'function',
    'name': 'chercher_contact',
    'description': 'Cherche un contact.',
    'parameters': {
        'type': 'object',
        'properties': {'nom': {'type': 'string'}},
    },
}


def _trame(message: dict[str, Any]) -> bytes:
    """Une trame texte du serveur (non masquée)."""
    raw = json.dumps(message).encode()
    if len(raw) < 126:
        return b'\x81' + bytes([len(raw)]) + raw
    return b'\x81\x7e' + len(raw).to_bytes(2, 'big') + raw


class FauxPhonic:
    """Une socket qui rend des trames écrites à l'avance et garde ce que
    Serge envoie (démasqué)."""

    def __init__(self, messages: list[dict[str, Any]]) -> None:
        self.entrant = [_trame(m) for m in messages]
        self.brut: list[bytes] = []
        self.closed = False

    def settimeout(self, _timeout: float) -> None:
        pass

    def sendall(self, data: bytes) -> None:
        self.brut.append(bytes(data))

    def recv(self, _size: int) -> bytes:
        if not self.entrant:
            raise TimeoutError('rien')
        return self.entrant.pop(0)

    def close(self) -> None:
        self.closed = True

    def envoyes(self) -> list[dict[str, Any]]:
        """Les messages JSON que Serge a envoyés."""
        out = []
        for raw in self.brut:
            longueur, debut = raw[1] & 0x7F, 2
            if longueur == 126:
                longueur, debut = int.from_bytes(raw[2:4], 'big'), 4
            masque, utile = raw[debut : debut + 4], raw[debut + 4 :]
            texte = bytes(b ^ masque[i % 4] for i, b in enumerate(utile))
            out.append(json.loads(texte[:longueur]))
        return out


class PhonicTests(unittest.TestCase):
    def _ouvrir(self, faux: FauxPhonic) -> PhonicCall:
        with mock.patch.object(
            WsClient, 'connect', return_value=WsClient(faux)
        ):
            return PhonicCall.dial(
                'cle',
                'phonic-1.1',
                'Tu es Serge.',
                'henri',
                'fr',
                timeout=0.5,
                tools=[OUTIL],
            )

    def test_ouverture_et_appel(self) -> None:
        faux = FauxPhonic(
            [
                {'type': 'conversation_created', 'conversation_id': 'c1'},
                {'type': 'ready_to_start_conversation'},
                {'type': 'audio_chunk ', 'audio': 'QQ==', 'text': 'Bonjour, '},
                {'type': 'audio_chunk', 'audio': 'Qg==', 'text': 'ici Serge.'},
                {'type': 'assistant_finished_speaking'},
                {
                    'type': 'input_text',
                    'text': 'Oui, bonjour.',
                    'language': 'fr',
                },
                {
                    'type': 'tool_call',
                    'tool_call_id': 't1',
                    'tool_name': 'chercher_contact',
                    'parameters': {'nom': 'Marc'},
                },
                {'type': 'audio_chunk', 'audio': 'Qw==', 'text': 'Je vous'},
                {'type': 'interrupted_response', 'text': 'Je'},
            ]
        )
        call = self._ouvrir(faux)
        config = faux.envoyes()[0]
        self.assertEqual(
            {
                k: config[k]
                for k in (
                    'type',
                    'model',
                    'voice_id',
                    'default_language',
                    'input_format',
                    'output_format',
                    'system_prompt',
                )
            },
            {
                'type': 'config',
                'model': 'phonic-1.1',
                'voice_id': 'henri',
                'default_language': 'fr',
                'input_format': 'pcm_8000',
                'output_format': 'pcm_8000',
                'system_prompt': 'Tu es Serge.',
            },
        )
        self.assertEqual(config['tools'][0]['type'], 'custom_websocket')
        fonction = config['tools'][0]['tool_schema']['function']
        self.assertEqual(
            (fonction['name'], fonction['strict']), ('chercher_contact', True)
        )
        self.assertEqual(call.pcm_rate, 8000)
        actions = []
        for _ in range(7):
            actions += call.poll()
        self.assertEqual(
            actions,
            [
                # Le texte arrive au fil du son : le pont garde ce que
                # Serge disait si la ligne est coupée au milieu.
                ('transcript_delta', 'Bonjour, '),
                ('audio', 'QQ=='),
                ('transcript_delta', 'ici Serge.'),
                ('audio', 'Qg=='),
                ('transcript', 'Bonjour, ici Serge.'),
                ('done', {}),
                ('heard', 'Oui, bonjour.'),
                (
                    'tool',
                    {
                        'call_id': 't1',
                        'name': 'chercher_contact',
                        'arguments': '{"nom": "Marc"}',
                    },
                ),
                ('transcript_delta', 'Je vous'),
                ('audio', 'Qw=='),
                ('transcript', 'Je'),
                ('done', {}),
            ],
        )
        call.inject_text('Dis bonjour.')
        call.send_audio('AAAA')
        call.commit_turn()
        call.send_tool_output('t1', '{"trouve": true}')
        self.assertEqual(
            faux.envoyes()[1:],
            [
                {'type': 'generate_reply', 'system_message': 'Dis bonjour.'},
                {'type': 'audio_chunk', 'audio': 'AAAA'},
                {
                    'type': 'tool_call_output',
                    'tool_call_id': 't1',
                    'output': {'trouve': True},
                },
            ],
        )
        call.close()
        self.assertTrue(faux.closed)

    def test_un_refus_de_phonic_passe_au_suivant(self) -> None:
        refus = FauxPhonic(
            [
                {
                    'type': 'error',
                    'error': {
                        'code': 'bad_config',
                        'message': 'voix inconnue',
                    },
                }
            ]
        )
        with mock.patch.object(
            WsClient, 'connect', return_value=WsClient(refus)
        ):
            with self.assertRaisesRegex(
                RealtimeError, '^PROVIDER: phonic bad_config voix inconnue'
            ):
                PhonicCall.dial('cle', 'phonic-1.1', 'i', timeout=0.5)
        self.assertTrue(refus.closed)
        xai = object()
        with (
            mock.patch.object(
                WsClient,
                'connect',
                return_value=WsClient(
                    FauxPhonic([{'type': 'error', 'error': {'code': 'x'}}])
                ),
            ),
            mock.patch(
                'serge.voice.s2s.RealtimeCall.dial', return_value=xai
            ) as dial,
        ):
            session = open_session(
                {'phonic': 'pk', 'xai': 'xk'}, 'i', cfg=REGLAGES
            )
        self.assertIs(session, xai)
        self.assertEqual(dial.call_args[0][:3], ('xai', 'xk', 'grok-voice'))

    def test_sans_cle_phonic_est_passe(self) -> None:
        with mock.patch(
            'serge.voice.s2s.RealtimeCall.dial', return_value='xai'
        ) as dial:
            self.assertEqual(
                open_session({'phonic': '', 'xai': 'xk'}, cfg=REGLAGES), 'xai'
            )
        self.assertEqual(dial.call_args[0][0], 'xai')


if __name__ == '__main__':
    unittest.main()
