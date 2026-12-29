"""Real-time WebSocket alert hub and authorised telephony adapter interface."""

from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket


@dataclass(eq=False)
class AlertSubscriber:
    """Tracks an authenticated WebSocket subscriber with prison and RBAC scope."""

    ws: WebSocket
    user_id: str = ""
    role_code: str = ""
    permissions: Set[str] = field(default_factory=set)
    prison_id: Optional[str] = None


class AlertBroadcastHub:
    """Centralized event publisher with prison-level and RBAC filtering."""

    def __init__(self) -> None:
        self._subscribers: Dict[WebSocket, AlertSubscriber] = {}

    async def connect(
        self,
        ws: WebSocket,
        user_id: str = "",
        role_code: str = "",
        permissions: Optional[Set[str]] = None,
        prison_id: Optional[str] = None,
    ) -> None:
        await ws.accept()
        self._subscribers[ws] = AlertSubscriber(
            ws=ws,
            user_id=user_id,
            role_code=role_code,
            permissions=set(permissions or set()),
            prison_id=prison_id,
        )

    def disconnect(self, ws: WebSocket) -> None:
        self._subscribers.pop(ws, None)

    @staticmethod
    def _is_authorized(sub: AlertSubscriber, prison_id: Optional[str]) -> bool:
        if sub.permissions:
            if "*" not in sub.permissions and "alerts:view" not in sub.permissions:
                return False
        if prison_id and "*" not in sub.permissions and sub.prison_id and sub.prison_id != prison_id:
            return False
        return True

    @staticmethod
    def sanitize_alert_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Strip unnecessary raw transcript excerpts from WebSocket broadcasts."""
        safe = dict(payload)
        if "excerpt" in safe:
            safe["excerpt"] = "Open Alerts to inspect full segment context."
        return safe

    async def broadcast(
        self,
        event_type: str,
        payload: Dict[str, Any],
        prison_id: Optional[str] = None,
        severity: Optional[str] = None,
        reference_id: Optional[str] = None,
    ) -> str:
        event_id = str(uuid.uuid4())
        canonical_type = event_type.upper().replace(".", "_")
        safe_payload = self.sanitize_alert_payload(payload) if "alert" in event_type.lower() else dict(payload)
        envelope = {
            "event_id": event_id,
            "event_type": canonical_type,
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "prison_id": prison_id,
            "severity": severity or safe_payload.get("priority"),
            "reference_id": reference_id or safe_payload.get("id") or safe_payload.get("alert_code"),
            "data": safe_payload,
        }
        message = json.dumps(envelope, default=str)
        stale: List[WebSocket] = []
        for ws, sub in list(self._subscribers.items()):
            if not self._is_authorized(sub, prison_id):
                continue
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._subscribers.pop(ws, None)
        return event_id


alert_hub = AlertBroadcastHub()


class AuthorisedTelephonyAdapter(ABC):
    """Contract for future authorised SIP/VoIP/jail-booth audio integrations.

    PRISON360 never supports covert cellular interception. Any real-world
    integration must implement this interface with verifiable legal authorisation.
    """

    @abstractmethod
    def adapter_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def validate_authorisation(self, authorisation_ref: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def connect_stream(self, source_id: str, endpoint_uri: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def disconnect_stream(self, source_id: str) -> None:
        raise NotImplementedError

