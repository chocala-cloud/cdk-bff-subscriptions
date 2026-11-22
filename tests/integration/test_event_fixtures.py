import json
from pathlib import Path

import pytest
from aws_lambda_powertools.utilities.parser.models import ApiGatewayAuthorizerRequestV2, APIGatewayProxyEventV2Model
from pydantic import BaseModel

pytestmark = pytest.mark.integration

_TESTS = Path(__file__).resolve().parents[1]
_MODELS: dict[str, type[BaseModel]] = {
    "http_api_v2": APIGatewayProxyEventV2Model,
    "api_gateway_authorizer_v2": ApiGatewayAuthorizerRequestV2,
}
_FIXTURES = sorted(path for path in _TESTS.glob("*/fixtures/events/*.json") if not path.name.endswith("_bodies.json"))


def _to_id(path: Path) -> str:
    return str(path.relative_to(_TESTS))


def _get_model(fixture: Path) -> type[BaseModel]:
    models = [model for prefix, model in _MODELS.items() if fixture.stem.startswith(prefix)]
    assert models, f"no model registered for {fixture.name}"
    return models[0]


def test_event_fixtures_exist() -> None:
    assert _FIXTURES, "no tests/*/fixtures/events/*.json: the validation below would be vacuous"


@pytest.mark.parametrize("fixture", _FIXTURES, ids=_to_id)
def test_event_fixture_matches_its_model(fixture: Path) -> None:
    _get_model(fixture).model_validate(json.loads(fixture.read_text()))
