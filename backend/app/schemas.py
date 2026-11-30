"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class PatrolIssuePayload(BaseModel):
    """批量签发防控交接：值班员圈定的一轮读数。"""

    reading_ids: list[int] = Field(default_factory=list)
    round_no: str | None = None
    duty_map: dict[str, str] | None = None


class PatrolCorrectPayload(BaseModel):
    """更正读数归属的保管区。"""

    reading_id: int
    zone: str
    reason: str | None = None


class PatrolReassignPayload(BaseModel):
    """确认前调班：收条改派其他班组。"""

    receipt_id: int
    team: str


class PatrolClaimPayload(BaseModel):
    team: str
    person: str = ""


class PatrolConfirmPayload(BaseModel):
    team: str
    person: str = ""
    measure: str = ""
