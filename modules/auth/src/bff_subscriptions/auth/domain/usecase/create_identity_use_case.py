from dataclasses import dataclass

from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.inbound.create_identity_port import CreateIdentityInputValue, CreateIdentityPort
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class CreateIdentityUseCase(CreateIdentityPort):
    identity_client: IdentityClient

    def handle(self, create_identity_input_value: CreateIdentityInputValue) -> Identity:
        return self.identity_client.create(
            create_identity_input_value.subject,
            create_identity_input_value.username,
            create_identity_input_value.email,
            create_identity_input_value.email_verified,
        )
