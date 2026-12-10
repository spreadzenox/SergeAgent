#!/usr/bin/env python3
"""Une tâche en échec prévient Julien et Clem (décision Q142).

Chaque échec ouvre un ticket « Tâche échouée » (type ``TACHE_ECHOUEE``), sur
Discord et dans Mission Control (page En direct, « Échouées à
relancer »). « Relancer » fait repartir la tâche avec sa suite, comme
« Repartir d'ici » ; « Laisser » ferme le ticket, la tâche reste en
échec.

Une relève qui échoue toutes les deux minutes n'envoie pas trente
messages par heure : tant que le ticket d'une invocation et d'un business
attend, les échecs suivants le mettent à jour (la dernière erreur,
combien de fois), et « Relancer » repart du dernier. Exemple : « Lire un
flux » échoue 12 fois pour le même business pendant la nuit ; le matin,
un seul ticket dit « 12 fois » et la dernière erreur.
"""

from __future__ import annotations

import json
import sqlite3

from serge.db.store import utcnow
from serge.interpreter.tasks import task_lane, task_pipeline
from serge.tickets.lifecycle import OPENISH, create_ticket, publish
from serge.tickets.shared import record_event
from serge.tickets.types import ticket_types
from serge.trial import lane

TYPE_ECHEC = 'TACHE_ECHOUEE'
# Les champs de la carte (``fields`` de ce type en base).
TACHE, BUSINESS, ERREUR, FOIS = (
    'La tâche',
    'Le business',
    'L’erreur',
    'Combien de fois',
)


def prevenir_echec(conn: sqlite3.Connection, task_id: str, error: str) -> str:
    """Ouvre le ticket d'un échec, ou met à jour celui qui attend déjà
    pour la même invocation et le même business ; rend son id."""
    row = conn.execute(
        "SELECT t.invocation_id, COALESCE(NULLIF(i.title, ''),"
        " t.invocation_id), COALESCE(p.value, ''), COALESCE(v.name, '')"
        ' FROM tasks t LEFT JOIN invocations i ON i.id=t.invocation_id'
        ' LEFT JOIN task_params p'
        " ON p.task_id=t.id AND p.name='venture_id'"
        ' LEFT JOIN ventures v ON v.id=p.value WHERE t.id=?',
        (task_id,),
    ).fetchone()
    if row is None:
        return ''
    invocation, titre, venture, nom = map(str, row)
    trial_run = task_lane(conn, task_id)[0]
    charge = {
        'invocation': invocation,
        TACHE: titre,
        BUSINESS: nom or '—',
        ERREUR: error[:1000],
        FOIS: 1,
    }
    trous = ','.join('?' * len(OPENISH))
    ouvert = conn.execute(
        f'SELECT id, payload_json FROM tickets WHERE type=?'
        f' AND state IN ({trous}) AND venture_id=? AND trial=?'
        " AND json_extract(payload_json, '$.invocation')=?",
        (
            TYPE_ECHEC,
            *sorted(OPENISH),
            venture,
            int(bool(trial_run)),
            invocation,
        ),
    ).fetchone()
    if ouvert:
        ancien = json.loads(str(ouvert[1]) or '{}')
        charge[FOIS] = int(ancien.get(FOIS) or 1) + 1
        # La carte Discord se redessine quand le ticket change.
        conn.execute(
            'UPDATE tickets SET payload_json=?, ref_id=?, task_id=?,'
            ' updated_at=? WHERE id=?',
            (
                json.dumps(charge, ensure_ascii=False),
                task_id,
                task_id,
                utcnow(),
                ouvert[0],
            ),
        )
        record_event(
            conn, str(ouvert[0]), 'serge', 'echec.encore', {'task': task_id}
        )
        return str(ouvert[0])
    pour = f' pour {nom}' if nom else ''
    # Dans le couloir de la tâche : un ticket d'essai le dit, un ticket du
    # B2C aussi, et le ticket garde la tâche (« Repartir d'ici » le ferme).
    with lane(trial_run, task_id, task_pipeline(conn, task_id)):
        ticket_id = create_ticket(
            conn,
            ticket_types(conn),
            TYPE_ECHEC,
            f'Tâche échouée : « {titre} »{pour}',
            charge,
        )
    conn.execute(
        "UPDATE tickets SET ref_table='tasks', ref_id=?, venture_id=?"
        ' WHERE id=?',
        (task_id, venture, ticket_id),
    )
    publish(conn, ticket_id)
    return ticket_id


def relancer(conn: sqlite3.Connection, ticket_id: str, task_id: str) -> str:
    """« Relancer » : la tâche repart avec sa suite ; rend la tâche neuve.

    Une relance refusée (son invocation est éteinte, par exemple) ouvre un
    ticket d'information avec la raison, et la tâche reste en échec.
    """
    from serge.interpreter.restart import RestartError, restart_from

    try:
        nouvelle = restart_from(conn, task_id)
    except RestartError as exc:
        record_event(
            conn,
            ticket_id,
            'serge',
            'echec.relance_refusee',
            {'raison': str(exc)},
        )
        refus = create_ticket(
            conn,
            ticket_types(conn),
            'FYI',
            'Une tâche échouée n’a pas pu repartir',
            {'contenu': f'Tâche {task_id} : {exc}.'},
        )
        publish(conn, refus)
        return ''
    record_event(
        conn, ticket_id, 'serge', 'echec.relancee', {'task': nouvelle}
    )
    return nouvelle
