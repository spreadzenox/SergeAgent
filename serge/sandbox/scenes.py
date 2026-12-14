#!/usr/bin/env python3
"""La bibliothèque des scènes de Serge (décision Q144).

Une vidéo s'assemble de scènes préfaites : celles de l'atelier
(``image_video/scenes``), et celles que Serge a faites pour une vidéo.
Une scène sur mesure est rangée dans le projet, au format de l'atelier
(``<vidéo>/scenes/<nom>/`` : ``scene.html`` et ``fiche.json``). Quand la
vidéo est relue « bon », elle rejoint la bibliothèque de Serge :

- elle est sortie du chantier et rangée dans ``files/scenes/<nom>/`` ;
- elle est notée dans la table ``video_scenes`` : Mission Control la
  montre, un humain la retire (son dossier part dans
  ``files/scenes/.retirees/``) ;
- chaque atelier dont le profil le dit (réglage ``scenes_serge``) la
  reçoit dans ``/work/.scenes-serge``, où « assembler » la trouve.

Une scène gardée garde son nom ; si une autre scène le porte déjà, elle
prend un numéro (``prix-barre-2``). Une scène refaite par la même vidéo
remplace la sienne.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import sqlite3
import tarfile
import time
from pathlib import Path
from typing import Any

from serge.db.store import append_event, utcnow
from serge.sandbox.bibliotheque import bibliotheque
from serge.sandbox.chantier import _exec, _path, ensure_chantier
from serge.sandbox.docker import DockerError, docker_bytes

ATELIER = Path(__file__).with_name('image_video') / 'scenes'
NOM = re.compile(r'^[a-z0-9][a-z0-9-]{1,40}$')
# Une scène, c'est du code et quelques images dessinées.
MAX_SCENE = 3_000_000
MAX_TOUT = 20_000_000
MAX_FICHIERS = 30


def _raison(dossier: Path) -> str:
    """Pourquoi une scène ne peut pas rejoindre la bibliothèque, ou ``''``."""
    if not NOM.match(dossier.name):
        return 'son nom : des minuscules, des chiffres et des tirets'
    fichiers = [f for f in dossier.rglob('*') if f.is_file()]
    if len(fichiers) > MAX_FICHIERS:
        return f'plus de {MAX_FICHIERS} fichiers'
    if sum(f.stat().st_size for f in fichiers) > MAX_SCENE:
        return f'plus de {MAX_SCENE // 1_000_000} Mo'
    try:
        fiche = json.loads((dossier / 'fiche.json').read_text('utf-8'))
        html = (dossier / 'scene.html').read_text('utf-8')
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return f'scene.html ou fiche.json illisible ({exc})'
    if not isinstance(fiche, dict) or not str(fiche.get('titre') or ''):
        return 'sa fiche n’a pas de titre'
    variables = fiche.get('variables') or []
    if not isinstance(fiche.get('temps') or [], list) or not all(
        isinstance(v, dict) and v.get('id') for v in variables
    ):
        return 'sa fiche : « temps » et « variables » sont des listes'
    if '__timelines["SCENE"]' not in html.replace("'", '"'):
        return 'scene.html n’enregistre pas son timeline sous « SCENE »'
    return ''


def _place(conn: sqlite3.Connection, nom: str, video_id: str) -> str:
    """Le nom libre pour cette scène dans la bibliothèque."""
    for n in range(1, 100):
        essai = nom if n == 1 else f'{nom}-{n}'
        if (ATELIER / essai).exists():
            continue
        ligne = conn.execute(
            "SELECT video_id FROM video_scenes WHERE id=? AND deleted_at=''",
            (essai,),
        ).fetchone()
        occupe = (bibliotheque() / essai).exists()
        if (ligne is None and not occupe) or (
            ligne is not None and str(ligne[0]) == video_id
        ):
            return essai
    raise ValueError(f'trop de scènes nommées {nom}')


def _ranger(dossier: Path, nom: str) -> None:
    """Range la scène sous son nom (une scène renommée suit son nom)."""
    if nom != dossier.name:
        fiche_path = dossier / 'fiche.json'
        fiche = json.loads(fiche_path.read_text('utf-8'))
        fiche['nom'] = nom
        fiche_path.write_text(
            json.dumps(fiche, ensure_ascii=False, indent=1), 'utf-8'
        )
        html = dossier / 'scene.html'
        html.write_text(
            html.read_text('utf-8').replace(
                f'assets/scenes/{dossier.name}/', f'assets/scenes/{nom}/'
            ),
            'utf-8',
        )
    cible = bibliotheque() / nom
    if cible.exists():
        shutil.rmtree(cible)
    shutil.move(str(dossier), cible)


def sandbox_keep_scenes(
    conn: sqlite3.Connection,
    _tool: str,
    args: dict[str, Any],
    invocation_id: str,
) -> dict[str, Any]:
    """Range dans la bibliothèque les scènes sur mesure d'un projet."""
    chantier, name, _profil = ensure_chantier(conn, args)
    projet = str(args.get('dir') or '').strip().strip('/')
    source = _path(f'{projet}/scenes' if projet else 'scenes')
    if _exec(name, ['test', '-d', source], timeout=60).returncode != 0:
        return {'ok': True, 'gardees': [], 'detail': 'aucune scène sur mesure'}
    taille = _exec(name, ['du', '-sb', source], timeout=120).stdout or '0'
    if int((taille.split() or ['0'])[0]) > MAX_TOUT:
        return {
            'ok': False,
            'code': 'scenes_trop_lourdes',
            'detail': f'{source} pèse plus de {MAX_TOUT // 1_000_000} Mo',
        }
    try:
        brut = docker_bytes(
            ['exec', name, 'tar', '-C', source, '-cf', '-', '.'], timeout=300
        )
    except DockerError as exc:
        return {'ok': False, 'code': 'scenes_illisibles', 'detail': str(exc)}
    video_id = str(args.get('video_id') or projet)
    attente = bibliotheque() / f'.arrivee-{int(time.time() * 1000)}'
    attente.mkdir(parents=True)
    gardees, refusees = [], []
    try:
        with tarfile.open(fileobj=io.BytesIO(brut), mode='r:') as archive:
            archive.extractall(attente, filter='data')
        for dossier in sorted(p for p in attente.iterdir() if p.is_dir()):
            raison = _raison(dossier)
            if raison:
                refusees.append({'scene': dossier.name, 'raison': raison})
                continue
            nom = _place(conn, dossier.name, video_id)
            titre = str(
                json.loads((dossier / 'fiche.json').read_text('utf-8'))[
                    'titre'
                ]
            )
            _ranger(dossier, nom)
            conn.execute(
                'INSERT INTO video_scenes(id, title, venture_id, video_id,'
                ' task_id, path, created_at) VALUES(?,?,?,?,?,?,?)'
                ' ON CONFLICT(id) DO UPDATE SET title=excluded.title,'
                ' task_id=excluded.task_id, path=excluded.path,'
                " created_at=excluded.created_at, deleted_at=''",
                (
                    nom,
                    titre,
                    str(args.get('venture_id') or ''),
                    video_id,
                    str(args.get('task_id') or ''),
                    str(bibliotheque() / nom),
                    utcnow(),
                ),
            )
            gardees.append(nom)
    finally:
        shutil.rmtree(attente, ignore_errors=True)
    if gardees:
        append_event(
            conn,
            actor=f'invocation:{invocation_id}',
            type='video.scenes_kept',
            venture_id=str(args.get('venture_id') or ''),
            payload={'chantier': chantier, 'scenes': gardees},
            rows=[('video_scenes', n) for n in gardees],
        )
    return {'ok': True, 'gardees': gardees, 'refusees': refusees}


def retirer_scene(conn: sqlite3.Connection, nom: str, qui: str) -> str:
    """Retire une scène de la bibliothèque ; rend ``''`` ou la raison."""
    ligne = conn.execute(
        "SELECT path FROM video_scenes WHERE id=? AND deleted_at=''", (nom,)
    ).fetchone()
    if ligne is None:
        return 'scène inconnue ou déjà retirée'
    dossier = bibliotheque() / nom
    if dossier.is_dir():
        retirees = bibliotheque() / '.retirees'
        retirees.mkdir(parents=True, exist_ok=True)
        shutil.move(str(dossier), retirees / f'{nom}-{int(time.time())}')
    conn.execute(
        'UPDATE video_scenes SET deleted_at=? WHERE id=?', (utcnow(), nom)
    )
    append_event(
        conn,
        actor=qui,
        type='video.scene_removed',
        payload={'scene': nom},
        rows=[('video_scenes', nom)],
    )
    return ''
