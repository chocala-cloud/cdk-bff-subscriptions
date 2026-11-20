import hashlib
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from bff_subscriptions.web.common.util.adapter.timestamps import parse_timestamp, to_timestamp
from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_TTL_AFTER_EXPIRY = timedelta(days=1)


def _new_session_id() -> str:
    return secrets.token_urlsafe(32)


@dataclass(frozen=True, slots=True)
class DynamoDbSessionRepository(SessionRepository):
    table: Table
    new_session_id: Callable[[], str] = _new_session_id
    clock: Callable[[], datetime] = get_utc_now

    def create(self, session: Session) -> str:
        session_id = self.new_session_id()
        now = self.clock()
        self.table.put_item(Item=_to_item(session_id, session, created_at=now, updated_at=now), ConditionExpression="attribute_not_exists(sessionId)")
        return session_id

    def find(self, session_id: str) -> Session | None:
        response = self.table.get_item(Key={"sessionId": _hash(session_id)}, ConsistentRead=True)
        item = response.get("Item")
        return None if item is None else _to_session(session_id, item)

    def update(self, session: Session) -> Session:
        if session.session_id is None or session.created_at is None or session.updated_at is None:
            raise ValueError("only a session read from the table can be updated")
        now = self.clock()
        try:
            self.table.put_item(
                Item=_to_item(session.session_id, session, created_at=session.created_at, updated_at=now),
                ConditionExpression="updatedAt = :readUpdatedAt",
                ExpressionAttributeValues={":readUpdatedAt": to_timestamp(session.updated_at)},
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException as error:
            raise InternalServerError("the session changed after it was read") from error
        return replace(session, updated_at=now)

    def delete(self, session_id: str) -> None:
        self.table.delete_item(Key={"sessionId": _hash(session_id)})


def _hash(session_id: str) -> str:
    return hashlib.sha256(session_id.encode()).hexdigest()


def _to_item(session_id: str, session: Session, *, created_at: datetime, updated_at: datetime) -> dict[str, str | int | None]:
    return {
        "sessionId": _hash(session_id),
        "identityId": session.identity_id,
        "personId": session.person_id,
        "refreshToken": session.encrypted_refresh_token,
        "revalidatedAt": to_timestamp(session.revalidated_at),
        "lastSeenAt": to_timestamp(session.last_seen_at),
        "expiresAt": to_timestamp(session.expires_at),
        "createdAt": to_timestamp(created_at),
        "updatedAt": to_timestamp(updated_at),
        "ttl": int((session.expires_at + _TTL_AFTER_EXPIRY).timestamp()),
    }


def _to_session(session_id: str, item: Mapping[str, object]) -> Session:
    person_id = item.get("personId")
    return Session(
        session_id=session_id,
        identity_id=str(item["identityId"]),
        person_id=None if person_id is None else str(person_id),
        encrypted_refresh_token=str(item["refreshToken"]),
        revalidated_at=parse_timestamp(str(item["revalidatedAt"])),
        last_seen_at=parse_timestamp(str(item["lastSeenAt"])),
        expires_at=parse_timestamp(str(item["expiresAt"])),
        created_at=parse_timestamp(str(item["createdAt"])),
        updated_at=parse_timestamp(str(item["updatedAt"])),
    )
