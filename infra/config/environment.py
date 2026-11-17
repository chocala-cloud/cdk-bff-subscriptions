from dataclasses import dataclass
from typing import Literal

from infra.config.github import GithubConfig

EnvironmentName = Literal["DEVELOPMENT", "PRODUCTION"]
EnvironmentSlug = Literal["development", "production"]


@dataclass(frozen=True)
class EnvironmentConfig:
    env: EnvironmentName
    env_slug: EnvironmentSlug
    account: str
    region: str
    termination_protection: bool
    github: GithubConfig

    def __post_init__(self) -> None:
        if self.env_slug != self.env.lower():
            raise ValueError(f"env_slug {self.env_slug!r} must be {self.env.lower()!r}")
