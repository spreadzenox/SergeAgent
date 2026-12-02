#!/usr/bin/env python3
"""Les consignes des humains, à tout instant (décision Q138).

Sur la fiche d'un business, dans Mission Control, Julien ou Clem envoie à
Serge une consigne, avec des fichiers s'il veut (``serge/mc/
consigne_actions.py``). Elle est notée dans ``consignes`` ; les fichiers,
dans ``files/<business>/fichiers-des-humains/`` (100 Mo au plus chacun).

- La tâche qui travaille sur ce business la reçoit avant son prochain appel
  au modèle, à la fin de son historique (``consignes_arrivees``, appelée
  par ``serge/interpreter/prompt.py``) : elle n'attend pas la fin de son
  travail, et le début de l'historique reste dans le cache du modèle.
- Les tâches suivantes la lisent avec les réponses aux tickets, dans
  « Ce que les humains ont demandé » (la vue ``demandes_des_humains``).
- Les fichiers sont copiés dans chaque chantier du business, dans
  ``/work/fichiers-des-humains/`` (``deposer_dans_le_chantier``, appelée
  quand un chantier s'allume).

Exemple : pendant que Serge construit Piano Une Fois, Clem écrit « sois
plus laxiste sur les fausses notes » et joint ``sol4-de-mon-piano.wav`` ;
le constructeur le lit au tour suivant, et trouve le fichier dans son
chantier.
"""

from __future__ import annotations

import os
import re
import sqlite3
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any, BinaryIO

from serge.db.store import append_event, utcnow
from serge.interpreter.intro import serge_text
from serge.paths import files_root
from serge.sandbox.docker import DockerError, docker, journal

DOSSIER = 'fichiers-des-humains'
DANS_LE_CHANTIER = f'/work/{DOSSIER}'
MAX_OCTETS = 100_000_000
MORCEAU = 1 << 20
# Ce qui a déjà été copié dans chaque conteneur : (nom, taille, date).
_COPIES: dict[str, frozenset[tuple[str, int, int]]] = {}


class ConsigneError(ValueError):
    """La consigne ou le fichier est refusé ; le message dit pourquoi."""


def dossier(venture_id: str) -> Path:
    """``files/<business>/fichiers-des-humains``."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+', venture_id):
        raise ConsigneError('business invalide')
    return files_root() / venture_id / DOSSIER


def nom_sur(nom: str) -> str:
    """Un nom de fichier sans chemin ni caractère qui gêne une commande.

    Exemple : ``../Mon Sol 4 (faux).wav`` devient ``Mon-Sol-4-faux-.wav``.
    """
    base = nom.replace('\\', '/').rsplit('/', 1)[-1]
    propre = re.sub(r'[^\w.-]+', '-', base, flags=re.UNICODE).lstrip('.-')
    return propre[:120] or 'fichier'


def _venture(conn: sqlite3.Connection, venture_id: str) -> int:
    """Le drapeau d'essai du business ; refuse un business inconnu."""
    row = conn.execute(
        'SELECT trial FROM ventures WHERE id=?', (venture_id,)
    ).fetchone()
    if row is None:
        raise ConsigneError('business inconnu')
    return int(row[0] or 0)


def recevoir_fichier(
    conn: sqlite3.Connection,
    venture_id: str,
    nom: str,
    flux: BinaryIO,
    taille: int,
) -> str:
    """Range un fichier envoyé par un humain ; rend son nom dans le dossier.

    Le fichier est lu par morceaux et écrit d'abord sous un nom provisoire :
    un envoi coupé ne laisse rien. Un nom déjà pris reçoit un numéro
    (``2-sol4.wav``).

    Raises:
        ConsigneError: Business inconnu, fichier vide, trop gros, ou envoi
            incomplet.
    """
    _venture(conn, venture_id)
    if taille <= 0:
        raise ConsigneError('fichier vide')
    if taille > MAX_OCTETS:
        raise ConsigneError('fichier trop gros : 100 Mo au plus')
    ici = dossier(venture_id)
    ici.mkdir(parents=True, exist_ok=True)
    nom = nom_sur(nom)
    final, rang = ici / nom, 1
    while final.exists():
        rang += 1
        final = ici / f'{rang}-{nom}'
    provisoire = ici / f'.envoi-{uuid.uuid4().hex}'
    reste = taille
    try:
        with provisoire.open('wb') as sortie:
            while reste:
                morceau = flux.read(min(MORCEAU, reste))
                if not morceau:
                    raise ConsigneError('envoi incomplet')
                sortie.write(morceau)
                reste -= len(morceau)
        os.replace(provisoire, final)
    finally:
        provisoire.unlink(missing_ok=True)
    return final.name


def noter_consigne(
    conn: sqlite3.Connection,
    venture_id: str,
    texte: str,
    fichiers: list[str],
    par: str,
) -> str:
    """Note la consigne d'un humain sur un business ; rend son numéro.

    Raises:
        ConsigneError: Business inconnu, consigne vide, ou fichier absent
            du dossier du business.
    """
    essai = _venture(conn, venture_id)
    texte = texte.strip()
    noms = [str(n) for n in fichiers]
    if not texte and not noms:
        raise ConsigneError('écris une consigne ou joins un fichier')
    ici = dossier(venture_id)
    for nom in noms:
        if nom != nom_sur(nom) or not (ici / nom).is_file():
            raise ConsigneError(f'fichier inconnu : {nom}')
    ident = f'con_{uuid.uuid4().hex[:12]}'
    conn.execute(
        'INSERT INTO consignes(id, venture_id, text, fichiers, answered_by,'
        ' trial, created_at) VALUES(?,?,?,?,?,?,?)',
        (ident, venture_id, texte, '\n'.join(noms), par, essai, utcnow()),
    )
    append_event(
        conn,
        actor=par,
        type='consigne.donnee',
        venture_id=venture_id,
        payload={'consigne': ident, 'fichiers': noms},
        rows=[('consignes', ident)],
    )
    return ident


def consignes_arrivees(
    conn: sqlite3.Connection, task: Mapping[str, Any], depuis: str
) -> tuple[str, str]:
    """Les consignes données depuis ``depuis`` sur le business de la tâche.

    Rend le message à ajouter à son historique (``''`` s'il n'y en a pas)
    et le nouveau repère de temps.
    """
    venture_id = str(task.get('venture_id') or '')
    if not venture_id:
        return '', depuis
    lignes = conn.execute(
        'SELECT id, text, fichiers, created_at FROM consignes'
        ' WHERE venture_id=? AND created_at>? ORDER BY created_at, rowid',
        (venture_id, depuis),
    ).fetchall()
    if not lignes:
        return '', depuis
    parties = [serge_text(conn, 'consigne_humaine')]
    for _ident, texte, fichiers, _quand in lignes:
        noms = [n for n in str(fichiers).split('\n') if n]
        if texte:
            parties.append(str(texte))
        if noms:
            parties.append(
                serge_text(
                    conn,
                    'consigne_fichiers',
                    fichiers=', '.join(noms),
                    dossier=DANS_LE_CHANTIER,
                )
            )
    task_id = str(task.get('task_id') or '')
    append_event(
        conn,
        actor='serge',
        type='consigne.recue',
        venture_id=venture_id,
        payload={'task': task_id, 'consignes': [str(r[0]) for r in lignes]},
        rows=[('consignes', str(r[0])) for r in lignes],
    )
    return '\n\n'.join(p for p in parties if p), str(lignes[-1][3])


def deposer_dans_le_chantier(conteneur: str, venture_id: str) -> None:
    """Copie les fichiers des humains dans le chantier, s'ils ont changé
    depuis la dernière copie dans ce conteneur. Une copie ratée est notée
    au journal ; le chantier sert quand même."""
    try:
        ici = dossier(venture_id)
    except ConsigneError:
        return
    if not ici.is_dir():
        return
    etat = frozenset(
        (f.name, f.stat().st_size, int(f.stat().st_mtime))
        for f in ici.iterdir()
        if f.is_file() and not f.name.startswith('.')
    )
    if not etat or _COPIES.get(conteneur) == etat:
        return
    try:
        docker(
            ['exec', conteneur, 'mkdir', '-p', DANS_LE_CHANTIER], timeout=60
        )
        for nom, _taille, _date in sorted(etat):
            docker(
                [
                    'cp',
                    str(ici / nom),
                    f'{conteneur}:{DANS_LE_CHANTIER}/{nom}',
                ],
                timeout=600,
            )
    except DockerError as exc:
        journal(f'fichiers des humains non copiés dans {conteneur} : {exc}')
        return
    _COPIES[conteneur] = etat
