from dataclasses import dataclass

from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityPort
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class GetIdentityUseCase(GetIdentityPort):
    identity_client: IdentityClient

    def handle(self, get_identity_input_value: GetIdentityInputValue) -> Identity | None:
        return self.identity_client.find_by_identity_id(get_identity_input_value.identity_id)
