class LoginRejectedError(Exception):
    pass


class SessionNotFoundError(Exception):
    pass


class IdentityNotFoundError(Exception):
    pass


class InternalServerError(Exception):
    pass


class OriginRejectedError(Exception):
    pass
