#!/usr/bin/env python3
"""La voix en direct chez Phonic (décision Q125).

Phonic parle par WebSocket (``wss://api.phonic.ai/v1/sts/ws``, clé en
``Bearer``), avec ses propres messages : ce module les traduit dans les
actions que le pont lit déjà (``serge/voice/s2s.py``), comme
``RealtimeCall`` le fait pour xAI et OpenAI. Exemple : un ``input_text``
de Phonic (ce qu'a dit la personne) devient ``('heard', texte)``.

- La session s'ouvre par un message ``config`` : le modèle (``phonic-1.1``),
  la voix (``henri``), la langue (``fr``), le prompt et les outils de
  l'agent, tous des réglages de l'agent vocal en base. Le son est celui du
  téléphone, PCM 16 bits à 8 kHz (``pcm_8000``) dans les deux sens : rien
  n'est rééchantillonné. L'ouverture attend que Phonic accepte la
  configuration (``ready_to_start_conversation``) : un refus fait passer au
  fournisseur suivant.
- Phonic détecte lui-même la fin d'un tour de parole : ``commit_turn`` ne
  fait rien.
- Une consigne (le début de l'appel) part en ``generate_reply`` ; le
  résultat d'un outil en ``tool_call_output``.

Toute erreur de Phonic est une ``RealtimeError`` : le pont passe au
fournisseur suivant, puis au secours tour par tour.
"""

from __future__ import annotations

import json
import time
from typing import Any

from serge.voice.realtime import RealtimeError
from serge.voice.ws import WsClient, WsError, WsTimeout

URL = 'wss://api.phonic.ai/v1/sts/ws'
# Le son du téléphone, sans conversion (Phonic accepte pcm_8000).
RATE = 8000
FORMAT = 'pcm_8000'


def build_config(
    model: str,
    prompt: str,
    voice: str = '',
    language: str = '',
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Le message ``config`` qui ouvre la session.

    Les outils de l'agent (``{type, name, description, parameters}``)
    deviennent des outils exécutés par Serge (``custom_websocket``) : Phonic
    demande l'appel (``tool_call``), Serge rend le résultat. Phonic refuse
    un outil sans ``strict`` (« tools.0 : Invalid input », essai du 28
    novembre 2026).
    """
    config: dict[str, Any] = {
        'type': 'config',
        'model': model,
        'system_prompt': prompt,
        'input_format': FORMAT,
        'output_format': FORMAT,
    }
    if voice:
        config['voice_id'] = voice
    if language:
        config['default_language'] = language
    if tools:
        config['tools'] = [
            {
                'type': 'custom_websocket',
                'tool_schema': {
                    'type': 'function',
                    'function': {
                        'name': str(tool.get('name') or ''),
                        'description': str(tool.get('description') or ''),
                        'parameters': tool.get('parameters')
                        or {'type': 'object', 'properties': {}},
                        'strict': True,
                    },
                },
            }
            for tool in tools
        ]
    return config


def route_event(event: dict[str, Any], state: dict[str, Any]) -> list[Any]:
    """Un message de Phonic → les actions du pont.

    ``state['said']`` garde le texte de la réplique en cours : Phonic le
    donne morceau par morceau avec le son, le pont l'écrit au fil d'un coup.
    """
    # La spécification de Phonic écrit « audio_chunk » avec une espace.
    kind = str(event.get('type') or '').strip()
    if kind == 'ready_to_start_conversation':
        return [('ready', True)]
    if kind == 'audio_chunk':
        text = str(event.get('text') or '')
        state['said'] = str(state.get('said') or '') + text
        audio = str(event.get('audio') or '')
        # Le texte au fil du son : le pont garde ce que Serge disait quand
        # la ligne est coupée au milieu d'une phrase.
        return [
            *([('transcript_delta', text)] if text else []),
            *([('audio', audio)] if audio else []),
        ]
    if kind in ('assistant_finished_speaking', 'interrupted_response'):
        # Coupé par la personne : seul ce qui a été dit compte.
        said = str(
            event.get('text')
            if kind == 'interrupted_response'
            else state.get('said') or ''
        ).strip()
        state['said'] = ''
        return [('transcript', said), ('done', {})]
    if kind == 'input_text':
        return [('heard', str(event.get('text') or ''))]
    if kind == 'tool_call':
        return [
            (
                'tool',
                {
                    'call_id': str(event.get('tool_call_id') or ''),
                    'name': str(event.get('tool_name') or ''),
                    'arguments': json.dumps(
                        event.get('parameters') or {}, ensure_ascii=False
                    ),
                },
            )
        ]
    if kind == 'error':
        detail = event.get('error') or {}
        if isinstance(detail, dict):
            return [
                (
                    'error',
                    f'{detail.get("code") or ""} {detail.get("message") or ""}'.strip(),
                )
            ]
        return [('error', str(detail))]
    return []


class PhonicCall:
    """Une session Phonic, avec les mêmes fonctions que ``RealtimeCall``."""

    provider = 'phonic'
    pcm_rate = RATE
    # Phonic veut le micro en continu : il détecte lui-même les tours et
    # coupe sa réplique quand la personne parle. Il envoie aussi du son sans
    # arrêt (silences compris) : le pont ne doit pas attendre que ce son soit
    # joué pour ouvrir le micro, sinon il ne s'ouvre jamais (appel du 28
    # novembre 2026 : « audio 1430 mic 0 », Serge n'entendait rien).
    full_duplex = True

    def __init__(self, ws: WsClient) -> None:
        self.ws = ws
        self.state: dict[str, Any] = {}

    @classmethod
    def dial(
        cls,
        api_key: str,
        model: str,
        prompt: str,
        voice: str = '',
        language: str = '',
        timeout: float = 8.0,
        tools: list[dict[str, Any]] | None = None,
    ) -> PhonicCall:
        """Ouvre la session et attend que Phonic accepte la configuration.

        Raises:
            RealtimeError: Clé absente, réseau, configuration refusée, ou
                pas de réponse dans le délai.
        """
        if not api_key:
            raise RealtimeError('PROVIDER: clé manquante')
        try:
            ws = WsClient.connect(
                URL, {'Authorization': f'Bearer {api_key}'}, timeout
            )
        except WsError as exc:
            raise RealtimeError(f'WS: {exc}') from exc
        call = cls(ws)
        call._send(build_config(model, prompt, voice, language, tools))
        fin = time.monotonic() + timeout
        while time.monotonic() < fin:
            try:
                actions = call.poll()
            except RealtimeError as exc:
                if 'time' in str(exc).lower():
                    continue
                call.close()
                raise
            if ('ready', True) in actions:
                return call
        call.close()
        raise RealtimeError('PROVIDER: phonic, configuration sans réponse')

    def _send(self, message: dict[str, Any]) -> None:
        try:
            self.ws.send_text(json.dumps(message, ensure_ascii=False))
        except WsError as exc:
            raise RealtimeError(f'WS: {message["type"]} ({exc})') from exc

    def send_audio(self, audio_b64: str) -> None:
        """Envoie un morceau du micro (au plus 40 ms, ce que donne Asterisk)."""
        self._send({'type': 'audio_chunk', 'audio': audio_b64})

    def commit_turn(self) -> None:
        """Rien : Phonic détecte lui-même la fin d'un tour de parole."""

    def inject_text(self, text: str) -> None:
        """Une consigne (le début de l'appel) : Phonic répond en la suivant."""
        self._send({'type': 'generate_reply', 'system_message': text})

    def send_tool_output(self, call_id: str, output: str) -> None:
        """Le résultat d'un outil : Phonic enchaîne seul."""
        try:
            valeur: Any = json.loads(output)
        except ValueError:
            valeur = output
        self._send(
            {
                'type': 'tool_call_output',
                'tool_call_id': call_id,
                'output': valeur,
            }
        )

    def poll(self) -> list[tuple[str, Any]]:
        """Lit les messages de Phonic et rend les actions du pont.

        Raises:
            RealtimeError: Socket rompue, ou erreur de Phonic.
        """
        try:
            frames = self.ws.recv()
        except WsTimeout as exc:
            raise RealtimeError(f'WS: poll timeout ({exc})') from exc
        except WsError as exc:
            raise RealtimeError(f'WS: poll ({exc})') from exc
        actions: list[tuple[str, Any]] = []
        for opcode, payload in frames:
            if opcode != 0x1:
                continue
            try:
                event = json.loads(payload.decode('utf-8'))
            except (ValueError, UnicodeDecodeError) as exc:
                raise RealtimeError(f'PROTO: JSON ({exc})') from exc
            if not isinstance(event, dict):
                raise RealtimeError('PROTO: événement non-objet')
            for action in route_event(event, self.state):
                if action[0] == 'error':
                    raise RealtimeError(f'PROVIDER: phonic {action[1]}')
                actions.append(action)
        return actions

    def close(self) -> None:
        """Ferme la session (au mieux)."""
        self.ws.close()
