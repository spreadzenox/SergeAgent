#!/usr/bin/env python3
"""MC : envoyer une consigne à Serge, avec des fichiers (décision Q138).

- POST /owner/api/business/fichier?venture_id=…&nom=… : le fichier brut
  (100 Mo au plus), lu par morceaux et rangé avec le business ; rend son
  nom dans le dossier. Cette route passe avant la limite de 64 Kio des
  autres requêtes, qui ne portent que du JSON.
- POST /owner/api/business/consigne : ``{venture_id, texte, fichiers}``,
  les fichiers étant ceux que la route précédente a rangés. La tâche qui
  travaille sur ce business la reçoit avant son prochain appel au modèle
  (``serge/consignes.py``).

L'action « Envoyer à Serge » de la fiche d'un business fait les deux.
"""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING, Any, Protocol

from serge.consignes import (
    MAX_OCTETS,
    ConsigneError,
    noter_consigne,
    recevoir_fichier,
)


class _Handler(Protocol):
    path: str
    headers: Any
    rfile: Any
    close_connection: bool

    def _require_owner(self) -> bool: ...
    def _json_body(self) -> dict | None: ...
    def _refus(self, http: int, erreur: str, code: str, aide: str) -> None: ...
    def _send_json(self, code: int, obj: dict) -> None: ...
    def _db(self) -> Any: ...


if TYPE_CHECKING:
    _Base = _Handler
else:
    _Base = object


class ConsigneActionsMixin(_Base):
    def _api_recevoir_fichier(self) -> None:
        if not self._require_owner():
            return
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        venture = (query.get('venture_id') or [''])[0]
        nom = (query.get('nom') or [''])[0]
        try:
            taille = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            taille = -1
        if taille <= 0 or taille > MAX_OCTETS:
            self.close_connection = True
            self._refus(
                413,
                'Fichier vide ou trop gros.',
                'taille',
                'Un fichier fait 100 Mo au plus.',
            )
            return
        if not venture or not nom:
            self.close_connection = True
            self._refus(
                400,
                'Business et nom du fichier requis.',
                'venture_id',
                'Envoie ?venture_id=…&nom=…',
            )
            return
        try:
            with self._db() as conn:
                nom_range = recevoir_fichier(
                    conn, venture, nom, self.rfile, taille
                )
        except ConsigneError as exc:
            self.close_connection = True
            self._refus(400, f'Fichier refusé : {exc}.', 'fichier', nom)
            return
        self._send_json(200, {'ok': True, 'nom': nom_range})

    def _api_consigne(self) -> None:
        if not self._require_owner():
            return
        body = self._json_body() or {}
        venture = str(body.get('venture_id') or '')
        texte = str(body.get('texte') or '')
        fichiers = body.get('fichiers') or []
        if not venture or not isinstance(fichiers, list):
            self._refus(
                400,
                'Business requis.',
                'venture_id',
                'Envoie {"venture_id": "…", "texte": "…", "fichiers": []}.',
            )
            return
        try:
            with self._db() as conn:
                ident = noter_consigne(
                    conn, venture, texte, [str(f) for f in fichiers], 'owner'
                )
        except ConsigneError as exc:
            self._refus(400, f'Consigne refusée : {exc}.', 'consigne', '')
            return
        self._send_json(200, {'ok': True, 'id': ident})
