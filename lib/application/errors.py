class MessagingError(Exception):
    pass


class ValidationError(MessagingError):
    pass


class UnauthorizedError(MessagingError):
    pass


class ForbiddenError(MessagingError):
    pass


class NotFoundError(MessagingError):
    pass


class RateLimitError(MessagingError):
    pass


class IntegrationError(MessagingError):
    pass
