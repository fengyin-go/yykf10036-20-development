"""risk_control领域服务"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class RiskControlService(BaseModuleService):
    MODULE = "risk_control"
    ENTITY = "防控记录"
    OPERATION_TERM = "确认措施"
    LIST_FIELDS = ["防控对象", "风险类型", "风险等级", "防控措施", "检查周期", "责任人", "防控状态", "备注说明"]
    REQUIRED_FIELDS = ["防控对象", "风险类型", "风险等级"]
    STATUS_ORDER = ["草稿", "待确认", "已落实", "已解除"]
    ACTION_RULES = {"确认措施": "已落实", "升级防控": "草稿", "解除风险": "已解除"}
    NEGATIVE_ACTIONS = []

    LEVEL_ORDER = {"低": 1, "中": 2, "高": 3, "紧急": 4}

    def level_breakdown(self) -> dict[str, int]:
        rows = store.rows(self.MODULE)
        bd: dict[str, int] = {}
        for row in rows:
            level = row.get("风险等级", "未标注")
            bd[level] = bd.get(level, 0) + 1
        return dict(sorted(bd.items(), key=lambda kv: self.LEVEL_ORDER.get(kv[0], 0), reverse=True))

    def active_risks(self) -> list[dict[str, Any]]:
        rows = store.rows(self.MODULE)
        risks = [row for row in rows if row.get("status") != "已解除"]
        return sorted(risks, key=lambda r: self.LEVEL_ORDER.get(r.get("风险等级", ""), 0), reverse=True)

    def trigger_from_environment(self) -> dict[str, Any]:
        env_rows = store.rows("environment")
        anomalies = []
        for row in env_rows:
            temp = float(row.get("温度", 0))
            humidity = float(row.get("湿度", 0))
            if temp < 15 or temp > 25 or humidity < 40 or humidity > 60:
                anomalies.append({"zone": row.get("监测区域"), "temp": temp, "humidity": humidity, "date": row.get("监测日期")})
        if anomalies:
            risk_rows = store.rows(self.MODULE)
            new_id = max((int(r.get("id", 0)) for r in risk_rows), default=0) + 1
            risk_entry = {"id": new_id, "防控对象": anomalies[0]["zone"], "风险类型": "环境异常", "风险等级": "高",
                "防控措施": "调整温湿度至正常范围", "检查周期": "每天", "责任人": "环境监测人员",
                "防控状态": "草稿", "备注说明": f"由环境监测模块自动触发检测到{len(anomalies)}处异常",
                "status": "草稿", "pending": True, "abnormal": True}
            risk_rows.append(risk_entry)
            return {"triggered": True, "anomaly_count": len(anomalies), "new_risk_id": new_id}
        return {"triggered": False, "anomaly_count": 0}

    def check_cross_module_risks(self) -> dict[str, Any]:
        mat_rows = store.rows("material")
        low_stock = [m for m in mat_rows if m.get("status") == "已入库" and int(m.get("现存数量", 0)) < 5]
        loan_rows = store.rows("loan_manage")
        overdue = [loan for loan in loan_rows if loan.get("status") == "借出中"]
        env_rows = store.rows("environment")
        env_anomalies = []
        for row in env_rows:
            temp = float(row.get("温度", 0))
            if temp < 15 or temp > 25:
                env_anomalies.append(row)
                break
        return {"material_low_stock": len(low_stock), "overdue_loans": len(overdue),
                "environment_anomalies": len(env_anomalies),
                "total_risk_signals": len(low_stock) + len(overdue) + len(env_anomalies)}

    # ---- 区域派办收条：按收条确认领取和实际措施 ----

    def _patrol_receipt(self, receipt_id: int) -> dict[str, Any] | None:
        row = store.find(self.MODULE, receipt_id)
        if row is None or not row.get("派办编号"):
            return None
        return row

    def claim_receipt(self, receipt_id: int, team: str, person: str) -> dict[str, Any]:
        """领取收条：只有收条本轮负责班组可以领取，领取后进入已领取待确认。"""
        receipt = self._patrol_receipt(receipt_id)
        if receipt is None:
            return {"ok": False, "message": f"区域派办收条 {receipt_id} 不存在"}
        owner = receipt.get("责任班组", "")
        if team != owner:
            return {"ok": False, "message": f"跨班组领取应拒绝：该收条由{owner}负责"}
        status = receipt.get("status")
        if status == "已解除":
            return {"ok": False, "message": "收条已作废，无法领取"}
        if status == "已落实":
            return {"ok": False, "message": "措施已确认，无需重复领取"}
        if status == "待确认":
            return {"ok": False, "message": f"收条已由{receipt.get('领取班组')}领取"}
        receipt["status"] = "待确认"
        receipt["防控状态"] = "已领取"
        receipt["领取人"] = person or team
        receipt["领取班组"] = team
        receipt["pending"] = True
        for rid in receipt.get("支持读数", []):
            reading = store.find("environment", rid)
            if reading is not None:
                reading["交接状态"] = "已领取"
        return {"ok": True, "message": f"{receipt.get('处置区域')}收条已由{team}领取", "receipt": receipt}

    def confirm_receipt(self, receipt_id: int, team: str, person: str, measure: str) -> dict[str, Any]:
        """确认实际措施：跨班组提交拒绝；确认后保留读数与人员关联，并回写监测待办。"""
        receipt = self._patrol_receipt(receipt_id)
        if receipt is None:
            return {"ok": False, "message": f"区域派办收条 {receipt_id} 不存在"}
        owner = receipt.get("责任班组", "")
        if team != owner:
            return {"ok": False, "message": f"跨班组提交措施应拒绝：该收条由{owner}负责"}
        status = receipt.get("status")
        if status == "已解除":
            return {"ok": False, "message": "收条已作废，无法确认措施"}
        if status == "已落实":
            return {"ok": False, "message": "措施已确认，与所采用读数和人员保留关联"}
        if status != "待确认":
            return {"ok": False, "message": "请先按收条确认领取，再确认实际措施"}
        measure = (measure or "").strip()
        if not measure:
            return {"ok": False, "message": "请填写实际防控措施"}
        receipt["防控措施"] = measure
        receipt["确认人"] = person or team
        receipt["确认班组"] = team
        receipt["status"] = "已落实"
        receipt["防控状态"] = "已确认"
        receipt["pending"] = False
        # 分区处理结果回写监测待办：本收条支持的读数全部办结。
        for rid in receipt.get("支持读数", []):
            reading = store.find("environment", rid)
            if reading is None:
                continue
            reading["交接状态"] = "已确认"
            reading["status"] = "已确认"
            reading["pending"] = False
        return {"ok": True, "message": f"{receipt.get('处置区域')}收条措施已确认并回写监测待办", "receipt": receipt}

    def run_action(self, entry_id: int, action: str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if entry.get("派办编号") and action == "确认措施":
            return None, "区域派办收条须在防控交接中按班组确认领取与措施"
        if action == "确认措施":
            if not entry.get("防控措施") or entry.get("防控措施") == "待制定":
                return None, "防控措施尚未制定无法确认请先填写防控措施"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
