import os
from collections.abc import Mapping


class MissingConfigError(Exception):
    pass


def read_env(name: str, env: Mapping[str, str] = os.environ) -> str:
    try:
        return env[name]
    except KeyError as error:
        raise MissingConfigError(f"environment variable {name} is not set") from error
