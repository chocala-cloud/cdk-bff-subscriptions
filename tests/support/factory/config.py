from infra.config.environment import EnvironmentConfig, EnvironmentName, EnvironmentSlug
from infra.config.github import GithubConfig

TEST_ACCOUNT = "111111111111"
TEST_REGION = "eu-west-1"
TEST_DEPLOY_REF = "refs/heads/main"
TEST_DEPLOY_ACTOR_ID = "1234567"
TEST_EXTRA_CALLBACK_URL = "https://localhost:3001/api/auth/callback"
TEST_EXTRA_LOGOUT_URL = "http://localhost:3000"

_SLUGS: dict[EnvironmentName, EnvironmentSlug] = {
    "DEVELOPMENT": "development",
    "PRODUCTION": "production",
}


def create_github(
    *,
    deploy_ref: str | None = TEST_DEPLOY_REF,
    deploy_environment: str | None = None,
    deploy_actor_id: str | None = None,
) -> GithubConfig:
    return GithubConfig(deploy_ref=deploy_ref, deploy_environment=deploy_environment, deploy_actor_id=deploy_actor_id)


def create_config(
    *,
    env: EnvironmentName = "DEVELOPMENT",
    env_slug: EnvironmentSlug | None = None,
    github: GithubConfig | None = None,
    extra_callback_urls: tuple[str, ...] = (),
    extra_logout_urls: tuple[str, ...] = (),
) -> EnvironmentConfig:
    return EnvironmentConfig(
        env=env,
        env_slug=env_slug or _SLUGS[env],
        account=TEST_ACCOUNT,
        region=TEST_REGION,
        termination_protection=env == "PRODUCTION",
        github=github or create_github(),
        extra_callback_urls=extra_callback_urls,
        extra_logout_urls=extra_logout_urls,
    )
