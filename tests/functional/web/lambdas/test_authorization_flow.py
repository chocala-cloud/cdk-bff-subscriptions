from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import boto3
import httpx
import pytest
import respx
from moto import mock_aws
from mypy_boto3_dynamodb.service_resource import Table

from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
from bff_subscriptions.web.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.lambdas import session_authorizer_function
from tests.support.events import load_authorizer_event
from tests.support.web.stubs import create_lambda_context

pytestmark = pytest.mark.functional

_USER_POOL_ID = "eu-west-1_test"


@dataclass
class FakeCognito:
    refused: bool = False
    refreshed: list[str] = field(default_factory=list)

    def answer_token_request(self, request: httpx.Request) -> httpx.Response:
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        assert form["grant_type"] == "refresh_token"
        self.refreshed.append(form["refresh_token"])
        if self.refused:
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"id_token": "id-token", "access_token": "access"})


@dataclass
class Platform:
    cognito: FakeCognito
    sessions: DynamoDbSessionRepository
    encryption_client: KmsEncryptionClient


@pytest.fixture
def platform(monkeypatch: pytest.MonkeyPatch) -> Iterator[Platform]:
    cognito = FakeCognito()
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")

    with mock_aws(), respx.mock(assert_all_called=False) as router:
        router.post("https://auth.test/oauth2/token").mock(side_effect=cognito.answer_token_request)
        sessions = _create_sessions_table()
        kms = boto3.client("kms")
        encryption_client = KmsEncryptionClient(kms=kms, key_arn=kms.create_key()["KeyMetadata"]["Arn"])
        for name, value in {
            "SESSIONS_TABLE_NAME": sessions.name,
            "SESSION_KEY_ARN": encryption_client.key_arn,
            "COGNITO_DOMAIN": "auth.test",
            "COGNITO_USER_POOL_ID": _USER_POOL_ID,
            "COGNITO_CLIENT_ID": "client-1",
            "COGNITO_CLIENT_SECRET_ARN": boto3.client("secretsmanager").create_secret(Name="client-secret", SecretString="secret-1")["ARN"],
            "COGNITO_REDIRECT_URI": "https://app.test/api/auth/callback",
            "IDENTITIES_TABLE_ARN": _create_identities_table().table_arn,
        }.items():
            monkeypatch.setenv(name, value)
        session_authorizer_function._build_port.cache_clear()
        yield Platform(
            cognito=cognito,
            sessions=DynamoDbSessionRepository(table=sessions, new_session_id=lambda: "session-1"),
            encryption_client=encryption_client,
        )
    session_authorizer_function._build_port.cache_clear()


def _create_sessions_table() -> Table:
    return boto3.resource("dynamodb").create_table(
        TableName="sessions",
        KeySchema=[{"AttributeName": "sessionId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "sessionId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


def _create_identities_table() -> Table:
    table = boto3.resource("dynamodb").create_table(
        TableName="identities",
        KeySchema=[{"AttributeName": "providerSubject", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "providerSubject", "AttributeType": "S"}, {"AttributeName": "identityId", "AttributeType": "S"}],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "byIdentityId",
                "KeySchema": [{"AttributeName": "identityId", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "INCLUDE", "NonKeyAttributes": ["personId", "status"]},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    table.put_item(
        Item={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana", "identityId": "identity-ana", "personId": "person-ana", "status": "active"}
    )
    return table


def _start_session(platform: Platform, *, person_id: str | None, age: timedelta) -> None:
    started_at = datetime.now(UTC) - age
    session = Session(
        identity_id="identity-ana",
        person_id=person_id,
        encrypted_refresh_token=platform.encryption_client.encrypt_refresh_token("refresh-1"),
        revalidated_at=started_at,
        last_seen_at=started_at,
        expires_at=started_at + timedelta(days=30),
    )
    platform.sessions.create(session)


def _authorize(event_name: str = "session") -> dict[str, Any]:
    response: dict[str, Any] = session_authorizer_function.handler(load_authorizer_event("functional", event_name), create_lambda_context())
    return response


def test_a_fresh_session_is_authorized_without_cognito(platform: Platform) -> None:
    _start_session(platform, person_id=None, age=timedelta(minutes=5))

    assert _authorize() == {"isAuthorized": True, "context": {"identityId": "identity-ana"}}
    assert platform.cognito.refreshed == []


def test_a_session_gets_the_same_answer_on_every_guarded_route(platform: Platform) -> None:
    _start_session(platform, person_id="person-ana", age=timedelta(minutes=5))

    answers = [_authorize(event_name) for event_name in ("session", "session_identities_me")]

    allowed = {"isAuthorized": True, "context": {"identityId": "identity-ana", "personId": "person-ana"}}
    assert answers == [allowed, allowed]


def test_an_hour_old_session_is_revalidated_and_picks_up_the_person(platform: Platform) -> None:
    _start_session(platform, person_id=None, age=timedelta(hours=2))

    response = _authorize()

    assert response == {"isAuthorized": True, "context": {"identityId": "identity-ana", "personId": "person-ana"}}
    assert platform.cognito.refreshed == ["refresh-1"]
    stored = platform.sessions.find("session-1")
    assert stored is not None, "the revalidated session is gone"
    assert stored.person_id == "person-ana"


def test_a_session_cognito_refuses_is_unauthorized_and_deleted(platform: Platform) -> None:
    _start_session(platform, person_id="person-ana", age=timedelta(hours=2))
    platform.cognito.refused = True

    assert _authorize() == {"errorMessage": "Unauthorized"}
    assert platform.sessions.find("session-1") is None
