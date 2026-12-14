#!/usr/bin/env python3
"""Préparer ce qu'une invocation LLM reçoit, et appeler le modèle.

Le prompt est assemblé à partir de la base : le bloc « Qui est Serge » si
l'invocation le demande (la chaîne, sa place, ce qui vient avant et après
elle), ses consignes et le format de réponse attendu. Le message suivant
contient ce qu'elle reçoit d'office : ses lectures (ce qu'elle doit
traiter), la version courte des tables à comparer, et ses leçons. Le
modèle peut ensuite appeler ses outils, dans la limite réglée sur
l'invocation.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from serge.capabilities import CAPABILITIES
from serge.consignes import consignes_arrivees
from serge.db.store import utcnow
from serge.interpreter.halt import TaskFrozen, check_halt
from serge.interpreter.intro import lessons_block, serge_intro, serge_text
from serge.interpreter.output import Field, describe_format
from serge.interpreter.seen import short_blocks
from serge.interpreter.settings import (
    fill_prompt,
    load_settings,
    prompt_values,
    resolve_count,
)
from serge.interpreter.tool_calls import (
    bounded,
    call_limits,
    drop_old_images,
    limited_call,
    tool_text,
)
from serge.interpreter.tools import fixed_params, run_tool, tool_schema
from serge.llm.client import ChatResult
from serge.policy_store import policy_en_vigueur


@dataclass(frozen=True)
class Invocation:
    id: str
    title: str
    type: str
    model_tier: str
    prompt: str
    gets_serge_intro: bool
    default_max_rows: int
    max_tool_turns: int
    capability_id: str
    step_id: str
    # L'effort de réflexion du modèle (``low`` … ``max``) ; vide : celui du
    # modèle.
    effort: str = ''


def load_invocation(
    conn: sqlite3.Connection, invocation_id: str
) -> Invocation:
    row = conn.execute(
        'SELECT id, title, type, model_tier, prompt, gets_serge_intro,'
        ' default_max_rows, max_tool_turns, capability_id, step_id, effort'
        ' FROM invocations'
        ' WHERE id=?',
        (invocation_id,),
    ).fetchone()
    if row is None:
        raise KeyError(invocation_id)
    return Invocation(
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3]),
        str(row[4]),
        bool(row[5]),
        int(row[6]),
        int(row[7]),
        str(row[8]),
        str(row[9] or ''),
        str(row[10] or ''),
    )


def given_blocks(
    conn: sqlite3.Connection,
    inv: Invocation,
    task_id: str,
    task: Mapping[str, str],
) -> list[str]:
    """Ce qu'elle reçoit d'office, en blocs du prompt.

    D'abord chaque lecture donnée d'office (ce qu'elle doit traiter,
    réglé sur ses liens aux outils), puis la version courte des tables à
    comparer, puis ses leçons. Exemple : « Le cycle en cours », suivi de
    ses lignes. Le nombre de lignes données et laissées de côté est noté
    en base (``task_inputs``, ``task_seen_tables``), pour Mission Control.

    Une lecture réglée « par paquets » (``batch_size``) est découpée : il
    y a alors un message par paquet, chacun avec les autres blocs, et le
    modèle est appelé une fois par paquet. Exemple : trier 60 pages par
    paquets de 20 donne trois appels.

    Returns:
        Le contenu du message, un par paquet (un seul sans paquets).
    """
    settings = load_settings(conn, inv.id)
    blocks: list[str] = []
    batched: tuple[int, str, list] | None = None
    for link_id, tool_id, label, max_rows, batch in conn.execute(
        'SELECT id, tool_id, label, max_rows, batch_size FROM invocation_tools'
        " WHERE invocation_id=? AND mode='given' ORDER BY position",
        (inv.id,),
    ).fetchall():
        result = run_tool(conn, inv.id, int(link_id), str(tool_id), {}, task)
        rows = result.get('rows')
        limit = int(max_rows) or inv.default_max_rows
        size = resolve_count(str(batch), settings)
        if isinstance(rows, list):
            total = int(result.get('total') or len(rows))
            shown, left = rows[:limit], max(0, total - min(len(rows), limit))
            body = json.dumps(shown, ensure_ascii=False, default=str)
            if left:
                body += f'\n({left} autres lignes ne sont pas montrées.)'
        else:
            shown, left = [result], 0
            body = json.dumps(result, ensure_ascii=False, default=str)
        conn.execute(
            'INSERT OR REPLACE INTO task_inputs(task_id, invocation_tool_id,'
            ' rows_given, rows_left_out) VALUES(?,?,?,?)',
            (task_id, int(link_id), len(shown), left),
        )
        title = f'## {label or tool_id}'
        if size and batched is None and isinstance(rows, list):
            batched = (
                len(blocks),
                title,
                [shown[i : i + size] for i in range(0, len(shown), size)],
            )
            blocks.append('')
            continue
        blocks.append(f'{title}\n{body}')
    blocks += short_blocks(conn, inv.id, task_id, inv.default_max_rows)
    lessons = lessons_block(
        conn,
        inv.id,
        inv.step_id,
        task_id,
        inv.default_max_rows,
        peut_noter=inv.max_tool_turns > 0,
    )
    if lessons:
        blocks.append(lessons)
    if batched is None:
        return ['\n\n'.join(blocks)]
    place, title, chunks = batched
    contents = []
    for number, chunk in enumerate(chunks or [[]], 1):
        body = json.dumps(chunk, ensure_ascii=False, default=str)
        head = f'{title} (paquet {number} sur {max(1, len(chunks))})'
        parts = [*blocks[:place], f'{head}\n{body}', *blocks[place + 1 :]]
        contents.append('\n\n'.join(p for p in parts if p))
    return contents


def system_prompt(
    conn: sqlite3.Connection, inv: Invocation, fields: list[Field]
) -> str:
    parts: list[str] = []
    if inv.gets_serge_intro:
        parts.append(serge_intro(conn, inv.id, inv.title, inv.step_id))
    parts.append(fill_prompt(inv.prompt.strip(), prompt_values(conn, inv.id)))
    fmt = describe_format(fields, serge_text(conn, 'format_intro'))
    if fmt:
        parts.append(f'# Format de ta réponse\n{fmt}')
    return '\n\n'.join(p for p in parts if p)


def callable_tools(
    conn: sqlite3.Connection, inv: Invocation, task: Mapping[str, str]
) -> tuple[list[dict[str, Any]], dict[str, int | None]]:
    """Les schémas des outils appelables, et leur lien (par nom d'outil).

    En plus des outils de l'invocation, chaque invocation LLM peut appeler
    les outils marqués « partout » (``tools.montre_partout``), par exemple
    « Demander une nouvelle capacité ». Ceux-là n'ont pas de lien, donc
    pas de paramètre figé. Un outil qui ne lui sert à rien n'est pas
    proposé : « Lire les tables que je vois », pour une invocation qui ne
    voit aucune table.
    """
    schemas: list[dict[str, Any]] = []
    links: dict[str, int | None] = {}
    for link_id, tool_id in conn.execute(
        'SELECT id, tool_id FROM invocation_tools'
        " WHERE invocation_id=? AND mode='callable' ORDER BY position",
        (inv.id,),
    ).fetchall():
        fixed = set(fixed_params(conn, inv.id, int(link_id), task))
        schema = tool_schema(conn, str(tool_id), fixed, inv.id)
        if schema is not None:
            schemas.append(schema)
            links[str(tool_id)] = int(link_id)
    for (tool_id,) in conn.execute(
        'SELECT t.id FROM tools t JOIN capabilities c ON c.id=t.capability_id'
        ' WHERE t.montre_partout=1 AND c.available=1 ORDER BY t.id'
    ).fetchall():
        schema = tool_schema(conn, str(tool_id), set(), inv.id)
        if str(tool_id) not in links and schema is not None:
            schemas.append(schema)
            links[str(tool_id)] = None
    # Un outil qu'Anthropic connaît : son type, pour l'appel direct.
    natifs = {c.id: c.anthropic for c in CAPABILITIES if c.anthropic}
    sortes = dict(conn.execute('SELECT id, capability_id FROM tools'))
    for schema in schemas:
        natif = natifs.get(sortes.get(schema['function']['name'], ''))
        if natif:
            schema['anthropic'] = natif
    return schemas, links


Caller = Callable[..., ChatResult]
# Noter un appel au modèle : sa réponse (``None`` s'il a échoué) et son
# résultat (``outil``, ``erreur``…).
Record = Callable[[ChatResult | None, str], None]

# Exemples : « API: OpenRouter HTTP 429 », « API: Anthropic HTTP 529 ».
_PASSAGERE = re.compile(r'(NETWORK|EMPTY|API: \w+ HTTP (429|5\d\d))')


def assistant_turn(result: ChatResult) -> dict[str, Any]:
    """La réponse du modèle, telle qu'elle entre dans l'historique.

    Venue d'Anthropic, elle garde aussi ses blocs tels qu'il les a rendus
    (``blocks`` : sa réflexion comprise), qui repartent tels quels au tour
    suivant.
    """
    turn: dict[str, Any] = {
        'role': 'assistant',
        'content': result.text or None,
    }
    if result.tool_calls:
        turn['tool_calls'] = [
            {
                'id': call.id,
                'type': 'function',
                'function': {'name': call.name, 'arguments': call.arguments},
            }
            for call in result.tool_calls
        ]
    if result.blocks:
        turn['blocks'] = [dict(block) for block in result.blocks]
    return turn


def _passagere(exc: Exception) -> bool:
    """Une erreur qui peut disparaître en réessayant (délai, réponse vide,
    trop de requêtes, panne ou surcharge du fournisseur)."""
    return _PASSAGERE.match(str(exc)) is not None


def _call_model(
    caller: Caller,
    record: Record | None,
    pauses: list[float],
    *args: Any,
    **kwargs: Any,
) -> ChatResult:
    """Un appel au modèle, réessayé après chaque pause si l'erreur est
    passagère. Exemple : pauses 3 et 10 secondes, trois essais en tout.

    Chaque échec est noté (sans jetons, puisqu'il n'y a pas de réponse).
    """
    from serge.llm.client import LlmError

    for pause in (*pauses, None):
        try:
            return caller(*args, **kwargs)
        except LlmError as exc:
            if record is not None:
                record(None, 'erreur')
            if pause is None or not _passagere(exc):
                raise
            time.sleep(pause)
    raise AssertionError('inatteignable')


def converse(
    conn: sqlite3.Connection,
    inv: Invocation,
    messages: list[dict[str, Any]],
    task: Mapping[str, str],
    *,
    caller: Caller,
    api_key: str,
    model: str,
    record: Record | None = None,
    stop: Callable[[], bool] | None = None,
    tools_allowed: bool = True,
) -> tuple[ChatResult, list[dict[str, Any]]]:
    """Laisse le modèle appeler ses outils, puis rend sa réponse finale.

    Après ``max_tool_turns`` tours d'outils, le modèle doit répondre sans
    outil. Un outil réglé avec ``max_calls`` (un nombre ou un réglage)
    répond « limite atteinte » au-delà : exemple, au plus 10 recherches.
    Le modèle peut appeler plusieurs outils dans le même tour. Chaque tour
    d'outils est noté (``record``) ; la réponse finale est rendue, à noter
    par l'appelant une fois son format vérifié. Si ``stop`` répond vrai
    après un tour (le plafond de dépense du jour est atteint), le modèle
    doit répondre tout de suite, sans plus d'outil ; de même dès le départ
    si ``tools_allowed`` est faux (une redemande de format : le modèle
    corrige sa réponse, il ne recommence pas ses recherches).

    Avant chaque appel au modèle et chaque outil, la tâche s'arrête si
    Serge a été coupé ou si elle a dépensé son plafond
    (``serge/interpreter/halt.py``). Un outil qui ouvre une demande à
    Julien gèle la tâche (``gel``) : le tour s'enregistre, puis elle
    attend sa réponse.

    Tout l'historique repart au modèle à chaque tour : un résultat d'outil
    plus long que la taille réglée est coupé, avec une note, pour qu'un
    seul résultat ne coûte pas à chaque tour. L'attente, les pauses et
    cette taille se règlent sur la page Pipeline (« Appels au modèle »),
    les textes ajoutés au modèle aussi.

    L'historique ne fait que s'allonger. Appelé directement, Anthropic
    retire lui-même les vieux résultats d'outils et résume un long
    historique : une image rendue par un outil reste dans son résultat.
    Par OpenRouter, elle part dans un message à part, et les vieilles
    captures sont retirées ici, par paquets.
    """
    from serge.llm.anthropic_direct import direct

    chez_anthropic = direct(conn, model)
    reglages = policy_en_vigueur(conn)['llm_calls']
    pauses = [float(p) for p in reglages['retry_pauses_s']]
    max_result_chars = int(reglages['tool_result_max_chars'])
    captures_gardees = int(reglages['screenshots_kept'])
    fin_des_outils = serge_text(conn, 'tools_exhausted')
    note_coupure = serge_text(conn, 'result_truncated')
    schemas, links = callable_tools(conn, inv, task)
    limits = call_limits(conn, inv.id, links)
    task_id = str(task.get('task_id') or '')
    calls: dict[str, int] = {}
    history = [dict(m) for m in messages]
    turns = 0
    depuis = utcnow()
    while True:
        force_text = (
            not schemas
            or not tools_allowed
            or turns >= inv.max_tool_turns
            or (turns > 0 and stop is not None and stop())
        )
        if force_text and schemas and tools_allowed and fin_des_outils:
            # Certains modèles rendent une réponse vide quand on leur
            # interdit les outils sans rien dire : on le leur dit.
            history.append({'role': 'user', 'content': fin_des_outils})
        if not chez_anthropic:
            drop_old_images(
                history,
                captures_gardees,
                serge_text(conn, 'capture_retiree', n=str(captures_gardees)),
            )
        check_halt(conn, task_id)
        result = _call_model(
            caller,
            record,
            pauses,
            api_key,
            model,
            history,
            tools=schemas or None,
            tool_choice='none' if force_text and schemas else None,
            parallel_tool_calls=True,
            timeout=float(reglages['timeout_s']),
        )
        if force_text or not result.tool_calls:
            return result, history
        if record is not None:
            record(result, 'outil')
        history.append(assistant_turn(result))
        images: list[str] = []
        gel: tuple[str, str] | None = None
        for call in result.tool_calls:
            check_halt(conn, task_id)
            outcome = limited_call(
                conn, inv.id, links, limits, calls, call, task
            )
            if outcome.get('gel') and task_id:
                gel = (
                    str(outcome.get('ticket_id') or ''),
                    str(outcome.get('attente') or ''),
                )
            image = outcome.pop('image', None)
            vue = isinstance(image, str) and image.startswith('data:image/')
            if vue and not chez_anthropic:
                outcome['image'] = 'montrée dans le message suivant'
                images.append(str(image))
            resultat: dict[str, Any] = {
                'role': 'tool',
                'tool_call_id': call.id,
                'content': bounded(
                    tool_text(outcome), max_result_chars, note_coupure
                ),
            }
            if vue and chez_anthropic:
                resultat['images'] = [image]
            history.append(resultat)
        if images:
            # Une image ne peut pas être le résultat d'un outil chez tous
            # les fournisseurs : elle part dans un message à part, juste
            # après les résultats du tour.
            intro = serge_text(conn, 'captures_intro')
            parts: list[dict[str, Any]] = (
                [{'type': 'text', 'text': intro}] if intro else []
            )
            parts += [
                {'type': 'image_url', 'image_url': {'url': image}}
                for image in images
            ]
            history.append({'role': 'user', 'content': parts})
        # Une consigne d'un humain arrivée pendant la tâche (fiche du
        # business, Mission Control) : à la fin de l'historique, avant le
        # prochain appel, pour garder le début en cache (décision Q138).
        consigne, depuis = consignes_arrivees(conn, task, depuis)
        if consigne:
            history.append({'role': 'user', 'content': consigne})
        turns += 1
        # Les outils ont pu écrire (un ticket, une demande) : on enregistre
        # avant de rappeler le modèle, pour ne pas bloquer la base pendant
        # l'appel.
        conn.commit()
        if gel is not None and any(gel):
            raise TaskFrozen(*gel)
