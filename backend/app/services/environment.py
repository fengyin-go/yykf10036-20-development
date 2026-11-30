"""environment领域服务"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class EnvironmentService(BaseModuleService):
    MODULE = "environment"
    ENTITY = "监测记录"
    OPERATION_TERM = "确认记录"
    LIST_FIELDS = ["监测区域", "温度", "湿度", "光照强度", "污染物", "监测日期", "监测状态", "备注说明"]
    REQUIRED_FIELDS = ["监测区域", "温度", "湿度"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已忽略"]
    ACTION_RULES = {"确认记录": "已确认", "标注异常": "草稿", "忽略波动": "已忽略"}
    NEGATIVE_ACTIONS = ["忽略波动"]

    TEMP_LOW = 15.0
    TEMP_HIGH = 25.0
    HUMIDITY_LOW = 40.0
    HUMIDITY_HIGH = 60.0

    # 夜间巡视防控交接：保管区 -> 本轮负责班组；未列出的区域默认夜间值班组。
    ZONE_DUTY_TEAMS = {"二层冷库": "冷库值班组", "相邻展柜": "展柜值班组"}
    DEFAULT_DUTY_TEAM = "夜间值班组"
    HANDOFF_STATES = ["未签发", "待领取", "已领取", "已确认"]
    # 区域派办收条借用风险防控既有状态位：草稿=待领取，待确认=已领取，已落实=已确认，已解除=已作废。
    RECEIPT_OPEN_STATUSES = ("草稿", "待确认")

    def check_threshold(self, entry_id: int) -> dict[str, Any]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return {"ok": False, "message": "记录不存在"}
        temp = float(entry.get("温度", 0))
        humidity = float(entry.get("湿度", 0))
        anomalies = []
        if temp < self.TEMP_LOW:
            anomalies.append(f"温度过低({temp}°C<{self.TEMP_LOW}°C)")
        elif temp > self.TEMP_HIGH:
            anomalies.append(f"温度过高({temp}°C>{self.TEMP_HIGH}°C)")
        if humidity < self.HUMIDITY_LOW:
            anomalies.append(f"湿度过低({humidity}%<{self.HUMIDITY_LOW}%)")
        elif humidity > self.HUMIDITY_HIGH:
            anomalies.append(f"湿度过高({humidity}%>{self.HUMIDITY_HIGH}%)")
        return {"ok": len(anomalies) == 0, "anomalies": anomalies, "temp": temp, "humidity": humidity}

    def get_anomaly_records(self) -> list[dict[str, Any]]:
        rows = store.rows(self.MODULE)
        anomalies = []
        for row in rows:
            temp = float(row.get("温度", 0))
            humidity = float(row.get("湿度", 0))
            if temp < self.TEMP_LOW or temp > self.TEMP_HIGH or humidity < self.HUMIDITY_LOW or humidity > self.HUMIDITY_HIGH:
                anomalies.append(row)
        return anomalies

    def zone_summary(self) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        zones: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            z = row.get("监测区域", "未命名")
            zones.setdefault(z, []).append(row)
        result = {}
        for zone, records in zones.items():
            latest = records[-1] if records else {}
            result[zone] = {"temp": latest.get("温度"), "humidity": latest.get("湿度"), "records": len(records)}
        return result

    def run_action(self, entry_id: int, action: str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "标注异常":
            threshold = self.check_threshold(entry_id)
            if threshold["ok"]:
                return entry, "环境数据在正常范围内，不需要标注异常"
            entry["abnormal"] = True
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS or entry.get("abnormal", False)
        return entry, f"{self.ENTITY}已{action}"

    # ---- 夜间巡视防控交接：从监测记录批量签发区域派办收条 ----

    def team_for_zone(self, zone: str) -> str:
        """保管区对应的本轮负责班组。"""
        return self.ZONE_DUTY_TEAMS.get(zone, self.DEFAULT_DUTY_TEAM)

    def handoff_state(self, row: dict[str, Any]) -> str:
        return row.get("交接状态") or "未签发"

    def _reading_abnormal(self, row: dict[str, Any]) -> bool:
        if row.get("abnormal"):
            return True
        try:
            temp = float(row.get("温度", 0))
            humidity = float(row.get("湿度", 0))
        except (TypeError, ValueError):
            return False
        return (
            temp < self.TEMP_LOW or temp > self.TEMP_HIGH
            or humidity < self.HUMIDITY_LOW or humidity > self.HUMIDITY_HIGH
        )

    def _receipt_zone(self, receipt: dict[str, Any]) -> str:
        return receipt.get("处置区域") or receipt.get("防控对象", "")

    def _receipts(self) -> list[dict[str, Any]]:
        return [row for row in store.rows("risk_control") if row.get("派办编号")]

    def _actionable_receipt(self, assignment_no: str, zone: str) -> dict[str, Any] | None:
        """该轮该区域仍可处置（待领取/已领取）的收条；已确认与已作废的收条不再变动。"""
        for row in self._receipts():
            if (
                row.get("派办编号") == assignment_no
                and self._receipt_zone(row) == zone
                and row.get("status") in self.RECEIPT_OPEN_STATUSES
            ):
                return row
        return None

    def _next_assignment_no(self) -> str:
        prefix = f"PB-{date.today():%Y%m%d}"
        seq = 0
        for row in self._receipts():
            no = str(row.get("派办编号", ""))
            if no.startswith(prefix):
                try:
                    seq = max(seq, int(no.rsplit("-", 1)[1]))
                except (ValueError, IndexError):
                    continue
        return f"{prefix}-{seq + 1:03d}"

    def _reading_summary(self, reading_id: int) -> dict[str, Any]:
        row = store.find(self.MODULE, reading_id)
        if row is None:
            return {"id": reading_id, "缺失": True}
        return {
            "id": row.get("id"),
            "监测区域": row.get("监测区域"),
            "实际处置范围": row.get("实际处置范围") or row.get("监测区域"),
            "温度": row.get("温度"),
            "湿度": row.get("湿度"),
            "交接状态": self.handoff_state(row),
            "责任班组": row.get("责任班组", ""),
            "派办编号": row.get("派办编号", ""),
        }

    def hydrate_receipt(self, receipt: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": receipt.get("id"),
            "派办编号": receipt.get("派办编号"),
            "处置区域": self._receipt_zone(receipt),
            "责任班组": receipt.get("责任班组", ""),
            "状态": receipt.get("防控状态") or receipt.get("status"),
            "status": receipt.get("status"),
            "风险等级": receipt.get("风险等级"),
            "防控措施": receipt.get("防控措施"),
            "领取人": receipt.get("领取人", ""),
            "领取班组": receipt.get("领取班组", ""),
            "确认人": receipt.get("确认人", ""),
            "确认班组": receipt.get("确认班组", ""),
            "可处置": receipt.get("status") in self.RECEIPT_OPEN_STATUSES,
            "备注说明": receipt.get("备注说明", ""),
            "支持读数": [self._reading_summary(rid) for rid in receipt.get("支持读数", [])],
        }

    def _create_receipt(
        self,
        assignment_no: str,
        zone: str,
        team: str,
        reading_ids: list[int],
        note: str = "",
    ) -> dict[str, Any]:
        risk_rows = store.rows("risk_control")
        new_id = max((int(row.get("id", 0)) for row in risk_rows), default=0) + 1
        abnormal = any(
            (reading := store.find(self.MODULE, rid)) is not None and self._reading_abnormal(reading)
            for rid in reading_ids
        )
        receipt = {
            "id": new_id,
            "防控对象": zone,
            "风险类型": "环境异常",
            "风险等级": "高" if abnormal else "中",
            "防控措施": "待制定",
            "检查周期": "每班",
            "责任人": team,
            "防控状态": "待领取",
            "备注说明": note or f"巡查圈{assignment_no}区域派办收条",
            "status": "草稿",
            "pending": True,
            "abnormal": abnormal,
            "派办编号": assignment_no,
            "处置区域": zone,
            "责任班组": team,
            "支持读数": list(reading_ids),
            "领取人": "",
            "领取班组": "",
            "确认人": "",
            "确认班组": "",
        }
        risk_rows.append(receipt)
        return receipt

    def issue_patrol_handoff(
        self,
        reading_ids: list[int],
        duty_map: dict[str, str] | None = None,
        round_no: str | None = None,
    ) -> dict[str, Any]:
        """值班员圈定一轮读数后批量签发：按读数实际处置范围分区生成派办收条。

        同一巡查圈共享一个派办编号；同一区域重复上报的读数并入同一张收条，
        已签发且仍在办理中的读数视为重复上报，保留原派办编号不再重签。
        """
        duty_map = duty_map or {}
        unique_ids: list[int] = []
        for rid in reading_ids or []:
            if rid not in unique_ids:
                unique_ids.append(rid)
        if not unique_ids:
            return {"ok": False, "message": "请先按巡视路线圈定本轮读数"}
        missing = [rid for rid in unique_ids if store.find(self.MODULE, rid) is None]
        if missing:
            return {"ok": False, "message": f"监测记录不存在：{missing}"}
        assignment_no = (round_no or "").strip()
        duplicates: list[dict[str, Any]] = []
        fresh: list[dict[str, Any]] = []
        for rid in unique_ids:
            row = store.find(self.MODULE, rid)
            no = row.get("派办编号") or ""
            zone = row.get("实际处置范围") or row.get("监测区域") or ""
            if no and self.handoff_state(row) != "未签发" and self._actionable_receipt(no, zone):
                duplicates.append(self._reading_summary(rid))
            else:
                fresh.append(row)
        if not fresh:
            shared = sorted({str(item.get("派办编号", "")) for item in duplicates if item.get("派办编号")})
            return {
                "ok": True,
                "message": f"{len(duplicates)}条读数均为重复上报，共享原派办编号{'、'.join(shared)}",
                "assignment_no": shared[0] if shared else "",
                "receipts": [],
                "duplicates": duplicates,
            }
        if not assignment_no:
            assignment_no = self._next_assignment_no()
        groups: dict[str, list[dict[str, Any]]] = {}
        for row in fresh:
            zone = row.get("实际处置范围") or row.get("监测区域") or "未命名区域"
            groups.setdefault(zone, []).append(row)
        receipts: list[dict[str, Any]] = []
        for zone, rows in groups.items():
            team = duty_map.get(zone) or self.team_for_zone(zone)
            receipt = self._actionable_receipt(assignment_no, zone)
            if receipt is None:
                receipt = self._create_receipt(assignment_no, zone, team, [])
            for row in rows:
                if row["id"] not in receipt["支持读数"]:
                    receipt["支持读数"].append(row["id"])
                row["派办编号"] = assignment_no
                row["实际处置范围"] = zone
                row["责任班组"] = team
                row["交接状态"] = "待领取"
            if any(self._reading_abnormal(row) for row in rows):
                receipt["风险等级"] = "高"
                receipt["abnormal"] = True
            receipts.append(self.hydrate_receipt(receipt))
        message = f"已按巡查圈{assignment_no}签发{len(receipts)}张区域派办收条"
        if duplicates:
            message += f"，{len(duplicates)}条重复上报读数共享原派办编号"
        return {
            "ok": True,
            "message": message,
            "assignment_no": assignment_no,
            "receipts": receipts,
            "duplicates": duplicates,
        }

    def correct_reading_scope(self, reading_id: int, new_zone: str, reason: str = "") -> dict[str, Any]:
        """更正读数归属的保管区：收条按读数实际处置范围重新分派。

        未确认的收条剔除该读数，仍有其他读数支持的区域保留处置，全部更正的收条作废；
        已确认的收条保留原读数关联；新归属区域在本轮补办收条，共享原派办编号。
        """
        row = store.find(self.MODULE, reading_id)
        if row is None:
            return {"ok": False, "message": f"监测记录 {reading_id} 不存在或已归档"}
        new_zone = (new_zone or "").strip()
        if not new_zone:
            return {"ok": False, "message": "请填写更正后的保管区"}
        old_zone = row.get("实际处置范围") or row.get("监测区域")
        if old_zone == new_zone:
            return {"ok": False, "message": f"读数{reading_id}已归属{new_zone}，无需更正"}
        note = f"读数{reading_id}归属由{old_zone}更正为{new_zone}"
        if reason:
            note += f"（{reason}）"
        assignment_no = row.get("派办编号") or ""
        row["实际处置范围"] = new_zone
        row["责任班组"] = self.team_for_zone(new_zone)
        affected: list[dict[str, Any]] = []
        if assignment_no:
            old_receipt = self._actionable_receipt(assignment_no, old_zone)
            if old_receipt and reading_id in old_receipt.get("支持读数", []):
                old_receipt["支持读数"].remove(reading_id)
                if old_receipt["支持读数"]:
                    old_receipt["备注说明"] += f"；{note}，本收条仍有其他读数支持，保留处置"
                else:
                    old_receipt["status"] = "已解除"
                    old_receipt["防控状态"] = "已作废"
                    old_receipt["pending"] = False
                    old_receipt["备注说明"] += f"；{note}，收条无支持读数作废"
                affected.append(self.hydrate_receipt(old_receipt))
            new_receipt = self._actionable_receipt(assignment_no, new_zone)
            if new_receipt is None:
                new_receipt = self._create_receipt(
                    assignment_no, new_zone, self.team_for_zone(new_zone), [],
                    note=f"巡查圈{assignment_no}补办收条：{note}",
                )
            if reading_id not in new_receipt["支持读数"]:
                new_receipt["支持读数"].append(reading_id)
            if self._reading_abnormal(row):
                new_receipt["风险等级"] = "高"
                new_receipt["abnormal"] = True
            row["交接状态"] = "已领取" if new_receipt.get("status") == "待确认" else "待领取"
            affected.append(self.hydrate_receipt(new_receipt))
        return {
            "ok": True,
            "message": note,
            "reading": self._reading_summary(reading_id),
            "receipts": affected,
        }

    def reassign_receipt_team(self, receipt_id: int, new_team: str) -> dict[str, Any]:
        """确认前调班：收条改派其他班组，已领取的退回待领取，可处置范围随之变化。"""
        receipt = store.find("risk_control", receipt_id)
        if receipt is None or not receipt.get("派办编号"):
            return {"ok": False, "message": "目标不是区域派办收条"}
        new_team = (new_team or "").strip()
        if not new_team:
            return {"ok": False, "message": "请填写新的负责班组"}
        if receipt.get("status") == "已落实":
            return {"ok": False, "message": "措施已确认，调班不再影响该收条"}
        if receipt.get("status") == "已解除":
            return {"ok": False, "message": "收条已作废，无法调班"}
        old_team = receipt.get("责任班组", "")
        receipt["责任班组"] = new_team
        receipt["责任人"] = new_team
        if receipt.get("status") == "待确认":
            receipt["status"] = "草稿"
            receipt["防控状态"] = "待领取"
            receipt["领取人"] = ""
            receipt["领取班组"] = ""
        for rid in receipt.get("支持读数", []):
            reading = store.find(self.MODULE, rid)
            if reading is not None:
                reading["责任班组"] = new_team
                reading["交接状态"] = "待领取"
        return {
            "ok": True,
            "message": f"{self._receipt_zone(receipt)}收条已由{old_team}调班至{new_team}，确认前仍可处置",
            "receipt": self.hydrate_receipt(receipt),
        }

    def patrol_board(self, team: str | None = None) -> dict[str, Any]:
        """班组待办看板：列出区域派办收条及其真实读数、责任人，标出仍可处置的范围。"""
        receipts = [self.hydrate_receipt(row) for row in self._receipts()]
        teams = sorted({r["责任班组"] for r in receipts if r.get("责任班组")})
        visible = receipts
        if team:
            visible = [r for r in receipts if r.get("责任班组") == team]
        actionable = [
            {"receipt_id": r["id"], "处置区域": r["处置区域"], "责任班组": r["责任班组"], "状态": r["状态"]}
            for r in visible
            if r["可处置"]
        ]
        return {"ok": True, "teams": teams, "actionable_zones": actionable, "receipts": visible}
