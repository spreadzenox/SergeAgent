#!/usr/bin/env python3
"""Voice CDR ledger (calls) + consent/blocklist via le canon global."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import serge.voice.consents as _canon
from serge.coupe_circuit import serge_demarre
from serge.db.store import default_canon_path, open_db
from serge.e164 import E164_RE
from serge.voice.policy import (
    VoiceBrokerDenied,
    VoicePolicy,
    call_limits,
    paris_now,
    within_legal_hours,
)

PURPOSES = frozenset({'prospection', 'contract', 'callback', 'test'})
# L'accord d'un membre de l'équipe qui essaie Serge (bouton d'essai).
TEST_BASIS = 'test'
PENDING_CLAIM_SECONDS = 600


def assurer_colonnes_calls(connection: sqlite3.Connection) -> None:
    """Ajoute ``transcript`` si la table existe déjà sans cette colonne."""
    cols = {
        str(row[1]) for row in connection.execute('PRAGMA table_info(calls)')
    }
    if cols and 'transcript' not in cols:
        connection.execute(
            "ALTER TABLE calls ADD COLUMN transcript TEXT NOT NULL DEFAULT ''"
        )


# Un appel sortant accepté dont l'issue n'est pas encore écrite.
PENDING = "direction='outbound' AND decision='allowed' AND outcome='pending'"
# Aucun appel ne dure une heure : au-delà, un appel resté « en cours » n'a
# jamais été refermé, et ne doit plus bloquer les appels vers ce numéro.
STALE_AFTER = timedelta(hours=1)
# Tient la ligne : un appel décroché, ou composé depuis moins de 90 secondes
# (la sonnerie en dure 60 au plus, le Dial de kit/asterisk.py).
RINGING = timedelta(seconds=90)
LINE = "(claimed_at<>'' OR created_at>?)"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


class VoiceLedger:
    """CDR voix + consent/blocklist (canon global, canal 'voice'). 0600."""

    def __init__(self, db_path: Path, canon_path: Path | None = None):
        self.db_path = db_path
        self.canon_path = canon_path or default_canon_path()
        fresh = not db_path.exists()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(db_path, timeout=30)
        try:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS calls (
                    request_id TEXT PRIMARY KEY, cdr_id TEXT NOT NULL,
                    direction TEXT NOT NULL, to_e164 TEXT NOT NULL,
                    to_hash TEXT NOT NULL, cli TEXT NOT NULL,
                    purpose TEXT NOT NULL, task_id TEXT NOT NULL,
                    decision TEXT NOT NULL, reason TEXT NOT NULL,
                    created_at TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT 'pending',
                    duration_s INTEGER NOT NULL DEFAULT 0,
                    recording_path TEXT NOT NULL DEFAULT '',
                    callback_requested INTEGER NOT NULL DEFAULT 0,
                    claimed_at TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS outbound_messages (
                    request_id TEXT PRIMARY KEY, message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            assurer_colonnes_calls(connection)
            connection.commit()
        finally:
            connection.close()
        if fresh:
            try:
                db_path.chmod(0o600)
            except OSError:
                pass
        canon = open_db(self.canon_path)
        canon.close()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=30)

    def grant_consent(self, to_e164: str, basis: str) -> dict[str, Any]:
        return _canon.grant_consent(self.canon_path, to_e164, basis)

    def revoke_consent(self, to_e164: str) -> dict[str, Any]:
        return _canon.revoke_consent(self.canon_path, to_e164)

    def consent_basis(self, to_e164: str) -> str | None:
        return _canon.consent_basis(self.canon_path, to_e164)

    def block(self, to_e164: str, reason: str) -> dict[str, Any]:
        return _canon.block(self.canon_path, to_e164, reason)

    def unblock(self, to_e164: str) -> dict[str, Any]:
        return _canon.unblock(self.canon_path, to_e164)

    def is_blocked(self, to_e164: str) -> bool:
        return _canon.is_blocked(self.canon_path, to_e164)

    def _count_allowed(
        self,
        connection: sqlite3.Connection,
        to_hash: str | None,
        since: str,
    ) -> int:
        if to_hash is None:
            row = connection.execute(
                "SELECT COUNT(*) FROM calls WHERE direction='outbound'"
                " AND decision='allowed' AND created_at>=?",
                (since,),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT COUNT(*) FROM calls WHERE direction='outbound'"
                " AND decision='allowed' AND to_hash=? AND created_at>=?",
                (to_hash, since),
            ).fetchone()
        return int(row[0]) if row else 0

    def counts(
        self, to_e164: str, now: datetime | None = None
    ) -> dict[str, int]:
        moment = paris_now(now)
        day_start = moment.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = moment - timedelta(days=30)
        connection = self._connect()
        try:
            return {
                'today': self._count_allowed(
                    connection,
                    None,
                    day_start.astimezone(UTC).isoformat(),
                ),
                'recipient_30d': self._count_allowed(
                    connection,
                    _hash(to_e164),
                    month_start.astimezone(UTC).isoformat(),
                ),
            }
        finally:
            connection.close()

    def close_pending(
        self, older: timedelta = timedelta(0), now: datetime | None = None
    ) -> int:
        """Ferme les appels sortants restés « en cours » depuis plus de
        ``older`` (leur issue devient ``failed``) ; rend leur nombre.

        Exemple : le pont s'arrête pendant un appel. L'appel reste « en
        cours » au journal, et tout nouvel appel vers ce numéro serait
        refusé (``already_in_progress``).
        """
        limit = (
            (now or datetime.now(UTC)).astimezone(UTC) - older
        ).isoformat()
        connection = self._connect()
        try:
            done = connection.execute(
                f"UPDATE calls SET outcome='failed' WHERE {PENDING}"
                ' AND created_at<=?',
                (limit,),
            ).rowcount
            connection.commit()
        finally:
            connection.close()
        return done

    def request_call(
        self,
        policy: VoicePolicy,
        *,
        request_id: str,
        to_e164: str,
        cli: str,
        purpose: str,
        task_id: str = '',
        message: str = '',
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Decide an outbound call. Denials are recorded, never raised."""
        created = (now or datetime.now(UTC)).astimezone(UTC)
        created_iso = created.isoformat()
        self.close_pending(STALE_AFTER, created)
        cdr_id = (
            f'cdr_{created.strftime("%Y%m%dT%H%M%S")}_{_hash(request_id)[:12]}'
        )
        connection = self._connect()
        try:
            prior = connection.execute(
                'SELECT decision,reason,cdr_id,to_e164,cli,purpose'
                ' FROM calls WHERE request_id=?',
                (request_id,),
            ).fetchone()
            if prior:
                if (prior[3], prior[4], prior[5]) != (to_e164, cli, purpose):
                    raise VoiceBrokerDenied('divergent voice replay')
                return {
                    'decision': prior[0],
                    'reason': prior[1],
                    'cdr_id': prior[2],
                    'request_id': request_id,
                    'duplicate': True,
                }
            reason = self._decide(
                connection,
                policy,
                to_e164,
                cli,
                purpose,
                created,
            )
            decision = 'allowed' if reason == 'allowed' else 'denied'
            connection.execute(
                'INSERT INTO calls(request_id,cdr_id,direction,to_e164,to_hash,cli,'
                'purpose,task_id,decision,reason,created_at)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (
                    request_id,
                    cdr_id,
                    'outbound',
                    to_e164,
                    _hash(to_e164),
                    cli,
                    purpose,
                    task_id[:200],
                    decision,
                    reason,
                    created_iso,
                ),
            )
            if decision == 'allowed' and message:
                connection.execute(
                    'INSERT OR REPLACE INTO outbound_messages(request_id,message,created_at)'
                    ' VALUES(?,?,?)',
                    (request_id, message[:2000], created_iso),
                )
            connection.commit()
        finally:
            connection.close()
        return {
            'decision': decision,
            'reason': reason,
            'cdr_id': cdr_id,
            'request_id': request_id,
            'duplicate': False,
        }

    def _decide(
        self,
        connection: sqlite3.Connection,
        policy: VoicePolicy,
        to_e164: str,
        cli: str,
        purpose: str,
        created: datetime,
    ) -> str:
        if not serge_demarre(self.canon_path):
            return 'serge_arrete'
        if not E164_RE.match(to_e164):
            return 'invalid_recipient_e164'
        if purpose not in PURPOSES:
            return 'invalid_purpose'
        if policy.mode == 'sandbox':
            return 'sandbox_no_outbound'
        if not policy.external_actions:
            return 'external_actions_disabled'
        if not policy.mandate_outbound_allowed:
            return 'mandate_deny'
        if not policy.cli_expected or cli != policy.cli_expected:
            return 'cli_not_locked_npv'
        if self.is_blocked(to_e164):
            return 'blocklisted'
        basis = self.consent_basis(to_e164)
        if basis is None:
            return 'no_consent_or_contract'
        # Un accord « test » (le bouton d'essai de Mission Control) : un
        # membre de l'équipe qui essaie Serge. L'appel part à toute heure et
        # ne compte pas dans le plafond par personne (décision Q79).
        testing = basis == TEST_BASIS
        try:
            paris = paris_now(created)
        except VoiceBrokerDenied:
            return 'timezone_unavailable'
        per_day, per_recipient, hours, at_once = call_limits(self.canon_path)
        if not testing and not within_legal_hours(paris, hours):
            return 'outside_legal_hours'
        day_start = paris.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = paris - timedelta(days=30)
        if (
            self._count_allowed(
                connection,
                None,
                day_start.astimezone(UTC).isoformat(),
            )
            >= per_day
        ):
            return 'daily_quota_exceeded'
        if (
            not testing
            and self._count_allowed(
                connection,
                _hash(to_e164),
                month_start.astimezone(UTC).isoformat(),
            )
            >= per_recipient
        ):
            return 'recipient_quota_30d'
        if self._live(connection, 'to_hash=?', _hash(to_e164)):
            return 'already_in_progress'
        # La ligne est prise (« Appels en même temps, au plus », Q130) par
        # les appels qui sonnent encore ou qu'on a décrochés.
        ringing = (created - RINGING).isoformat()
        if self._live(connection, LINE, ringing) >= at_once:
            return 'line_busy'
        return 'allowed'

    @staticmethod
    def _live(connection: sqlite3.Connection, where: str, value: str) -> int:
        """Les appels sortants pas finis qui répondent à ``where``."""
        return connection.execute(
            f'SELECT COUNT(*) FROM calls WHERE {PENDING} AND {where}', (value,)
        ).fetchone()[0]

    def claim_outbound(
        self,
        to_e164: str,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Claim the newest allowed, unclaimed outbound for the AGI leg."""
        connection = self._connect()
        try:
            row = connection.execute(
                'SELECT request_id,cdr_id,task_id,purpose,created_at'
                " FROM calls WHERE direction='outbound' AND to_hash=?"
                " AND decision='allowed' AND outcome='pending' AND claimed_at=''"
                ' ORDER BY created_at DESC LIMIT 1',
                (_hash(to_e164),),
            ).fetchone()
            if not row:
                return None
            try:
                created = datetime.fromisoformat(row[4])
            except ValueError:
                return None
            moment = (now or datetime.now(UTC)).astimezone(UTC)
            age = moment - created.astimezone(UTC)
            if age.total_seconds() > PENDING_CLAIM_SECONDS:
                return None
            now_iso = moment.isoformat()
            connection.execute(
                'UPDATE calls SET claimed_at=? WHERE request_id=?',
                (now_iso, row[0]),
            )
            message_row = connection.execute(
                'SELECT message FROM outbound_messages WHERE request_id=?',
                (row[0],),
            ).fetchone()
            connection.commit()
        finally:
            connection.close()
        return {
            'request_id': row[0],
            'cdr_id': row[1],
            'task_id': row[2],
            'purpose': row[3],
            'message': message_row[0] if message_row else '',
        }

    def record_inbound(
        self,
        *,
        caller: str,
        did: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        created = (now or datetime.now(UTC)).astimezone(UTC)
        request_id = f'in_{created.strftime("%Y%m%dT%H%M%S")}_{_hash(caller + did)[:12]}'
        cdr_id = (
            f'cdr_{created.strftime("%Y%m%dT%H%M%S")}_{_hash(request_id)[:12]}'
        )
        connection = self._connect()
        try:
            connection.execute(
                'INSERT OR IGNORE INTO calls(request_id,cdr_id,direction,to_e164,'
                'to_hash,cli,purpose,task_id,decision,reason,created_at)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (
                    request_id,
                    cdr_id,
                    'inbound',
                    did,
                    _hash(did),
                    caller,
                    'inbound',
                    '',
                    'allowed',
                    'inbound_answer',
                    created.isoformat(),
                ),
            )
            connection.commit()
        finally:
            connection.close()
        return {'cdr_id': cdr_id, 'request_id': request_id}

    def record_outcome(
        self,
        cdr_id: str,
        *,
        outcome: str,
        duration_s: int = 0,
        recording_path: str = '',
        callback_requested: bool = False,
        transcript: str = '',
    ) -> dict[str, Any]:
        if outcome not in {
            'completed',
            'no_answer',
            'busy',
            'failed',
            'originate_failed',
            'congestion',
            'cancelled',
        }:
            raise VoiceBrokerDenied('invalid outcome')
        connection = self._connect()
        try:
            assurer_colonnes_calls(connection)
            sql = (
                'UPDATE calls SET outcome=?,duration_s=?,recording_path=?,'
                'callback_requested=?'
            )
            args: list[Any] = [
                outcome,
                max(0, int(duration_s)),
                recording_path[:500],
                1 if callback_requested else 0,
            ]
            if transcript:
                sql += ',transcript=?'
                args.append(transcript[:8000])
            sql += ' WHERE cdr_id=?'
            args.append(cdr_id)
            row = connection.execute(sql, args)
            connection.commit()
        finally:
            connection.close()
        return {'status': 'recorded' if row.rowcount else 'unknown_cdr'}

    def calls_for_task(self, task_id: str) -> list[dict[str, str]]:
        """Les demandes d'appel d'un envoi (``task_id``), de la plus ancienne
        à la plus récente : décision, raison, issue, numéro de l'appel."""
        connection = self._connect()
        try:
            rows = connection.execute(
                'SELECT request_id, decision, reason, outcome, cdr_id'
                ' FROM calls WHERE task_id=? ORDER BY created_at',
                (task_id,),
            ).fetchall()
        finally:
            connection.close()
        names = ('request_id', 'decision', 'reason', 'outcome', 'cdr_id')
        return [dict(zip(names, map(str, r), strict=True)) for r in rows]

    def doctor(self) -> dict[str, Any]:
        connection = self._connect()
        try:
            calls = connection.execute('SELECT COUNT(*) FROM calls').fetchone()
            pending = connection.execute(
                "SELECT COUNT(*) FROM calls WHERE outcome='pending'"
                " AND decision='allowed'",
            ).fetchone()
        finally:
            connection.close()
        stored = _canon.counts(self.canon_path)
        return {
            'status': 'ok',
            'db': str(self.db_path),
            'calls': int(calls[0]),
            'pending': int(pending[0]),
            'consents': stored['consents'],
            'blocklisted': stored['blocklisted'],
        }
