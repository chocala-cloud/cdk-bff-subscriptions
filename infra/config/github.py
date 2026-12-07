import re
from dataclasses import dataclass

_EXPRESSION_ENVIRONMENT = re.compile(r"[a-z0-9-]+")


@dataclass(frozen=True)
class GithubConfig:
    deploy_ref: str | None = None
    deploy_environment: str | None = None
    deploy_actor_id: str | None = None

    def __post_init__(self) -> None:
        if self.deploy_ref is None and self.deploy_environment is None:
            raise ValueError("a deploy role needs deploy_ref, deploy_environment or both")
        if self.deploy_ref is not None and not self.deploy_ref.startswith(("refs/heads/", "refs/tags/")):
            raise ValueError(f"deploy_ref {self.deploy_ref!r} must start with refs/heads/ or refs/tags/")
        if self.deploy_environment is not None and not _EXPRESSION_ENVIRONMENT.fullmatch(self.deploy_environment):
            raise ValueError(f"deploy_environment {self.deploy_environment!r} must be lowercase letters, digits and hyphens")
        if self.deploy_actor_id is not None and not self.deploy_actor_id.isdigit():
            raise ValueError(f"deploy_actor_id {self.deploy_actor_id!r} must be a numeric GitHub user id")
