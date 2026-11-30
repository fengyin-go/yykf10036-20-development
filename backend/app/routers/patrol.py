"""夜间巡视防控交接路由：从监测记录批量签发区域派办收条，并按班组领取确认。

业务判断全部落在 environment / risk_control 领域服务，路由只做参数传递。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import (
    PatrolClaimPayload,
    PatrolConfirmPayload,
    PatrolCorrectPayload,
    PatrolIssuePayload,
    PatrolReassignPayload,
)
from app.services import service_for

router = APIRouter(prefix="/api/patrol", tags=["夜间巡视防控交接"])


def _env_service():
    service = service_for("environment")
    if service is None or not hasattr(service, "issue_patrol_handoff"):
        raise HTTPException(status_code=404, detail="环境监测模块不支持防控交接")
    return service


def _risk_service():
    service = service_for("risk_control")
    if service is None or not hasattr(service, "claim_receipt"):
        raise HTTPException(status_code=404, detail="风险防控模块不支持收条确认")
    return service


@router.post("/issue")
def issue_handoff(payload: PatrolIssuePayload) -> dict[str, Any]:
    """值班员圈定一轮读数，按实际处置范围批量签发区域派办收条。"""
    return _env_service().issue_patrol_handoff(
        payload.reading_ids, duty_map=payload.duty_map or {}, round_no=payload.round_no)


@router.post("/correct")
def correct_reading(payload: PatrolCorrectPayload) -> dict[str, Any]:
    """更正读数归属：收条按实际处置范围重新分派，原区域有其他读数支持仍保留处置。"""
    return _env_service().correct_reading_scope(
        payload.reading_id, payload.zone, reason=payload.reason or "")


@router.post("/reassign")
def reassign_team(payload: PatrolReassignPayload) -> dict[str, Any]:
    """确认前调班：收条改派其他班组，可处置范围随之变化。"""
    return _env_service().reassign_receipt_team(payload.receipt_id, payload.team)


@router.get("/board")
def patrol_board(team: str | None = Query(default=None)) -> dict[str, Any]:
    """班组待办看板：各收条的真实读数、责任人和仍可处置范围。"""
    return _env_service().patrol_board(team=team or None)


@router.post("/receipts/{receipt_id}/claim")
def claim_receipt(receipt_id: int, payload: PatrolClaimPayload) -> dict[str, Any]:
    """按收条确认领取：只有本轮负责班组可领取。"""
    return _risk_service().claim_receipt(receipt_id, payload.team, payload.person)


@router.post("/receipts/{receipt_id}/confirm")
def confirm_receipt(receipt_id: int, payload: PatrolConfirmPayload) -> dict[str, Any]:
    """确认实际措施：跨班组提交拒绝，确认后回写监测待办。"""
    return _risk_service().confirm_receipt(
        receipt_id, payload.team, payload.person, payload.measure)
