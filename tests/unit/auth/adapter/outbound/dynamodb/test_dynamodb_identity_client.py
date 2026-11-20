import pytest

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import to_person_id

pytestmark = pytest.mark.unit


# Computed with cdk-modulith-core's persons derivation: a different answer here points identities at other persons
@pytest.mark.parametrize(
    ("identity_id", "person_id"),
    [
        ("01JD8X3Q5M7G2V9K4T6R8W0Y1Z", "01JD8X3Q5MEMXSH19EWRKPH0Q2"),
        ("01KAB2C3D4E5F6G7H8J9K0M1N2", "01KAB2C3D4BJSWVF2XN63Z44G7"),
        ("00000000000000000000000000", "0000000000SRM5HVRQYFG7QWQG"),
        ("7ZZZZZZZZZZZZZZZZZZZZZZZZZ", "7ZZZZZZZZZH73A7590K301A64T"),
    ],
    ids=["2024", "2025", "earliest-ulid", "latest-ulid"],
)
def test_person_id_is_derived_from_the_identity_id_as_cdk_modulith_core_derives_it(identity_id: str, person_id: str) -> None:
    assert to_person_id(identity_id) == person_id


def test_identity_id_that_is_not_a_ulid_has_no_person_id() -> None:
    with pytest.raises(ValueError, match=r"^Encoded ULID has to be exactly 26 characters long\.$"):
        to_person_id("identity-ana")
