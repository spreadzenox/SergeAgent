#!/usr/bin/env python3
"""L'agent vocal, réglé en base comme une invocation.

Un appel est une tâche de l'invocation allumée de la file « Appels »
(``voice``), menée en direct par le pont téléphonique au lieu d'une file
de tâches. Tout ce qui la règle est en base, comme pour n'importe quelle
invocation (décision Q79) :

- son prompt, avec « Qui est Serge » ;
- ce qu'elle reçoit au décrochage (ses lectures d'office) : la fiche du
  contact, son fil, la fiche du business et la fiche produit, et, pour un
  appel sortant, l'envoi qui l'a lancé (le but de l'appel) ;
- ses outils appelables pendant l'appel : chercher un contact, noter une
  adresse ;
- ses réglages : fournisseurs, modèles et voix, durée maximale d'un appel ;
- ses écritures : à la fin, la transcription des deux voix entre dans le
  fil du contact (``inbound_events``), ce qui lance « Traiter une
  réponse » comme pour un e-mail.

Le transport de la voix (``serge/voice/s2s.py``) reste du code.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from typing import Any

from serge.funnels.contacts import normalise_value
from serge.interpreter.flow import pass_links
from serge.interpreter.prompt import (
    Invocation,
    callable_tools,
    given_blocks,
    load_invocation,
    system_prompt,
)
from serge.interpreter.run import fail_task
from serge.interpreter.settings import load_settings
from serge.interpreter.tasks import (
    enqueue_task,
    finish_task,
    start_task,
    task_lane,
    task_params,
)
from serge.interpreter.tools import ToolError, run_tool, tool_capability
from serge.interpreter.triggers import fire_row_triggers
from serge.interpreter.writer import write_answer
from serge.trial import lane, run_for_row

# La file dont l'invocation allumée mène les appels.
VOICE_QUEUE = 'voice'
# Ce qu'un résultat d'outil rend au plus à l'agent vocal (caractères).
TOOL_OUTPUT_MAX = 4000
# La capacité de l'outil qui fait raccrocher Serge.
HANG_UP = 'hang_up'
# Comment un appel se finit, et ce qu'en dit la dernière ligne de la
# transcription : c'est elle que lit l'invocation qui traite l'appel.
# ``refused`` : la personne que Serge appelait a raccroché pendant qu'il se
# présentait.
ENDINGS = {
    'refused': 'la personne a raccroché pendant que Serge se présentait',
    'contact': 'la personne a raccroché',
    'serge': 'Serge a raccroché',
    'silence': 'plus personne ne parlait, Serge a raccroché',
    'time_limit': "la durée maximale d'un appel était atteinte",
    'error': 'la voix de Serge a lâché',
}


@dataclass
class Call:
    """Un appel en cours : sa tâche, ce qu'elle a reçu, ce qui s'est dit."""

    task_id: str
    inv: Invocation
    task: dict[str, str]
    links: dict[str, int | None] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    # Le contact trouvé pendant l'appel (un appelant inconnu, reconnu par
    # l'outil « Chercher un contact » quand il ne rend qu'une fiche).
    found: dict[str, str] = field(default_factory=dict)


def peer_from_uuid(raw: bytes) -> tuple[str, str]:
    """Le sens et le numéro d'un appel, lus dans l'UUID d'AudioSocket.

    Le plan d'appel d'Asterisk (``kit/asterisk.py``) écrit « 5e7e », l'heure
    de l'appel, le sens (1 : entrant, 2 : sortant) puis les 15 derniers
    chiffres du numéro, complétés de zéros. Exemple :
    ``5e7e2612-0114-3055-2000-033612345678`` est un appel sortant vers
    ``+33612345678``, le 1er décembre 2026 à 14 h 30 min 55 s. L'heure n'est
    pas lue ici : elle distingue les appels, dont l'enregistrement porte ce
    nom (``serge/voice/s2s.py``). Un UUID d'une autre forme : ``('', '')``.
    """
    try:
        digits = uuid.UUID(bytes=raw).hex
    except ValueError:
        return '', ''
    if not digits.startswith('5e7e') or digits[16] not in '12':
        return '', ''
    number = digits[17:].lstrip('0')
    direction = 'inbound' if digits[16] == '1' else 'outbound'
    return direction, f'+{number}' if number else ''


def agent_invocation(conn: sqlite3.Connection) -> str:
    """L'invocation qui mène les appels, ou ``''`` s'il n'y en a pas.

    La file « Appels » coupée dans Mission Control : l'agent vocal se tait,
    seul le secours prend un message, et Serge ne compose plus (un appel
    demandé attend, ``serge/voice/bridge.py``).
    """
    row = conn.execute(
        'SELECT i.id FROM invocations i JOIN queues q ON q.id=i.queue_id'
        " WHERE i.queue_id=? AND i.enabled=1 AND i.deleted_at=''"
        ' AND q.enabled=1 ORDER BY i.priority DESC, i.id LIMIT 1',
        (VOICE_QUEUE,),
    ).fetchone()
    return str(row[0]) if row else ''


def _contact(conn: sqlite3.Connection, phone: str) -> tuple[str, str]:
    """Le contact qui porte ce numéro (celui à qui Serge a écrit le plus
    récemment, s'il y en a plusieurs) et son business."""
    row = conn.execute(
        'SELECT c.id, c.venture_id FROM contact_addresses a'
        ' JOIN contacts c ON c.id=a.contact_id'
        " WHERE a.channel='phone' AND a.value_norm=?"
        ' ORDER BY (SELECT MAX(t.created_at) FROM touches t'
        ' WHERE t.contact_id=c.id) DESC, c.created_at DESC LIMIT 1',
        (normalise_value('phone', phone),),
    ).fetchone()
    return (str(row[0]), str(row[1])) if row else ('', '')


def start_call(
    conn: sqlite3.Connection,
    direction: str,
    phone: str,
    cdr_id: str,
    touch_id: str = '',
) -> Call | None:
    """La tâche d'un appel qui commence, ou ``None`` sans agent en base.

    Args:
        direction: ``inbound`` ou ``outbound``.
        phone: Le numéro de l'interlocuteur (E.164).
        cdr_id: Le numéro de l'appel dans le journal des appels.
        touch_id: L'envoi qui a lancé un appel sortant.
    """
    inv_id = agent_invocation(conn)
    if not inv_id:
        return None
    contact_id, venture_id = _contact(conn, phone)
    params = {
        'direction': direction,
        'phone': phone,
        'cdr_id': cdr_id,
        'touch_id': touch_id,
        'contact_id': contact_id,
        'venture_id': venture_id,
    }
    # Une tâche par branche de l'appel : le secours tour par tour, qui
    # reprend un appel dont la session vocale a lâché, a la sienne.
    task_id = enqueue_task(
        conn,
        inv_id,
        params,
        origin_ref=f'appel {cdr_id}',
        key=f'appel:{cdr_id}:{uuid.uuid4().hex[:8]}',
        # L'appel d'un contact d'essai est mené dans le couloir d'essai.
        trial_run=run_for_row(conn, {'venture_id': venture_id}, ''),
    )
    if task_id is None or not start_task(conn, task_id):
        return None
    conn.commit()
    return Call(
        task_id, load_invocation(conn, inv_id), task_params(conn, task_id)
    )


def instructions(conn: sqlite3.Connection, call: Call) -> str:
    """Le prompt de l'agent : le sien, puis ce qu'il reçoit au décrochage."""
    with _couloir(conn, call):
        blocks = given_blocks(conn, call.inv, call.task_id, call.task)
        return '\n\n'.join(
            [system_prompt(conn, call.inv, []), *blocks[:1]]
        ).strip()


def _couloir(conn: sqlite3.Connection, call: Call):
    """Ce que l'agent lit, écrit et lance est du couloir de son appel."""
    return lane(task_lane(conn, call.task_id)[0], call.task_id)


def tools(conn: sqlite3.Connection, call: Call) -> list[dict[str, Any]]:
    """Les outils appelables, sous la forme d'une session vocale."""
    schemas, call.links = callable_tools(conn, call.inv, call.task)
    out = []
    for schema in schemas:
        function = schema.get('function') or {}
        out.append(
            {
                'type': 'function',
                'name': str(function.get('name') or ''),
                'description': str(function.get('description') or ''),
                'parameters': function.get('parameters') or {},
            }
        )
    return out


def settings(conn: sqlite3.Connection, call: Call) -> dict[str, str]:
    """Les réglages de l'agent (fournisseurs, modèles, voix, durée)."""
    return load_settings(conn, call.inv.id)


def run_tool_call(
    conn: sqlite3.Connection, call: Call, name: str, arguments: str
) -> str:
    """Exécute un outil demandé pendant l'appel ; rend son résultat (JSON).

    Un appelant inconnu reconnu par « Chercher un contact » (une seule
    fiche trouvée) devient le contact de l'appel.
    """
    if not call.links:
        tools(conn, call)
    if name not in call.links:
        return json.dumps({'ok': False, 'code': 'outil_inconnu'})
    try:
        args = json.loads(arguments or '{}')
    except json.JSONDecodeError:
        return json.dumps({'ok': False, 'code': 'arguments_illisibles'})
    if not isinstance(args, dict):
        args = {}
    with _couloir(conn, call):
        result = run_tool(
            conn, call.inv.id, call.links[name], name, args, call.task
        )
    rows = result.get('rows')
    if (
        not call.task.get('contact_id')
        and tool_capability(conn, name) == 'contact_search'
        and isinstance(rows, list)
        and len(rows) == 1
    ):
        call.found = {'contact_id': str(rows[0]['id'])}
    conn.commit()
    return json.dumps(result, ensure_ascii=False, default=str)[
        :TOOL_OUTPUT_MAX
    ]


def hear(call: Call, speaker: str, text: str) -> None:
    """Note ce que dit ``Serge`` ou ``Contact``, une ligne par tour de parole.

    Un fournisseur peut donner un tour en plusieurs morceaux (Phonic donne
    ce que dit la personne mot par mot) : les morceaux d'une même voix qui
    se suivent font une seule ligne. Exemple : « Oui, » puis « allô ? »
    donnent ``Contact : Oui, allô ?``.
    """
    text = text.strip()
    if not text:
        return
    start = f'{speaker} : '
    if call.lines and call.lines[-1].startswith(start):
        call.lines[-1] += f' {text}'
    else:
        call.lines.append(start + text)


def ends_call(conn: sqlite3.Connection, tool: str) -> bool:
    """Cet outil fait-il raccrocher Serge (capacité « Raccrocher ») ?"""
    try:
        return tool_capability(conn, tool) == HANG_UP
    except ToolError:
        return False


def transcript(call: Call, ending: str = '', seconds: int = 0) -> str:
    """Ce qui s'est dit, puis comment l'appel s'est fini.

    Exemple de dernière ligne : ``(Fin de l'appel après 9 secondes : la
    personne a raccroché pendant que Serge se présentait.)`` Un appel sans
    un mot n'a pas de transcription.
    """
    if not call.lines:
        return ''
    lines = list(call.lines)
    if ending in ENDINGS:
        lines.append(
            f"(Fin de l'appel après {seconds} secondes : {ENDINGS[ending]}.)"
        )
    return '\n'.join(lines)


def finish_call(
    conn: sqlite3.Connection, call: Call, ending: str = '', seconds: int = 0
) -> None:
    """Range l'appel : sa transcription entre dans le fil du contact.

    Les règles d'écriture de l'invocation rangent la réponse ; un appel
    sans un mot ne laisse rien dans le fil. Un appel d'un contact connu
    (par son numéro, ou reconnu pendant l'appel) lance la suite, comme un
    e-mail reçu. La transcription finit par la façon dont l'appel s'est
    fini (``ending``, une clé de ``ENDINGS``) et sa durée.
    """
    contact = call.task.get('contact_id') or call.found.get('contact_id', '')
    venture = call.task.get('venture_id', '')
    if contact and not venture:
        row = conn.execute(
            'SELECT venture_id FROM contacts WHERE id=?', (contact,)
        ).fetchone()
        venture = str(row[0]) if row else ''
        # L'appelant reconnu pendant l'appel : la tâche garde son business,
        # et ses minutes comptent dans ce que ce business a dépensé.
        if venture:
            conn.execute(
                'INSERT OR REPLACE INTO task_params(task_id, name, value)'
                " VALUES(?, 'venture_id', ?)",
                (call.task_id, venture),
            )
    if call.lines:
        answer = {
            'transcript': transcript(call, ending, seconds),
            'contact_id': contact,
            'venture_id': venture,
            'status': 'attached' if contact else 'unattached',
        }
        with _couloir(conn, call):
            written = write_answer(
                conn, call.inv.id, call.task_id, call.task, answer
            )
            fire_row_triggers(conn, written, call.task_id)
            pass_links(conn, call.inv.id, call.task_id, written, answer)
    finish_task(conn, call.task_id)
    conn.commit()


def close_interrupted_calls(conn: sqlite3.Connection) -> int:
    """Les appels restés « en cours » quand le pont s'est arrêté : en échec.

    Un appel ne se reprend pas : la ligne est coupée. Appelé au démarrage
    du pont téléphonique. Comme toute tâche en échec, chacun ouvre un
    ticket « Tâche échouée ».
    """
    taches = [
        str(r[0])
        for r in conn.execute(
            "SELECT id FROM tasks WHERE queue_id=? AND status='running'",
            (VOICE_QUEUE,),
        ).fetchall()
    ]
    for task_id in taches:
        fail_task(
            conn,
            task_id,
            'appel interrompu : le pont téléphonique a redémarré',
        )
    conn.commit()
    return len(taches)
