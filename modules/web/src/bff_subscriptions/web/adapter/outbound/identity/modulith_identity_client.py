import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from boto3.dynamodb.conditions import Key

from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table
    from mypy_boto3_lambda.client import LambdaClient


@dataclass(frozen=True, slots=True)
class ModulithIdentityClient(IdentityClient):
    identities: Table
    user_pool_id: str
    lambda_client: LambdaClient | None = None
    create_identity_function_arn: str | None = None

    def find_by_subject(self, subject: str) -> Identity | None:
        response = self.identities.get_item(Key={"providerSubject": f"cognito#{self.user_pool_id}#{subject}"})
        item = response.get("Item")
        return None if item is None else _to_identity(item)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        response = self.identities.query(IndexName="byIdentityId", KeyConditionExpression=Key("identityId").eq(identity_id), Limit=1)
        items = response["Items"]
        return _to_identity(items[0]) if items else None

    def create(self, claims: IdTokenClaims) -> Identity:
        if self.lambda_client is None or self.create_identity_function_arn is None:
            raise InternalServerError("identity client was built without the create identity function")
        request = {"userId": claims.subject, "username": claims.username}
        response = self.lambda_client.invoke(FunctionName=self.create_identity_function_arn, Payload=json.dumps(request).encode())
        if response.get("FunctionError"):
            raise InternalServerError(f"CreateIdentity failed: {response['FunctionError']}")
        return _to_identity(json.loads(response["Payload"].read()))


def _to_identity(item: Mapping[str, object]) -> Identity:
    person_id = item.get("personId")
    return Identity(identity_id=str(item["identityId"]), person_id=None if person_id is None else str(person_id))
