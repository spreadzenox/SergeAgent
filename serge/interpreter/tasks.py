#!/usr/bin/env python3
"""La file des tâches : une tâche lance une invocation avec ses paramètres.

Chaque file (``conversations``, ``works``) est vidée par son propre
programme, une tâche après l'autre, la plus prioritaire d'abord.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping
from typing import Any

from serge.db.store import utcnow


class TaskError(ValueError):
    """Une tâche ne peut pas être créée."""


# « Cette tâche démarre un essai » : l'essai porte le numéro de la tâche.
SELF = 'self'


def task_key(
    invocation_id: str,
    origin: str,
    origin_ref: str,
    params: Mapping[str, Any],
    rerun: str = '',
) -> str:
    """Clé stable d'une tâche : la même demande donne toujours la même clé.

    Exemple : le lien ``l1`` qui passe la ligne ``v_3`` produit toujours la
    même clé, même après un redémarrage ; la tâche n'est donc jamais créée
    deux fois. La marque d'un redémarrage (« Repartir d'ici ») entre dans
    la clé : la suite d'une tâche rejouée est faite de tâches neuves.
    """
    parts = [invocation_id, origin, origin_ref, sorted(params.items())]
    blob = json.dumps(
        [*parts, rerun] if rerun else parts,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()[:32]


def enqueue_task(
    conn: sqlite3.Connection,
    invocation_id: str,
    params: Mapping[str, Any] | None = None,
    *,
    origin: str = '',
    origin_ref: str = '',
    not_before: str = '',
    key: str = '',
    trial_run: str = '',
    parent: str = '',
    rerun: str = '',
) -> str | None:
    """Ajoute une tâche à la file de son invocation.

    La file et la priorité sont lues sur l'invocation au moment de la
    création. Une invocation éteinte ou supprimée ne reçoit pas de tâche.
    ``trial_run`` : l'essai dont elle fait partie (vide : le vrai
    pipeline ; ``SELF`` : elle démarre un essai, qui porte son numéro) ;
    ``parent`` : la tâche qui la crée ; ``rerun`` : la marque d'un
    redémarrage, héritée de sa mère.

    Returns:
        L'id de la tâche, celui de la tâche déjà existante pour la même
        clé (ou qui attend déjà pour le même ``single_pending_param``), ou
        ``None`` si l'invocation ne peut pas être lancée.

    Raises:
        TaskError: Invocation inconnue.
    """
    row = conn.execute(
        'SELECT queue_id, priority, enabled, deleted_at, single_pending_param'
        ' FROM invocations WHERE id=?',
        (invocation_id,),
    ).fetchone()
    if row is None:
        raise TaskError(f'invocation inconnue : {invocation_id}')
    if not int(row[2]) or str(row[3] or ''):
        return None
    values = {
        str(k): '' if v is None else str(v) for k, v in (params or {}).items()
    }
    # Une seule tâche en attente par valeur de ce paramètre : deux messages
    # d'un contact coup sur coup ne créent qu'une réponse, qui lit tout le
    # fil.
    single = str(row[4] or '')
    if single and values.get(single):
        waiting = conn.execute(
            'SELECT t.id FROM tasks t JOIN task_params p ON p.task_id=t.id'
            " WHERE t.invocation_id=? AND t.status='ready' AND p.name=?"
            ' AND p.value=? LIMIT 1',
            (invocation_id, single, values[single]),
        ).fetchone()
        if waiting is not None:
            return str(waiting[0])
    idem = key or task_key(invocation_id, origin, origin_ref, values, rerun)
    found = conn.execute(
        'SELECT id FROM tasks WHERE idempotency_key=?', (idem,)
    ).fetchone()
    if found is not None:
        return str(found[0])
    # L'id vient de l'empreinte de la clé entière : deux clés qui commencent
    # pareil (les appels « appel:cdr_20261008T16… » et
    # « appel:cdr_20261008T17… ») ne donnent jamais le même id.
    task_id = f't_{hashlib.sha256(idem.encode("utf-8")).hexdigest()[:20]}'
    try:
        conn.execute(
            'INSERT INTO tasks(id, invocation_id, queue_id, priority, status,'
            ' not_before, origin, origin_ref, idempotency_key, created_at,'
            ' trial_run, parent_id, rerun) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                task_id,
                invocation_id,
                str(row[0]),
                int(row[1]),
                'ready',
                not_before,
                origin,
                origin_ref,
                idem,
                utcnow(),
                task_id if trial_run == SELF else trial_run,
                parent,
                rerun,
            ),
        )
    except sqlite3.IntegrityError:
        # Les deux files lancent les mêmes déclencheurs horaires : l'autre
        # vient d'écrire la même tâche, entre notre lecture et notre
        # écriture. C'est la même tâche.
        found = conn.execute(
            'SELECT id FROM tasks WHERE idempotency_key=?', (idem,)
        ).fetchone()
        if found is None:
            raise
        return str(found[0])
    for name, value in values.items():
        conn.execute(
            'INSERT INTO task_params(task_id, name, value) VALUES(?,?,?)',
            (task_id, name, value),
        )
    return task_id


def task_lane(conn: sqlite3.Connection, task_id: str) -> tuple[str, str]:
    """L'essai d'une tâche (vide : le vrai pipeline) et la marque de son
    redémarrage (vide : la chaîne d'origine)."""
    row = conn.execute(
        'SELECT trial_run, rerun FROM tasks WHERE id=?', (task_id,)
    ).fetchone()
    return (str(row[0]), str(row[1])) if row else ('', '')


def task_pipeline(conn: sqlite3.Connection, task_id: str) -> str:
    """Le pipeline de l'étape de son invocation, ou ``''`` (hors étape)."""
    row = conn.execute(
        'SELECT s.pipeline_id FROM tasks t'
        ' JOIN invocations i ON i.id=t.invocation_id'
        ' JOIN pipeline_steps s ON s.id=i.step_id WHERE t.id=?',
        (task_id,),
    ).fetchone()
    return str(row[0]) if row else ''


def task_params(conn: sqlite3.Connection, task_id: str) -> dict[str, str]:
    """Les paramètres d'une tâche."""
    return {
        str(name): str(value)
        for name, value in conn.execute(
            'SELECT name, value FROM task_params WHERE task_id=?', (task_id,)
        ).fetchall()
    }


def next_task(
    conn: sqlite3.Connection, queue_id: str, now: str, *, llm: bool = True
) -> str | None:
    """La tâche prête la plus prioritaire de cette file, ou ``None``.

    Une tâche est prête si sa date « pas avant » est passée, si son
    invocation est allumée, et si l'étape de l'invocation et son pipeline
    ne sont pas coupés.
    Avec ``llm`` faux (plafond de dépense du jour atteint), les tâches des
    invocations LLM attendent le lendemain.
    """
    no_llm = '' if llm else " AND i.type<>'llm'"
    row = conn.execute(
        'SELECT t.id FROM tasks t'
        ' JOIN invocations i ON i.id=t.invocation_id'
        ' LEFT JOIN pipeline_steps s ON s.id=i.step_id'
        ' LEFT JOIN pipelines p ON p.id=s.pipeline_id'
        " WHERE t.queue_id=? AND t.status='ready'"
        " AND (t.not_before='' OR t.not_before<=?)"
        " AND i.enabled=1 AND i.deleted_at=''"
        ' AND COALESCE(s.enabled, 1)=1 AND COALESCE(p.enabled, 1)=1'
        f'{no_llm}'
        ' ORDER BY t.priority DESC, t.created_at, t.id LIMIT 1',
        (queue_id, now),
    ).fetchone()
    return str(row[0]) if row else None


def start_task(conn: sqlite3.Connection, task_id: str) -> bool:
    """Passe une tâche prête en cours. Faux si elle ne l'était plus."""
    cursor = conn.execute(
        "UPDATE tasks SET status='running', started_at=?,"
        " attempts=attempts+1 WHERE id=? AND status='ready'",
        (utcnow(), task_id),
    )
    return cursor.rowcount == 1


def finish_task(
    conn: sqlite3.Connection, task_id: str, *, error: str = ''
) -> None:
    """Termine une tâche : ``done``, ou ``failed`` avec la raison."""
    conn.execute(
        'UPDATE tasks SET status=?, last_error=?, finished_at=? WHERE id=?',
        ('failed' if error else 'done', error[:500], utcnow(), task_id),
    )


def cancel_task(conn: sqlite3.Connection, task_id: str, reason: str) -> bool:
    """Annule une tâche en attente, ou gelée. Faux sinon.

    Une tâche en cours ne s'annule pas : elle finit ce qu'elle a commencé
    (ou s'arrête par le coupe-circuit).
    """
    from serge.horloge import iso_utc

    cursor = conn.execute(
        "UPDATE tasks SET status='cancelled', finished_at=?, last_error=?"
        " WHERE id=? AND status IN ('ready', 'blocked')",
        (iso_utc(), reason, task_id),
    )
    return cursor.rowcount == 1


# Le paramètre d'une tâche qui porte les réponses de Julien à ses demandes :
# le modèle le lit dans « Paramètres de la tâche » quand elle repart.
REPONSES = 'reponses_de_julien'


def freeze_task(
    conn: sqlite3.Connection, task_id: str, ticket_id: str, waiting: str = ''
) -> None:
    """Gèle une tâche : elle attend la réponse de Julien au ticket, ou ce
    que dit ``waiting`` (« en attente du service « mapbox » »).

    Elle n'a rien écrit (ses écritures ne partent qu'à la fin) ; elle
    repartira du début, avec la réponse (``thaw_task``).
    """
    raison = (
        waiting or f'en attente de la réponse de Julien (ticket {ticket_id})'
    )
    conn.execute(
        "UPDATE tasks SET status='blocked', started_at='', last_error=?"
        ' WHERE id=?',
        (raison, task_id),
    )


def thaw_task(conn: sqlite3.Connection, task_id: str, reponse: str) -> bool:
    """Fait repartir une tâche gelée, avec la réponse de Julien.

    La réponse s'ajoute à celles déjà reçues (paramètre
    ``reponses_de_julien``). Faux si la tâche n'était pas gelée.
    """
    cursor = conn.execute(
        "UPDATE tasks SET status='ready', last_error='', not_before=''"
        " WHERE id=? AND status='blocked'",
        (task_id,),
    )
    if cursor.rowcount != 1:
        return False
    avant = task_params(conn, task_id).get(REPONSES, '')
    conn.execute(
        'DELETE FROM task_params WHERE task_id=? AND name=?',
        (task_id, REPONSES),
    )
    conn.execute(
        'INSERT INTO task_params(task_id, name, value) VALUES(?,?,?)',
        (task_id, REPONSES, '\n\n'.join(r for r in (avant, reponse) if r)),
    )
    return True
