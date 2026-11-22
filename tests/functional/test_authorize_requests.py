from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest

from bff_subscriptions.web.common.util.adapter.timestamps import to_timestamp
from tests.support.containers import WireMock
from tests.support.expected import assert_matches
from tests.support.fixtures import load_response
from tests.support.web.sign_in import call_session_authorizer, load_event_with_cookies, sign_in

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs(
        "cognito/jwks.json", "cognito/token_code_ana.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"
    ),
]

_REFRESH_REQUEST = {"method": "POST", "url": "/oauth2/token", "bodyPatterns": [{"contains": "grant_type=refresh_token"}]}


def _authorize(event_name: str, session_cookie: str) -> dict[str, Any]:
    return call_session_authorizer(load_event_with_cookies(event_name, session_cookie))


def _let_two_hours_pass(sessions_table: Table) -> None:
    # The sessions run on the real clock: moving their timestamps back is how two hours pass
    two_hours_ago = to_timestamp(datetime.now(UTC) - timedelta(hours=2))
    for item in sessions_table.scan()["Items"]:
        sessions_table.update_item(
            Key={"sessionId": item["sessionId"]},
            UpdateExpression="SET revalidatedAt = :at, lastSeenAt = :at",
            ExpressionAttributeValues={":at": two_hours_ago},
        )


def _store_the_person_id(identities_table: Table) -> None:
    # What scripts/migrate_identities.py does for an identity created before the person id
    identities_table.update_item(
        Key={"providerSubject": "cognito#eu-west-1_test#sub-ana"},
        UpdateExpression="SET personId = :person_id",
        ExpressionAttributeValues={":person_id": "01JD8X3Q5MEMXSH19EWRKPH0Q2"},
    )


def test_a_fresh_session_is_authorized_on_every_guarded_route_without_cognito(wiremock: WireMock) -> None:
    signed_in = sign_in()

    answers = [
        _authorize(name, signed_in.session_cookie)
        for name in ("api_gateway_authorizer_v2_session", "api_gateway_authorizer_v2_session_identities_me")
    ]

    assert_matches(answers[0], load_response("functional", "authorizer_allowed"))
    assert answers[1] == answers[0]
    assert wiremock.count_requests(_REFRESH_REQUEST) == 0


@pytest.mark.wiremock_stubs("cognito/token_refresh_ana_with_a_new_email.json")
@pytest.mark.dynamodb_items("identities", "ana_without_a_person.json")
def test_two_hours_later_the_session_is_revalidated_and_picks_up_the_person_and_the_email(
    sessions_table: Table, identities_table: Table, wiremock: WireMock
) -> None:
    signed_in = sign_in()

    before = _authorize("api_gateway_authorizer_v2_session", signed_in.session_cookie)
    _store_the_person_id(identities_table)
    _let_two_hours_pass(sessions_table)
    after = _authorize("api_gateway_authorizer_v2_session", signed_in.session_cookie)

    assert before == load_response("functional", "authorizer_allowed_of_ana_without_a_person")
    assert after == load_response("functional", "authorizer_allowed_of_ana")
    assert wiremock.count_requests(_REFRESH_REQUEST) == 1
    stored = identities_table.get_item(Key={"providerSubject": "cognito#eu-west-1_test#sub-ana"})["Item"]
    assert (stored["email"], stored["emailVerified"]) == ("ana@new.example", True)


@pytest.mark.wiremock_stubs("cognito/token_refresh_refused.json")
def test_two_hours_later_a_session_cognito_refuses_is_unauthorized_and_deleted(sessions_table: Table) -> None:
    signed_in = sign_in()

    _let_two_hours_pass(sessions_table)
    answer = _authorize("api_gateway_authorizer_v2_session", signed_in.session_cookie)

    assert answer == load_response("functional", "authorizer_unauthorized")
    assert sessions_table.scan()["Items"] == []
