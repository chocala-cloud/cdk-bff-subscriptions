from infra.config.environment import EnvironmentConfig, EnvironmentName, EnvironmentSlug

TEST_ACCOUNT = "111111111111"
TEST_REGION = "eu-west-1"

_SLUGS: dict[EnvironmentName, EnvironmentSlug] = {
    "DEVELOPMENT": "development",
    "PRODUCTION": "production",
}


def create_config(
    *,
    env: EnvironmentName = "DEVELOPMENT",
    env_slug: EnvironmentSlug | None = None,
) -> EnvironmentConfig:
    return EnvironmentConfig(
        env=env,
        env_slug=env_slug or _SLUGS[env],
        account=TEST_ACCOUNT,
        region=TEST_REGION,
        termination_protection=env == "PRODUCTION",
    )
