from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest

from tests.support.containers import DynamoDbLocal, MotoServer, TableName, WireMock
from tests.support.fixtures import build_fixture_path, get_layer, require_container_layer

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


# Session fixtures live only here: imported into two conftest files, each layer would start its own container
@pytest.fixture(scope="session")
def dynamodb_local_container() -> Iterator[DynamoDbLocal]:
    container = DynamoDbLocal()
    container.start()
    yield container
    container.stop()


@pytest.fixture(scope="session")
def wiremock_container() -> Iterator[WireMock]:
    container = WireMock()
    container.start()
    yield container
    container.stop()


@pytest.fixture(scope="session")
def moto_server_container() -> Iterator[MotoServer]:
    container = MotoServer()
    container.start()
    yield container
    container.stop()


@pytest.fixture
def dynamodb(request: pytest.FixtureRequest, dynamodb_local_container: DynamoDbLocal) -> DynamoDbLocal:
    require_container_layer(request.path)
    dynamodb_local_container.reset()
    layer = get_layer(request.path)
    for table, file in _get_dynamodb_items(request.node):
        dynamodb_local_container.load_items(table, build_fixture_path(layer, "dynamodb", table, file))
    return dynamodb_local_container


@pytest.fixture
def wiremock(request: pytest.FixtureRequest, wiremock_container: WireMock) -> WireMock:
    require_container_layer(request.path)
    wiremock_container.reset()
    layer = get_layer(request.path)
    for file in _get_wiremock_stubs(request.node):
        wiremock_container.load_stubs(build_fixture_path(layer, "wiremock", file))
    return wiremock_container


@pytest.fixture
def kms(request: pytest.FixtureRequest, moto_server_container: MotoServer) -> MotoServer:
    require_container_layer(request.path)
    moto_server_container.reset()
    return moto_server_container


@pytest.fixture
def session_key_arn(kms: MotoServer) -> str:
    return kms.create_key()


@pytest.fixture(autouse=True)
def _load_marked_fixtures(request: pytest.FixtureRequest) -> None:
    if request.node.get_closest_marker("dynamodb_items"):
        request.getfixturevalue("dynamodb")
    if request.node.get_closest_marker("wiremock_stubs"):
        request.getfixturevalue("wiremock")


@pytest.fixture
def sessions_table(dynamodb: DynamoDbLocal) -> Table:
    return dynamodb.table("sessions")


@pytest.fixture
def identities_table(dynamodb: DynamoDbLocal) -> Table:
    return dynamodb.table("identities")


@pytest.fixture
def modulith_identities_table(dynamodb: DynamoDbLocal) -> Table:
    return dynamodb.table("modulith_identities")


def _get_dynamodb_items(node: pytest.Item) -> list[tuple[TableName, str]]:
    items: list[tuple[TableName, str]] = []
    for marker in node.iter_markers("dynamodb_items"):
        table: TableName = marker.args[0]
        items.extend((table, file) for file in marker.args[1:])
    return list(dict.fromkeys(items))


def _get_wiremock_stubs(node: pytest.Item) -> list[str]:
    files: list[str] = []
    for marker in node.iter_markers("wiremock_stubs"):
        files.extend(marker.args)
    return list(dict.fromkeys(files))
