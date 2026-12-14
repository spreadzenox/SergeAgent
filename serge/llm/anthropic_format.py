#!/usr/bin/env python3
"""La requête envoyée à Anthropic : l'historique traduit, les outils, la
réflexion, et ce qu'Anthropic fait d'un long historique.

L'interpréteur garde son historique au format d'OpenRouter ; il est
traduit ici à chaque appel (``anthropic_direct.py`` l'envoie). Exemple :
un résultat d'outil (``role: tool``) devient un bloc ``tool_result`` dans
un message de l'utilisateur, et une réponse d'Anthropic repart telle qu'il
l'a rendue, réflexion comprise.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

# Une réponse peut écrire un fichier entier dans un appel d'outil : la
# réponse arrive en flux, sans limite de durée de l'appel entier.
MAX_TOKENS = 64000
# Un autre modèle d'Anthropic reprend la demande si le modèle la refuse
# (classifieurs de sécurité) ; Haiku n'en a pas.
FALLBACK_BETA = 'server-side-fallback-2026-07-01'
# Une réflexion qui ne vaut plus (l'historique a changé) est retirée au lieu
# de faire échouer l'appel ; retirer les vieux résultats d'outils et résumer
# l'historique.
BINDING_BETA = 'thinking-binding-controls-2026-08-01'
CLEARING_BETA = 'context-management-2025-06-27'
COMPACT_BETA = 'compact-2026-01-12'
# La compaction d'Anthropic ne se déclenche pas sous 50 000 jetons.
COMPACT_MIN = 50000
# Les outils qu'Anthropic connaît : un outil de Serge qui en a le schéma est
# envoyé sous son type, et le modèle l'appelle par son nom à lui.
NATIFS = {'text_editor_20250728': 'str_replace_based_edit_tool'}
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
_AVEC_RELAIS = (
    'claude-sonnet-5-5',
    'claude-opus-5',
    'claude-fable',
    'claude-mythos',
)


def anthropic_model(model: str) -> str:
    """Le nom chez Anthropic : ``anthropic/claude-haiku-5.5`` →
    ``claude-haiku-5-5``."""
    return model.lstrip('~').removeprefix('anthropic/').replace('.', '-')


def translate(
    history: list[dict[str, Any]], noms: Mapping[str, str] | None = None
) -> tuple[str, list[dict[str, Any]]]:
    """L'historique d'OpenRouter au format d'Anthropic : le prompt système
    à part, et des messages qui alternent l'utilisateur et le modèle (deux
    messages de suite du même côté sont réunis).

    Une réponse venue d'Anthropic repart telle qu'il l'a rendue (clé
    ``blocks`` : sa réflexion, son texte, ses appels d'outils). Une image
    rendue par un outil (clé ``images`` du résultat) va dans son résultat :
    elle en sort avec lui quand Anthropic retire les vieux résultats.
    ``noms`` : le nom, chez Anthropic, d'un outil qu'il connaît
    (l'éditeur de fichiers d'un chantier → ``str_replace_based_edit_tool``).
    """
    noms = noms or {}
    system: list[str] = []
    out: list[dict[str, Any]] = []
    for message in history:
        role = message.get('role')
        if role == 'system':
            system.append(str(message.get('content') or ''))
            continue
        if role == 'tool':
            role = 'user'
            texte = str(message.get('content') or '')
            images = [image(str(u)) for u in message.get('images') or []]
            blocks = [
                {
                    'type': 'tool_result',
                    'tool_use_id': str(message.get('tool_call_id') or ''),
                    'content': [{'type': 'text', 'text': texte}, *images]
                    if images
                    else texte,
                }
            ]
        elif role == 'assistant' and message.get('blocks'):
            blocks = [dict(b) for b in message['blocks']]
        elif role == 'assistant':
            blocks = _blocks(message.get('content'))
            blocks += [
                {
                    'type': 'tool_use',
                    'id': str(call.get('id') or ''),
                    'name': noms.get(name, name),
                    'input': _input(
                        (call.get('function') or {}).get('arguments')
                    ),
                }
                for call in message.get('tool_calls') or []
                if (name := str((call.get('function') or {}).get('name')))
            ]
        else:
            role = 'user'
            blocks = _blocks(message.get('content'))
        if not blocks:
            continue
        if out and out[-1]['role'] == role:
            out[-1]['content'].extend(blocks)
        else:
            out.append({'role': role, 'content': blocks})
    return '\n\n'.join(s for s in system if s), out


def _blocks(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}] if content.strip() else []
    blocks: list[dict[str, Any]] = []
    for part in content or []:
        if not isinstance(part, dict):
            continue
        if part.get('type') == 'text' and str(part.get('text') or '').strip():
            blocks.append({'type': 'text', 'text': str(part['text'])})
        elif part.get('type') == 'image_url':
            url = str((part.get('image_url') or {}).get('url') or '')
            if url:
                blocks.append(image(url))
    return blocks


def image(url: str) -> dict[str, Any]:
    """Une capture ``data:image/png;base64,…`` ou une adresse d'image."""
    if url.startswith('data:') and ';base64,' in url:
        media, data = url[len('data:') :].split(';base64,', 1)
        source = {'type': 'base64', 'media_type': media, 'data': data}
    else:
        source = {'type': 'url', 'url': url}
    return {'type': 'image', 'source': source}


def _input(raw: Any) -> dict[str, Any]:
    """Les paramètres d'un appel d'outil ; ``{}`` s'ils sont illisibles
    (l'outil a alors répondu « arguments illisibles »)."""
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(str(raw or '{}'))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def request(
    model: str,
    system: str,
    history: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    tool_choice: str | dict[str, Any] | None,
    effort: str = '',
    context: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    name = anthropic_model(model)
    params: dict[str, Any] = {
        'model': name,
        'max_tokens': MAX_TOKENS,
        'messages': history,
    }
    betas: list[str] = []
    if system:
        params['system'] = system
    if tools:
        params['tools'] = [
            tool(schema)
            for schema in tools
            if isinstance(schema.get('function'), dict)
        ]
        params['tool_choice'] = {
            'type': 'none' if tool_choice == 'none' else 'auto'
        }
    effort = effort if effort in EFFORTS else ''
    thinking = _thinking(name, effort)
    params['thinking'] = thinking
    if 'block_binding' in thinking:
        betas.append(BINDING_BETA)
    if effort:
        params['output_config'] = {'effort': effort}
    edits = _edits(context or {}) if tools else []
    if edits:
        params['context_management'] = {'edits': edits}
        types = {edit['type'] for edit in edits}
        if 'clear_tool_uses_20250919' in types:
            betas.append(CLEARING_BETA)
        if 'compact_20260112' in types:
            betas.append(COMPACT_BETA)
    if name.startswith(_AVEC_RELAIS):
        betas.append(FALLBACK_BETA)
        params['fallbacks'] = 'default'
    if betas:
        params['betas'] = betas
    return params


def tool(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Un outil au format d'Anthropic : sous son type s'il le connaît
    (sans schéma : il sait s'en servir), sinon avec son schéma."""
    natif = str(schema.get('anthropic') or '')
    if natif in NATIFS:
        return {'type': natif, 'name': NATIFS[natif]}
    fn = schema['function']
    return {
        'name': str(fn.get('name')),
        'description': str(fn.get('description') or ''),
        'input_schema': fn.get('parameters')
        or {'type': 'object', 'properties': {}},
    }


def _thinking(name: str, effort: str) -> dict[str, Any]:
    """La réflexion du modèle.

    Opus 5.5 et Fable réfléchissent toujours. Sonnet 5.5 et Haiku 5.5
    réfléchissent quand l'invocation a un effort ; sans effort, comme avant,
    Sonnet ne réfléchit qu'entre deux outils et Haiku pas du tout. Une
    réflexion repart au tour suivant ; si l'historique a changé avant elle,
    Anthropic la retire au lieu de refuser l'appel.
    """
    garde = {
        'type': 'adaptive',
        'block_binding': {'prefix_mismatch_behavior': 'drop_block'},
    }
    if name.startswith(('claude-opus-5-5', 'claude-fable', 'claude-mythos')):
        return garde
    if effort and name.startswith(('claude-sonnet-5-5', 'claude-haiku-5-5')):
        return garde
    if name.startswith('claude-sonnet-5-5'):
        return {'type': 'between_tools'}
    return {'type': 'disabled'}


def _edits(context: Mapping[str, int]) -> list[dict[str, Any]]:
    """Ce qu'Anthropic fait d'un long historique, d'après les réglages.

    Exemple : au-delà de 100 000 jetons, il retire les plus vieux résultats
    d'outils (au moins 20 000 jetons d'un coup, pour que le cache perdu en
    vaille la peine) et garde les 5 derniers ; au-delà de 180 000, il résume
    l'historique.
    """
    edits: list[dict[str, Any]] = []
    if context.get('clear'):
        edit: dict[str, Any] = {
            'type': 'clear_tool_uses_20250919',
            'trigger': {'type': 'input_tokens', 'value': context['clear']},
            'keep': {
                'type': 'tool_uses',
                'value': max(1, context.get('kept') or 1),
            },
        }
        if context.get('clear_min'):
            edit['clear_at_least'] = {
                'type': 'input_tokens',
                'value': context['clear_min'],
            }
        edits.append(edit)
    if context.get('compact'):
        edits.append(
            {
                'type': 'compact_20260112',
                'trigger': {
                    'type': 'input_tokens',
                    'value': max(COMPACT_MIN, context['compact']),
                },
            }
        )
    return edits
