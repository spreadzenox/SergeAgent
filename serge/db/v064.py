#!/usr/bin/env python3
"""Migration v64 : les vidéos que Serge monte (décision Q124).

Une table, ``videos`` : une vidéo verticale d'un business, de son script à
sa publication par un humain.

- ce qu'elle dit : son angle, son accroche, son texte (``script``, dit par
  la voix), ses plans (``shots``), sa légende et ses mots-dièse, écrits
  par « Écrire une vidéo » ;
- où elle en est (``status``) : ``script`` (écrite), ``built`` (montée),
  ``unfinished`` (montage pas fini), ``reviewed`` (relue), ``to_validate``
  (rendue, un humain la regarde), ``published`` (un humain l'a publiée),
  ``dropped`` (abandonnée) ;
- son montage : le passage en cours (``pass``), le compte rendu du monteur
  (``report``), le verdict du relecteur (``verdict`` : ``bon`` ou
  ``a_corriger``), ses remarques, son compte rendu (``review``) et le
  résultat du contrôle automatique (``control``) ;
- ``owner_notes`` : ce qu'un humain a demandé de retoucher ;
- ``artifact`` : la fiche du fichier rendu (table ``artifacts``), que le
  ticket « Vidéo » joint sur Discord et montre dans Mission Control ;
- ``tiktok_url``, ``instagram_url``, ``published_at`` : où et quand un
  humain l'a publiée (Serge ne publie rien lui-même).

Exemple : la vidéo ``vid_3f2a…`` du business « Calculatrice », demandée
par un bouton, montée en deux passages, validée par Clem sur Discord.
"""

from __future__ import annotations

import sqlite3


def apply_v064(connection: sqlite3.Connection) -> None:
    """Crée la table des vidéos."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY,
            venture_id TEXT NOT NULL,
            purpose TEXT NOT NULL DEFAULT 'demande',
            brief TEXT NOT NULL DEFAULT '',
            angle TEXT NOT NULL DEFAULT '',
            hook TEXT NOT NULL DEFAULT '',
            script TEXT NOT NULL DEFAULT '',
            shots TEXT NOT NULL DEFAULT '',
            caption TEXT NOT NULL DEFAULT '',
            hashtags TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'script',
            pass INTEGER NOT NULL DEFAULT 0,
            report TEXT NOT NULL DEFAULT '',
            control TEXT NOT NULL DEFAULT '',
            verdict TEXT NOT NULL DEFAULT '',
            remarks TEXT NOT NULL DEFAULT '',
            review TEXT NOT NULL DEFAULT '',
            owner_notes TEXT NOT NULL DEFAULT '',
            artifact TEXT NOT NULL DEFAULT '',
            tiktok_url TEXT NOT NULL DEFAULT '',
            instagram_url TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS videos_venture
            ON videos(venture_id, created_at);
        """
    )
