from aws_cdk.aws_apigatewayv2 import HttpNoneAuthorizer, HttpRoute, HttpRouteIntegration, HttpRouteKey, IHttpApi, IHttpRouteAuthorizer
from constructs import Construct

ANONYMOUS_ROUTE_KEYS = frozenset(
    {
        "GET /auth/login",
        "GET /auth/callback",
        "GET /auth/session",
        "POST /auth/refresh",
        "POST /auth/logout",
    }
)


# A subclass, not a wrapper construct: a wrapper adds a level to every logical ID and CloudFormation replaces the routes
class WebApiRoute(HttpRoute):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        http_api: IHttpApi,
        route_key: HttpRouteKey,
        integration: HttpRouteIntegration,
        authorizer: IHttpRouteAuthorizer | None = None,
    ) -> None:
        is_anonymous = authorizer is None or isinstance(authorizer, HttpNoneAuthorizer)
        if is_anonymous and route_key.key not in ANONYMOUS_ROUTE_KEYS:
            raise ValueError(f"route {route_key.key} needs an authorizer: it is not on the anonymous allowlist")
        super().__init__(scope, construct_id, http_api=http_api, route_key=route_key, integration=integration, authorizer=authorizer)
