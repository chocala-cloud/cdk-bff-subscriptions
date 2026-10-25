import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self


class MissingConfigError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class AppConfig:
    env_slug: str

    @classmethod
    def load(cls, env: Mapping[str, str] = os.environ) -> Self:
        try:
            return cls(env_slug=env["ENV_SLUG"])
        except KeyError as exc:
            raise MissingConfigError(f"environment variable {exc.args[0]} is not set") from exc
