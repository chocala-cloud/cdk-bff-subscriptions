from dataclasses import dataclass, field

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient

ANA = Identity(identity_id="identity-ana", subject="sub-ana", person_id="person-ana", email="ana@example.com", email_verified=True)
LEO = Identity(identity_id="identity-leo", subject="sub-leo", person_id=None, email=None, email_verified=None)


@dataclass
class IdentityClientStub(IdentityClient):
    by_subject: dict[str, Identity] = field(default_factory=lambda: {"sub-ana": ANA, "sub-leo": LEO})
    created: list[tuple[str, str, str, bool]] = field(default_factory=list)
    updated: list[Identity] = field(default_factory=list)
    failure: InternalServerError | None = None

    def find_by_subject(self, subject: str) -> Identity | None:
        return self.by_subject.get(subject)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        return next((identity for identity in self.by_subject.values() if identity.identity_id == identity_id), None)

    def create(self, subject: str, username: str, email: str, email_verified: bool) -> Identity:
        if self.failure is not None:
            raise self.failure
        self.created.append((subject, username, email, email_verified))
        return Identity(identity_id="identity-new", subject=subject, person_id=None, email=email, email_verified=email_verified)

    def update(self, identity: Identity) -> None:
        if self.failure is not None:
            raise self.failure
        self.updated.append(identity)
