from pathlib import Path

import pytest
from aws_cdk import Stack

from app import build_app

pytestmark = pytest.mark.infra


def test_app_creates_both_stacks_for_every_environment(tmp_path: Path) -> None:
    app = build_app(code_path=tmp_path)
    stacks = [child for child in app.node.children if isinstance(child, Stack)]

    assert sorted((stack.stack_name, stack.account, stack.region, stack.termination_protection) for stack in stacks) == [
        ("BffSubscriptions-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptions-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsData-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsData-production", "792289066708", "eu-west-1", True),
    ]

    app.synth()
