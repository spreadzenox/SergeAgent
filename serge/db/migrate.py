#!/usr/bin/env python3
"""Applique les migrations canon dans l’ordre. Ne sème pas le catalogue."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence

from serge.db.schema import SCHEMA_VERSION, apply_v007
from serge.db.v008 import apply_v008
from serge.db.v009 import apply_v009
from serge.db.v010 import apply_v010
from serge.db.v011 import apply_v011
from serge.db.v012 import apply_v012
from serge.db.v013 import apply_v013
from serge.db.v014 import apply_v014
from serge.db.v015 import apply_v015
from serge.db.v016 import apply_v016
from serge.db.v017 import apply_v017
from serge.db.v018 import apply_v018
from serge.db.v019 import apply_v019
from serge.db.v020 import apply_v020
from serge.db.v021 import apply_v021
from serge.db.v022 import apply_v022
from serge.db.v023 import apply_v023
from serge.db.v024 import apply_v024
from serge.db.v025 import apply_v025
from serge.db.v026 import apply_v026
from serge.db.v027 import apply_v027
from serge.db.v028 import apply_v028
from serge.db.v029 import apply_v029
from serge.db.v030 import apply_v030
from serge.db.v031 import apply_v031
from serge.db.v032 import apply_v032
from serge.db.v033 import apply_v033
from serge.db.v034 import apply_v034
from serge.db.v035 import apply_v035
from serge.db.v036 import apply_v036
from serge.db.v037 import apply_v037
from serge.db.v038 import apply_v038
from serge.db.v039 import apply_v039
from serge.db.v040 import apply_v040
from serge.db.v041 import apply_v041
from serge.db.v042 import apply_v042
from serge.db.v043 import apply_v043
from serge.db.v044 import apply_v044
from serge.db.v045 import apply_v045
from serge.db.v046 import apply_v046
from serge.db.v047 import apply_v047
from serge.db.v048 import apply_v048
from serge.db.v049 import apply_v049
from serge.db.v050 import apply_v050
from serge.db.v051 import apply_v051
from serge.db.v052 import apply_v052
from serge.db.v053 import apply_v053
from serge.db.v054 import apply_v054
from serge.db.v055 import apply_v055
from serge.db.v056 import apply_v056
from serge.db.v057 import apply_v057
from serge.db.v058 import apply_v058
from serge.db.v059 import apply_v059
from serge.db.v060 import apply_v060
from serge.db.v061 import apply_v061
from serge.db.v062 import apply_v062
from serge.db.v063 import apply_v063
from serge.db.v064 import apply_v064
from serge.db.v065 import apply_v065
from serge.db.v066 import apply_v066
from serge.db.v067 import apply_v067
from serge.db.v068 import apply_v068
from serge.db.v069 import apply_v069
from serge.db.v070 import apply_v070

ApplyFn = Callable[[sqlite3.Connection], None]
Migration = tuple[int, ApplyFn]

MIGRATIONS: tuple[Migration, ...] = (
    (7, apply_v007),
    (8, apply_v008),
    (9, apply_v009),
    (10, apply_v010),
    (11, apply_v011),
    (12, apply_v012),
    (13, apply_v013),
    (14, apply_v014),
    (15, apply_v015),
    (16, apply_v016),
    (17, apply_v017),
    (18, apply_v018),
    (19, apply_v019),
    (20, apply_v020),
    (21, apply_v021),
    (22, apply_v022),
    (23, apply_v023),
    (24, apply_v024),
    (25, apply_v025),
    (26, apply_v026),
    (27, apply_v027),
    (28, apply_v028),
    (29, apply_v029),
    (30, apply_v030),
    (31, apply_v031),
    (32, apply_v032),
    (33, apply_v033),
    (34, apply_v034),
    (35, apply_v035),
    (36, apply_v036),
    (37, apply_v037),
    (38, apply_v038),
    (39, apply_v039),
    (40, apply_v040),
    (41, apply_v041),
    (42, apply_v042),
    (43, apply_v043),
    (44, apply_v044),
    (45, apply_v045),
    (46, apply_v046),
    (47, apply_v047),
    (48, apply_v048),
    (49, apply_v049),
    (50, apply_v050),
    (51, apply_v051),
    (52, apply_v052),
    (53, apply_v053),
    (54, apply_v054),
    (55, apply_v055),
    (56, apply_v056),
    (57, apply_v057),
    (58, apply_v058),
    (59, apply_v059),
    (60, apply_v060),
    (61, apply_v061),
    (62, apply_v062),
    (63, apply_v063),
    (64, apply_v064),
    (65, apply_v065),
    (66, apply_v066),
    (67, apply_v067),
    (68, apply_v068),
    (69, apply_v069),
    (70, apply_v070),
)


class MigrateError(ValueError):
    """Canon plus récent que le code, ou trou dans la chaîne."""


def read_version(connection: sqlite3.Connection) -> int:
    """Version tamponnée, ou 0 si la table n’existe pas encore.

    Args:
        connection: Connexion SQLite.

    Returns:
        Entier ≥ 0.
    """
    try:
        row = connection.execute(
            'SELECT MAX(version) FROM schema_version'
        ).fetchone()
    except sqlite3.OperationalError:
        return 0
    if row is None or row[0] is None:
        return 0
    return int(row[0])


def stamp(connection: sqlite3.Connection, version: int) -> None:
    """Écrit la tête du schéma (une ligne).

    Args:
        connection: Connexion (commit par l’appelant).
        version: Version appliquée.
    """
    connection.execute('DELETE FROM schema_version')
    connection.execute(
        'INSERT INTO schema_version(version, applied_at)'
        " VALUES(?, datetime('now'))",
        (version,),
    )


def apply_pending(
    connection: sqlite3.Connection,
    migrations: Sequence[Migration] | None = None,
    head: int | None = None,
) -> int:
    """Enchaîne les migrations manquantes, puis s’arrête.

    Une base vide (version 0) absorbe la première migration même si
    son numéro n’est pas 1 (socle v7). Ensuite : strictement +1.

    Chaque déploiement redémarre plusieurs services, qui ouvrent tous la
    base au même moment. Les migrations manquantes passent donc dans une
    seule transaction, qui prend dès son début le verrou d'écriture de
    SQLite (``BEGIN IMMEDIATE``) : un service qui arrive pendant ce temps
    attend (au plus le délai de sa connexion, 30 secondes dans
    ``open_db``), relit la version sous le verrou, la trouve à jour et ne
    fait rien. Si une migration échoue, tout est annulé : la base garde
    la version qu'elle avait.

    Sans ce verrou (6 décembre 2026, version 69) : deux services lisent la
    version 68, tous deux ajoutent la colonne ``lessons.task_id``, et le
    second s'arrête sur « duplicate column name ».

    Args:
        connection: Connexion. Ce qu'elle avait en cours est validé avant
            les migrations, et les migrations sont validées ici.
        migrations: Chaîne (défaut : ``MIGRATIONS``).
        head: Version du code (défaut : ``SCHEMA_VERSION``).

    Returns:
        Version atteinte.

    Raises:
        MigrateError: DB plus récente que le code, ou trou après le socle.
    """
    chain = tuple(migrations) if migrations is not None else MIGRATIONS
    target = SCHEMA_VERSION if head is None else head
    if chain and chain[-1][0] != target:
        raise MigrateError(
            f'tête des migrations {chain[-1][0]} ≠ code v{target}'
        )
    if read_version(connection) == target:
        return target
    # En mode « autocommit », Python n'ouvre ni ne valide plus rien de
    # lui-même : sinon ``executescript``, dont la plupart des migrations se
    # servent, validerait la transaction et rendrait le verrou au milieu.
    mode = connection.autocommit
    connection.autocommit = True
    try:
        connection.execute('BEGIN IMMEDIATE')
        have = read_version(connection)
        if have > target:
            raise MigrateError(
                f'canon v{have} plus récent que le code v{target}'
            )
        for version, apply in chain:
            if version <= have:
                continue
            if have != 0 and version != have + 1:
                raise MigrateError(f'trou de migration : {have} → {version}')
            apply(connection)
            stamp(connection, version)
            have = version
        connection.execute('COMMIT')
    finally:
        # Après une erreur, la transaction est encore ouverte, sauf si
        # SQLite l'a déjà annulée lui-même (disque plein, par exemple).
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        connection.autocommit = mode
    return have
