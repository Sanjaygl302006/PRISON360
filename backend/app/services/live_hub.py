"""Real-time WebSocket alert hub and authorised telephony adapter interface."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Set

from fastapi import WebSocket


class AlertBroadcastHub:
    """Manages active WebSocket clients subscribed to real-time alerts."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, event_type: str, payload: Dict[str, Any]) -> None:
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        stale: List[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._connections.discard(ws)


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

