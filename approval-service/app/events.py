"""
Thin domain-event bus. Default publisher logs structured JSON.
Swap in a Kafka/RabbitMQ adapter without touching callers.
Payloads never include secrets, emails, tokens, or raw provider data.
"""
from __future__ import annotations

import json
import logging
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("approval.events")


class DomainEvent:
    def __init__(
        self,
        *,
        event_type: str,
        workspace_id: str,
        request_id: str,
        actor_user_id: str,
        source_type: str,
        source_id: str,
        status: str,
        **extra: Any,
    ) -> None:
        self.event_id = str(uuid.uuid4())
        self.event_type = event_type
        self.occurred_at = datetime.now(timezone.utc).isoformat()
        self.workspace_id = workspace_id
        self.request_id = request_id
        self.actor_user_id = actor_user_id
        self.source_type = source_type
        self.source_id = source_id
        self.status = status
        self.extra = extra

    def to_dict(self) -> dict[str, Any]:
        return {
            "eventId": self.event_id,
            "eventType": self.event_type,
            "occurredAt": self.occurred_at,
            "workspaceId": self.workspace_id,
            "requestId": self.request_id,
            "actorUserId": self.actor_user_id,
            "sourceType": self.source_type,
            "sourceId": self.source_id,
            "status": self.status,
            **self.extra,
        }


class EventPublisher(ABC):
    @abstractmethod
    def publish(self, event: DomainEvent) -> None: ...


class LoggingEventPublisher(EventPublisher):
    def publish(self, event: DomainEvent) -> None:
        logger.info("domain_event %s", json.dumps(event.to_dict()))


class InMemoryEventPublisher(EventPublisher):
    """Collects events in memory — for tests."""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def publish(self, event: DomainEvent) -> None:
        self.events.append(event)


_publisher: EventPublisher = LoggingEventPublisher()


def get_publisher() -> EventPublisher:
    return _publisher


def set_publisher(publisher: EventPublisher) -> None:
    global _publisher
    _publisher = publisher


def publish(event: DomainEvent) -> None:
    _publisher.publish(event)
