import re
from dataclasses import dataclass
from typing import Literal

from infra.config.github import GithubConfig

EnvironmentName = Literal["DEVELOPMENT", "PRODUCTION"]
EnvironmentSlug = Literal["development", "production"]

_EXPRESSION_CALLBACK_URL = re.compile(r"https://[^\s,#]+")
_EXPRESSION_LOGOUT_URL = re.compile(r"https://[^\s,#]+|http://localhost(:[0-9]+)?(/[^\s,#]*)?")


@dataclass(frozen=True)
class EnvironmentConfig:
    env: EnvironmentName
    env_slug: EnvironmentSlug
    account: str
    region: str
    termination_protection: bool
    github: GithubConfig
    extra_callback_urls: tuple[str, ...] = ()
    extra_logout_urls: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.env_slug != self.env.lower():
            raise ValueError(f"env_slug {self.env_slug!r} must be {self.env.lower()!r}")
        for callback_url in self.extra_callback_urls:
            if not _EXPRESSION_CALLBACK_URL.fullmatch(callback_url):
                raise ValueError(f"extra callback URL {callback_url!r} must be https")
        for logout_url in self.extra_logout_urls:
            if not _EXPRESSION_LOGOUT_URL.fullmatch(logout_url):
                raise ValueError(f"extra logout URL {logout_url!r} must be https or http://localhost")
