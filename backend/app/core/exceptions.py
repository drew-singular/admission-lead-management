"""Custom exception classes with structured error codes."""

from typing import Optional


class AppException(Exception):
    """Base application exception with structured error fields."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        trace_id: Optional[str] = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.trace_id = trace_id
        super().__init__(message)


# --- Concrete exceptions matching the required error codes ---

class UnauthorizedException(AppException):
    def __init__(self, message: str = "未登录或token已过期"):
        super().__init__("UNAUTHORIZED", message, 401)


class ForbiddenException(AppException):
    def __init__(self, message: str = "无权访问"):
        super().__init__("FORBIDDEN", message, 403)


class ValidationException(AppException):
    def __init__(self, message: str = "参数验证失败"):
        super().__init__("VALIDATION_ERROR", message, 400)


class IllegalStateTransitionException(AppException):
    def __init__(self, message: str = "非法的状态流转"):
        super().__init__("ILLEGAL_STATE_TRANSITION", message, 400)


class LeadAlreadyClaimedException(AppException):
    def __init__(self, message: str = "该线索已被他人抢走"):
        super().__init__("LEAD_ALREADY_CLAIMED", message, 409)


class QuotaExceededException(AppException):
    def __init__(self, message: str = "抢单配额已用完"):
        super().__init__("QUOTA_EXCEEDED", message, 409)


class LeadNotFoundException(AppException):
    def __init__(self, message: str = "线索不存在"):
        super().__init__("LEAD_NOT_FOUND", message, 404)


class NotOwnerException(AppException):
    def __init__(self, message: str = "不是您的线索"):
        super().__init__("NOT_OWNER", message, 403)


class AccountNotApprovedException(AppException):
    def __init__(self, message: str = "您的账号尚未通过主管审批，请耐心等待"):
        super().__init__("ACCOUNT_NOT_APPROVED", message, 403)


class DuplicateRequestException(AppException):
    """Idempotency hit — return same result as first request."""

    def __init__(
        self,
        message: str = "重复请求",
        status_code: int = 200,
        existing_result: Optional[dict] = None,
    ):
        super().__init__("DUPLICATE_REQUEST", message, status_code)
        self.existing_result = existing_result
