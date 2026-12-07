from infra.config.environment import EnvironmentConfig, EnvironmentName
from infra.config.github import GithubConfig

REGION = "eu-west-1"

environments: dict[EnvironmentName, EnvironmentConfig] = {
    "DEVELOPMENT": EnvironmentConfig(
        env="DEVELOPMENT",
        env_slug="development",
        account="068889454979",
        region=REGION,
        termination_protection=False,
        github=GithubConfig(deploy_ref="refs/heads/main"),
        extra_callback_urls=("https://localhost:3001/api/auth/callback",),
        extra_logout_urls=("http://localhost:3000",),
    ),
    "PRODUCTION": EnvironmentConfig(
        env="PRODUCTION",
        env_slug="production",
        account="792289066708",
        region=REGION,
        termination_protection=True,
        github=GithubConfig(deploy_ref="refs/tags/v*", deploy_environment="production", deploy_actor_id="12084834"),
    ),
}
