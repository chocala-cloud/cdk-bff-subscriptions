from dataclasses import dataclass

from bff_subscriptions.web.domain.model.errors import IdentityNotFoundError
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityOutputValue, GetIdentityPort
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class GetIdentityUseCase(GetIdentityPort):
    identity_client: IdentityClient

    def handle(self, get_identity_input_value: GetIdentityInputValue) -> GetIdentityOutputValue:
        identity_id = get_identity_input_value.identity_id
        identity = self.identity_client.find_by_identity_id(identity_id)
        if identity is None:
            raise IdentityNotFoundError(f"no identity {identity_id!r}")
        if identity.email is None:
            raise IdentityNotFoundError(f"identity {identity_id!r} has no email yet")
        return GetIdentityOutputValue(identity_id=identity.identity_id, person_id=identity.person_id, email=identity.email)
