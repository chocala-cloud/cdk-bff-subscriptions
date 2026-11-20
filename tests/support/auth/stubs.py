from dataclasses import dataclass, field

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient

ANA = Identity(identity_id="identity-ana", person_id="person-ana")
LEO = Identity(identity_id="identity-leo", person_id=None)


@dataclass
class IdentityClientStub(IdentityClient):
    by_subject: dict[str, Identity] = field(default_factory=lambda: {"sub-ana": ANA, "sub-leo": LEO})
    created: list[tuple[str, str]] = field(default_factory=list)
    failure: InternalServerError | None = None

    def find_by_subject(self, subject: str) -> Identity | None:
        return self.by_subject.get(subject)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        return next((identity for identity in self.by_subject.values() if identity.identity_id == identity_id), None)

    def create(self, subject: str, username: str) -> Identity:
        if self.failure is not None:
            raise self.failure
        self.created.append((subject, username))
        return Identity(identity_id="identity-new", person_id=None)
