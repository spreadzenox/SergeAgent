#!/usr/bin/env python3
"""Le faux micro : le vrai Chrome entend un fichier WAV (décision Q137).

Le navigateur sans écran n'a pas de micro : il répond « Not supported »
à une page qui en demande un, même avec la permission (essayé le 1er
décembre 2026). Le vrai Chrome est donc lancé avec un faux micro, qui
joue en boucle le fichier ``/tmp/serge-micro.wav`` de son conteneur
(``image_chrome/demarrer.sh`` ; au départ, un silence). « Brancher un faux
micro » :

1. fait passer la tâche au vrai Chrome, à la même adresse, si elle n'y
   est pas encore (``sessions.py``) ;
2. y pose le fichier WAV demandé : un chemin du site ouvert
   (``/test/notes-piano.wav``), que la page lit elle-même, ou l'adresse
   d'un autre site public ; sans fichier, du silence. Chromium relit le
   fichier chaque fois qu'une page ouvre le micro : une page qui l'a déjà
   ouvert l'entend après avoir été rechargée ;
3. accorde le micro au site de la page ouverte, ou le lui retire. Le vrai
   Chrome refuse d'office toute demande de permission
   (``--deny-permission-prompts``) : sans accord, la page reçoit un refus,
   au lieu d'une demande qui attendrait un clic.

Exemple : un jeu de piano qui écoute les notes. Le relecteur branche
``/test/fausses-notes.wav``, touche « Jouer », et voit les fausses notes
comptées.
"""

from __future__ import annotations

import base64
import io
import os
import sqlite3
import tempfile
import urllib.error
import urllib.request
import wave
from typing import Any
from urllib.parse import urljoin, urlsplit

from serge.listen.page import USER_AGENT, PageError, _SafeRedirect, check_host
from serge.sandbox import chrome
from serge.sandbox.docker import DockerError, docker
from serge.sandbox.sessions import (
    _ETAT_VRAI,
    _PASSEES,
    _passer_au_vrai_chrome,
    _session,
)

MICRO = '/tmp/serge-micro.wav'
# Un fichier de 20 Mo : deux minutes en qualité CD, en stéréo.
MAX_OCTETS = 20_000_000
PERMISSIONS = ('accorder', 'refuser')

# Lit le fichier depuis la page : même adresse, mêmes cookies, même réseau.
_LIRE = """async ([url, max]) => {
  const r = await fetch(url);
  if (!r.ok) return {erreur: 'le fichier répond ' + r.status};
  const o = new Uint8Array(await r.arrayBuffer());
  if (o.length > max) return {erreur: 'fichier trop gros'};
  let s = '';
  for (let i = 0; i < o.length; i += 32768)
    s += String.fromCharCode.apply(null, o.subarray(i, i + 32768));
  return {b64: btoa(s)};
}"""


class MicroError(ValueError):
    """Le son ne peut pas être branché ; le message dit pourquoi."""


def silence(secondes: float = 0.1, frequence: int = 8000) -> bytes:
    """Un fichier WAV muet (16 bits, mono)."""
    tampon = io.BytesIO()
    with wave.open(tampon, 'wb') as sortie:
        sortie.setnchannels(1)
        sortie.setsampwidth(2)
        sortie.setframerate(frequence)
        sortie.writeframes(b'\0\0' * int(secondes * frequence))
    return tampon.getvalue()


def duree(octets: bytes) -> float | None:
    """La durée du fichier en secondes, ou ``None`` s'il n'est pas lisible
    en PCM (un WAV en virgule flottante, par exemple)."""
    try:
        with wave.open(io.BytesIO(octets), 'rb') as son:
            return round(son.getnframes() / son.getframerate(), 2)
    except (wave.Error, EOFError, ZeroDivisionError):
        return None


def _par_la_page(page: Any, url: str) -> bytes:
    rendu = page.evaluate(_LIRE, [url, MAX_OCTETS])
    if rendu.get('erreur'):
        raise MicroError(str(rendu['erreur']))
    return base64.b64decode(rendu['b64'])


def _du_web(url: str) -> bytes:
    """Un fichier d'un autre site public ; jamais une adresse du serveur
    ni d'un réseau privé."""
    check_host(url)
    ouvreur = urllib.request.build_opener(_SafeRedirect)
    demande = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with ouvreur.open(demande, timeout=30) as reponse:
            octets = reponse.read(MAX_OCTETS + 1)
    except urllib.error.HTTPError as exc:
        raise MicroError(f'le fichier répond {exc.code}') from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MicroError(f'fichier injoignable ({exc})') from exc
    if len(octets) > MAX_OCTETS:
        raise MicroError('fichier trop gros')
    return octets


def poser(octets: bytes) -> None:
    """Met le son dans le conteneur du vrai Chrome, à la place du micro."""
    descripteur, chemin = tempfile.mkstemp(suffix='.wav')
    try:
        with os.fdopen(descripteur, 'wb') as fichier:
            fichier.write(octets)
        # Chromium tourne sous un autre utilisateur : il doit pouvoir le lire.
        os.chmod(chemin, 0o644)
        docker(['cp', chemin, f'{chrome.VRAI}:{MICRO}'], timeout=60)
    finally:
        os.unlink(chemin)


def regler_permission(session: Any, origine: str, permission: str) -> None:
    """Accorde le micro au site dans le contexte de la session, ou retire
    les accords (le refus d'office reprend)."""
    if permission == 'accorder':
        session.context.grant_permissions(['microphone'], origin=origine)
    else:
        session.context.clear_permissions()


def fake_microphone(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """« Brancher un faux micro » : ``{task_id, son, permission}``."""
    task_id = str(args.get('task_id') or '')
    account = str(args.get('account') or '').strip().lower()
    son = str(args.get('son') or '').strip()
    permission = str(args.get('permission') or 'accorder').strip().lower()
    if permission not in PERMISSIONS:
        return {'ok': False, 'detail': 'permission : accorder ou refuser'}
    if task_id not in _PASSEES:
        refus = _passer_au_vrai_chrome(conn, task_id, account)
        if refus:
            return {'ok': False, 'detail': refus}
    session = _session(conn, task_id, _ETAT_VRAI, account)
    adresse = session.page.url
    morceaux = urlsplit(adresse)
    if morceaux.scheme not in ('http', 'https'):
        return {
            'ok': False,
            'detail': 'ouvre d’abord la page du produit : le micro est'
            ' accordé à son site',
        }
    origine = f'{morceaux.scheme}://{morceaux.netloc}'
    try:
        if son:
            url = urljoin(adresse, son)
            meme_site = urlsplit(url).netloc == morceaux.netloc
            octets = (
                _par_la_page(session.page, url)
                if meme_site
                else (_du_web(url))
            )
            if octets[:4] != b'RIFF' or octets[8:12] != b'WAVE':
                raise MicroError(f'{url} n’est pas un fichier WAV')
        else:
            url, octets = 'silence', silence()
        poser(octets)
    except (MicroError, PageError, DockerError) as exc:
        return {'ok': False, 'detail': str(exc).splitlines()[0][:300]}
    regler_permission(session, origine, permission)
    return {
        'ok': True,
        'son': url,
        'secondes': duree(octets),
        'permission': permission,
        'site': origine,
        'detail': 'Le micro joue ce son en boucle chaque fois que la page'
        ' l’ouvre ; si elle l’a déjà ouvert, recharge-la. Ta session est'
        ' dans le vrai Chrome.',
    }
