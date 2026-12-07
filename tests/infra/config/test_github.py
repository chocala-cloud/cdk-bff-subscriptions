import dataclasses
import re

import pytest

from tests.support.factory.config import TEST_DEPLOY_ACTOR_ID, create_github

pytestmark = pytest.mark.infra


def test_github_is_immutable() -> None:
    github = create_github()

    with pytest.raises(dataclasses.FrozenInstanceError):
        github.deploy_ref = "refs/heads/other"  # type: ignore[misc]  # asserting frozen


@pytest.mark.parametrize("deploy_ref", ["refs/heads/main", "refs/tags/v*"], ids=["branch", "tag-pattern"])
def test_github_accepts_branch_and_tag_refs(deploy_ref: str) -> None:
    assert create_github(deploy_ref=deploy_ref).deploy_ref == deploy_ref


@pytest.mark.parametrize(
    "deploy_ref",
    ["main", "heads/main", "refs/pull/1/merge"],
    ids=["bare-name", "no-refs-prefix", "pull-request"],
)
def test_github_rejects_a_ref_that_is_not_a_branch_or_tag(deploy_ref: str) -> None:
    with pytest.raises(ValueError, match=rf"^deploy_ref '{deploy_ref}' must start with refs/heads/ or refs/tags/$"):
        create_github(deploy_ref=deploy_ref)


def test_github_environment_is_optional() -> None:
    assert create_github().deploy_environment is None


def test_github_keeps_an_environment_with_or_without_a_ref() -> None:
    with_ref = create_github(deploy_environment="production")
    without_ref = create_github(deploy_ref=None, deploy_environment="production")

    assert (with_ref.deploy_ref, with_ref.deploy_environment) == ("refs/heads/main", "production")
    assert (without_ref.deploy_ref, without_ref.deploy_environment) == (None, "production")


def test_github_rejects_neither_a_ref_nor_an_environment() -> None:
    with pytest.raises(ValueError, match=r"^a deploy role needs deploy_ref, deploy_environment or both$"):
        create_github(deploy_ref=None)


@pytest.mark.parametrize(
    "deploy_environment",
    ["Production", "prod*", "", "pre production"],
    ids=["uppercase", "wildcard", "empty", "space"],
)
def test_github_rejects_an_environment_that_is_not_a_plain_name(deploy_environment: str) -> None:
    with pytest.raises(ValueError, match=rf"^deploy_environment '{re.escape(deploy_environment)}' must be lowercase letters, digits and hyphens$"):
        create_github(deploy_environment=deploy_environment)


def test_github_actor_id_is_optional() -> None:
    assert create_github().deploy_actor_id is None


def test_github_keeps_a_numeric_actor_id() -> None:
    github = create_github(deploy_actor_id=TEST_DEPLOY_ACTOR_ID)

    assert github.deploy_actor_id == "1234567"


@pytest.mark.parametrize("deploy_actor_id", ["Zewenaco", "", "12a4"], ids=["login", "empty", "mixed"])
def test_github_rejects_an_actor_id_that_is_not_numeric(deploy_actor_id: str) -> None:
    with pytest.raises(ValueError, match=rf"^deploy_actor_id '{deploy_actor_id}' must be a numeric GitHub user id$"):
        create_github(deploy_actor_id=deploy_actor_id)
