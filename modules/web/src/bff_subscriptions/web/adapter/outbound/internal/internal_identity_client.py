from dataclasses import dataclass

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import (
    CreateIdentityRequest,
    IdentityInternalClient,
    IdentityInternalClientError,
    IdentityResponse,
    UpdateIdentityEmailRequest,
)
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class InternalIdentityClient(IdentityClient):
    identity_internal_client: IdentityInternalClient

    def find_by_subject(self, subject: str) -> Identity | None:
        response = self.identity_internal_client.find_by_subject(subject)
        return None if response is None else _to_identity(response)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        response = self.identity_internal_client.find_by_identity_id(identity_id)
        return None if response is None else _to_identity(response)

    def create(self, claims: IdTokenClaims) -> Identity:
        try:
            response = self.identity_internal_client.create(
                CreateIdentityRequest(subject=claims.subject, username=claims.username, email=claims.email, email_verified=claims.email_verified)
            )
        except IdentityInternalClientError as error:
            raise InternalServerError(str(error)) from error
        return _to_identity(response)

    def update_email(self, claims: IdTokenClaims) -> None:
        try:
            self.identity_internal_client.update_email(
                UpdateIdentityEmailRequest(subject=claims.subject, email=claims.email, email_verified=claims.email_verified)
            )
        except IdentityInternalClientError as error:
            raise InternalServerError(str(error)) from error


def _to_identity(response: IdentityResponse) -> Identity:
    return Identity(identity_id=response.identity_id, person_id=response.person_id, email=response.email)
