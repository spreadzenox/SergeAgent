#!/usr/bin/env python3
"""Appeler un modèle d'Anthropic directement, sans OpenRouter.

Le réglage « Modèles d'Anthropic : appeler Anthropic directement » (page
Pipeline, famille « Appels au modèle ») envoie chez Anthropic les appels
des modèles ``anthropic/…``, avec la clé de l'instance
(``secrets/anthropic-api-key``) : l'abonnement Claude y donne du crédit
d'API pour les essais (décision Q97). Les autres modèles passent toujours par
OpenRouter.

L'interpréteur garde son historique au format d'OpenRouter ; il est
traduit ici à chaque appel. Exemples : un résultat d'outil
(``role: tool``) devient un bloc ``tool_result`` dans un message de
l'utilisateur, une capture ``image_url`` un bloc ``image``, et
``anthropic/claude-sonnet-5.5`` devient ``claude-sonnet-5-5``.

La réponse d'Anthropic repart telle quelle au tour suivant, réflexion
comprise : l'historique ne fait que s'allonger, jamais retouché. Le modèle
garde ainsi son raisonnement d'un tour à l'autre, et le cache sert. Ce qui
allège un long historique se fait chez Anthropic, réglé sur la page
Pipeline (« Appels au modèle ») : les vieux résultats d'outils (captures
comprises) sont retirés par paquets au-delà d'un nombre de jetons, et
l'historique est résumé au-delà d'un autre.

Anthropic ne donne pas le coût d'un appel : il est calculé avec ses jetons
et les prix du catalogue d'OpenRouter, qui sont ceux d'Anthropic. Exemple :
10 000 jetons lus, 90 000 relus en cache et 1 000 écrits avec Sonnet 5.5
coûtent 0,02 + 0,009 + 0,01 = 0,039 $.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Any

import anthropic

from serge.llm.anthropic_format import (
    NATIFS,
    anthropic_model,
    request,
    translate,
)
from serge.llm.client import ChatResult, LlmError, ToolCall, _keeps_cache
from serge.llm.client import chat as openrouter_chat
from serge.llm.runtime import read_api_key
from serge.paths import config_root
from serge.policy_store import policy_en_vigueur
from serge.secrets import read_secret_file

Prices = Callable[[str], dict[str, Any] | None]


def is_anthropic(model: str) -> bool:
    """Un modèle d'Anthropic, chez OpenRouter (``anthropic/…``)."""
    return model.lstrip('~').startswith('anthropic/')


def direct(conn: sqlite3.Connection, model: str) -> bool:
    """L'appel part chez Anthropic directement : le réglage le demande, et
    le modèle est d'Anthropic."""
    reglages = policy_en_vigueur(conn)['llm_calls']
    return reglages.get('anthropic_direct') == 'oui' and is_anthropic(model)


def caller_for(
    conn: sqlite3.Connection,
    model: str,
    root: Path | None = None,
    effort: str = '',
) -> tuple[Callable[..., ChatResult], str]:
    """Qui appelle le modèle, et avec quelle clé : Anthropic directement si
    le réglage le demande et que le modèle est d'Anthropic, sinon
    OpenRouter. Sans clé Anthropic, l'appel échoue et le dit.

    Une clé qui vaut pour tous les workspaces du compte (celle d'un
    abonnement) doit dire lequel sert : c'est le réglage « Anthropic,
    identifiant du workspace », envoyé avec chaque appel. L'effort de
    réflexion est celui de l'invocation (vide : celui du modèle).
    """
    if direct(conn, model):
        reglages = policy_en_vigueur(conn)['llm_calls']
        base = root or config_root()
        cle = read_secret_file(base / 'secrets/anthropic-api-key')
        workspace = str(reglages.get('anthropic_workspace') or '').strip()
        contexte = {
            'clear': int(reglages.get('context_clear_tokens') or 0),
            'clear_min': int(reglages.get('context_clear_min_tokens') or 0),
            'kept': int(reglages.get('context_results_kept') or 0),
            'compact': int(reglages.get('context_compact_tokens') or 0),
        }
        return (
            partial(
                chat, workspace_id=workspace, effort=effort, context=contexte
            ),
            cle,
        )
    return openrouter_chat, read_api_key(root)


def chat(
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    timeout: float = 60.0,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict[str, Any] | None = None,
    parallel_tool_calls: bool = False,
    workspace_id: str = '',
    effort: str = '',
    context: Mapping[str, int] | None = None,
    client: Any = None,
    prices: Prices | None = None,
    **_openrouter: Any,
) -> ChatResult:
    """Un appel à Anthropic, avec les paramètres du client OpenRouter.

    Args:
        api_key: Clé Anthropic (jamais écrite au journal).
        model: Le modèle chez OpenRouter (``anthropic/claude-sonnet-5.5``).
        messages: L'historique au format d'OpenRouter.
        timeout: Attente maximale entre deux morceaux de la réponse.
        tools: Schémas des outils, au format d'OpenRouter.
        tool_choice: ``none`` pour une réponse sans outil.
        parallel_tool_calls: Plusieurs outils dans le même tour.
        workspace_id: Le workspace à utiliser (``wrkspc_…``), pour une clé
            qui vaut pour tous ceux du compte ; vide sinon.
        effort: L'effort de réflexion (``low`` … ``max``) ; vide : celui
            du modèle.
        context: Les seuils, en jetons, au-delà desquels Anthropic retire
            les vieux résultats d'outils (``clear``, ``clear_min``, et
            ``kept`` résultats gardés) et résume l'historique
            (``compact``) ; 0 : jamais.
        client: Remplace le client Anthropic (tests).
        prices: Rend les prix d'un modèle (tests ; défaut : le catalogue).

    Raises:
        LlmError: AUTH, CREDIT, NETWORK, API, EMPTY, comme OpenRouter.
    """
    if not api_key and client is None:
        raise LlmError(
            'AUTH: pas de clé Anthropic (secrets/anthropic-api-key) ;'
            ' poser la clé ou couper « appeler Anthropic directement »'
        )
    noms = {
        str(schema['function'].get('name')): NATIFS[str(schema['anthropic'])]
        for schema in tools or []
        if schema.get('anthropic') in NATIFS
    }
    system, history = translate(messages, noms)
    params = request(
        model, system, history, tools, tool_choice, effort, context or {}
    )
    if tools and not parallel_tool_calls and tool_choice != 'none':
        params['tool_choice']['disable_parallel_tool_use'] = True
    if _keeps_cache(model, messages, tool_choice):
        params['cache_control'] = {'type': 'ephemeral'}
    if workspace_id:
        params['workspace_id'] = workspace_id
    client = client or anthropic.Anthropic(api_key=api_key, timeout=timeout)
    started = time.monotonic()
    try:
        with client.beta.messages.stream(**params) as stream:
            message = stream.get_final_message().to_dict()
    except anthropic.APIConnectionError as exc:
        raise LlmError(f'NETWORK: Anthropic unreachable ({exc})') from exc
    except anthropic.APIStatusError as exc:
        raise _error(exc) from exc
    latency_ms = int((time.monotonic() - started) * 1000)
    retour = {natif: nom for nom, natif in noms.items()}
    return _result(
        message, model, latency_ms, prices or _catalog_prices, retour
    )


def _result(
    message: dict[str, Any],
    model: str,
    latency_ms: int,
    prices: Prices,
    noms: Mapping[str, str] | None = None,
) -> ChatResult:
    """La réponse : son texte, ses appels d'outils, ses jetons et son coût.

    Si un autre modèle a repris la demande en cours de réponse (bloc
    ``fallback``), seule sa partie compte. Un résumé de l'historique fait
    en route (``usage.iterations``) compte dans les jetons. ``noms`` : le
    nom, chez Serge, d'un outil qu'Anthropic connaît sous un autre nom.
    """
    noms = noms or {}
    content = [b for b in message.get('content') or [] if isinstance(b, dict)]
    relais = [i for i, b in enumerate(content) if b.get('type') == 'fallback']
    if relais:
        content = content[relais[-1] + 1 :]
    stop = str(message.get('stop_reason') or '?')
    if stop == 'refusal':
        details = message.get('stop_details') or {}
        raise LlmError(
            f'API: Anthropic a refusé la demande (catégorie :'
            f' {details.get("category") or "?"})'
        )
    text = '\n'.join(
        str(b.get('text') or '') for b in content if b.get('type') == 'text'
    ).strip()
    calls = tuple(
        ToolCall(
            str(b.get('id')),
            noms.get(str(b.get('name')), str(b.get('name'))),
            json.dumps(b.get('input') or {}, ensure_ascii=False),
        )
        for b in content
        if b.get('type') == 'tool_use'
    )
    used = str(message.get('model') or anthropic_model(model))
    if not text and not calls:
        raise LlmError(
            f'EMPTY: Anthropic empty reply (fin : {stop} ; modèle : {used})'
        )
    usage = message.get('usage') or {}
    parts = usage.get('iterations') or [usage]
    fresh, read, written, out = (
        sum(int(p.get(cle) or 0) for p in parts if isinstance(p, dict))
        for cle in (
            'input_tokens',
            'cache_read_input_tokens',
            'cache_creation_input_tokens',
            'output_tokens',
        )
    )
    return ChatResult(
        text=text,
        tokens_in=fresh + read + written,
        tokens_out=out,
        model=f'anthropic/{used}' if used != anthropic_model(model) else model,
        latency_ms=latency_ms,
        tool_calls=calls,
        cost_usd=_cost(prices(model), fresh, read, written, out),
        provider=_provider(message, content),
        cached_tokens=read,
        cache_write_tokens=written,
        blocks=tuple(content),
    )


def _provider(message: Mapping[str, Any], content: list[dict]) -> str:
    """« Anthropic (direct) », et ce qu'il a fait de l'historique : le
    résumer, ou retirer une réflexion qui ne valait plus (l'historique
    avait changé avant elle : à corriger dans le code)."""
    notes = []
    if any(b.get('type') == 'compaction' for b in content):
        notes.append('historique résumé')
    if any(
        isinstance(t, dict)
        and t.get('type') == 'thinking_dropped'
        and t.get('reason') == 'prefix_binding_mismatch'
        for t in message.get('input_transformations') or []
    ):
        notes.append('réflexion perdue')
    return 'Anthropic (direct' + ''.join(f', {n}' for n in notes) + ')'


def _cost(
    price: dict[str, Any] | None, fresh: int, read: int, written: int, out: int
) -> float | None:
    """Le coût en dollars ; ``None`` sans prix (les jetons sont alors
    comptés à part, comme un appel au coût inconnu)."""
    if not price:
        return None
    prompt = float(price.get('prompt_usd') or 0)
    return (
        fresh * prompt
        + read * float(price.get('cache_read_usd') or prompt)
        + written * float(price.get('cache_write_usd') or prompt)
        + out * float(price.get('completion_usd') or 0)
    ) / 1_000_000


def _catalog_prices(model: str) -> dict[str, Any] | None:
    from serge.llm.catalog import model_prices

    return model_prices(model)


def _error(exc: anthropic.APIStatusError) -> LlmError:
    """Une erreur d'Anthropic, avec sa raison (jamais la clé)."""
    raison = str(getattr(exc, 'message', '') or exc)[:400]
    if isinstance(
        exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError
    ):
        return LlmError(f'AUTH: Anthropic key rejected : {raison}')
    if 'credit balance' in raison.lower() or isinstance(
        exc, anthropic.EnforcedSpendLimitReachedError
    ):
        return LlmError(f'CREDIT: Anthropic HTTP {exc.status_code} : {raison}')
    if 'anthropic-workspace-id' in raison:
        raison += (
            ' — régler « Anthropic, identifiant du workspace » (page'
            ' Pipeline, « Appels au modèle »)'
        )
    return LlmError(f'API: Anthropic HTTP {exc.status_code} : {raison}')
