from collections.abc import Iterator

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy


@pytest.fixture(scope="session")
def dynamodb() -> Iterator[DynamoDBServiceResource]:
    container = DockerContainer("amazon/dynamodb-local:2.6.1").with_exposed_ports(8000).waiting_for(LogMessageWaitStrategy("CorsParams"))
    with container:
        yield boto3.resource(
            "dynamodb",
            region_name="eu-west-1",
            endpoint_url=f"http://{container.get_container_host_ip()}:{container.get_exposed_port(8000)}",
            aws_access_key_id="test",
            aws_secret_access_key="test",
        )
