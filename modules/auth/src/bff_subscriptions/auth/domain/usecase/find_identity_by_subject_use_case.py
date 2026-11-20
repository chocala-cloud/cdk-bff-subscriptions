from dataclasses import dataclass

from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.inbound.find_identity_by_subject_port import FindIdentityBySubjectInputValue, FindIdentityBySubjectPort
from bff_subscriptions.auth.domain.port.outbound.identity_client import IdentityClient


@dataclass(frozen=True, slots=True)
class FindIdentityBySubjectUseCase(FindIdentityBySubjectPort):
    identity_client: IdentityClient

    def handle(self, find_identity_by_subject_input_value: FindIdentityBySubjectInputValue) -> Identity | None:
        return self.identity_client.find_by_subject(find_identity_by_subject_input_value.subject)
