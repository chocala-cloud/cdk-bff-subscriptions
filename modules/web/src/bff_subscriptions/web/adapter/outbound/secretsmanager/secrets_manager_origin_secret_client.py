from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.port.outbound.origin_secret_client import OriginSecretClient

if TYPE_CHECKING:
    from mypy_boto3_secretsmanager.client import SecretsManagerClient

_CACHE_DURATION = timedelta(minutes=5)


# Not frozen: it caches both versions across the invocations of a warm Lambda
@dataclass(slots=True)
class SecretsManagerOriginSecretClient(OriginSecretClient):
    secretsmanager: SecretsManagerClient
    secret_name: str
    clock: Callable[[], datetime] = get_utc_now
    _secrets: tuple[str, ...] = field(default=(), init=False, repr=False)
    _expires_at: datetime = field(default=datetime.min.replace(tzinfo=UTC), init=False, repr=False)

    def read_origin_secrets(self) -> tuple[str, ...]:
        now = self.clock()
        if now < self._expires_at:
            return self._secrets

        self._secrets = self._fetch_secrets()
        self._expires_at = now + _CACHE_DURATION
        return self._secrets

    def _fetch_secrets(self) -> tuple[str, ...]:
        current = self.secretsmanager.get_secret_value(SecretId=self.secret_name)["SecretString"]
        try:
            previous = self.secretsmanager.get_secret_value(SecretId=self.secret_name, VersionStage="AWSPREVIOUS")["SecretString"]
        except self.secretsmanager.exceptions.ResourceNotFoundException:
            return (current,)
        return (current, previous)
