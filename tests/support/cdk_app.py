import json
from pathlib import Path
from typing import Any

from aws_cdk import App

_CDK_JSON = Path(__file__).resolve().parents[2] / "cdk.json"


def create_app() -> App:
    # Same feature flags as `cdk synth`, so the tests assert on the template that gets deployed
    context: dict[str, Any] = json.loads(_CDK_JSON.read_text())["context"]
    return App(context=context)
