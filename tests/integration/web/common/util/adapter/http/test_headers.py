import pytest
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2

from bff_subscriptions.web.common.util.adapter.http.headers import get_forwarded_host_name, get_origin_verify_header
from tests.support.fixtures import load_event

pytestmark = pytest.mark.integration


def _request_with_headers(headers: dict[str, str]) -> APIGatewayProxyEventV2:
    event = load_event("integration", "http_api_v2_auth_login")
    event["headers"] = headers
    return APIGatewayProxyEventV2(event)


def _authorizer_request_with_headers(headers: dict[str, str]) -> APIGatewayAuthorizerEventV2:
    event = load_event("integration", "api_gateway_authorizer_v2_session")
    event["headers"] = headers
    return APIGatewayAuthorizerEventV2(event)


@pytest.mark.parametrize(
    ("forwarded_host", "expected"),
    [("localhost:3001", "localhost"), ("app.test", "app.test"), ("LOCALHOST:3001", "localhost")],
    ids=["with-port", "without-port", "upper-case"],
)
def test_forwarded_host_name_drops_the_port_and_the_case(forwarded_host: str, expected: str) -> None:
    assert get_forwarded_host_name(_request_with_headers({"x-forwarded-host": forwarded_host})) == expected


def test_forwarded_host_header_name_is_case_insensitive() -> None:
    assert get_forwarded_host_name(_request_with_headers({"X-Forwarded-Host": "localhost:3001"})) == "localhost"


@pytest.mark.parametrize("headers", [{}, {"x-forwarded-host": ""}], ids=["missing", "empty"])
def test_no_forwarded_host_has_no_name(headers: dict[str, str]) -> None:
    assert get_forwarded_host_name(_request_with_headers(headers)) is None


def test_origin_verify_header_is_read_from_the_authorizer_event() -> None:
    request = _authorizer_request_with_headers({"x-amzn-waf-origin-verify": "origin-secret-current"})

    assert get_origin_verify_header(request) == "origin-secret-current"


def test_origin_verify_header_name_is_case_insensitive() -> None:
    request = _authorizer_request_with_headers({"X-Amzn-Waf-Origin-Verify": "origin-secret-current"})

    assert get_origin_verify_header(request) == "origin-secret-current"


@pytest.mark.parametrize("headers", [{}, {"x-amzn-waf-origin-verify": ""}], ids=["missing", "empty"])
def test_no_origin_verify_header_is_none(headers: dict[str, str]) -> None:
    assert get_origin_verify_header(_authorizer_request_with_headers(headers)) is None


def test_authorizer_event_without_headers_has_no_origin_verify_header() -> None:
    event = load_event("integration", "api_gateway_authorizer_v2_session")
    del event["headers"]

    assert get_origin_verify_header(APIGatewayAuthorizerEventV2(event)) is None
