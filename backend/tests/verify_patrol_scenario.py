"""夜间巡视防控交接验收场景。

场景：二层冷库的高湿读数(7)与误归冷库的展柜读数(8)在同一巡查圈；
旧值班员（冷库值班组）刚接冷库处置，传感器校准把读数8更正到相邻展柜；
已交班的人只负责冷库，展柜仍属另一班，跨班组提交措施应拒绝；
两个班组各自打开待办，仍各有真实读数和责任人。

运行：cd backend && .venv/bin/python tests/verify_patrol_scenario.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import service_for  # noqa: E402
from app.store import store  # noqa: E402

env = service_for("environment")
risk = service_for("risk_control")

failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        failures.append(name)


def receipt_by_zone(zone: str, status: tuple[str, ...] | None = None) -> dict | None:
    for row in store.rows("risk_control"):
        if row.get("派办编号") and (row.get("处置区域") or row.get("防控对象")) == zone:
            if status is None or row.get("status") in status:
                return row
    return None


# 1. 同一巡查圈圈定冷库高湿(7)与误归冷库的展柜读数(8)，批量签发防控交接
result = env.issue_patrol_handoff([7, 8])
check("批量签发成功", result["ok"], result["message"])
assignment = result["assignment_no"]
check("同一巡查圈共享一个派办编号", bool(assignment))
check("签发产生一张冷库收条", len(result["receipts"]) == 1)
cold = receipt_by_zone("二层冷库")
check("冷库收条含两条支持读数", cold is not None and cold["支持读数"] == [7, 8])
check("冷库收条责任班组为冷库值班组", cold["责任班组"] == "冷库值班组")
check("读数7交接状态为待领取", store.find("environment", 7)["交接状态"] == "待领取")
check("读数8交接状态为待领取", store.find("environment", 8)["交接状态"] == "待领取")

# 2. 监测上报重复：同一轮重复签发共享原派办编号，不重复建收条
again = env.issue_patrol_handoff([7, 8])
check("重复上报共享该轮派办编号", again["ok"] and len(again["duplicates"]) == 2, again["message"])
check("重复上报未新增收条", len([r for r in store.rows("risk_control") if r.get("派办编号")]) == 1)

# 3. 旧值班员（冷库值班组）领取冷库收条，开始签冷库措施
claim = risk.claim_receipt(cold["id"], "冷库值班组", "老周")
check("冷库值班组领取冷库收条", claim["ok"], claim["message"])
check("收条进入已领取", cold["防控状态"] == "已领取")

# 4. 签冷库措施途中，传感器校准把读数8更正到相邻展柜
correct = env.correct_reading_scope(8, "相邻展柜", reason="传感器校准")
check("更正展柜归属成功", correct["ok"], correct["message"])
check("冷库收条仍有读数7支持，保留处置", cold["支持读数"] == [7] and cold["status"] == "待确认")
case = receipt_by_zone("相邻展柜")
check("展柜补办收条共享同一派办编号", case is not None and case["派办编号"] == assignment)
check("展柜收条责任班组为展柜值班组", case["责任班组"] == "展柜值班组")
check("展柜收条支持读数为8", case["支持读数"] == [8])
check("读数8实际处置范围已更正", store.find("environment", 8)["实际处置范围"] == "相邻展柜")

# 5. 刚交班的人只负责冷库：对展柜收条提交措施应拒绝
reject = risk.confirm_receipt(case["id"], "冷库值班组", "老周", "擦拭展柜玻璃")
check("跨班组提交措施应拒绝", not reject["ok"] and "跨班组" in reject["message"], reject["message"])
reject_claim = risk.claim_receipt(case["id"], "冷库值班组", "老周")
check("跨班组领取同样拒绝", not reject_claim["ok"] and "跨班组" in reject_claim["message"])

# 6. 确认前调班：展柜收条改派夜班增援组，可处置范围随之变化，再调回
reassign = env.reassign_receipt_team(case["id"], "夜班增援组")
check("确认前可调班", reassign["ok"], reassign["message"])
board_old = env.patrol_board(team="展柜值班组")
check("调班后原班组待办不再含该收条", all(r["id"] != case["id"] for r in board_old["receipts"]))
board_new = env.patrol_board(team="夜班增援组")
check("调班后新班组看到可处置范围", any(z["receipt_id"] == case["id"] for z in board_new["actionable_zones"]))
env.reassign_receipt_team(case["id"], "展柜值班组")

# 7. 两个值班班组各自打开待办：各有真实读数和责任人
board_cold = env.patrol_board(team="冷库值班组")
board_case = env.patrol_board(team="展柜值班组")
cold_todo = next((r for r in board_cold["receipts"] if r["id"] == cold["id"]), None)
case_todo = next((r for r in board_case["receipts"] if r["id"] == case["id"]), None)
check("冷库班组待办含冷库收条", cold_todo is not None)
check("冷库收条挂真实读数7", cold_todo is not None and [r["id"] for r in cold_todo["支持读数"]] == [7])
check("冷库收条责任人为本班组", cold_todo is not None and cold_todo["责任班组"] == "冷库值班组")
check("展柜班组待办含展柜收条", case_todo is not None)
check("展柜收条挂真实读数8", case_todo is not None and [r["id"] for r in case_todo["支持读数"]] == [8])
check("展柜收条责任人为本班组", case_todo is not None and case_todo["责任班组"] == "展柜值班组")

# 8. 展柜值班组领取并确认措施，分区结果回写监测待办
check("展柜班组领取展柜收条", risk.claim_receipt(case["id"], "展柜值班组", "小秦")["ok"])
confirm_case = risk.confirm_receipt(case["id"], "展柜值班组", "小秦", "校准展柜传感器并复测")
check("展柜班组确认措施", confirm_case["ok"], confirm_case["message"])
reading8 = store.find("environment", 8)
check("读数8回写为已确认", reading8["交接状态"] == "已确认" and reading8["status"] == "已确认")
check("读数8监测待办已办结", reading8["pending"] is False)
check("展柜收条保留读数关联", case["支持读数"] == [8])
check("展柜收条保留确认人员", case["确认人"] == "小秦" and case["确认班组"] == "展柜值班组")

# 9. 冷库值班组确认冷库收条措施
confirm_cold = risk.confirm_receipt(cold["id"], "冷库值班组", "老周", "冷库除湿并复核湿度")
check("冷库班组确认冷库措施", confirm_cold["ok"], confirm_cold["message"])
reading7 = store.find("environment", 7)
check("读数7回写为已确认", reading7["交接状态"] == "已确认" and reading7["pending"] is False)
check("冷库收条保留读数与人员关联", cold["支持读数"] == [7] and cold["确认人"] == "老周")

# 10. 已确认的措施保留关联：读数7再更正归属，原收条不动，新区域补办收条仍可领取
late = env.correct_reading_scope(7, "二层缓冲间", reason="复核划定")
check("确认后再更正读数仍受理", late["ok"], late["message"])
check("已确认冷库收条保留原读数关联", cold["支持读数"] == [7] and cold["status"] == "已落实")
buffer_receipt = receipt_by_zone("二层缓冲间", status=("草稿", "待确认"))
check("需要补办的范围生成新收条", buffer_receipt is not None and buffer_receipt["派办编号"] == assignment)
claim_late = risk.claim_receipt(buffer_receipt["id"], "夜间值班组", "接班")
check("补办范围仍可在交接后领取", claim_late["ok"], claim_late["message"])

print()
if failures:
    print(f"共 {len(failures)} 项未通过：")
    for name in failures:
        print(f" - {name}")
    sys.exit(1)
print("全部验收场景通过")
