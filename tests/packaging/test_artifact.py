import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from importlib.util import cache_from_source
from pathlib import Path
from typing import Any, NoReturn

import httpx
import pytest

from tests.support.fixtures import load_event

pytestmark = pytest.mark.packaging

_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE = _ROOT / "dist" / "web" / "package"
_ZIP = _ROOT / "dist" / "web" / "bff_subscriptions_web.zip"
_SOURCES = sorted(_ROOT.glob("modules/*/src/bff_subscriptions"))
_LAMBDA_IMAGE = "public.ecr.aws/lambda/python:3.14"
_UNCHECKED_HASH = 0b01  # PEP 552 flags: hash-based, the source is never checked
# Building a port needs every variable, but no AWS call happens before these answers
_ENVIRONMENT = {
    "AWS_DEFAULT_REGION": "eu-west-1",
    "SESSIONS_TABLE_NAME": "sessions",
    "LOGIN_STATE_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:111111111111:secret:login-state-secret",
    "SESSION_KEY_ARN": "arn:aws:kms:eu-west-1:111111111111:key/00000000-0000-0000-0000-000000000000",
    "COGNITO_DOMAIN": "auth.test",
    "COGNITO_ISSUER_URL": "https://cognito-idp.eu-west-1.amazonaws.com/eu-west-1_test",
    "COGNITO_USER_POOL_ID": "eu-west-1_test",
    "COGNITO_CLIENT_ID": "client-1",
    "COGNITO_CLIENT_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:111111111111:secret:client-secret",
    "IDENTITIES_TABLE_ARN": "arn:aws:dynamodb:eu-west-1:111111111111:table/identities",
    "ORIGIN_VERIFY_MODE": "off",
    "ORIGIN_VERIFY_SECRET_NAME": "avila-labs/development/cdk-platform-infra/waf/origin-verify",
}


def _skip_or_fail(reason: str) -> NoReturn:
    # A deploy sets PACKAGING_REQUIRE=1: there a missing artifact or Docker fails instead of skipping
    if os.environ.get("PACKAGING_REQUIRE") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
    return port


def _invoke(url: str, event: dict[str, Any]) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    while True:
        try:
            response: dict[str, Any] = httpx.post(url, json=event, timeout=10).json()
        except httpx.TransportError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
        else:
            return response


def _python_files(root: Path) -> set[Path]:
    return {path.relative_to(root) for path in root.rglob("*.py")}


def _elf_machine(path: Path) -> int:
    with path.open("rb") as file:
        header = file.read(20)
    assert header[:4] == b"\x7fELF", f"{path.name} is not an ELF file"
    return int.from_bytes(header[18:20], "little")


def _read_pyc_flags(module: Path) -> int | None:
    bytecode = Path(cache_from_source(str(module)))
    if not bytecode.is_file():
        return None
    with bytecode.open("rb") as file:
        header = file.read(8)
    return int.from_bytes(header[4:8], "little")


@pytest.fixture
def package() -> Path:
    if not _PACKAGE.is_dir():
        _skip_or_fail("dist/web/package is missing: run make package")
    return _PACKAGE


@pytest.fixture
def lambda_runtime(package: Path, request: pytest.FixtureRequest) -> Iterator[str]:
    handler: str = request.param
    docker = shutil.which("docker")
    if docker is None or subprocess.run([docker, "info"], capture_output=True, check=False).returncode != 0:
        _skip_or_fail("Docker is not available: the Lambda runtime test needs it")
    port = _free_port()
    container = subprocess.run(
        [
            docker,
            "run",
            "--detach",
            "--rm",
            "--platform=linux/arm64",
            f"--publish=127.0.0.1:{port}:8080",
            f"--volume={package}:/var/task:ro",
            *[f"--env={name}={value}" for name, value in _ENVIRONMENT.items()],
            _LAMBDA_IMAGE,
            handler,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    yield f"http://127.0.0.1:{port}/2015-03-31/functions/function/invocations"
    subprocess.run([docker, "rm", "--force", container], capture_output=True, check=False)


def test_artifact_ships_every_workspace_module_under_the_namespace_package(package: Path) -> None:
    assert _SOURCES, "no workspace module found: the comparison would be vacuous"

    sources = set().union(*(_python_files(source) for source in _SOURCES))

    assert _python_files(package / "bff_subscriptions") == sources


def test_artifact_has_no_build_or_test_dependencies(package: Path) -> None:
    assert (package / "aws_lambda_powertools").is_dir(), "no runtime dependencies: wrong directory?"

    shipped = {path.name for path in package.iterdir()}

    assert not shipped & {"aws_cdk", "constructs", "jsii", "pytest", "_pytest", "mypy", "ruff"}


def test_artifact_leaves_the_aws_sdk_to_the_lambda_runtime(package: Path) -> None:
    assert (package / "aws_lambda_powertools").is_dir(), "no runtime dependencies: wrong directory?"

    shipped = {path.name for path in package.iterdir()}

    assert not shipped & {"boto3", "botocore", "s3transfer", "urllib3", "dateutil", "six.py"}


def test_every_module_ships_bytecode_that_never_checks_its_source(package: Path) -> None:
    modules = list(package.rglob("*.py"))
    assert modules, "no module found: the bytecode check would be vacuous"

    flags = {str(module.relative_to(package)): _read_pyc_flags(module) for module in modules}

    assert set(flags.values()) == {_UNCHECKED_HASH}, {name: flag for name, flag in flags.items() if flag != _UNCHECKED_HASH}


def test_native_extensions_are_built_for_arm64(package: Path) -> None:
    extensions = list(package.rglob("*.so"))
    assert extensions, "no native extension found: the architecture check would be vacuous"

    machines = {str(path.relative_to(package)): _elf_machine(path) for path in extensions}

    assert set(machines.values()) == {183}, machines  # 183 = EM_AARCH64


def test_zipped_artifact_fits_a_direct_upload(package: Path) -> None:
    assert _ZIP.stat().st_size < 50 * 1024 * 1024


def test_unzipped_artifact_fits_the_lambda_limit(package: Path) -> None:
    unzipped = sum(path.stat().st_size for path in package.rglob("*") if path.is_file())

    assert unzipped < 250 * 1024 * 1024


def test_artifact_ships_pyjwt_with_its_crypto_backend(package: Path) -> None:
    assert (package / "jwt").is_dir()
    assert (package / "cryptography").is_dir()


@pytest.mark.parametrize("lambda_runtime", ["bff_subscriptions.web.lambdas.auth_function.handler"], indirect=True)
def test_callback_answers_inside_the_lambda_runtime(lambda_runtime: str) -> None:
    event = load_event("packaging", "http_api_v2_auth_callback_without_code")

    response = _invoke(lambda_runtime, event)

    assert response["statusCode"] == 401
    assert response["cookies"] == ["__Host-avl-login=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"]


@pytest.mark.parametrize("lambda_runtime", ["bff_subscriptions.web.lambdas.auth_function.handler"], indirect=True)
def test_identity_route_answers_inside_the_lambda_runtime(lambda_runtime: str) -> None:
    event = load_event("packaging", "http_api_v2_auth_identities_me_without_identity")

    assert _invoke(lambda_runtime, event)["statusCode"] == 401


@pytest.mark.parametrize("lambda_runtime", ["bff_subscriptions.web.lambdas.session_authorizer_function.handler"], indirect=True)
def test_session_authorizer_answers_inside_the_lambda_runtime(lambda_runtime: str) -> None:
    event = load_event("packaging", "api_gateway_authorizer_v2_session_without_session_cookie")

    assert _invoke(lambda_runtime, event) == {"errorMessage": "Unauthorized"}


@pytest.mark.parametrize("lambda_runtime", ["bff_subscriptions.web.lambdas.origin_authorizer_function.handler"], indirect=True)
def test_origin_authorizer_answers_inside_the_lambda_runtime(lambda_runtime: str) -> None:
    event = load_event("packaging", "api_gateway_authorizer_v2_origin")

    assert _invoke(lambda_runtime, event) == {"isAuthorized": True}
