from typing import Protocol


class OriginSecretClient(Protocol):
    def read_origin_secrets(self) -> tuple[str, ...]: ...
