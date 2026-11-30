#!/usr/bin/env python3
"""Le couloir d'une tâche : son essai, et son pipeline.

Ce qu'un essai lit, écrit et lance est à part.

Une tâche est soit du vrai pipeline, soit d'un essai (``tasks.trial_run``
porte le numéro de son essai). Pendant qu'elle tourne, ce fichier dit dans
quel couloir on est, et tout le reste suit, sans rien savoir d'une
invocation :

- une ligne écrite par une tâche d'essai est marquée (``trial`` à 1) dans
  les tables qui ont cette colonne ; les autres lignes suivent leur
  business, par leur ``venture_id`` ;
- une lecture ne rend que les lignes du couloir (``lane_clause``) ;
- une tâche créée pour une ligne est du couloir de cette ligne, sinon de
  la tâche qui l'a créée (``run_for_row``).

Exemple : « Choisir les business » ne voit jamais la calculatrice d'un
essai, et une page lue par l'essai n'est pas « déjà gardée » pour la
vraie écoute. Démarrer et arrêter un essai : ``serge/trial_run.py``.

Le pipeline suit la même mécanique (décision Q131). Une tâche dont
l'invocation est d'une étape du B2C ne lit que les business du B2C, dans
les tables qui portent ``pipeline_id`` (le registre des business), et un
business qu'elle écrit est marqué B2C ; de même pour le B2B. Une
invocation hors étape (un ticket, un compte web) n'est d'aucun pipeline :
elle voit tout. Exemple : « Choisir les business » du B2B ne voit jamais
une idée du B2C, et une idée du B2C n'est pas un doublon d'un business du
B2B. Une ligne écrite d'un pipeline ne lance jamais l'invocation d'une
étape de l'autre (``same_pipeline``) : une vente d'un produit du B2C ne
réveille que l'enregistrement de vente du B2C.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

# Le drapeau qui porte le numéro de l'essai en cours.
FLAG = 'essai_en_cours'
# Une tâche d'essai lancée hors de tout essai en cours. Exemple :
# « Supprimer de Stripe » sur la calculatrice d'un essai déjà arrêté.
NO_RUN = 'sans'

# La tâche en cours : son essai (vide : le vrai pipeline) et son numéro.
# Une file exécute une tâche à la fois ; le pont téléphonique mène
# plusieurs appels, chacun dans son propre contexte.
_RUN: ContextVar[str] = ContextVar('trial_run', default='')
_TASK: ContextVar[str] = ContextVar('trial_task', default='')
# Le pipeline de l'étape de son invocation (vide : hors étape).
_PIPELINE: ContextVar[str] = ContextVar('task_pipeline', default='')


def current_run() -> str:
    """L'essai de la tâche en cours, ou ``''`` (le vrai pipeline)."""
    return _RUN.get()


def current_task() -> str:
    """Le numéro de la tâche en cours, ou ``''``."""
    return _TASK.get()


def in_trial() -> bool:
    return bool(_RUN.get())


def current_pipeline() -> str:
    """Le pipeline de la tâche en cours, ou ``''`` (hors étape)."""
    return _PIPELINE.get()


@contextmanager
def lane(
    trial_run: str, task_id: str = '', pipeline: str = ''
) -> Iterator[None]:
    """Le temps d'une tâche (ou d'un appel), on est dans son couloir."""
    if not re.fullmatch(r'[a-z0-9_]*', pipeline):
        raise ValueError(f'pipeline mal nommé : {pipeline}')
    run, task = _RUN.set(trial_run), _TASK.set(task_id)
    chaine = _PIPELINE.set(pipeline)
    try:
        yield
    finally:
        _RUN.reset(run)
        _TASK.reset(task)
        _PIPELINE.reset(chaine)


def active_run(conn: sqlite3.Connection) -> str:
    """Le numéro de l'essai en cours, ou ``''`` s'il n'y en a pas."""
    row = conn.execute(
        'SELECT value FROM runtime_flags WHERE name=?', (FLAG,)
    ).fetchone()
    return str(row[0]) if row else ''


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(r[1]) for r in conn.execute(f'PRAGMA table_info("{table}")')}


def lane_clause(
    conn: sqlite3.Connection,
    table: str,
    alias: str = '',
    trial: bool | None = None,
) -> str:
    """La condition SQL qui ne garde que les lignes du couloir, ou ``''``.

    Une table qui a la colonne ``trial`` est filtrée dessus ; une table
    qui a ``venture_id`` suit son business ; les autres n'ont pas de
    couloir (les canaux, les réglages…). Si la tâche a un pipeline, une
    table qui a ``pipeline_id`` est filtrée dessus, et une table qui a
    ``venture_id`` écarte les lignes des business d'un autre pipeline (une
    ligne sans business reste). Exemple, dans le vrai pipeline, pour une
    tâche du B2C : ``"ventures"."trial"=0 AND
    "ventures"."pipeline_id"='b2c'`` ; pour une demande d'un client, elle
    ne voit que celles des business du B2C.
    """
    name = f'"{alias or table}"'
    columns = _columns(conn, table)
    essai = in_trial() if trial is None else trial
    clauses = []
    if 'trial' in columns:
        clauses.append(f'{name}."trial"={int(essai)}')
    elif 'venture_id' in columns:
        word = 'IN' if essai else 'NOT IN'
        clauses.append(
            f'{name}."venture_id" {word}'
            ' (SELECT id FROM ventures WHERE trial=1)'
        )
    pipeline = _PIPELINE.get()
    if pipeline and 'pipeline_id' in columns:
        clauses.append(f'{name}."pipeline_id"=\'{pipeline}\'')
    elif pipeline and 'venture_id' in columns:
        clauses.append(
            f'{name}."venture_id" NOT IN (SELECT id FROM ventures'
            f" WHERE pipeline_id<>'{pipeline}')"
        )
    return ' AND '.join(clauses)


def row_in_trial(
    conn: sqlite3.Connection, row: Mapping[str, Any]
) -> bool | None:
    """Cette ligne est-elle d'un essai ? ``None`` : elle ne le dit pas."""
    if row.get('trial') is not None:
        return bool(int(row['trial'] or 0))
    venture = str(row.get('venture_id') or '')
    if not venture:
        return None
    found = conn.execute(
        'SELECT trial FROM ventures WHERE id=?', (venture,)
    ).fetchone()
    return bool(int(found[0])) if found else None


def run_for_row(
    conn: sqlite3.Connection, row: Mapping[str, Any], inherited: str
) -> str:
    """L'essai d'une tâche créée pour cette ligne (``''`` : le vrai).

    La ligne décide si elle le dit (un e-mail reçu d'un contact d'essai
    lance une tâche d'essai, même relevé par une vraie tâche) ; sinon la
    tâche hérite du couloir de celle qui l'a créée.
    """
    essai = row_in_trial(conn, row)
    if essai is None:
        return inherited
    if not essai:
        return ''
    return inherited or active_run(conn) or NO_RUN


def row_pipeline(conn: sqlite3.Connection, row: Mapping[str, Any]) -> str:
    """Le pipeline d'une ligne : le sien (``pipeline_id``), sinon celui de
    son business ; ``''`` : elle ne le dit pas."""
    if row.get('pipeline_id'):
        return str(row['pipeline_id'])
    venture = str(row.get('venture_id') or '')
    if not venture:
        return ''
    found = conn.execute(
        'SELECT pipeline_id FROM ventures WHERE id=?', (venture,)
    ).fetchone()
    return str(found[0] or '') if found else ''


def same_pipeline(
    conn: sqlite3.Connection, invocation_id: str, row: Mapping[str, Any]
) -> bool:
    """Cette ligne peut-elle lancer cette invocation ? Non si elles sont
    de deux pipelines ; une invocation hors étape, ou une ligne qui ne dit
    pas son pipeline, passe toujours."""
    theirs = row_pipeline(conn, row)
    if not theirs:
        return True
    mine = conn.execute(
        'SELECT s.pipeline_id FROM invocations i'
        ' JOIN pipeline_steps s ON s.id=i.step_id WHERE i.id=?',
        (invocation_id,),
    ).fetchone()
    return mine is None or str(mine[0]) == theirs


def mark(
    conn: sqlite3.Connection, table: str, values: Mapping[str, Any]
) -> dict[str, Any]:
    """Les valeurs d'une ligne nouvelle, marquée si on est dans un essai,
    et du pipeline de la tâche si la table le porte."""
    columns = _columns(conn, table)
    out = dict(values)
    if in_trial() and 'trial' in columns:
        out['trial'] = 1
    pipeline = _PIPELINE.get()
    if pipeline and 'pipeline_id' in columns:
        out['pipeline_id'] = pipeline
    return out
