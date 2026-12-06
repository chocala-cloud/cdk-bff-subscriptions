import hmac
from dataclasses import dataclass

from bff_subscriptions.web.domain.model.errors import OriginRejectedError
from bff_subscriptions.web.domain.model.origin_verify import OriginCheck, OriginVerifyMode
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginInputValue, VerifyOriginPort
from bff_subscriptions.web.domain.port.outbound.origin_secret_client import OriginSecretClient


@dataclass(frozen=True, slots=True)
class VerifyOriginUseCase(VerifyOriginPort):
    origin_secret_client: OriginSecretClient
    mode: OriginVerifyMode

    def handle(self, verify_origin_input_value: VerifyOriginInputValue) -> OriginCheck:
        if self.mode is OriginVerifyMode.OFF:
            return OriginCheck.SKIPPED

        origin_check = self._check_origin_header(verify_origin_input_value.origin_header)
        if self.mode is OriginVerifyMode.ENFORCE and origin_check is not OriginCheck.VERIFIED:
            raise OriginRejectedError(origin_check)
        return origin_check

    def _check_origin_header(self, origin_header: str | None) -> OriginCheck:
        if not origin_header:
            return OriginCheck.MISSING

        # compare_digest raises TypeError on a str with non-ASCII characters: compare the bytes
        received = origin_header.encode()
        for secret in self.origin_secret_client.read_origin_secrets():
            if hmac.compare_digest(received, secret.encode()):
                return OriginCheck.VERIFIED
        return OriginCheck.MISMATCH
