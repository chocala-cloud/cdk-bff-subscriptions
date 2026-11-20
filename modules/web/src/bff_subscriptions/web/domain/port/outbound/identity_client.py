from typing import Protocol

from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims


class IdentityClient(Protocol):
    def find_by_subject(self, subject: str) -> Identity | None: ...

    def find_by_identity_id(self, identity_id: str) -> Identity | None: ...

    def create(self, claims: IdTokenClaims) -> Identity: ...
