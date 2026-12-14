#!/usr/bin/env python3
"""MC : retirer une scène de la bibliothèque de Serge (décision Q144).

POST /owner/api/scene/retirer ``{scene}`` : la scène quitte la
bibliothèque (son dossier part dans ``files/scenes/.retirees/``) ; les
ateliers vidéo ne la reçoivent plus. Les vidéos déjà faites ne changent
pas : elles ont leur copie.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol


class _Handler(Protocol):
    def _require_owner(self) -> bool: ...
    def _json_body(self) -> dict | None: ...
    def _refus(self, http: int, erreur: str, code: str, aide: str) -> None: ...
    def _send_json(self, code: int, obj: dict) -> None: ...
    def _db(self) -> Any: ...


if TYPE_CHECKING:
    _Base = _Handler
else:
    _Base = object


class SceneActionsMixin(_Base):
    def _api_scene_retirer(self) -> None:
        if not self._require_owner():
            return
        from serge.sandbox.scenes import retirer_scene

        scene = str((self._json_body() or {}).get('scene') or '').strip()
        with self._db() as conn:
            raison = retirer_scene(conn, scene, 'owner')
        if raison:
            self._refus(400, f'Scène pas retirée : {raison}.', 'scene', '')
            return
        self._send_json(200, {'ok': True, 'scene': scene})
