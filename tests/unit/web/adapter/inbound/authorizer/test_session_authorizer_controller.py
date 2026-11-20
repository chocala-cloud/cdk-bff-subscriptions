import pytest

from bff_subscriptions.web.adapter.inbound.authorizer.session_authorizer_controller import handle
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue
from tests.support.events import load_authorizer_event
from tests.support.web.stubs import AuthorizeSessionPortStub, create_session

pytestmark = pytest.mark.unit


def test_authorizer_passes_the_session_cookie_to_the_port() -> None:
    port = AuthorizeSessionPortStub()

    handle(load_authorizer_event("unit", "session"), port)

    assert port.received == [AuthorizeSessionInputValue(session_id="session-1")]


def test_session_with_a_person_is_allowed_with_identity_and_person() -> None:
    response = handle(load_authorizer_event("unit", "session"), AuthorizeSessionPortStub())

    assert response == {"isAuthorized": True, "context": {"identityId": "identity-ana", "personId": "person-ana"}}


def test_session_without_a_person_leaves_the_person_out_of_the_context() -> None:
    port = AuthorizeSessionPortStub(session=create_session(identity_id="identity-leo", person_id=None))

    response = handle(load_authorizer_event("unit", "session"), port)

    assert response == {"isAuthorized": True, "context": {"identityId": "identity-leo"}}


def test_session_gets_the_same_answer_on_every_route() -> None:
    port = AuthorizeSessionPortStub()

    responses = [handle(load_authorizer_event("unit", name), port) for name in ("session", "session_identities_me")]

    allowed = {"isAuthorized": True, "context": {"identityId": "identity-ana", "personId": "person-ana"}}
    assert responses == [allowed, allowed]
    assert port.received == [AuthorizeSessionInputValue(session_id="session-1")] * 2


def test_request_without_session_cookie_is_unauthorized_before_the_port() -> None:
    event = load_authorizer_event("unit", "session")
    del event["cookies"]
    port = AuthorizeSessionPortStub()

    response = handle(event, port)

    assert (response, port.received) == ({"errorMessage": "Unauthorized"}, [])


def test_lost_session_is_unauthorized() -> None:
    assert handle(load_authorizer_event("unit", "session"), AuthorizeSessionPortStub(missing=True)) == {"errorMessage": "Unauthorized"}
