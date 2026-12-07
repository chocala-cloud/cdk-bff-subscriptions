from datetime import UTC, datetime, timedelta

from bff_subscriptions.web.domain.model.session import Session

NOW = datetime(2026, 10, 28, 9, 0, tzinfo=UTC)


def create_session(
    *,
    session_id: str | None = "session-1",
    identity_id: str = "identity-ana",
    person_id: str | None = "person-ana",
    encrypted_refresh_token: str = "encrypted",  # noqa: S107  # a placeholder ciphertext, not a secret
) -> Session:
    return Session(
        session_id=session_id,
        identity_id=identity_id,
        person_id=person_id,
        encrypted_refresh_token=encrypted_refresh_token,
        revalidated_at=NOW,
        last_seen_at=NOW,
        expires_at=NOW + timedelta(days=30),
        created_at=NOW,
        updated_at=NOW,
    )


SESSION = create_session()
