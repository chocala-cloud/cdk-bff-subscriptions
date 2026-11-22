import json
import socket
from collections.abc import Mapping
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import httpx
from aws_cdk import Environment
from aws_cdk.assertions import Template
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.aws import create_dynamodb_client, create_dynamodb_resource, create_kms_client
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBServiceResource
    from mypy_boto3_dynamodb.service_resource import Table

TableName = Literal["sessions", "identities", "modulith_identities"]

DYNAMODB_LOCAL_IMAGE = "amazon/dynamodb-local:3.3.2"
WIREMOCK_IMAGE = "wiremock/wiremock:3.13.1"
MOTO_SERVER_IMAGE = "motoserver/moto:5.1.18"
# Fixed: the ID tokens and the JWKS in fixtures/wiremock/cognito/ carry this issuer
WIREMOCK_HOST_PORT = 47815
WIREMOCK_ENDPOINT = f"http://localhost:{WIREMOCK_HOST_PORT}"
_DYNAMODB_LOCAL_PORT = 8000
_WIREMOCK_PORT = 8080
_WIREMOCK_HTTPS_PORT = 8443
_MOTO_SERVER_PORT = 5000
_TABLE_NAMES: tuple[TableName, ...] = ("sessions", "identities", "modulith_identities")
_DATA_STACK_TABLES: dict[TableName, str] = {"sessions": "SessionsTable", "identities": "IdentitiesTable"}
# cdk-modulith-core's identities table, the source of scripts/migrate_identities.py: this repo cannot synthesise it
_MODULITH_IDENTITIES_TABLE: dict[str, Any] = {
    "TableName": "modulith_identities",
    "KeySchema": [{"AttributeName": "providerSubject", "KeyType": "HASH"}],
    "AttributeDefinitions": [{"AttributeName": "providerSubject", "AttributeType": "S"}],
    "BillingMode": "PAY_PER_REQUEST",
}


class DynamoDbLocal:
    def __init__(self) -> None:
        self._container = (
            DockerContainer(DYNAMODB_LOCAL_IMAGE)
            .with_exposed_ports(_DYNAMODB_LOCAL_PORT)
            .waiting_for(LogMessageWaitStrategy("Initializing DynamoDB Local"))
        )

    @property
    def endpoint(self) -> str:
        return f"http://{self._container.get_container_host_ip()}:{self._container.get_exposed_port(_DYNAMODB_LOCAL_PORT)}"

    @cached_property
    def _resource(self) -> DynamoDBServiceResource:
        return create_dynamodb_resource(self.endpoint)

    def start(self) -> None:
        self._container.start()
        client = create_dynamodb_client(self.endpoint)
        template = Template.from_stack(_build_data_stack())
        for name, construct_id in _DATA_STACK_TABLES.items():
            client.create_table(**_to_create_table_arguments(template, construct_id, name))
        client.create_table(**_MODULITH_IDENTITIES_TABLE)

    def stop(self) -> None:
        self._container.stop()

    def table(self, name: TableName) -> Table:
        return self._resource.Table(name)

    def reset(self) -> None:
        for name in _TABLE_NAMES:
            _empty(self.table(name))

    def load_items(self, name: TableName, path: Path) -> None:
        try:
            _put_items(self.table(name), json.loads(path.read_text(), parse_float=Decimal))
        except Exception as error:
            error.add_note(f"while loading {path}")
            raise


class WireMock:
    def __init__(self) -> None:
        self._container = (
            DockerContainer(WIREMOCK_IMAGE)
            .with_command(f"--https-port {_WIREMOCK_HTTPS_PORT}")
            .with_bind_ports(_WIREMOCK_PORT, WIREMOCK_HOST_PORT)
            .with_exposed_ports(_WIREMOCK_HTTPS_PORT)
            .waiting_for(LogMessageWaitStrategy("https-port:"))
        )

    @property
    def endpoint(self) -> str:
        return WIREMOCK_ENDPOINT

    @property
    def https_host(self) -> str:
        return f"localhost:{self._container.get_exposed_port(_WIREMOCK_HTTPS_PORT)}"

    def start(self) -> None:
        _require_free_port(WIREMOCK_HOST_PORT)
        self._container.start()

    def stop(self) -> None:
        self._container.stop()

    def reset(self) -> None:
        httpx.post(f"{self.endpoint}/__admin/reset").raise_for_status()

    def load_stubs(self, path: Path) -> None:
        try:
            stubs: dict[str, Any] = json.loads(path.read_text())
            for mapping in stubs.get("mappings", [stubs]):
                httpx.post(f"{self.endpoint}/__admin/mappings", json=mapping).raise_for_status()
        except Exception as error:
            error.add_note(f"while loading {path}")
            raise

    def count_requests(self, pattern: Mapping[str, Any]) -> int:
        response = httpx.post(f"{self.endpoint}/__admin/requests/count", json=pattern)
        response.raise_for_status()
        count: int = response.json()["count"]
        return count


class MotoServer:
    def __init__(self) -> None:
        self._container = DockerContainer(MOTO_SERVER_IMAGE).with_exposed_ports(_MOTO_SERVER_PORT).waiting_for(LogMessageWaitStrategy("Running on"))

    @property
    def endpoint(self) -> str:
        return f"http://{self._container.get_container_host_ip()}:{self._container.get_exposed_port(_MOTO_SERVER_PORT)}"

    def start(self) -> None:
        self._container.start()

    def stop(self) -> None:
        self._container.stop()

    def reset(self) -> None:
        httpx.post(f"{self.endpoint}/moto-api/reset").raise_for_status()

    def create_key(self) -> str:
        return create_kms_client(self.endpoint).create_key()["KeyMetadata"]["Arn"]


def _require_free_port(port: int) -> None:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as error:
            raise RuntimeError(f"port {port} is taken: WireMock needs it, the issuer of the Cognito fixtures is on it") from error


def _build_data_stack() -> BffSubscriptionsDataStack:
    config = create_config()
    env = Environment(account=TEST_ACCOUNT, region=config.region)
    return BffSubscriptionsDataStack(create_app(), f"BffSubscriptionsData-{config.env_slug}", environment_config=config, env=env)


def _to_create_table_arguments(template: Template, construct_id: str, table_name: str) -> dict[str, Any]:
    # The definition comes from the synthesised template: keys and indexes have one source of truth
    tables = template.find_resources("AWS::DynamoDB::GlobalTable")
    matches = [table["Properties"] for logical_id, table in tables.items() if logical_id.startswith(construct_id)]
    assert len(matches) == 1, f"expected exactly one {construct_id} in the data stack"
    properties: Mapping[str, Any] = matches[0]
    arguments: dict[str, Any] = {
        "TableName": table_name,
        "KeySchema": properties["KeySchema"],
        "AttributeDefinitions": properties["AttributeDefinitions"],
        "BillingMode": properties["BillingMode"],
    }
    indexes = properties.get("GlobalSecondaryIndexes", [])
    if indexes:
        arguments["GlobalSecondaryIndexes"] = [{key: index[key] for key in ("IndexName", "KeySchema", "Projection")} for index in indexes]
    return arguments


def _put_items(table: Table, items: list[dict[str, Any]]) -> None:
    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)


def _empty(table: Table) -> None:
    key_names = [key["AttributeName"] for key in table.key_schema]
    items = _scan_all(table)
    with table.batch_writer() as batch:
        for item in items:
            batch.delete_item(Key={name: item[name] for name in key_names})


def _scan_all(table: Table) -> list[dict[str, Any]]:
    response = table.scan()
    items = list(response["Items"])
    while "LastEvaluatedKey" in response:
        response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response["Items"])
    return items
