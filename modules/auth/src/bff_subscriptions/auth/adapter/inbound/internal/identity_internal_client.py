from dataclasses import dataclass

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.inbound.create_identity_port import CreateIdentityInputValue, CreateIdentityPort
from bff_subscriptions.auth.domain.port.inbound.find_identity_by_subject_port import FindIdentityBySubjectInputValue, FindIdentityBySubjectPort
from bff_subscriptions.auth.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityPort
from bff_subscriptions.auth.domain.port.inbound.update_identity_email_port import UpdateIdentityEmailInputValue, UpdateIdentityEmailPort


class IdentityInternalClientError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class IdentityResponse:
    identity_id: str
    person_id: str | None
    email: str | None


@dataclass(frozen=True, slots=True)
class CreateIdentityRequest:
    subject: str
    username: str
    email: str
    email_verified: bool


@dataclass(frozen=True, slots=True)
class UpdateIdentityEmailRequest:
    subject: str
    email: str
    email_verified: bool


@dataclass(frozen=True, slots=True)
class IdentityInternalClient:
    find_identity_by_subject_port: FindIdentityBySubjectPort
    get_identity_port: GetIdentityPort
    create_identity_port: CreateIdentityPort
    update_identity_email_port: UpdateIdentityEmailPort

    def find_by_subject(self, subject: str) -> IdentityResponse | None:
        identity = self.find_identity_by_subject_port.handle(FindIdentityBySubjectInputValue(subject=subject))
        return None if identity is None else _to_response(identity)

    def find_by_identity_id(self, identity_id: str) -> IdentityResponse | None:
        identity = self.get_identity_port.handle(GetIdentityInputValue(identity_id=identity_id))
        return None if identity is None else _to_response(identity)

    def create(self, request: CreateIdentityRequest) -> IdentityResponse:
        try:
            identity = self.create_identity_port.handle(
                CreateIdentityInputValue(
                    subject=request.subject, username=request.username, email=request.email, email_verified=request.email_verified
                )
            )
        except InternalServerError as error:
            raise IdentityInternalClientError(str(error)) from error
        return _to_response(identity)

    def update_email(self, request: UpdateIdentityEmailRequest) -> None:
        try:
            self.update_identity_email_port.handle(
                UpdateIdentityEmailInputValue(subject=request.subject, email=request.email, email_verified=request.email_verified)
            )
        except InternalServerError as error:
            raise IdentityInternalClientError(str(error)) from error


def _to_response(identity: Identity) -> IdentityResponse:
    return IdentityResponse(identity_id=identity.identity_id, person_id=identity.person_id, email=identity.email)
