#!/usr/bin/env python3
"""Mission Control : les tâches échouées à relancer (décision Q142).

Chaque échec ouvre un ticket « Tâche échouée » (``serge/interpreter/
echec.py``). Tant qu'il attend, sa tâche est ici, la plus récente
d'abord, avec son erreur, combien de fois elle a échoué, et deux
boutons : « Relancer » et « Laisser », les mêmes que sur Discord. Une
tâche relancée ou laissée sort de la liste.

La page En direct montre leur nombre sous « File d'exécution » ; un clic
ouvre cette fiche (``#/objet/file/echouees``).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from serge.interpreter.echec import BUSINESS, ERREUR, FOIS, TACHE, TYPE_ECHEC
from serge.mc.proj_objet_base import _champs
from serge.tickets.lifecycle import OPENISH

_OUVERTS = (
    f'FROM tickets WHERE type=? AND state IN ({",".join("?" * len(OPENISH))})'
)


def compte_echecs(conn: sqlite3.Connection) -> int:
    """Combien de tâches échouées attendent qu'on les relance."""
    row = conn.execute(
        f'SELECT COUNT(*) {_OUVERTS}', (TYPE_ECHEC, *sorted(OPENISH))
    ).fetchone()
    return int(row[0]) if row else 0


def _cadre(ident: str, charge: dict[str, Any], quand: str, tache: str):
    business = str(charge.get(BUSINESS) or '—')
    titre = str(charge.get(TACHE) or tache)
    acte = {'route': '/owner/api/ticket/acte'}
    return {
        'titre': titre if business == '—' else f'{titre} · {business}',
        'champs': _champs(
            [
                ('Dernier échec', quand),
                ('Combien de fois', charge.get(FOIS) or 1),
                ('L’erreur', charge.get(ERREUR) or '—'),
            ]
        ),
        'liens': [
            {
                'type': 'task',
                'id': tache,
                'titre': 'La fiche de la tâche : son journal, ses appels',
            }
        ],
        'actions': [
            {
                **acte,
                'libelle': 'Relancer',
                'charge': {'ticket_id': ident, 'acte': 'relancer'},
                'confirmer': 'Une tâche neuve, copie de celle-ci, part dans'
                ' sa file, et toute sa suite repart avec elle.',
            },
            {
                **acte,
                'libelle': 'Laisser',
                'charge': {'ticket_id': ident, 'acte': 'laisser'},
                'confirmer': 'La tâche reste en échec et sort de la liste.'
                ' Son ticket se ferme, sur Discord aussi.',
            },
        ],
    }


def project_echecs(conn: sqlite3.Connection) -> dict[str, Any]:
    """La fiche « Tâches échouées à relancer »."""
    rows = conn.execute(
        f'SELECT id, payload_json, updated_at, ref_id {_OUVERTS}'
        ' ORDER BY updated_at DESC',
        (TYPE_ECHEC, *sorted(OPENISH)),
    ).fetchall()
    cadres = []
    for ident, charge_json, quand, tache in rows:
        try:
            charge = json.loads(str(charge_json) or '{}')
        except ValueError:
            charge = {}
        cadres.append(_cadre(str(ident), charge, str(quand), str(tache)))
    return {
        'type': 'file',
        'id': 'echouees',
        'titre': 'Tâches échouées à relancer',
        'pourquoi': (
            'Chaque tâche en échec ouvre un ticket « Tâche échouée », sur'
            ' Discord et ici. « Relancer » la fait repartir avec sa suite ;'
            ' « Laisser » la garde en échec. Une invocation qui échoue'
            ' encore pour le même business ne fait pas de nouvelle ligne :'
            ' la sienne compte les échecs, et « Relancer » repart du dernier.'
        ),
        'champs': _champs([('À relancer', len(rows))]),
        'cadres': cadres
        or [{'titre': 'Rien à relancer', 'texte': 'Aucune tâche échouée.'}],
        'enfants': [],
        'preuve': '',
    }
