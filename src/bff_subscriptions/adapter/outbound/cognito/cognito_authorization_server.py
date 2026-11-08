from dataclasses import dataclass
from urllib.parse import urlencode

from bff_subscriptions.domain.port.outbound.authorization_server import AuthorizationServer


@dataclass(frozen=True, slots=True)
class CognitoAuthorizationServer(AuthorizationServer):
    domain: str
    client_id: str
    redirect_uri: str
    logout_uri: str

    def build_authorization_url(self, state: str, code_challenge: str) -> str:
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": "openid email",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://{self.domain}/oauth2/authorize?{query}"

    def build_logout_url(self) -> str:
        query = urlencode({"client_id": self.client_id, "logout_uri": self.logout_uri})
        return f"https://{self.domain}/logout?{query}"
