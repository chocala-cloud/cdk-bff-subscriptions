import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn

import httpx
import pytest

pytestmark = pytest.mark.packaging

_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE = _ROOT / "dist" / "package"
_ZIP = _ROOT / "dist" / "bff_subscriptions.zip"
_SOURCE = _ROOT / "src" / "bff_subscriptions"
_EVENT = Path(__file__).resolve().parent / "events" / "http_api_v2_auth_login.json"
_LAMBDA_IMAGE = "public.ecr.aws/lambda/python:3.14"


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


@pytest.fixture
def package() -> Path:
    if not _PACKAGE.is_dir():
        _skip_or_fail("dist/package is missing: run make package")
    return _PACKAGE


@pytest.fixture
def lambda_runtime(package: Path) -> Iterator[str]:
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
            # Only the region: without SESSION_KEY_ARN the login stops while wiring, before any AWS call
            "--env=AWS_DEFAULT_REGION=eu-west-1",
            _LAMBDA_IMAGE,
            "bff_subscriptions.lambdas.login_function.handler",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    yield f"http://127.0.0.1:{port}/2015-03-31/functions/function/invocations"
    subprocess.run([docker, "rm", "--force", container], capture_output=True, check=False)


def test_artifact_ships_the_whole_runtime_package(package: Path) -> None:
    assert _python_files(package / "bff_subscriptions") == _python_files(_SOURCE)


def test_artifact_has_no_build_or_test_dependencies(package: Path) -> None:
    assert (package / "aws_lambda_powertools").is_dir(), "no runtime dependencies: wrong directory?"

    shipped = {path.name for path in package.iterdir()}

    assert not shipped & {"aws_cdk", "constructs", "jsii", "pytest", "_pytest", "mypy", "ruff"}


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


def test_login_runs_inside_the_lambda_runtime(lambda_runtime: str) -> None:
    event = json.loads(_EVENT.read_text())

    response = _invoke(lambda_runtime, event)

    assert (response["errorType"], response["errorMessage"]) == ("MissingConfigError", "environment variable SESSION_KEY_ARN is not set")
