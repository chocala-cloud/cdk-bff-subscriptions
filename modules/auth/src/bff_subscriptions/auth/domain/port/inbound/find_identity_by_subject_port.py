from dataclasses import dataclass
from typing import Protocol

from bff_subscriptions.auth.domain.model.identity import Identity


@dataclass(frozen=True, slots=True)
class FindIdentityBySubjectInputValue:
    subject: str


class FindIdentityBySubjectPort(Protocol):
    def handle(self, find_identity_by_subject_input_value: FindIdentityBySubjectInputValue) -> Identity | None: ...
