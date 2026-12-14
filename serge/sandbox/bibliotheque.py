#!/usr/bin/env python3
"""La bibliothèque des scènes de Serge, copiée dans l'atelier vidéo (Q144).

Les scènes gardées (``serge/sandbox/scenes.py``) sont dans
``files/scenes/<nom>/``. Un atelier dont le profil le dit (réglage
``scenes_serge``) les reçoit dans ``/work/.scenes-serge``, où
« assembler » les trouve, à chaque fois qu'elles ont changé.
"""

from __future__ import annotations

from pathlib import Path

from serge.paths import files_root
from serge.sandbox.docker import DockerError, docker, journal

DANS_LE_CHANTIER = '/work/.scenes-serge'
_COPIES: dict[str, frozenset[tuple[str, int, int]]] = {}


def bibliotheque() -> Path:
    return files_root() / 'scenes'


def deposer_les_scenes(conteneur: str) -> None:
    """Copie la bibliothèque dans le chantier, si elle a changé depuis la
    dernière copie dans ce conteneur. Une copie ratée est notée au
    journal ; l'atelier sert quand même (avec les scènes de l'atelier)."""
    racine = bibliotheque()
    scenes = (
        sorted(
            p
            for p in racine.iterdir()
            if p.is_dir() and not p.name.startswith('.')
        )
        if racine.is_dir()
        else []
    )
    etat = frozenset(
        (str(f.relative_to(racine)), f.stat().st_size, int(f.stat().st_mtime))
        for p in scenes
        for f in p.rglob('*')
        if f.is_file()
    )
    if _COPIES.get(conteneur) == etat:
        return
    try:
        docker(
            [
                'exec',
                conteneur,
                'sh',
                '-c',
                f'rm -rf {DANS_LE_CHANTIER} && mkdir -p {DANS_LE_CHANTIER}',
            ],
            timeout=60,
        )
        for scene in scenes:
            docker(
                [
                    'cp',
                    str(scene),
                    f'{conteneur}:{DANS_LE_CHANTIER}/{scene.name}',
                ],
                timeout=300,
            )
    except DockerError as exc:
        journal(f'scènes de Serge non copiées dans {conteneur} : {exc}')
        return
    _COPIES[conteneur] = etat
