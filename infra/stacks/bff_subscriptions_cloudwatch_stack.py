from typing import Any

from aws_cdk import Duration, Stack, Tags
from aws_cdk.aws_cloudwatch import Dashboard, GraphWidget, IWidget, LogQueryVisualizationType, LogQueryWidget, PeriodOverride, TextWidget
from aws_cdk.aws_lambda import Function
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class BffSubscriptionsCloudWatchStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        functions: tuple[Function, ...],
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        period = Duration.minutes(1)

        rows: list[list[IWidget]] = [
            [
                LogQueryWidget(
                    title="Cold starts: init and first invocation (ms)",
                    width=24,
                    height=6,
                    view=LogQueryVisualizationType.TABLE,
                    log_group_names=[function.log_group.log_group_name for function in functions],
                    query_lines=[
                        'filter type = "platform.report" and ispresent(record.metrics.initDurationMs)',
                        r"parse @logStream /\d{4}\/\d{2}\/\d{2}\/(?<func>[^\[]+)\[/",
                        "stats count(*) as coldStarts, avg(record.metrics.initDurationMs) as avgInit, "
                        "pct(record.metrics.initDurationMs, 95) as p95Init, max(record.metrics.initDurationMs) as maxInit, "
                        "avg(record.metrics.durationMs) as avgFirstInvocation, max(record.metrics.durationMs) as maxFirstInvocation by func",
                    ],
                )
            ]
        ]
        for function in functions:
            rows.append([TextWidget(markdown=f"### {function.function_name}", width=24, height=1)])
            rows.append(
                [
                    GraphWidget(
                        title="Errors",
                        width=6,
                        height=6,
                        left=[function.metric_errors(statistic="Sum", period=period)],
                    ),
                    GraphWidget(
                        title="Duration",
                        width=6,
                        height=6,
                        left=[
                            function.metric_duration(statistic="Average", period=period, label="Average"),
                            function.metric_duration(statistic="p99", period=period, label="p99"),
                        ],
                    ),
                    GraphWidget(
                        title="Invocations",
                        width=6,
                        height=6,
                        left=[function.metric_invocations(statistic="Sum", period=period)],
                    ),
                    GraphWidget(
                        title="Concurrent executions",
                        width=6,
                        height=6,
                        left=[function.metric("ConcurrentExecutions", statistic="Maximum", period=period)],
                    ),
                ]
            )

        Dashboard(
            self,
            "LambdaDashboard",
            dashboard_name=f"bff-subscriptions-{environment_config.env_slug}",
            period_override=PeriodOverride.AUTO,
            widgets=rows,
        )

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
