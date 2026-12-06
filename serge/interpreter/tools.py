#!/usr/bin/env python3
"""Exécuter un outil : une capacité du code, avec les réglages de l'outil.

Le code n'a qu'une fonction par capacité. Un outil (table ``tools``) dit
quelle capacité il utilise ; le lien entre une invocation et un outil
(``invocation_tools``) dit s'il est lu d'office (Serge le lit avant
l'appel et met le résultat dans le prompt) ou appelable, et quels
paramètres sont figés. Le modèle ne peut jamais changer un paramètre figé.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from typing import Any

from serge.aide_humaine import human_help
from serge.campaigns.follow import follow_campaign, stop_campaign
from serge.campaigns.measure import measure_test
from serge.campaigns.principal import apply_principal
from serge.campaigns.prospect import add_prospect
from serge.campaigns.sale import record_sale
from serge.campaigns.start import start_campaign
from serge.capabilities import CAPABILITIES
from serge.connecteurs.appel import api_schema, call_api, nom_pour_le_modele
from serge.conversations.contact import (
    add_contact,
    add_contact_address,
    contact_search,
)
from serge.conversations.followups import due_followups
from serge.conversations.receive import receive_messages
from serge.conversations.send import send_message
from serge.conversations.stop import stop_contact
from serge.conversations.thread import contact_thread
from serge.conversations.unsubscribe import unsubscribe_contact
from serge.identite import identity_read
from serge.ingress.adresse import product_address, server_address
from serge.interpreter.seen import CHOICES, read_seen_table, row_history
from serge.interpreter.settings import load_settings
from serge.login_hosts import answer as login_host_answer
from serge.memory.recipients import RUNNERS_MEMOIRE
from serge.missions import mission
from serge.policy_store import policy_en_vigueur, setting_value
from serge.product_services import (
    connect_service,
    finish_service,
    open_service_account,
)
from serge.sandbox.atelier import RUNNERS as RUNNERS_CHANTIER
from serge.sandbox.captures import browser_screenshot, real_browser_screenshot
from serge.sandbox.courriel import boite_relecteur
from serge.sandbox.micro import fake_microphone
from serge.sandbox.navigateur import (
    browser_action,
    browser_read,
    real_browser_action,
    real_browser_read,
)
from serge.sandbox.publier import publish_version
from serge.tickets.inform import inform_owners
from serge.verification import received_since_task
from serge.web_accounts import change_password, open_account

Runner = Callable[
    [sqlite3.Connection, str, dict[str, Any], str], dict[str, Any]
]


def _db_read(
    conn: sqlite3.Connection, tool_id: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    from serge.db.query_builder import execute_db_read

    result = execute_db_read(conn, tool_id, args)
    return {'ok': True, 'rows': result['data'], 'total': result['total']}


def _read_row(
    conn: sqlite3.Connection, tool_id: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    from serge.db.query_builder import execute_db_read

    rows = execute_db_read(conn, tool_id, args)['data']
    first = dict(rows[0]) if rows else {}
    return {**first, 'ok': True, 'trouve': 'oui' if rows else 'non'}


def _web_search(
    conn: sqlite3.Connection, tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    from serge.listen.web import web_search

    return web_search(conn, tool, args, inv)


def _memory_search(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    from serge.memory.search import memory_search

    types = args.get('types')
    result = dict(
        memory_search(
            conn,
            str(args.get('query') or ''),
            point=inv,
            types=list(types) if isinstance(types, list) else None,
            top_k=int(
                args.get('top_k')
                or policy_en_vigueur(conn)['tools']['memory_results']
            ),
        )
    )
    rows = result.pop('results', [])
    return {**result, 'rows': rows}


def _request_capability(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    from serge.demande_capacite import poser_demande

    return poser_demande(
        conn,
        str(args.get('need') or ''),
        point=inv,
        contexte=str(args.get('context') or ''),
        resume=str(args.get('summary') or ''),
        task_id=str(args.get('task_id') or ''),
    )


def _page_read(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """Lire une page : par son adresse, ou par sa ligne dans une table.

    Avec ``table`` et ``id``, seule une page déjà en base peut être lue
    (son adresse est dans la colonne ``url``).
    """
    from serge.interpreter.rules import safe_name
    from serge.listen.page import read_page

    url = str(args.get('url') or '')
    table = str(args.get('table') or '')
    if table:
        row = conn.execute(
            f'SELECT url FROM "{safe_name(table)}" WHERE id=?',
            (str(args.get('id') or ''),),
        ).fetchone()
        if row is None:
            return {'ok': False, 'code': 'page_inconnue', 'rows': []}
        url = str(row[0])
    result = dict(
        read_page(
            url,
            int(args.get('max_lines') or 0),
            policy_en_vigueur(conn)['web'],
        )
    )
    rows = result.pop('lines', [])
    return {**result, 'rows': rows}


def _rss_read(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """Lire un flux RSS : ses pages, avec un aperçu de quelques lignes.

    Sans nombre donné par le modèle, les valeurs par défaut de la page
    Pipeline (« Outils, valeurs par défaut »).
    """
    from serge.listen.collectors import fetch_rss
    from serge.listen.page import text_lines

    pol = policy_en_vigueur(conn)
    lines = int(args.get('max_lines') or pol['tools']['feed_preview_lines'])
    rows = []
    for item in fetch_rss(
        str(args.get('url') or ''),
        'rss',
        timeout=float(pol['web']['feed_timeout_s']),
        max_items=int(args.get('max_items') or pol['tools']['feed_items']),
    ):
        apercu = text_lines(
            item['excerpt'], int(pol['web']['line_max_chars'])
        )[1][:lines]
        rows.append(
            {
                'url': item['url'],
                'title': item['title'],
                'excerpt': '\n'.join(apercu),
                'published': item['published'],
            }
        )
    return {'ok': True, 'rows': rows}


def _echo(
    _conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    return dict(args)


def _next_round(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """Compter les tours d'une boucle : « encore » sous le maximum.

    Le maximum est un nombre (``max``), ou vient d'une liste d'attentes de
    la Policy (``waits``, le nom du réglage) : autant de tours que
    d'attentes, plus le premier.

    Exemples : au plus 3 critiques d'un plan ; au tour 3, « fini ». Avec
    six attentes avant chaque rappel, sept essais.
    """
    tour = int(str(args.get('round') or '1') or 1)
    attentes = str(args.get('waits') or '').strip()
    if attentes:
        liste = setting_value(conn, attentes)
        maximum = len(liste) + 1 if isinstance(liste, list) else 1
    else:
        maximum = int(str(args.get('max') or '1') or 1)
    if tour < maximum:
        return {'suite': 'encore', 'tour_suivant': tour + 1}
    return {'suite': 'fini', 'tour_suivant': tour}


def _pass_link(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    from serge.interpreter.flow import pass_waiting

    link_id, _, source_ref = str(args.get('passage') or '').partition(':')
    task_id = pass_waiting(conn, link_id, source_ref)
    if task_id is None:
        return {'ok': False, 'code': 'rien_n_attend'}
    return {'ok': True, 'task_id': task_id}


def _ask_owners(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    from serge.tickets.demander import ask_owners

    def lancer(tool: str, tool_args: dict[str, Any]) -> dict[str, Any]:
        return run_capability(
            conn, tool_capability(conn, tool), tool, tool_args, inv
        )

    return ask_owners(conn, args, inv, lancer)


RUNNERS: dict[str, Runner] = {
    'echo': _echo,
    'receive_messages': receive_messages,
    'contact_thread': contact_thread,
    'send_message': send_message,
    'due_followups': due_followups,
    'unsubscribe_contact': unsubscribe_contact,
    'stop_contact': stop_contact,
    'contact_search': contact_search,
    'add_contact': add_contact,
    'add_contact_address': add_contact_address,
    # Raccrocher : rien à écrire ; le pont téléphonique, qui exécute
    # l'outil, coupe la ligne une fois la phrase dite (serge/voice/s2s.py).
    'hang_up': lambda _conn, _tool, _args, _inv: {'ok': True},
    'inform_owners': inform_owners,
    'ask_owners': _ask_owners,
    'pass_link': _pass_link,
    'next_round': _next_round,
    'db_read': _db_read,
    'read_row': _read_row,
    'web_search': _web_search,
    'memory_search': _memory_search,
    'request_capability': _request_capability,
    **RUNNERS_MEMOIRE,
    'page_read': _page_read,
    'rss_read': _rss_read,
    'seen_table_read': read_seen_table,
    'row_history': row_history,
    # Les gestes du chantier et de l'atelier (serge/sandbox/atelier.py).
    **RUNNERS_CHANTIER,
    'browser_action': browser_action,
    'browser_read': browser_read,
    'browser_screenshot': browser_screenshot,
    'real_browser_action': real_browser_action,
    'real_browser_read': real_browser_read,
    'real_browser_screenshot': real_browser_screenshot,
    'fake_microphone': fake_microphone,
    'human_help': human_help,
    'publish_version': publish_version,
    'server_address': server_address,
    'product_address': product_address,
    'call_api': call_api,
    'mail_read': boite_relecteur,
    'start_campaign': start_campaign,
    'follow_campaign': follow_campaign,
    'stop_campaign': stop_campaign,
    'add_prospect': add_prospect,
    'measure_test': measure_test,
    'apply_principal': apply_principal,
    'record_sale': record_sale,
    'mission': mission,
    'open_web_account': open_account,
    'change_web_password': change_password,
    'login_host_answer': login_host_answer,
    'connect_service': connect_service,
    'open_service_account': open_service_account,
    'finish_service': finish_service,
    'serge_identity': identity_read,
    'verification_messages': received_since_task,
}


class ToolError(ValueError):
    """Un outil ne peut pas être exécuté."""


def _frozen(capability_id: str) -> set[str]:
    """Les paramètres d'une capacité qui ne viennent que de la base."""
    return {
        p.name
        for cap in CAPABILITIES
        if cap.id == capability_id
        for p in cap.params
        if p.frozen
    }


def tool_capability(conn: sqlite3.Connection, tool_id: str) -> str:
    """La capacité qu'utilise un outil."""
    row = conn.execute(
        'SELECT capability_id FROM tools WHERE id=?', (tool_id,)
    ).fetchone()
    if row is None or not str(row[0] or ''):
        raise ToolError(f'outil sans capacité : {tool_id}')
    return str(row[0])


def fixed_params(
    conn: sqlite3.Connection,
    invocation_id: str,
    invocation_tool_id: int | None,
    task: Mapping[str, str],
) -> dict[str, str]:
    """Les paramètres figés d'un outil (ou de la capacité, si l'id vaut 0).

    Un outil donné partout n'a pas de lien (``None``), donc rien de figé.
    """
    out: dict[str, str] = {}
    if invocation_tool_id is None:
        return out
    settings = load_settings(conn, invocation_id)
    for name, source, value in conn.execute(
        'SELECT param_name, source, value FROM invocation_tool_params'
        ' WHERE invocation_id=? AND invocation_tool_id=?',
        (invocation_id, invocation_tool_id),
    ).fetchall():
        if source == 'task':
            out[str(name)] = task.get(str(value), '')
        elif source == 'setting':
            out[str(name)] = settings.get(str(value), '')
        else:
            out[str(name)] = str(value)
    return out


def run_capability(
    conn: sqlite3.Connection,
    capability_id: str,
    tool_id: str,
    args: Mapping[str, Any],
    invocation_id: str,
) -> dict[str, Any]:
    """Appelle la fonction du code qui porte cette capacité."""
    runner = RUNNERS.get(capability_id)
    if runner is None:
        raise ToolError(f'capacité absente du code : {capability_id}')
    return runner(conn, tool_id, dict(args), invocation_id)


def run_tool(
    conn: sqlite3.Connection,
    invocation_id: str,
    invocation_tool_id: int | None,
    tool_id: str,
    model_args: Mapping[str, Any],
    task: Mapping[str, str],
) -> dict[str, Any]:
    """Exécute un outil : les paramètres figés passent devant ceux du modèle.

    Un outil donné partout (sans lien, donc sans paramètre figé) reçoit le
    numéro de la tâche : « Demander une nouvelle capacité » gèle sa tâche.
    """
    capability = tool_capability(conn, tool_id)
    # Un paramètre réservé à la base n'est jamais pris du modèle : sans
    # cela, il nommerait lui-même les secrets permis ou le compte à ouvrir.
    reserves = _frozen(capability)
    args = {
        **{k: v for k, v in model_args.items() if k not in reserves},
        **fixed_params(conn, invocation_id, invocation_tool_id, task),
    }
    if invocation_tool_id is None and task.get('task_id'):
        args['task_id'] = task['task_id']
    return run_capability(conn, capability, tool_id, args, invocation_id)


def tool_schema(
    conn: sqlite3.Connection,
    tool_id: str,
    fixed: set[str],
    invocation_id: str = '',
) -> dict[str, Any] | None:
    """Le schéma d'un outil appelable, tel qu'on le montre au modèle.

    Les paramètres figés n'y figurent pas : le modèle n'a pas à les
    choisir. Pour certaines capacités, le schéma dépend de l'invocation :
    « Lire les tables que je vois » ne propose que ses tables. ``None`` :
    l'outil ne sert à rien à cette invocation.
    """
    capability = tool_capability(conn, tool_id)
    choices = CHOICES.get(capability)
    chosen = choices(conn, invocation_id) if choices else ({}, '')
    if chosen is None:
        return None
    if capability == 'db_read':
        from serge.db.query_builder import openai_schema_for_tool

        schema = openai_schema_for_tool(conn, tool_id)
    elif capability == 'call_api':
        schema = api_schema(conn, tool_id)
    else:
        doc = conn.execute(
            'SELECT titre, doc_md FROM tools WHERE id=?', (tool_id,)
        ).fetchone()
        properties: dict[str, Any] = {}
        required: list[str] = []
        types = {
            'text': 'string',
            'number': 'number',
            'bool': 'boolean',
            'list': 'array',
        }
        for name, kind, needed, description in conn.execute(
            'SELECT name, type, required, description FROM capability_params'
            ' WHERE capability_id=? ORDER BY position',
            (capability,),
        ).fetchall():
            prop: dict[str, Any] = {
                'type': types.get(str(kind), 'string'),
                'description': str(description),
            }
            if kind == 'list':
                prop['items'] = {'type': 'string'}
            properties[str(name)] = prop
            if needed:
                required.append(str(name))
        enums, extra = chosen
        for name, values in enums.items():
            if name in properties:
                properties[name]['enum'] = values
        description = f'{doc[0]}. {doc[1]}' if doc else tool_id
        schema: dict[str, Any] = {
            'type': 'function',
            'function': {
                'name': tool_id,
                'description': f'{description} {extra}'.strip(),
                'parameters': {
                    'type': 'object',
                    'properties': properties,
                    'required': required,
                },
            },
        }
    # Un paramètre figé d'« Appeler une API » est aussi retiré sous son nom
    # du schéma (des points au lieu des crochets).
    return _without_fixed(
        schema,
        fixed | {nom_pour_le_modele(f) for f in fixed} | _frozen(capability),
    )


def _without_fixed(schema: dict[str, Any], fixed: set[str]) -> dict[str, Any]:
    """Retire du schéma les paramètres figés."""
    function: Any = schema.get('function')
    params: Any = (
        function.get('parameters') if isinstance(function, dict) else None
    )
    if not isinstance(params, dict):
        return schema
    props: Any = params.get('properties')
    if isinstance(props, dict):
        for name in fixed:
            props.pop(name, None)
    needed: Any = params.get('required')
    if isinstance(needed, list):
        params['required'] = [n for n in needed if n not in fixed]
    return schema
