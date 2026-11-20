import uuid

from aws_cdk import Environment
from aws_cdk.assertions import Template
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource, Table

from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config


def create_table_from_data_stack(dynamodb: DynamoDBServiceResource, construct_id: str) -> Table:
    # The schema comes from the synthesized template, so the test follows the deployed table
    stack = BffSubscriptionsDataStack(
        create_app(), "BffSubscriptionsData-development", environment_config=create_config(), env=Environment(account=TEST_ACCOUNT)
    )
    tables = Template.from_stack(stack).find_resources("AWS::DynamoDB::GlobalTable")
    (properties,) = [table["Properties"] for logical_id, table in tables.items() if logical_id.startswith(construct_id)]
    table_name = f"{construct_id}-{uuid.uuid4()}"
    indexes = properties.get("GlobalSecondaryIndexes")
    if indexes is None:
        return dynamodb.create_table(
            TableName=table_name,
            KeySchema=properties["KeySchema"],
            AttributeDefinitions=properties["AttributeDefinitions"],
            BillingMode="PAY_PER_REQUEST",
        )
    return dynamodb.create_table(
        TableName=table_name,
        KeySchema=properties["KeySchema"],
        AttributeDefinitions=properties["AttributeDefinitions"],
        GlobalSecondaryIndexes=indexes,
        BillingMode="PAY_PER_REQUEST",
    )
