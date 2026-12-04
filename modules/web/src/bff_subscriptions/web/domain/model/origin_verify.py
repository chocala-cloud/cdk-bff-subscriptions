from enum import StrEnum


class OriginVerifyMode(StrEnum):
    OFF = "off"
    INSERT = "insert"
    ENFORCE = "enforce"


class OriginCheck(StrEnum):
    SKIPPED = "skipped"
    VERIFIED = "verified"
    MISSING = "missing"
    MISMATCH = "mismatch"
