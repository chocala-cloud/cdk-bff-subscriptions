import pytest
from aws_cdk import Stack
from aws_cdk.assertions import Template
from aws_cdk.aws_apigatewayv2 import HttpApi, HttpAuthorizer, HttpMethod, HttpNoneAuthorizer, HttpRouteKey
from aws_cdk.aws_apigatewayv2_integrations import HttpUrlIntegration

from infra.web_api_route import ANONYMOUS_ROUTE_KEYS, WebApiRoute
from tests.support.cdk_app import create_app

pytestmark = pytest.mark.infra


@pytest.fixture
def stack() -> Stack:
    return Stack(create_app(), "WebApiRouteTest")


@pytest.fixture
def http_api(stack: Stack) -> HttpApi:
    return HttpApi(stack, "HttpApi", create_default_stage=False)


def test_anonymous_route_keys_are_the_auth_routes() -> None:
    assert sorted(ANONYMOUS_ROUTE_KEYS) == [
        "GET /auth/callback",
        "GET /auth/login",
        "GET /auth/session",
        "POST /auth/logout",
        "POST /auth/refresh",
    ]


@pytest.mark.parametrize(
    ("path", "method"),
    [("/v1/people", HttpMethod.POST), ("/auth/login", HttpMethod.POST)],
    ids=["unlisted-path", "listed-path-with-another-method"],
)
def test_route_without_an_authorizer_is_refused_unless_its_key_is_anonymous(stack: Stack, http_api: HttpApi, path: str, method: HttpMethod) -> None:
    integration = HttpUrlIntegration("Integration", "https://example.com")

    with pytest.raises(ValueError, match=rf"^route {method.value} {path} needs an authorizer: it is not on the anonymous allowlist$"):
        WebApiRoute(stack, "Route", http_api=http_api, route_key=HttpRouteKey.with_(path, method), integration=integration)


def test_route_with_the_none_authorizer_is_refused_unless_its_key_is_anonymous(stack: Stack, http_api: HttpApi) -> None:
    integration = HttpUrlIntegration("Integration", "https://example.com")

    with pytest.raises(ValueError, match=r"^route POST /v1/people needs an authorizer"):
        WebApiRoute(
            stack,
            "Route",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/v1/people", HttpMethod.POST),
            integration=integration,
            authorizer=HttpNoneAuthorizer(),
        )


def test_anonymous_route_is_created_without_authorization(stack: Stack, http_api: HttpApi) -> None:
    integration = HttpUrlIntegration("Integration", "https://example.com")

    WebApiRoute(stack, "Route", http_api=http_api, route_key=HttpRouteKey.with_("/auth/login", HttpMethod.GET), integration=integration)

    (route,) = Template.from_stack(stack).find_resources("AWS::ApiGatewayV2::Route").values()
    assert (route["Properties"]["RouteKey"], route["Properties"]["AuthorizationType"]) == ("GET /auth/login", "NONE")


def test_route_with_an_authorizer_sits_behind_it(stack: Stack, http_api: HttpApi) -> None:
    integration = HttpUrlIntegration("Integration", "https://example.com")
    authorizer = HttpAuthorizer.from_http_authorizer_attributes(stack, "SessionAuthorizer", authorizer_id="abc123", authorizer_type="CUSTOM")

    WebApiRoute(
        stack,
        "Route",
        http_api=http_api,
        route_key=HttpRouteKey.with_("/v1/people", HttpMethod.POST),
        integration=integration,
        authorizer=authorizer,
    )

    (route,) = Template.from_stack(stack).find_resources("AWS::ApiGatewayV2::Route").values()
    properties = route["Properties"]
    assert (properties["RouteKey"], properties["AuthorizationType"], properties["AuthorizerId"]) == ("POST /v1/people", "CUSTOM", "abc123")


def test_route_keeps_the_logical_id_an_http_route_would_have(stack: Stack, http_api: HttpApi) -> None:
    # A wrapper construct would add a level to the ID, and CloudFormation would replace every deployed route
    integration = HttpUrlIntegration("Integration", "https://example.com")

    WebApiRoute(
        stack, "AuthenticationLoginRoute", http_api=http_api, route_key=HttpRouteKey.with_("/auth/login", HttpMethod.GET), integration=integration
    )

    routes = Template.from_stack(stack).find_resources("AWS::ApiGatewayV2::Route")
    assert set(routes) == {"AuthenticationLoginRoute6CA7E413"}
