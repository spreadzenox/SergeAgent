#!/usr/bin/env python3
"""La suite de tests en parallèle : un processus par fichier de test.

``unittest discover`` lance les fichiers de ``tests/`` l'un après l'autre,
sur un seul processeur : 29 minutes en CI le 28 novembre 2026. Ici, chaque
fichier tourne dans son propre processus (son environnement, ses dossiers
temporaires), autant à la fois que de processeurs (``SERGE_TEST_WORKERS``
pour en choisir un autre nombre). Un fichier en échec est montré en entier ;
le code de sortie est 1 si un seul échoue.

Usage : ``uv run python scripts/run-tests-parallel.py [motif]`` (motif par
défaut : ``test_*.py``, comme ``unittest discover``).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_file(path: Path) -> tuple[Path, int, str, float]:
    """Lance un fichier de test ; rend son code, sa sortie et sa durée."""
    start = time.monotonic()
    done = subprocess.run(
        [sys.executable, '-m', 'unittest', '-q', f'tests.{path.stem}'],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        path,
        done.returncode,
        done.stderr + done.stdout,
        time.monotonic() - start,
    )


def main(pattern: str = 'test_*.py') -> int:
    # raccourci : les plus gros fichiers d'abord, la taille tenant lieu de
    # durée ; passer à des durées mesurées si un fichier long part en dernier.
    files = sorted(
        (ROOT / 'tests').glob(pattern), key=lambda p: -p.stat().st_size
    )
    workers = int(os.environ.get('SERGE_TEST_WORKERS') or os.cpu_count() or 1)
    start = time.monotonic()
    failed: list[tuple[Path, str]] = []
    slowest: list[tuple[float, Path]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for path, code, output, spent in pool.map(run_file, files):
            slowest.append((spent, path))
            if code != 0:
                failed.append((path, output))
    for path, output in failed:
        print(f'\n===== ÉCHEC : {path.name}\n{output}', file=sys.stderr)
    slowest.sort(reverse=True)
    lents = ', '.join(f'{p.stem} {s:.0f} s' for s, p in slowest[:5])
    print(
        f'{len(files)} fichiers de test, {workers} à la fois,'
        f' {time.monotonic() - start:.0f} s ; les plus longs : {lents}.'
        + (
            f' ÉCHECS : {", ".join(p.name for p, _ in failed)}'
            if failed
            else ''
        ),
        file=sys.stderr,
    )
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:2]))
