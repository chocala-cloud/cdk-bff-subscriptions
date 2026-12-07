from dataclasses import dataclass, replace

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.port.inbound.update_identity_email_port import UpdateIdentityEmailInputValue, UpdateIdentityEmailPort
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class UpdateIdentityEmailUseCase(UpdateIdentityEmailPort):
    identity_client: IdentityClient

    def handle(self, update_identity_email_input_value: UpdateIdentityEmailInputValue) -> None:
        subject = update_identity_email_input_value.subject
        identity = self.identity_client.find_by_subject(subject)
        if identity is None:
            raise InternalServerError(f"no identity of {subject!r} to update the email of")

        updated_identity = replace(
            identity,
            email=update_identity_email_input_value.email,
            email_verified=update_identity_email_input_value.email_verified,
        )
        self.identity_client.update(updated_identity)
