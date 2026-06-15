"""Common request/response schemas — pagination, error envelope."""
from typing import Generic, TypeVar, Optional
from pydantic import BaseModel

T = TypeVar("T")


class ErrorResponse(BaseModel):
    """Unified error response structure (all non-2xx responses)."""
    code: str
    message: str
    trace_id: Optional[str] = None


class PaginationParams(BaseModel):
    """Pagination query parameters."""
    page: int = 1
    size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response wrapper."""
    items: list[T]
    total: int
    page: int
    size: int
    pages: int
