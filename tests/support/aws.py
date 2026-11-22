from typing import TYPE_CHECKING

import boto3

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient, DynamoDBServiceResource
    from mypy_boto3_kms import KMSClient
    from mypy_boto3_secretsmanager import SecretsManagerClient

TEST_REGION = "eu-west-1"
TEST_KEY_ID = "test"
TEST_SECRET = "test"  # noqa: S105 - fake credential for local emulators


def create_dynamodb_client(endpoint: str) -> DynamoDBClient:
    return boto3.client("dynamodb", endpoint_url=endpoint, region_name=TEST_REGION, aws_access_key_id=TEST_KEY_ID, aws_secret_access_key=TEST_SECRET)


def create_dynamodb_resource(endpoint: str) -> DynamoDBServiceResource:
    return boto3.resource(
        "dynamodb", endpoint_url=endpoint, region_name=TEST_REGION, aws_access_key_id=TEST_KEY_ID, aws_secret_access_key=TEST_SECRET
    )


def create_kms_client(endpoint: str) -> KMSClient:
    return boto3.client("kms", endpoint_url=endpoint, region_name=TEST_REGION, aws_access_key_id=TEST_KEY_ID, aws_secret_access_key=TEST_SECRET)


def create_secrets_manager_client(endpoint: str) -> SecretsManagerClient:
    return boto3.client(
        "secretsmanager", endpoint_url=endpoint, region_name=TEST_REGION, aws_access_key_id=TEST_KEY_ID, aws_secret_access_key=TEST_SECRET
    )
