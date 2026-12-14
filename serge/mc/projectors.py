#!/usr/bin/env python3
"""MC projecteurs : socle (cache TTL, sig stables, enveloppes)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Mapping
from typing import Any

from serge.mc import MC_VERSION
from serge.mc.proj_analyse import (
    project_diffs,
    project_metriques_tickets,
)
from serge.mc.proj_carte import project_carte, project_carte_etat
from serge.mc.proj_coupes import project_coupes
from serge.mc.proj_discord import (
    project_admins_discord,
    project_types_tickets,
)
from serge.mc.proj_echecs import compte_echecs
from serge.mc.proj_economy import (
    project_audit_reponses,
    project_couts_cognitifs,
    project_entonnoir,
    project_transactions_subscriptions,
)
from serge.mc.proj_ecoute import project_ecoute
from serge.mc.proj_graphe import project_business, project_graphe
from serge.mc.proj_health import (
    project_audit_trail,
    project_charte_metriques,
    project_journal_serveur,
    project_versions_drift,
)
from serge.mc.proj_identite import project_identite_page
from serge.mc.proj_ilots import project_ilots
from serge.mc.proj_live import (
    project_feed,
    project_jauges,
    project_urgents,
)
from serge.mc.proj_memory import (
    project_couches,
    project_requested,
)
from serge.mc.proj_pipeline import project_pipeline
from serge.mc.proj_policy import (
    project_politique_active,
    project_reglages,
)
from serge.mc.proj_systeme import (
    project_comptes_web,
    project_essais,
    project_non_rattaches,
    project_population,
    project_scenes_video,
)
from serge.mc.proj_taches import (
    project_file,
    project_hero,
)
from serge.mc.proj_tickets import project_tickets
from serge.mc.proj_voice import (
    project_bridge_statut,
    project_cdr_appels,
    project_journal_voix,
)

LIVE_TTL_S = 2.0
SLOW_TTL_S = 30.0
SLOW_SECTIONS = frozenset(
    {
        'jauges',
        'ilots',
        'population',
        'diffs',
        'metriques',
        'couches',
        'requested',
        'entonnoir',
        'transactions_subscriptions',
        'couts_cognitifs',
        'audit_reponses',
        'cdr_appels',
        'bridge_statut',
        'journal_voix',
        'charte_metriques',
        'audit_trail',
        'versions_drift',
        'journal_serveur',
        'identite',
    }
)


def canonical(payload: Any) -> str:
    """JSON canonique stable (trié, compact, ASCII).

    Args:
        payload: Objet sérialisable.

    Returns:
        Chaîne JSON déterministe (même objet = même chaîne).
    """
    return json.dumps(
        payload, sort_keys=True, separators=(',', ':'), ensure_ascii=True
    )


def sig(payload: Any) -> str:
    """Signature stable d'un payload (16 hex).

    Args:
        payload: Objet sérialisable (JAMAIS de temps dedans).

    Returns:
        Préfixe SHA256 du JSON canonique.
    """
    return hashlib.sha256(canonical(payload).encode('utf-8')).hexdigest()[:16]


class SnapshotCache:
    """Cache TTL explicite par (page, section)."""

    def __init__(self, now_fn: Callable[[], float] | None = None) -> None:
        """Construit un cache vide (1 par connexion SSE).

        Args:
            now_fn: Horloge epoch (défaut : monotonic, injectable).
        """
        self._now = now_fn or time.monotonic
        self._slots: dict[tuple[str, str], tuple[Any, str, float]] = {}

    def get(
        self,
        page: str,
        section: str,
        ttl_s: float,
        compute: Callable[[], Any],
    ) -> tuple[Any, str, int]:
        """Payload + sig + âge (compute si absent/expiré).

        Args:
            page: Page MC (p0...).
            section: Section de la page.
            ttl_s: Durée de vie en secondes.
            compute: Fonction pure () -> payload.

        Returns:
            Tuple (payload, sig, age_ms).
        """
        now = self._now()
        slot = self._slots.get((page, section))
        if slot is not None:
            payload, digest, stored_at = slot
            if now - stored_at < ttl_s:
                return payload, digest, int((now - stored_at) * 1000)
        payload = compute()
        self._slots[(page, section)] = (payload, sig(payload), now)
        return payload, sig(payload), 0


def project_file_et_echecs(
    conn: sqlite3.Connection, policy: Mapping[str, Any], now_iso: str
) -> dict[str, Any]:
    """La file d'exécution, et combien de tâches échouées attendent qu'on
    les relance (« Échouées à relancer », décision Q142)."""
    return {
        **project_file(conn, policy, now_iso),
        'echecs': compte_echecs(conn),
    }


def project_meta(conn: object, policy: object, now_iso: str) -> dict[str, Any]:
    """Section meta (version, statique — sig stable, T1/T2/A10).

    Args:
        conn: Connexion canon (ignorée, uniformité).
        policy: Policy (ignorée, uniformité).
        now_iso: Maintenant ISO (ignoré : JAMAIS de temps signé).

    Returns:
        Dict {mc_version}.
    """
    _ = (conn, policy, now_iso)
    return {'mc_version': MC_VERSION}


PROJECTORS: dict[str, Callable[..., dict[str, Any]]] = {
    'meta': project_meta,
    'graphe': project_graphe,
    'business': project_business,
    'hero': project_hero,
    'coupes': project_coupes,
    'urgents': project_urgents,
    'file': project_file_et_echecs,
    'feed': project_feed,
    'jauges': project_jauges,
    'ilots': project_ilots,
    'population': project_population,
    'non_rattaches': project_non_rattaches,
    'essais': project_essais,
    'comptes_web': project_comptes_web,
    'scenes_video': project_scenes_video,
    'carte': project_carte,
    'carte_etat': project_carte_etat,
    'tickets': project_tickets,
    'diffs': project_diffs,
    'metriques': project_metriques_tickets,
    'admins_discord': project_admins_discord,
    'types_tickets': project_types_tickets,
    'couches': project_couches,
    'requested': project_requested,
    'politique_active': project_politique_active,
    'reglages': project_reglages,
    'entonnoir': project_entonnoir,
    'transactions_subscriptions': project_transactions_subscriptions,
    'couts_cognitifs': project_couts_cognitifs,
    'audit_reponses': project_audit_reponses,
    'cdr_appels': project_cdr_appels,
    'bridge_statut': project_bridge_statut,
    'journal_voix': project_journal_voix,
    'charte_metriques': project_charte_metriques,
    'audit_trail': project_audit_trail,
    'versions_drift': project_versions_drift,
    'journal_serveur': project_journal_serveur,
    'identite': project_identite_page,
    'ecoute': project_ecoute,
    'pipeline': project_pipeline,
}

PAGE_SECTIONS: dict[str, list[str]] = {
    'p0': [
        'meta',
        'graphe',
        'business',
        'hero',
        'coupes',
        'urgents',
        'file',
        'feed',
        'jauges',
    ],
    'p1': [
        'meta',
        'ilots',
        'essais',
        'comptes_web',
        'scenes_video',
        'population',
        'non_rattaches',
    ],
    'p2': ['meta', 'carte', 'carte_etat'],
    'p3': [
        'meta',
        'tickets',
        'diffs',
        'metriques',
        'admins_discord',
        'types_tickets',
    ],
    'p4': ['meta', 'couches', 'requested'],
    'p5': [
        'meta',
        'politique_active',
        'reglages',
    ],
    'p6': [
        'meta',
        'entonnoir',
        'transactions_subscriptions',
        'couts_cognitifs',
        'audit_reponses',
    ],
    'p7': ['meta', 'bridge_statut', 'cdr_appels', 'journal_voix'],
    'p8': [
        'meta',
        'charte_metriques',
        'versions_drift',
        'journal_serveur',
        'audit_trail',
    ],
    'p9': ['meta', 'identite'],
    'p10': ['meta', 'ecoute'],
    'p11': ['meta', 'pipeline'],
}
