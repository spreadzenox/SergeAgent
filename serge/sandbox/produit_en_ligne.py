#!/usr/bin/env python3
"""Lancer une commande dans un produit en ligne (décision Q132).

Un produit publié tourne dans son conteneur, sur le serveur de Serge
(``serge/sandbox/publier.py``). Cette capacité y lance une commande, sans
passer par le web, et rend sa sortie ; si la sortie est un objet JSON,
chacun de ses champs est rendu à part, pour que les règles d'écriture le
rangent. Exemple : ``cat /data/serge/compteurs.json`` dans la prod de
« Mon bail en clair » rend ``visiteurs``, ``usages`` et ``inscrits``.

La commande est figée en base par l'invocation : le modèle ne la choisit
pas. Un produit qui n'est pas en ligne, ou une commande qui échoue, est dit
dans la réponse et noté au journal, avec sa raison.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from serge.db.store import append_event
from serge.sandbox.docker import DockerError, docker

DELAI = 120
SORTIE_MAX = 20_000


def _conteneur(conn: sqlite3.Connection, args: dict[str, Any]) -> str:
    """Le conteneur de la dernière publication en ligne, ou ``''``."""
    row = conn.execute(
        'SELECT container FROM deployments WHERE venture_id=?'
        " AND deliverable=? AND target=? AND status='running'"
        ' ORDER BY created_at DESC, rowid DESC LIMIT 1',
        (
            str(args.get('venture_id') or ''),
            str(args.get('deliverable') or ''),
            str(args.get('target') or ''),
        ),
    ).fetchone()
    return str(row[0]) if row else ''


def product_command(
    conn: sqlite3.Connection,
    _tool: str,
    args: dict[str, Any],
    invocation_id: str,
) -> dict[str, Any]:
    """Lance la commande dans le conteneur du produit ; rend sa sortie."""
    commande = str(args.get('command') or '').strip()
    if not commande:
        return {'ok': False, 'code': 'commande_vide'}
    conteneur = _conteneur(conn, args)
    if not conteneur:
        return {
            'ok': False,
            'code': 'pas_en_ligne',
            'detail': 'ce produit n’est pas en ligne sur cette cible',
        }
    try:
        fait = docker(
            ['exec', conteneur, 'sh', '-c', commande],
            timeout=DELAI,
            check=False,
        )
        sortie = (fait.stdout or '') + (fait.stderr or '')
        ok = fait.returncode == 0
        raison = '' if ok else sortie.strip()[-300:]
    except DockerError as exc:
        sortie, ok, raison = '', False, str(exc)
    append_event(
        conn,
        actor=f'invocation:{invocation_id}',
        type='product.command' if ok else 'product.command_failed',
        venture_id=str(args.get('venture_id') or ''),
        payload={
            'container': conteneur,
            'command': commande[:300],
            **({} if ok else {'reason': raison}),
        },
    )
    if not ok:
        return {'ok': False, 'code': 'commande_ratee', 'detail': raison}
    resultat: dict[str, Any] = {'ok': True, 'output': sortie[:SORTIE_MAX]}
    try:
        champs = json.loads(sortie)
    except ValueError:
        champs = None
    if isinstance(champs, dict):
        resultat.update(
            {k: v for k, v in champs.items() if k not in ('ok', 'output')}
        )
    return resultat
