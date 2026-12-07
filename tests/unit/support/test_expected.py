import pytest

from tests.support.expected import (
    SECONDS_PLACEHOLDER,
    TIMESTAMP_PLACEHOLDER,
    TOKEN_PLACEHOLDER,
    ULID_PLACEHOLDER,
    assert_matches,
    to_json_response,
)

pytestmark = pytest.mark.unit


def test_assert_matches_accepts_equal_values() -> None:
    assert_matches({"items": [1, {"name": None}]}, {"items": [1, {"name": None}]})


def test_assert_matches_accepts_a_ulid_for_the_ulid_placeholder() -> None:
    assert_matches({"identityId": "01JC5Z8Y6Q7K3M2N1P0R9S8T7V"}, {"identityId": ULID_PLACEHOLDER})


def test_assert_matches_refuses_a_value_that_is_not_a_ulid() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.identityId: 'not-a-ulid' is not a ULID$"):
        assert_matches({"identityId": "not-a-ulid"}, {"identityId": ULID_PLACEHOLDER})


def test_assert_matches_accepts_a_timestamp_with_milliseconds_and_z() -> None:
    assert_matches({"expiresAt": "2026-11-07T10:00:00.000Z"}, {"expiresAt": TIMESTAMP_PLACEHOLDER})


def test_assert_matches_refuses_a_timestamp_without_milliseconds() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.expiresAt: '2026-11-07T10:00:00Z' does not match '<timestamp>'$"):
        assert_matches({"expiresAt": "2026-11-07T10:00:00Z"}, {"expiresAt": TIMESTAMP_PLACEHOLDER})


def test_assert_matches_accepts_a_token_inside_a_cookie() -> None:
    cookie = "__Host-avl-session=AbC-12_x; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax"

    assert_matches([cookie], [f"__Host-avl-session={TOKEN_PLACEHOLDER}; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax"])


def test_assert_matches_accepts_whole_seconds_for_the_seconds_placeholder() -> None:
    assert_matches("Max-Age=2591999", f"Max-Age={SECONDS_PLACEHOLDER}")


def test_assert_matches_refuses_a_fraction_for_the_seconds_placeholder() -> None:
    with pytest.raises(AssertionError, match=r"does not match"):
        assert_matches("Max-Age=1.5", f"Max-Age={SECONDS_PLACEHOLDER}")


def test_assert_matches_refuses_a_template_whose_literal_part_differs() -> None:
    with pytest.raises(AssertionError, match=r"^\$: '__Host-avl-session=abc; Max-Age=600' does not match '__Host-avl-session=<token>; Max-Age=0'$"):
        assert_matches("__Host-avl-session=abc; Max-Age=600", f"__Host-avl-session={TOKEN_PLACEHOLDER}; Max-Age=0")


def test_assert_matches_refuses_a_token_with_characters_outside_base64url() -> None:
    with pytest.raises(AssertionError, match=r"does not match"):
        assert_matches("state=a.b", f"state={TOKEN_PLACEHOLDER}")


def test_assert_matches_takes_the_literal_part_of_a_template_literally() -> None:
    with pytest.raises(AssertionError, match=r"does not match"):
        assert_matches("https://authXtest/?state=xyz", f"https://auth.test/?state={TOKEN_PLACEHOLDER}")


def test_assert_matches_refuses_an_extra_key() -> None:
    with pytest.raises(AssertionError, match=r"^\$: keys \['a', 'b'\] != \['a'\]$"):
        assert_matches({"a": 1, "b": 2}, {"a": 1})


def test_assert_matches_refuses_a_missing_key() -> None:
    with pytest.raises(AssertionError, match=r"^\$: keys \['a'\] != \['a', 'b'\]$"):
        assert_matches({"a": 1}, {"a": 1, "b": 2})


def test_assert_matches_refuses_lists_of_different_length() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.items: length 1 != 2$"):
        assert_matches({"items": [1]}, {"items": [1, 2]})


def test_assert_matches_refuses_a_placeholder_in_the_actual_value() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.identityId: '<ulid>' is not a ULID$"):
        assert_matches({"identityId": ULID_PLACEHOLDER}, {"identityId": ULID_PLACEHOLDER})


def test_assert_matches_refuses_a_bool_for_a_number() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.count: expected 1, got True$"):
        assert_matches({"count": True}, {"count": 1})


def test_assert_matches_names_the_path_that_differs() -> None:
    with pytest.raises(AssertionError, match=r"^\$\.body\.items\[1\]: expected 'b', got 'c'$"):
        assert_matches({"body": {"items": ["a", "c"]}}, {"body": {"items": ["a", "b"]}})


def test_to_json_response_parses_a_json_body() -> None:
    assert to_json_response({"statusCode": 200, "body": '{"a": 1}'}) == {"statusCode": 200, "body": {"a": 1}}


def test_to_json_response_keeps_a_missing_body() -> None:
    assert to_json_response({"statusCode": 302, "body": None}) == {"statusCode": 302, "body": None}
