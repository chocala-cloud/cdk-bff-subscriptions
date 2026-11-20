import json
import re
import uuid
from dataclasses import replace

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource
from pytest_httpserver import HTTPServer
from werkzeug import Request, Response

from bff_subscriptions.web.adapter.outbound.identity.modulith_identity_client import ModulithIdentityClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims

pytestmark = pytest.mark.integration

_CREATE_IDENTITY_ARN = "arn:aws:lambda:eu-west-1:111111111111:function:modulith-core-identity-create-identity-development"
_INVOKE_PATH = re.compile(r"^/2015-03-31/functions/.+/invocations$")


@pytest.fixture
def identity_client(dynamodb: DynamoDBServiceResource, httpserver: HTTPServer) -> ModulithIdentityClient:
    # Mirrors the identities table of cdk-modulith-core: personId is absent until the person is linked
    identities = dynamodb.create_table(
        TableName=f"identities-{uuid.uuid4()}",
        KeySchema=[{"AttributeName": "providerSubject", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "providerSubject", "AttributeType": "S"},
            {"AttributeName": "identityId", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "byIdentityId",
                "KeySchema": [{"AttributeName": "identityId", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "INCLUDE", "NonKeyAttributes": ["personId", "status"]},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    identities.put_item(
        Item={
            "providerSubject": "cognito#eu-west-1_test#sub-ana",
            "identityId": "identity-ana",
            "userId": "sub-ana",
            "username": "ana",
            "status": "active",
            "personId": "person-ana",
        }
    )
    identities.put_item(
        Item={
            "providerSubject": "cognito#eu-west-1_test#sub-leo",
            "identityId": "identity-leo",
            "userId": "sub-leo",
            "username": "leo",
            "status": "active",
        }
    )
    # A local HTTP fake of the Lambda Invoke API: boto3 serializes and signs a real request
    lambda_client = boto3.client(
        "lambda",
        region_name="eu-west-1",
        endpoint_url=httpserver.url_for("/"),
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    return ModulithIdentityClient(
        identities=identities, user_pool_id="eu-west-1_test", lambda_client=lambda_client, create_identity_function_arn=_CREATE_IDENTITY_ARN
    )


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("sub-ana", Identity("identity-ana", "person-ana")), ("sub-leo", Identity("identity-leo", None)), ("sub-new", None)],
    ids=["linked", "not-linked-yet", "unknown"],
)
def test_identity_is_found_by_the_cognito_subject(identity_client: ModulithIdentityClient, subject: str, expected: Identity | None) -> None:
    assert identity_client.find_by_subject(subject) == expected


def test_identity_is_found_by_its_id(identity_client: ModulithIdentityClient) -> None:
    assert identity_client.find_by_identity_id("identity-ana") == Identity("identity-ana", "person-ana")


def test_create_sends_the_user_id_and_username_and_returns_an_identity_without_person(
    httpserver: HTTPServer, identity_client: ModulithIdentityClient
) -> None:
    received: list[object] = []

    def respond(request: Request) -> Response:
        received.append(json.loads(request.data))
        created = {"identityId": "identity-new", "userId": "sub-ana", "username": "ana", "status": "active", "personId": None}
        return Response(json.dumps(created), content_type="application/json")

    httpserver.expect_request(_INVOKE_PATH, method="POST").respond_with_handler(respond)

    identity = identity_client.create(IdTokenClaims(subject="sub-ana", username="ana"))

    assert identity == Identity(identity_id="identity-new", person_id=None)
    assert received == [{"userId": "sub-ana", "username": "ana"}]


def test_create_failure_is_an_error(httpserver: HTTPServer, identity_client: ModulithIdentityClient) -> None:
    httpserver.expect_request(_INVOKE_PATH, method="POST").respond_with_json(
        {"errorMessage": "boom", "errorType": "RuntimeError"}, headers={"X-Amz-Function-Error": "Unhandled"}
    )

    with pytest.raises(InternalServerError, match=r"^CreateIdentity failed: Unhandled$"):
        identity_client.create(IdTokenClaims(subject="sub-ana", username="ana"))


def test_create_without_the_function_is_an_error(identity_client: ModulithIdentityClient) -> None:
    lookup_only = replace(identity_client, lambda_client=None, create_identity_function_arn=None)

    with pytest.raises(InternalServerError, match=r"^identity client was built without the create identity function$"):
        lookup_only.create(IdTokenClaims(subject="sub-ana", username="ana"))
