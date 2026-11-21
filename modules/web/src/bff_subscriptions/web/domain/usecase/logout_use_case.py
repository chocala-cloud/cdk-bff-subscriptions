from dataclasses import dataclass
from urllib.parse import urlsplit

from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue, LogoutPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository


@dataclass(frozen=True, slots=True)
class LogoutUseCase(LogoutPort):
    session_repository: SessionRepository
    authorization_server_client: AuthorizationServerClient
    logout_uri: str
    extra_logout_uris: tuple[str, ...] = ()

    def handle(self, logout_input_value: LogoutInputValue) -> str:
        if logout_input_value.session_id is not None:
            self.session_repository.delete(logout_input_value.session_id)
        return self.authorization_server_client.build_logout_url(self._choose_logout_uri(logout_input_value.forwarded_host_name))

    def _choose_logout_uri(self, forwarded_host_name: str | None) -> str:
        for logout_uri in self.extra_logout_uris:
            if urlsplit(logout_uri).hostname == forwarded_host_name:
                return logout_uri
        return self.logout_uri
