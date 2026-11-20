from dataclasses import dataclass

from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue, LogoutPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository


@dataclass(frozen=True, slots=True)
class LogoutUseCase(LogoutPort):
    session_repository: SessionRepository
    authorization_server_client: AuthorizationServerClient

    def handle(self, logout_input_value: LogoutInputValue) -> str:
        if logout_input_value.session_id is not None:
            self.session_repository.delete(logout_input_value.session_id)
        return self.authorization_server_client.build_logout_url()
