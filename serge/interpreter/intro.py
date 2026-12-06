#!/usr/bin/env python3
"""Ce qu'une invocation apprend sur elle-même : sa place, et ses leçons.

Le bloc « Qui est Serge » est fabriqué à chaque appel, à partir de la
base : la présentation de Serge (``serge_texts``), la chaîne des étapes de son
pipeline (``pipeline_steps``), l'étape de l'invocation, et ce qui vient juste avant
et juste après elle, lu dans les liens et les déclencheurs. Il est donc
toujours à jour, sans rien d'écrit pour une invocation en particulier.

Les leçons sont d'abord celles qu'elle a reçues (``lesson_recipients``,
décision Q140), les plus récentes d'abord, au plus le plafond de la page
Policy ; puis les anciennes leçons sans destinataire, rattachées à
l'invocation (portée ``invocation:<id>``), à son étape (``etape:<id>``) ou
à tout Serge (``global``), les plus fiables d'abord. Seule une leçon gardée
par un humain (statut ``active``) est donnée : une leçon proposée attend
son ticket « Leçon », et une leçon dépassée ou expirée n'est jamais donnée.

Suivent ses notes de l'épisode en cours sur ce business, prises à chaud et
pas encore relues, puis l'invitation à en prendre.
"""

from __future__ import annotations

import sqlite3

from serge.horloge import iso_utc
from serge.memory.notes import own_notes, task_venture
from serge.memory.recipients import plafond


def _titles(conn: sqlite3.Connection, sql: str, args: tuple) -> list[str]:
    return [
        f'« {title or other} »' + (f' (« {link} »)' if link else '')
        for title, other, link in conn.execute(sql, args).fetchall()
    ]


def serge_text(conn: sqlite3.Connection, ident: str, **values: object) -> str:
    """Un texte envoyé au modèle, tel qu'il est en base (page Pipeline).

    Ses repères sont remplacés par ``values``. Exemple :
    ``serge_text(conn, 'format_retry', erreurs='champ manquant')``
    remplace ``{erreurs}``. Un texte vide ou absent rend ``''`` : il n'est
    pas envoyé.
    """
    row = conn.execute(
        'SELECT body FROM serge_texts WHERE id=?', (ident,)
    ).fetchone()
    body = str(row[0]).strip() if row else ''
    for name, value in values.items():
        body = body.replace('{' + name + '}', str(value))
    return body


def serge_intro(
    conn: sqlite3.Connection, invocation_id: str, title: str, step_id: str
) -> str:
    """Le bloc « Qui est Serge » et « Ta place » d'une invocation."""
    parts: list[str] = []
    intro = serge_text(conn, 'presentation')
    # La chaîne est celle du pipeline de l'invocation ; hors étape, celle
    # du premier pipeline.
    steps = conn.execute(
        'SELECT id, titre FROM pipeline_steps WHERE pipeline_id=COALESCE('
        '(SELECT pipeline_id FROM pipeline_steps WHERE id=?),'
        ' (SELECT id FROM pipelines ORDER BY rang, id LIMIT 1), pipeline_id)'
        ' ORDER BY rang',
        (step_id,),
    ).fetchall()
    chain = ' → '.join(
        f'{n}. {titre or ident}' for n, (ident, titre) in enumerate(steps, 1)
    )
    if chain:
        intro += f'\n\nLa chaîne : {chain}.'
    if intro.strip():
        parts.append(f'# Qui est Serge\n{intro.strip()}')
    place = f'Tu es « {title} »'
    for n, (ident, titre) in enumerate(steps, 1):
        if ident == step_id:
            place += f', dans l’étape {n} « {titre or ident} »'
    lines = [place + '.']
    before = _titles(
        conn,
        'SELECT i.title, i.id, l.title FROM links l'
        ' JOIN invocations i ON i.id=l.from_invocation_id'
        " WHERE l.to_invocation_id=? AND l.enabled=1 AND l.deleted_at=''"
        " AND i.deleted_at='' ORDER BY l.id",
        (invocation_id,),
    )
    before += [
        f'le déclencheur « {t} »'
        for (t,) in conn.execute(
            'SELECT title FROM triggers WHERE invocation_id=? AND enabled=1'
            " AND deleted_at='' ORDER BY id",
            (invocation_id,),
        ).fetchall()
    ]
    if before:
        lines.append('Avant toi : ' + ' ; '.join(before) + '.')
    after = _titles(
        conn,
        'SELECT i.title, i.id, l.title FROM links l'
        ' JOIN invocations i ON i.id=l.to_invocation_id'
        " WHERE l.from_invocation_id=? AND l.enabled=1 AND l.deleted_at=''"
        " AND i.deleted_at='' ORDER BY l.id",
        (invocation_id,),
    )
    lines.append(
        'Après toi : ' + ' ; '.join(after) + '.'
        if after
        else 'Après toi : rien ; ta réponse est écrite en base.'
    )
    parts.append('# Ta place\n' + '\n'.join(lines))
    return '\n\n'.join(parts)


PORTEES = {
    'recue': '',
    'invocation': 'pour toi',
    'etape': 'pour ton étape',
    'global': 'pour tout Serge',
}


def lessons_for(
    conn: sqlite3.Connection, invocation_id: str, step_id: str, limit: int
) -> tuple[list[tuple[str, float, str]], int]:
    """Ses leçons gardées par un humain et leur nombre total : celles
    qu'elle a reçues, les plus récentes d'abord (au plus le plafond), puis
    les anciennes sans destinataire, les plus fiables d'abord.

    Returns:
        ``([(énoncé, fiabilité, portée)], total)`` ; la portée vaut
        ``recue``, ``invocation``, ``etape`` ou ``global``.
    """
    vivante = "l.status='active' AND (l.expires_at='' OR l.expires_at>?)"
    maintenant = iso_utc()
    recues = conn.execute(
        'SELECT l.statement, l.confidence FROM lesson_recipients r'
        ' JOIN lessons l ON l.id=r.lesson_id WHERE r.invocation_id=?'
        f" AND r.kept_at<>'' AND {vivante}"
        ' ORDER BY r.kept_at DESC, r.rowid DESC LIMIT ?',
        (invocation_id, maintenant, plafond(conn)),
    ).fetchall()
    scopes = (f'invocation:{invocation_id}', f'etape:{step_id}', 'global')
    where = (
        f' FROM lessons l WHERE {vivante} AND l.scope IN (?,?,?) AND NOT'
        ' EXISTS (SELECT 1 FROM lesson_recipients r WHERE r.lesson_id=l.id)'
    )
    args = (maintenant, *scopes)
    anciennes = conn.execute(
        'SELECT l.statement, l.confidence, l.scope'
        + where
        + ' ORDER BY CASE l.scope WHEN ? THEN 0 WHEN ? THEN 1 ELSE 2 END,'
        ' l.confidence DESC, l.id LIMIT ?',
        (*args, scopes[0], scopes[1], limit),
    ).fetchall()
    total = len(recues) + int(
        conn.execute('SELECT COUNT(*)' + where, args).fetchone()[0]
    )
    rows = [(str(s), float(c), 'recue') for s, c in recues] + [
        (str(s), float(c), str(scope).split(':')[0])
        for s, c, scope in anciennes
    ]
    return rows[:limit], total


def lessons_block(
    conn: sqlite3.Connection,
    invocation_id: str,
    step_id: str,
    task_id: str,
    limit: int,
    peut_noter: bool = False,
) -> str:
    """Ses leçons, données d'office, puis ses notes de l'épisode en cours et
    l'invitation à en prendre (décision Q140).

    ``peut_noter`` : l'invocation peut appeler des outils, donc « Prendre
    une note » ; elle reçoit alors ses notes et l'invitation (texte
    ``lecons_a_noter``), même sans leçon. Le nombre de leçons données et
    laissées de côté est noté dans ``task_seen_tables`` (table
    ``lessons``), pour la fiche de la tâche.
    """
    parts: list[str] = []
    rows, total = lessons_for(conn, invocation_id, step_id, limit)
    if total:
        left = max(0, total - len(rows))
        conn.execute(
            'INSERT OR REPLACE INTO task_seen_tables(task_id, table_name,'
            " rows_given, rows_left_out) VALUES(?, 'lessons', ?, ?)",
            (task_id, len(rows), left),
        )
        entete = serge_text(conn, 'lecons_entete')
        parts += ['## Tes leçons', *([entete] if entete else [])]
        parts += [
            f'- {statement}'
            + (f' ({PORTEES[scope]})' if PORTEES[scope] else '')
            for statement, _, scope in rows
        ]
        if left:
            parts.append(f'({left} autres leçons ne sont pas montrées.)')
    if not peut_noter:
        return '\n'.join(parts)
    notes = own_notes(conn, invocation_id, task_venture(conn, task_id), limit)
    if notes:
        entete = serge_text(conn, 'notes_entete')
        parts += [
            *([''] if parts else []),
            '## Tes notes de l’épisode en cours',
            *([entete] if entete else []),
            *(f'- {note}' for note in notes),
        ]
    noter = serge_text(conn, 'lecons_a_noter')
    if noter:
        parts += [*([''] if parts else []), noter]
    return '\n'.join(parts)
