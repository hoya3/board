from typing import Literal

Kind = Literal["post", "comment"]


class BoardError(Exception):
    """core 오류의 기반. message는 원인만 담고, 다음 행동은 어댑터가 덧붙인다."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(BoardError):
    def __init__(self, kind: Kind, id: int) -> None:
        label = "글" if kind == "post" else "댓글"
        super().__init__(f"{id}번 {label}이 없습니다.")
        self.kind = kind
        self.id = id


class Forbidden(BoardError):
    def __init__(
        self,
        reason: Literal["no_user", "invalid_user", "not_owner"],
        message: str,
        *,
        kind: Kind | None = None,
        id: int | None = None,
        owner: str | None = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.kind = kind
        self.id = id
        self.owner = owner


class Invalid(BoardError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
