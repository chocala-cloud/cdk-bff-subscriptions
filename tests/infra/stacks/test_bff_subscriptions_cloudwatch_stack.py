import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Template

from infra.config.environment import EnvironmentConfig
from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_DASHBOARD = "LambdaDashboard37109804"
_AUTHENTICATION_FUNCTION = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthenticationFunction0FEDB908444717FB>"
_AUTHORIZATION_FUNCTION = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthorizationSessionFunction2E99C15EC91AF417>"
_AUTHORIZATION_ORIGIN_FUNCTION = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthorizationOriginFunction624013EDB71CCE5B>"
_AUTHENTICATION_LOG_GROUP = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthenticationLambdaLogGroup19222ECD69F3AF7F>"
_AUTHORIZATION_LOG_GROUP = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthorizationLambdaLogGroupA5EAC65C35FE6209>"
_AUTHORIZATION_ORIGIN_LOG_GROUP = "<BffSubscriptionsAuth-development:eu-west-1:PublishOutputRefAuthorizationOriginLambdaLogGroupD9E1A7D459EC8C08>"
_COLD_START_QUERY = (
    f"SOURCE '{_AUTHENTICATION_LOG_GROUP}' | SOURCE '{_AUTHORIZATION_LOG_GROUP}' | SOURCE '{_AUTHORIZATION_ORIGIN_LOG_GROUP}'"
    ' | filter type = "platform.report" and ispresent(record.metrics.initDurationMs)\n'
    r"| parse @logStream /\d{4}\/\d{2}\/\d{2}\/(?<func>[^\[]+)\[/"
    "\n| stats count(*) as coldStarts, avg(record.metrics.initDurationMs) as avgInit, "
    "pct(record.metrics.initDurationMs, 95) as p95Init, max(record.metrics.initDurationMs) as maxInit, "
    "avg(record.metrics.durationMs) as avgFirstInvocation, max(record.metrics.durationMs) as maxFirstInvocation by func"
)


def _synth(config: EnvironmentConfig, code_path: Path) -> Template:
    return Template.from_stack(create_stacks(config, code_path).cloudwatch)


def _to_text(part: str | Mapping[str, Any]) -> str:
    if isinstance(part, str):
        return part
    if part == {"Ref": "AWS::Region"}:
        return "<region>"
    output = part["Fn::GetStackOutput"]
    return f"<{output['StackName']}:{output['Region']}:{output['OutputName']}>"


def _read_dashboard_body(template: Template) -> dict[str, Any]:
    dashboards = template.find_resources("AWS::CloudWatch::Dashboard")
    assert _DASHBOARD in dashboards, f"no dashboard {_DASHBOARD}"
    parts = dashboards[_DASHBOARD]["Properties"]["DashboardBody"]["Fn::Join"][1]
    body: dict[str, Any] = json.loads("".join(_to_text(part) for part in parts))
    return body


def _build_graph(title: str, x: int, y: int, metrics: list[list[Any]]) -> dict[str, Any]:
    return {
        "type": "metric",
        "width": 6,
        "height": 6,
        "x": x,
        "y": y,
        "properties": {"view": "timeSeries", "title": title, "region": "<region>", "metrics": metrics, "yAxis": {}},
    }


def _build_row(function_name: str, y: int) -> list[dict[str, Any]]:
    return [
        {"type": "text", "width": 24, "height": 1, "x": 0, "y": y, "properties": {"markdown": f"### {function_name}"}},
        _build_graph("Errors", 0, y + 1, [["AWS/Lambda", "Errors", "FunctionName", function_name, {"period": 60, "stat": "Sum"}]]),
        _build_graph(
            "Duration",
            6,
            y + 1,
            [
                ["AWS/Lambda", "Duration", "FunctionName", function_name, {"label": "Average", "period": 60}],
                ["AWS/Lambda", "Duration", "FunctionName", function_name, {"label": "p99", "period": 60, "stat": "p99"}],
            ],
        ),
        _build_graph("Invocations", 12, y + 1, [["AWS/Lambda", "Invocations", "FunctionName", function_name, {"period": 60, "stat": "Sum"}]]),
        _build_graph(
            "Concurrent executions",
            18,
            y + 1,
            [["AWS/Lambda", "ConcurrentExecutions", "FunctionName", function_name, {"period": 60, "stat": "Maximum"}]],
        ),
    ]


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return _synth(create_config(), tmp_path)


@pytest.fixture
def prod(tmp_path: Path) -> Template:
    return _synth(create_config(env="PRODUCTION"), tmp_path)


def test_owns_only_the_dashboard(dev: Template) -> None:
    dev.resource_count_is("AWS::CloudWatch::Dashboard", 1)


def test_dashboard_is_named_after_its_environment(dev: Template) -> None:
    dev.has_resource_properties("AWS::CloudWatch::Dashboard", {"DashboardName": "bff-subscriptions-development"})


def test_production_dashboard_has_its_own_name(prod: Template) -> None:
    prod.has_resource_properties("AWS::CloudWatch::Dashboard", {"DashboardName": "bff-subscriptions-production"})


def test_dashboard_adapts_the_period_to_the_time_range(dev: Template) -> None:
    assert _read_dashboard_body(dev)["periodOverride"] == "auto"


def test_dashboard_tabulates_the_cold_starts_of_every_function_from_their_log_groups(dev: Template) -> None:
    cold_starts, *_ = _read_dashboard_body(dev)["widgets"]

    assert cold_starts == {
        "type": "log",
        "width": 24,
        "height": 6,
        "x": 0,
        "y": 0,
        "properties": {
            "view": "table",
            "title": "Cold starts: init and first invocation (ms)",
            "region": "<region>",
            "query": _COLD_START_QUERY,
        },
    }


def test_dashboard_draws_errors_duration_invocations_and_concurrency_of_every_function(dev: Template) -> None:
    _, *function_widgets = _read_dashboard_body(dev)["widgets"]

    assert function_widgets == [
        *_build_row(_AUTHENTICATION_FUNCTION, 6),
        *_build_row(_AUTHORIZATION_FUNCTION, 13),
        *_build_row(_AUTHORIZATION_ORIGIN_FUNCTION, 20),
    ]


def test_dashboard_is_tagged(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::CloudWatch::Dashboard",
        {
            "Tags": [
                {"Key": "Environment", "Value": "DEVELOPMENT"},
                {"Key": "ManagedBy", "Value": "cdk"},
                {"Key": "Project", "Value": "cdk-bff-subscriptions"},
            ]
        },
    )


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {_DASHBOARD}
