#!/usr/bin/env python3
"""Pont AudioSocket ↔ Realtime : l'agent vocal en direct.

Au décrochage, l'UUID d'AudioSocket dit le sens et le numéro de l'appel :
l'appel devient une tâche de l'agent vocal réglé en base
(``serge/voice/agent.py``), avec son prompt, la fiche du contact et ses
outils. Pendant l'appel, les outils demandés sont exécutés ; à la fin, la
transcription des deux voix entre dans le fil du contact, avec la façon
dont l'appel s'est fini, et le journal des appels garde le chemin de
l'enregistrement, qu'Asterisk a nommé d'après ce même UUID. Repli : socket
fermée → AGI turn.py. Pas de secret en log.

Serge raccroche lui-même dans trois cas : il a appelé son outil
« Raccrocher » (un répondeur, un au revoir) et plus personne ne parle
depuis ``silence_au_revoir_secondes``, plus personne n'a dit un mot depuis
``silence_max_secondes``, ou la durée maximale est atteinte (décisions
Q133 et Q135). Raccrocher, c'est fermer la socket : Asterisk coupe la
ligne.
"""

from __future__ import annotations

import base64
import select
import socket
import sqlite3
import sys
import threading
import time
import traceback
import uuid

from serge.coupe_circuit import serge_demarre
from serge.db.store import default_canon_path, open_db
from serge.interpreter.intro import serge_text
from serge.paths import system_root
from serge.voice.agent import (
    ENDINGS,
    Call,
    ends_call,
    finish_call,
    hear,
    instructions,
    peer_from_uuid,
    run_tool_call,
    settings,
    start_call,
    tools,
    transcript,
)
from serge.voice.audiosocket import (
    LISTEN_HOST,
    LISTEN_PORT,
    AudioSocketError,
    decode_one,
)
from serge.voice.ledger import VoiceLedger
from serge.voice.pcm import is_speech, to_model_rate, to_phone_rate
from serge.voice.phoneout import PhoneOut
from serge.voice.phonic import PhonicCall
from serge.voice.policy import default_ledger_path
from serge.voice.providers import secrets
from serge.voice.realtime import PROVIDERS, RealtimeCall, RealtimeError

POLL_S = 0.05
MIC_OPEN_S = 6.0
COMMIT_S = 1.2
# Un « allô » tient en quelques mots. Au-delà, c'est une annonce (un
# répondeur, un standard) : sa coupure n'est pas un raccrochage au nez.
HELLO_WORDS = 6


def open_session(
    keys: dict[str, str],
    prompt: str = '',
    agent_tools: list[dict[str, object]] | None = None,
    cfg: dict[str, str] | None = None,
) -> RealtimeCall | PhonicCall:
    """Ouvre le premier fournisseur joignable. Refuse sans clé utilisable.

    L'ordre des fournisseurs, leurs modèles et leurs voix sont des réglages
    de l'agent vocal en base (``fournisseurs`` : ``phonic,xai,openai`` ;
    ``modele_xai``, ``voix_xai``… ; pour Phonic, aussi ``langue_phonic``,
    décision Q125). Un fournisseur sans modèle réglé est passé.

    Args:
        keys: Sortie de secrets() (openai / xai / phonic).
        prompt: Les instructions de l'agent.
        agent_tools: Les outils qu'il peut appeler.
        cfg: Ses réglages.

    Returns:
        Session Realtime prête.

    Raises:
        RealtimeError: Aucun provider joignable.
    """
    cfg = cfg or {}
    wanted = [p.strip() for p in cfg.get('fournisseurs', '').split(',')]
    last = 'PROVIDER: clé manquante'
    for name in (p for p in wanted if p in PROVIDERS or p == 'phonic'):
        key = keys.get(name) or ''
        model = cfg.get(f'modele_{name}') or ''
        if not key or not model:
            continue
        try:
            if name == 'phonic':
                return PhonicCall.dial(
                    key,
                    model,
                    prompt,
                    voice=cfg.get('voix_phonic') or '',
                    language=cfg.get('langue_phonic') or '',
                    tools=agent_tools,
                )
            return RealtimeCall.dial(
                name,
                key,
                model,
                prompt,
                voice=cfg.get(f'voix_{name}') or '',
                timeout=8.0,
                tools=agent_tools,
            )
        except RealtimeError:
            last = f'PROVIDER: {name} indisponible'
    raise RealtimeError(last)


def _first_uuid(ast: socket.socket, buf: bytearray) -> bytes:
    """L'UUID qu'AudioSocket envoie en premier (le sens et le numéro)."""
    ast.settimeout(2.0)
    while True:
        for kind, payload in _pull_ast(ast, buf):
            if kind == 'uuid':
                return payload
            if kind == 'hangup':
                return b''


def _begin(
    canon: sqlite3.Connection, ledger: VoiceLedger, raw_uuid: bytes
) -> tuple[Call, str]:
    """La tâche de l'appel et son numéro dans le journal des appels.

    Raises:
        RealtimeError: Pas d'agent vocal en base (repli : AGI turn.py).
    """
    direction, phone = peer_from_uuid(raw_uuid)
    if direction == 'outbound':
        claim = ledger.claim_outbound(phone) or {}
        cdr_id, touch_id = (
            str(claim.get('cdr_id') or ''),
            str(claim.get('task_id') or ''),
        )
    else:
        cdr_id = ledger.record_inbound(caller=phone or 'inconnu', did='')[
            'cdr_id'
        ]
        touch_id = ''
    call = start_call(canon, direction or 'inbound', phone, cdr_id, touch_id)
    if call is None:
        raise RealtimeError('AGENT: aucun agent vocal allumé en base')
    return call, cdr_id


def _recording(raw_uuid: bytes) -> str:
    """Le fichier où Asterisk a enregistré cet appel, ou ``''``.

    Le plan d'appel (``kit/asterisk.py``) donne à l'enregistrement le nom
    de l'UUID d'AudioSocket : le pont le retrouve sans le chercher. Exemple :
    ``state/voice/records/5e7e2612-0114-3055-2000-033612345678.wav``. Un
    fichier absent (plan d'appel pas encore régénéré, disque plein) est dit
    au journal du pont, et le journal des appels ne garde aucun chemin.
    """
    try:
        name = f'{uuid.UUID(bytes=raw_uuid)}.wav'
    except ValueError:
        return ''
    path = system_root() / 'state/voice/records' / name
    if path.is_file():
        return str(path)
    sys.stderr.write(f'voice-s2s: enregistrement introuvable ({name})\n')
    return ''


def _pull_ast(sock: socket.socket, buf: bytearray) -> list[tuple[str, bytes]]:
    chunk = sock.recv(4096)
    if not chunk:
        return [('hangup', b'')]
    buf.extend(chunk)
    out: list[tuple[str, bytes]] = []
    while True:
        msg = decode_one(buf)
        if msg is None:
            break
        out.append(msg)
    return out


def _queue_phone(
    out: PhoneOut, leftover: bytes, b64: str, rate: int
) -> tuple[bytes, bool]:
    """Met le son de Serge en file ; rend le reste et « c'est de la parole »
    (un fournisseur comme Phonic envoie aussi ses silences)."""
    try:
        chunk = base64.b64decode(b64)
    except ValueError:
        return leftover, False
    slin, rest = to_phone_rate(chunk, leftover, rate)
    out.push(slin)
    return rest, is_speech(slin)


def pump(ast: socket.socket, max_s: float | None = None) -> None:
    """Pompe AudioSocket ↔ Realtime jusqu’à la fin de l'appel.

    L'appel finit quand la personne raccroche, quand Serge raccroche (son
    outil, un silence trop long, la durée maximale) ou sur une erreur : la
    transcription dit laquelle (``ENDINGS``, ``serge/voice/agent.py``).

    Args:
        ast: Socket acceptée (Asterisk).
        max_s: Plafond d’appel (sinon le réglage de l'agent en base).

    Raises:
        RealtimeError: Pas de session (fermeture → AGI).
        AudioSocketError: TLV invalide.
    """
    buf = bytearray()
    canon = open_db(default_canon_path())
    ledger = VoiceLedger(default_ledger_path())
    try:
        raw_uuid = _first_uuid(ast, buf)
        agent, cdr_id = _begin(canon, ledger, raw_uuid)
    except BaseException:
        canon.close()
        raise
    sens = agent.task.get('direction') or 'inbound'
    sys.stderr.write(
        f'voice-s2s: appel {sens} pris en main'
        f' (journal {cdr_id or "introuvable"})\n'
    )
    cfg = settings(canon, agent)
    limit = max_s or float(cfg.get('duree_max_secondes') or 0)
    quiet = float(cfg.get('silence_max_secondes') or 0)
    # Après « Raccrocher », Serge finit sa phrase (un message sur un
    # répondeur dure plus de dix secondes) : la ligne est coupée quand plus
    # personne n'a dit un mot depuis ce réglage.
    bye = float(cfg.get('silence_au_revoir_secondes') or 0)
    ast.settimeout(POLL_S)
    out = PhoneOut(ast)
    call = None
    leftover = b''
    opened = time.monotonic()
    ending = 'error'
    partial = ''
    chunks = 0
    mic_n = 0
    try:
        # Le début de l'appel dépend de son sens : Serge appelle (il dit
        # pourquoi) ou décroche (il demande en quoi il peut aider). Ce texte
        # est aussi dans ses instructions : il sait quoi dire si la personne
        # parle la première.
        opening = serge_text(canon, f'voice_opening_{sens}')
        call = open_session(
            secrets(),
            f'{instructions(canon, agent)}\n\n{opening}'.strip(),
            tools(canon, agent),
            cfg,
        )
        call.ws.sock.settimeout(POLL_S)
        sys.stderr.write(
            f'voice-s2s: session {getattr(call, "provider", "?")}\n'
        )
        # Phonic écoute en continu (full_duplex) ; xAI et OpenAI n'ont le
        # micro qu'après le bonjour et quand le son de Serge est joué.
        duplex = getattr(call, 'full_duplex', False) is True
        raw_rate = getattr(call, 'pcm_rate', 24000)
        rate = raw_rate if isinstance(raw_rate, int) else 24000
        # Un appel que Serge passe : la personne dit « allô » la première
        # et Serge lui répond. Sans un mot d'elle après ce délai, ou si
        # Serge ne répond pas de lui-même, on lui dit de commencer. Un
        # fournisseur qui n'écoute pas pendant le bonjour commence toujours.
        wait = (
            float(cfg.get('attente_allo_secondes') or 0)
            if duplex and sens == 'outbound'
            else 0.0
        )
        open_at = time.monotonic() + wait
        greeting_done = False  # Serge a fini sa première réplique
        spoke = False  # Serge a commencé à parler
        words = 0  # les mots de la personne
        last_word = time.monotonic()  # le dernier mot, de l'un ou de l'autre
        closing = 0.0  # quand Serge a demandé à raccrocher
        last_voice = 0.0
        need_commit = False
        deadline = opened + limit
        while True:
            now = time.monotonic()
            if now >= deadline:
                ending = 'time_limit'
                break
            if quiet and now - last_word > quiet:
                ending = 'silence'
                break
            if (
                closing
                and now - max(closing, last_word) > bye
                and out.queued < 640
            ):
                ending = 'serge'
                break
            if opening and now >= open_at:
                call.inject_text(opening)
                opening = ''
            aged = now - opened >= MIC_OPEN_S
            mic_on = duplex or ((greeting_done or aged) and out.queued < 640)
            if (
                mic_on
                and need_commit
                and last_voice
                and now - last_voice > COMMIT_S
            ):
                try:
                    call.commit_turn()
                except RealtimeError:
                    pass
                need_commit = False
            ready, _, _ = select.select([ast], [], [], POLL_S)
            hung_up = False
            if ast in ready:
                try:
                    pulled = _pull_ast(ast, buf)
                except OSError:
                    # Asterisk a fermé sans prévenir : la ligne est coupée.
                    pulled = [('hangup', b'')]
                for kind, payload in pulled:
                    if kind == 'hangup':
                        hung_up = True
                        break
                    if kind == 'audio' and payload and mic_on:
                        pcm = to_model_rate(payload, rate)
                        if pcm:
                            call.send_audio(
                                base64.b64encode(pcm).decode('ascii')
                            )
                            mic_n += 1
                        if is_speech(payload):
                            last_voice = now
                            need_commit = True
                            # xAI et OpenAI ne donnent ce que dit la personne
                            # qu'à la fin de sa phrase : tant qu'elle parle,
                            # ce n'est pas un silence.
                            if not duplex:
                                last_word = now
            if hung_up:
                # Raccrocher au nez : la personne que Serge appelait coupe
                # pendant qu'il se présente, sans avoir dit plus qu'« allô ».
                cut = sens == 'outbound' and spoke and not greeting_done
                ending = (
                    'refused' if cut and words <= HELLO_WORDS else 'contact'
                )
                break
            try:
                actions = call.poll()
            except RealtimeError as exc:
                if 'time' in str(exc).lower():
                    continue
                raise
            for kind, value in actions:
                if kind == 'done':
                    greeting_done = True
                    need_commit = False
                if kind == 'transcript_delta':
                    partial += str(value)
                if kind == 'transcript':
                    partial = ''
                    if value:
                        hear(agent, 'Serge', str(value))
                if kind == 'heard' and value:
                    hear(agent, 'Contact', str(value))
                    words += len(str(value).split())
                    last_word = now
                    open_at = now + wait
                if kind == 'tool':
                    call.send_tool_output(
                        value['call_id'],
                        run_tool_call(
                            canon, agent, value['name'], value['arguments']
                        ),
                    )
                    if ends_call(canon, value['name']):
                        closing = now
                if kind == 'audio' and value:
                    leftover, loud = _queue_phone(
                        out, leftover, str(value), rate
                    )
                    chunks += 1
                    if loud:
                        spoke = True
                        last_word = now
                        opening = ''
    finally:
        seconds = int(time.monotonic() - opened)
        sys.stderr.write(
            f'voice-s2s: fin après {seconds} s ({ENDINGS[ending]}),'
            f' audio {chunks} mic {mic_n}\n'
        )
        try:
            # Ce que Serge disait quand la ligne a été coupée.
            if partial.strip():
                hear(agent, 'Serge', f'{partial.strip()}…')
            if cdr_id:
                ledger.record_outcome(
                    cdr_id,
                    outcome='completed',
                    duration_s=seconds,
                    recording_path=_recording(raw_uuid),
                    transcript=transcript(agent, ending, seconds),
                )
            finish_call(canon, agent, ending, seconds)
        except Exception as exc:  # noqa: BLE001 — l'appel est fini, le journal suit
            sys.stderr.write(f'voice-s2s: clore {type(exc).__name__}\n')
        canon.close()
        out.close()
        if call is not None:
            call.close()
        ast.close()


def handle_call(conn: socket.socket) -> None:
    """Un appel arrivé par AudioSocket : l'agent vocal, si Serge est démarré.

    Serge arrêté dans Mission Control : aucun modèle ne parle, la socket est
    fermée et Asterisk passe à la suite du plan d'appel, qui raccroche aussi.
    """
    if not serge_demarre():
        sys.stderr.write('voice-s2s: Serge arrêté, appel refusé\n')
        conn.close()
        return
    try:
        pump(conn)
    except (RealtimeError, AudioSocketError, OSError) as exc:
        sys.stderr.write(
            f'voice-s2s: fin ({type(exc).__name__} : {str(exc)[:300]})\n'
        )
        try:
            conn.close()
        except OSError:
            pass
    except Exception:  # noqa: BLE001 — l'erreur doit se lire dans le journal
        # Une erreur imprévue tue l'appel : sa trace complète va au journal
        # du pont, que Mission Control montre (page Voix).
        sys.stderr.write(
            'voice-s2s: erreur imprévue\n' + traceback.format_exc()
        )
        try:
            conn.close()
        except OSError:
            pass


def start_audiosocket_thread() -> None:
    """Listener daemon :8792. Bind raté = log, HTTP survit."""

    def run() -> None:
        try:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((LISTEN_HOST, LISTEN_PORT))
            server.listen(4)
            sys.stderr.write(
                f'voice-s2s: AudioSocket {LISTEN_HOST}:{LISTEN_PORT}\n'
            )
            while True:
                conn, _ = server.accept()
                sys.stderr.write('voice-s2s: appel\n')
                threading.Thread(
                    target=handle_call, args=(conn,), daemon=True
                ).start()
        except OSError as exc:
            sys.stderr.write(f'voice-s2s: écoute impossible ({exc})\n')

    threading.Thread(target=run, daemon=True).start()
