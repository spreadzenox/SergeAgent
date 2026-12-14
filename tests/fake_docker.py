#!/usr/bin/env python3
"""Un faux ``docker`` pour les tests : les commandes dont Serge se sert.

Chaque conteneur est un dossier de ``$FAKE_DOCKER_ROOT`` ; son volume,
monté sur ``/work``, est un autre dossier. Une commande lancée « dans » un
conteneur tourne sur la machine de test, dans ce dossier, avec ``/work``
remplacé par son chemin. Chaque appel est noté dans ``calls.jsonl``.

Pour essayer les pannes : ``FAKE_DOCKER_FAIL=run`` fait refuser
``docker run`` comme Docker le ferait ; ``FAKE_DOCKER_DU_MB=5000`` fait
mesurer 5 000 Mo à ``du``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ['FAKE_DOCKER_ROOT'])


def _state(name: str) -> dict | None:
    path = ROOT / 'containers' / name / 'state.json'
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def _save(name: str, state: dict) -> None:
    folder = ROOT / 'containers' / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'state.json').write_text(json.dumps(state), encoding='utf-8')


def _refuse(message: str, code: int = 125) -> int:
    print(f'Error response from daemon: {message}', file=sys.stderr)
    return code


def _ps(args: list[str]) -> int:
    wanted = ''
    for i, arg in enumerate(args):
        if arg == '--filter':
            wanted = args[i + 1].removeprefix('name=^').removesuffix('$')
    state = _state(wanted)
    if state is not None:
        print(state['state'])
    return 0


def _dossier_volume(volume: str) -> str:
    """Le dossier d'un volume : un chemin absolu (un montage du VPN)
    devient un nom de dossier."""
    return volume.replace('/', '_').lstrip('_')


def _run(args: list[str]) -> int:
    if os.environ.get('FAKE_DOCKER_FAIL') == 'run':
        return _refuse(
            'pull access denied for image, repository does not exist'
        )
    flags: dict[str, str] = {}
    env: list[str] = []
    publies: dict[str, str] = {}
    i = 0
    while i < len(args) and args[i].startswith('-'):
        if args[i] in ('-d', '--init'):
            i += 1
            continue
        if args[i] == '-e':
            # « -e NOM » sans valeur : Docker la prend dans son environnement.
            nom = args[i + 1]
            env.append(
                nom if '=' in nom else f'{nom}={os.environ.get(nom, "")}'
            )
        elif args[i] == '-p':
            valeur = args[i + 1]
            cport = valeur.rsplit(':', 1)[-1]
            publies[cport] = f'127.0.0.1:{49222 + len(publies)}'
            flags['-p'] = valeur
        else:
            flags[args[i]] = args[i + 1]
        i += 2
    image, command = args[i], args[i + 1 :]
    volume, _, _target = flags.get('-v', f'{flags["--name"]}:/x').partition(
        ':'
    )
    store = _dossier_volume(volume)
    (ROOT / 'volumes' / store).mkdir(parents=True, exist_ok=True)
    _save(
        flags['--name'],
        {
            'state': 'running',
            'image': image,
            'volume': volume,
            'flags': flags,
            'command': command,
            'ports': publies,
            'networks': [flags['--network']] if '--network' in flags else [],
            'env': env,
        },
    )
    print(f'id-{flags["--name"]}')
    return 0


def _set(name: str, value: str) -> int:
    state = _state(name)
    if state is None:
        return _refuse(f'No such container: {name}', 1)
    state['state'] = value
    _save(name, state)
    return 0


def _exec(args: list[str]) -> int:
    detach = stdin = False
    dossier = '/work'
    env = dict(os.environ)
    i = 0
    while args[i].startswith('-'):
        if args[i] == '-d':
            detach = True
        elif args[i] == '-i':
            stdin = True
        elif args[i] == '-w':
            dossier = args[i + 1]
            i += 1
        elif args[i] == '-e':
            # « -e NOM » sans valeur : Docker la prend dans son environnement.
            nom, egal, valeur = args[i + 1].partition('=')
            if egal:
                env[nom] = valeur
            i += 1
        i += 1
    name, argv = args[i], args[i + 1 :]
    state = _state(name)
    if state is None:
        return _refuse(f'No such container: {name}', 1)
    if state['state'] != 'running':
        return _refuse(f'container {name} is not running', 1)
    if argv[:1] == ['iptables']:
        # Le pare-feu du conteneur : « -C » dit si la règle y est (0) ou
        # non (1), « -I » la pose.
        regles = state.setdefault('iptables', [])
        if argv[1] == '-C':
            return 0 if argv[2:] in regles else 1
        regles.append(argv[2:])
        _save(name, state)
        return 0
    work = str(ROOT / 'volumes' / _dossier_volume(state['volume']))
    argv = [a.replace('/work', work) for a in argv]
    # « -w » : le dossier d'où part la commande. Les commandes d'une image
    # maison (FAKE_DOCKER_OUTILS) passent en tête du PATH de son shell.
    depart = dossier.replace('/work', work)
    outils = os.environ.get('FAKE_DOCKER_OUTILS')
    if outils and argv[-3:-1] == ['sh', '-lc']:
        argv[-1] = f'PATH="{outils}:$PATH"; {argv[-1]}'
    if argv[:2] == ['du', '-sm'] and os.environ.get('FAKE_DOCKER_DU_MB'):
        print(f'{os.environ["FAKE_DOCKER_DU_MB"]}\t{work}')
        return 0
    if detach:
        subprocess.Popen(
            argv,
            cwd=depart if os.path.isdir(depart) else work,
            start_new_session=True,
            env=env,
        )
        return 0
    done = subprocess.run(
        argv,
        cwd=depart if os.path.isdir(depart) else work,
        env=env,
        input=sys.stdin.buffer.read() if stdin else None,
        capture_output=True,
        check=False,
    )
    sys.stdout.buffer.write(done.stdout)
    sys.stderr.buffer.write(done.stderr)
    return done.returncode


def _network(args: list[str]) -> int:
    """``network ls/create/connect/inspect`` : un fichier par réseau."""
    folder = ROOT / 'networks'
    folder.mkdir(parents=True, exist_ok=True)
    if args[0] == 'ls':
        wanted = args[args.index('--filter') + 1]
        wanted = wanted.removeprefix('name=^').removesuffix('$')
        if (folder / wanted).exists():
            print(f'net-{wanted}')
        return 0
    if args[0] == 'create':
        (folder / args[1]).write_text('', encoding='utf-8')
        return 0
    if args[0] == 'connect':
        state = _state(args[2])
        if state is None:
            return _refuse(f'No such container: {args[2]}', 1)
        state.setdefault('networks', []).append(args[1])
        _save(args[2], state)
        return 0
    if args[0] == 'inspect':
        # La passerelle du réseau (le seul format que Serge demande).
        print('172.18.0.1')
        return 0
    return _refuse(f'network {args[0]} inconnu du faux docker')


def _inspect(args: list[str]) -> int:
    """``inspect -f <format> NAME`` : l'image du conteneur
    (``.Config.Image``), son identifiant (``.Id``), son réseau
    (``.HostConfig.NetworkMode``), sa santé (``.State.Health.Status``),
    sinon ses réseaux."""
    state = _state(args[-1])
    if state is None:
        print(f'Error: No such object: {args[-1]}', file=sys.stderr)
        return 1
    format = ' '.join(args[:-1])
    if 'Config.Image' in format:
        print(state['image'])
        return 0
    if '.Id' in format:
        print(f'id-{args[-1]}-{state.get("image", "")}'.replace(' ', ''))
        return 0
    if 'HostConfig.NetworkMode' in format:
        print(state.get('flags', {}).get('--network', 'bridge'))
        return 0
    if 'State.Health.Status' in format:
        if os.environ.get('FAKE_DOCKER_HEALTH'):
            print(os.environ['FAKE_DOCKER_HEALTH'])
        else:
            print(
                state.get(
                    'health',
                    'healthy' if state['state'] == 'running' else 'unhealthy',
                )
            )
        return 0
    print(' '.join(state.get('networks', [])))
    return 0


def _image(args: list[str]) -> int:
    """``image ls -q IMAGE`` : son identifiant si elle a été construite,
    rien sinon ; ``image inspect`` d'une image absente est un refus, comme
    chez Docker."""
    construite = (ROOT / 'images' / args[-1].replace('/', '_')).is_file()
    if args[0] == 'ls':
        if construite:
            print(f'id-{args[-1]}')
        return 0
    if construite:
        return 0
    return _refuse(f'No such image: {args[-1]}', 1)


def _port(args: list[str]) -> int:
    state = _state(args[0])
    if state is None:
        return _refuse(f'No such container: {args[0]}', 1)
    ports = state.get('ports', {})
    if len(args) < 2:
        for port, valeur in sorted(ports.items()):
            print(f'{port} -> {valeur}')
        return 0
    print(ports.get(args[1], state.get('port', '127.0.0.1:49222')))
    return 0


def _build(args: list[str]) -> int:
    """``build -t IMAGE DOSSIER`` : il faut un Dockerfile ; un fichier
    ECHEC_BUILD dans le dossier fait rater la construction."""
    image, dossier = args[args.index('-t') + 1], Path(args[-1])
    if (dossier / 'ECHEC_BUILD').exists():
        print('ERROR: failed to solve: npm install a échoué', file=sys.stderr)
        return 1
    if not (dossier / 'Dockerfile').is_file():
        print('ERROR: Dockerfile introuvable', file=sys.stderr)
        return 1
    images = ROOT / 'images'
    images.mkdir(parents=True, exist_ok=True)
    (images / image.replace('/', '_')).write_text(
        str(dossier), encoding='utf-8'
    )
    return 0


def _rm(args: list[str]) -> int:
    folder = ROOT / 'containers' / args[-1]
    if (folder / 'state.json').is_file():
        (folder / 'state.json').unlink()
    return 0


def _cp(args: list[str]) -> int:
    """``cp SOURCE NOM:CHEMIN`` : un fichier ou un dossier du serveur entre
    dans le volume du conteneur."""
    import shutil

    source, cible = Path(args[-2]), args[-1]
    name, _, chemin = cible.partition(':')
    state = _state(name)
    if state is None:
        return _refuse(f'No such container: {name}', 1)
    work = ROOT / 'volumes' / _dossier_volume(state['volume'])
    dest = Path(chemin.replace('/work', str(work), 1))
    if source.is_dir():
        shutil.copytree(source, dest, dirs_exist_ok=True)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    return 0


def main(args: list[str]) -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'calls.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps(args) + '\n')
    command, rest = args[0], args[1:]
    if command == 'ps':
        return _ps(rest)
    if command == 'run':
        return _run(rest)
    if command == 'start':
        return _set(rest[-1], 'running')
    if command == 'stop':
        return _set(rest[-1], 'exited')
    if command == 'exec':
        return _exec(rest)
    if command == 'network':
        return _network(rest)
    if command == 'inspect':
        return _inspect(rest)
    if command == 'port':
        return _port(rest)
    if command == 'build':
        return _build(rest)
    if command == 'image':
        return _image(rest)
    if command == 'rm':
        return _rm(rest)
    if command == 'cp':
        return _cp(rest)
    if command == 'logs':
        print('Error: listen EADDRINUSE: le produit ne démarre pas')
        return 0
    return _refuse(f'commande inconnue du faux docker : {command}')


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
