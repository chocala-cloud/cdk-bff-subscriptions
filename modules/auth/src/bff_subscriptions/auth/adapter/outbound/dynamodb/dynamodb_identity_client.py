import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from boto3.dynamodb.conditions import Key
from ulid import ULID

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


def to_person_id(identity_id: str) -> str:
    # Must stay identical to cdk-modulith-core's persons key: any other derivation points the identity at another person
    timestamp = ULID.from_str(identity_id).bytes[:6]
    randomness = hashlib.sha256(f"person:{identity_id}".encode()).digest()[:10]
    return str(ULID.from_bytes(timestamp + randomness))


def _new_identity_id() -> str:
    return str(ULID())


def _get_utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class DynamoDbIdentityClient(IdentityClient):
    identities: Table
    user_pool_id: str
    new_identity_id: Callable[[], str] = _new_identity_id
    clock: Callable[[], datetime] = _get_utc_now

    def find_by_subject(self, subject: str) -> Identity | None:
        response = self.identities.get_item(Key={"providerSubject": self._to_provider_subject(subject)}, ConsistentRead=True)
        item = response.get("Item")
        return None if item is None else self._to_identity(item)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        response = self.identities.query(IndexName="byIdentityId", KeyConditionExpression=Key("identityId").eq(identity_id), Limit=1)
        items = response["Items"]
        return self._to_identity(items[0]) if items else None

    def create(self, subject: str, username: str, email: str, email_verified: bool) -> Identity:
        identity_id = self.new_identity_id()
        item: dict[str, str | bool] = {
            "providerSubject": self._to_provider_subject(subject),
            "identityId": identity_id,
            "personId": to_person_id(identity_id),
            "username": username,
            "email": email,
            "emailVerified": email_verified,
            "status": "active",
            "createdAt": self.clock().astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        }
        try:
            self.identities.put_item(Item=item, ConditionExpression="attribute_not_exists(providerSubject)")
        except self.identities.meta.client.exceptions.ConditionalCheckFailedException:
            return self._find_created_meanwhile(subject)
        return self._to_identity(item)

    def update(self, identity: Identity) -> None:
        try:
            self.identities.update_item(
                Key={"providerSubject": self._to_provider_subject(identity.subject)},
                UpdateExpression="SET email = :email, emailVerified = :emailVerified",
                ConditionExpression="identityId = :identityId",
                ExpressionAttributeValues={":email": identity.email, ":emailVerified": identity.email_verified, ":identityId": identity.identity_id},
            )
        except self.identities.meta.client.exceptions.ConditionalCheckFailedException as error:
            raise InternalServerError(f"identity {identity.identity_id!r} is no longer stored under its subject") from error

    def _find_created_meanwhile(self, subject: str) -> Identity:
        identity = self.find_by_subject(subject)
        if identity is None:
            raise InternalServerError(f"the identity of {subject!r} was neither created nor found")
        return identity

    def _to_provider_subject(self, subject: str) -> str:
        return f"cognito#{self.user_pool_id}#{subject}"

    def _to_subject(self, provider_subject: str) -> str:
        return provider_subject.removeprefix(f"cognito#{self.user_pool_id}#")

    def _to_identity(self, item: Mapping[str, object]) -> Identity:
        person_id = item.get("personId")
        email = item.get("email")
        email_verified = item.get("emailVerified")
        return Identity(
            identity_id=str(item["identityId"]),
            subject=self._to_subject(str(item["providerSubject"])),
            person_id=None if person_id is None else str(person_id),
            email=None if email is None else str(email),
            email_verified=None if email_verified is None else bool(email_verified),
        )
