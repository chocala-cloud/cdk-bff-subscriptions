from dataclasses import dataclass


@dataclass(frozen=True)
class GithubConfig:
    deploy_ref: str
    deploy_actor_id: str | None = None

    def __post_init__(self) -> None:
        if not self.deploy_ref.startswith(("refs/heads/", "refs/tags/")):
            raise ValueError(f"deploy_ref {self.deploy_ref!r} must start with refs/heads/ or refs/tags/")
        if self.deploy_actor_id is not None and not self.deploy_actor_id.isdigit():
            raise ValueError(f"deploy_actor_id {self.deploy_actor_id!r} must be a numeric GitHub user id")
