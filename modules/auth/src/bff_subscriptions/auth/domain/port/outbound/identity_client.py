from typing import Protocol

from bff_subscriptions.auth.domain.model.identity import Identity


class IdentityClient(Protocol):
    def find_by_subject(self, subject: str) -> Identity | None: ...

    def find_by_identity_id(self, identity_id: str) -> Identity | None: ...

    def create(self, subject: str, username: str) -> Identity: ...
