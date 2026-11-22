import os
from collections.abc import Mapping


class MissingConfigError(Exception):
    pass


def read_env(name: str, env: Mapping[str, str] = os.environ) -> str:
    try:
        return env[name]
    except KeyError as error:
        raise MissingConfigError(f"environment variable {name} is not set") from error


def read_optional_env(name: str, env: Mapping[str, str] = os.environ) -> str | None:
    return env.get(name)


def read_env_list(name: str, env: Mapping[str, str] = os.environ) -> tuple[str, ...]:
    return tuple(value for value in read_env(name, env).split(",") if value)
