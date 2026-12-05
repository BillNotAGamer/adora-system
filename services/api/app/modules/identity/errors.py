"""Identity application errors translated by the HTTP adapter."""


class IdentityError(RuntimeError):
    pass


class DuplicateEmailError(IdentityError):
    pass


class InvalidCredentialsError(IdentityError):
    pass


class InactiveAccountError(IdentityError):
    pass


class InvalidRefreshTokenError(IdentityError):
    pass


class InvalidAccessTokenError(IdentityError):
    pass


class InvalidActionTokenError(IdentityError):
    pass


class PasswordUnchangedError(IdentityError):
    pass


class InvalidOtpError(IdentityError):
    pass


class OtpAttemptsExceededError(IdentityError):
    pass


class OtpCooldownError(IdentityError):
    def __init__(self, message: str, retry_after_seconds: int) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class AlreadyVerifiedError(IdentityError):
    pass
