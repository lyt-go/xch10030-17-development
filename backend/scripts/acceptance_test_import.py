#!/usr/bin/env python3
"""检测导入工作流端到端验收脚本（隔离临时库，不污染运行数据）。

剧本（对应用户需求第 9 点）：
  用真实校准的两条读数和一条错误部位读数模拟导入 → 撤回误传 →
  外部按原号重交签章 → 从选择检测结果入口检查正确读数恢复 →
  校验原出包与已确认原报告均可查出处。
另覆盖：无适用校准读数待复核、重复导入不增加可核销记录、
已作结论依据读数撤回后结论保留并可按原报告回查、回执校准出处查询。
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

_TMP = tempfile.mkdtemp(prefix="test-import-")
os.environ["WORKBENCH_DB"] = os.path.join(_TMP, "acceptance.sqlite3")

from app.services.test_import import (  # noqa: E402
    READING_ADOPTABLE,
    READING_REVIEW,
    READING_SELECTED,
    READING_WITHDRAWN,
    test_import_service as svc,
)

PASS = 0
FAIL = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✓ {label}")
    else:
        FAIL += 1
        print(f"  ✗ {label} {detail}")


def find(items, **criteria):
    for item in items:
        if all(item.get(k) == v for k, v in criteria.items()):
            return item
    return None


print("步骤0 初始种子：历史出包与已确认原报告")
history = svc.package_history("LAB-H01-2026")
check("历史报告包可查", history["found"])
check("历史读数已选为结论", history["readings"][0]["读数状态"] == READING_SELECTED)
check("历史回执记载校准出处", "计量档案#1" in history["receipts"][0]["读数明细"][0]["校准出处"])
check("历史外部验真已确认", history["verifications"][0]["验真状态"] == "已确认")
analysis_trace = svc.analysis_provenance(1)
check("分析报告#1可按原报告回查结论读数",
      analysis_trace["reading"]["读数编号"] == "RD-H01-001"
      and analysis_trace["原报告编号"] == "LAB-H01-2026")

print("\n步骤1 导入 LAB-P1-2026：两条真实校准读数 + 一条错标部位 + 一条无校准")
import_result = svc.import_package({
    "报告编号": "LAB-P1-2026",
    "实验室名称": "省博物馆检测中心",
    "样品编号": "SMP-BRONZE-02",
    "样品名称": "青铜鼎",
    "外部接收单号": "EXT-RCV-P1-001",
    "操作人": "陈思颖",
    "附件异常": True,
    "readings": [
        {"读数编号": "RD-P1-001", "检测设备": "X射线荧光光谱仪(XRF)",
         "检测时间": "2026-09-20 09:00", "检测部位": "鼎腹部",
         "部位标记正确": True, "读数结果": "Cu78.2% Sn14.8% Pb7.0%"},
        {"读数编号": "RD-P1-002", "检测设备": "扫描电子显微镜(SEM)",
         "检测时间": "2026-09-20 10:00", "检测部位": "鼎口沿",
         "部位标记正确": True, "读数结果": "Cu76.5% Sn16.2% Pb7.3%"},
        {"读数编号": "RD-P1-003", "检测设备": "X射线荧光光谱仪(XRF)",
         "检测时间": "2026-09-20 11:00", "检测部位": "附件误标为器盖（实为鼎足）",
         "部位标记正确": False, "读数结果": "Cu79.1% Sn14.0% Pb6.9%"},
        {"读数编号": "RD-P1-004", "检测设备": "热释光测年仪(TL)",
         "检测时间": "2026-09-20 12:00", "检测部位": "鼎腹部",
         "部位标记正确": True, "读数结果": "年代读数 3100±120a"},
    ],
})
check("导入成功", import_result["ok"], import_result.get("message", ""))
check("正式采用2条（两台仪器校准均有效）", import_result["正式采用数"] == 2)
check("待复核2条（错标部位+无校准）", import_result["待复核数"] == 2)
check("可核销读数计数=2", import_result["receipt"]["可核销读数计数"] == 2)

readings = svc.list_readings("LAB-P1-2026")
r1 = find(readings, 读数编号="RD-P1-001")
r2 = find(readings, 读数编号="RD-P1-002")
r3 = find(readings, 读数编号="RD-P1-003")
r4 = find(readings, 读数编号="RD-P1-004")
check("XRF读数可采用且绑定校准#1", r1["可采用"] and r1["适用校准ID"] == 1)
check("SEM读数可采用且绑定校准#2", r2["可采用"] and r2["适用校准ID"] == 2)
check("同一样品冲突读数并存（两台仪器均有效）",
      r1["读数状态"] == READING_ADOPTABLE and r2["读数状态"] == READING_ADOPTABLE)
check("错标部位读数待复核（校准有效也不能正式采用）",
      r3["读数状态"] == READING_REVIEW and "部位" in r3["待复核原因"])
check("无适用校准读数待复核",
      r4["读数状态"] == READING_REVIEW and "无适用校准" in r4["待复核原因"])

print("\n步骤2 外部签收：报告包完整接收单已签回，包内正确读数验真仍在处理")
verifies = svc.list_verifications()
package_receipt = find(verifies, 原报告编号="LAB-P1-2026", 验真类型="报告包")
check("报告包接收单已签回", package_receipt["验真状态"] == "已接收")
opened = svc.open_verification("LAB-P1-2026", "RD-P1-002")
check("正确读数验真接续处理中", opened["ok"] and opened["verification"]["验真状态"] == "验真中")

print("\n步骤3 重复导入同一报告同一读数：不增加可核销记录")
dup = svc.import_package({
    "报告编号": "LAB-P1-2026", "样品编号": "SMP-BRONZE-02", "样品名称": "青铜鼎",
    "readings": [
        {"读数编号": "RD-P1-001", "检测设备": "X射线荧光光谱仪(XRF)",
         "检测时间": "2026-09-20 09:00", "检测部位": "鼎腹部",
         "部位标记正确": True, "读数结果": "Cu78.2% Sn14.8% Pb7.0%"},
    ],
})
check("重复导入被拦截并提示撤回/重交流程", not dup["ok"])
all_readings = svc.list_readings("LAB-P1-2026")
check("读数总数未增加（仍为4条）", len(all_readings) == 4)

print("\n步骤4 分析员撤回该次导入")
withdraw = svc.withdraw_package("LAB-P1-2026", "附件误传含错标部位，整包撤回核对")
check("撤回成功", withdraw["ok"], withdraw.get("message", ""))
readings = svc.list_readings("LAB-P1-2026")
check("包内读数撤回失效、不再可采用",
      all(find(readings, 读数编号=n)["读数状态"] == READING_WITHDRAWN
          for n in ("RD-P1-001", "RD-P1-002", "RD-P1-003", "RD-P1-004")))
check("原导入回执标记已撤回",
      find(svc.list_receipts("LAB-P1-2026"), 回执类型="导入回执")["当前状态"] == "已撤回")
check("撤回回执可核销计数为0", withdraw["receipt"]["可核销读数计数"] == 0)

print("\n步骤5 撤回不溯及既往：历史结论读数保留且可按原报告回查")
history = svc.package_history("LAB-H01-2026")
check("历史读数仍为已选为结论", history["readings"][0]["读数状态"] == READING_SELECTED)
trace = svc.analysis_provenance(1)
check("分析报告#1结论依据未变、出处可回查",
      trace["found"] and trace["reading"]["报告编号"] == "LAB-H01-2026"
      and "RCV-H01-001" in trace["历史出处"])

print("\n步骤6 外部按原号重交签章（与收据重投、外部验真同时进行）")
resubmit = svc.resubmit_package({
    "报告编号": "LAB-P1-2026", "签章编号": "SEAL-P1-RES-001",
    "操作人": "外部校验人员",
})
check("重交成功", resubmit["ok"], resubmit.get("message", ""))
readings = svc.list_readings("LAB-P1-2026")
r1, r2 = find(readings, 读数编号="RD-P1-001"), find(readings, 读数编号="RD-P1-002")
r3, r4 = find(readings, 读数编号="RD-P1-003"), find(readings, 读数编号="RD-P1-004")
check("正确读数RD-P1-001恢复可采用", r1["读数状态"] == READING_ADOPTABLE and r1["可采用"])
check("正确读数RD-P1-002恢复可采用", r2["读数状态"] == READING_ADOPTABLE and r2["可采用"])
check("错标部位读数维持待复核", r3["读数状态"] == READING_REVIEW and not r3["可采用"])
check("无校准读数维持待复核", r4["读数状态"] == READING_REVIEW and not r4["可采用"])
check("重交回执不产生新可核销记录", resubmit["receipt"]["可核销读数计数"] == 0)
pkg = find(svc.list_packages(), 报告编号="LAB-P1-2026")
new_batch = pkg["重投批次号"]
check("读数保留版本链与历史出处",
      r1["版本"] == 2 and len(r1["历史出处"]) == 2
      and r1["历史出处"][-1] == new_batch)
check("报告包登记原包重投号与重投批次",
      pkg["原包重投号"] == "SEAL-P1-RES-001" and new_batch)

print("\n步骤7 外部验真确认接续那条内容及部位均正确的读数")
verify_record = find(svc.list_verifications(),
                     原报告编号="LAB-P1-2026", 读数编号="RD-P1-002", 验真类型="读数验真")
confirmed = svc.confirm_verification(verify_record["id"], "SEAL-VFY-P1-002")
check("验真确认成功", confirmed["ok"] and confirmed["verification"]["验真状态"] == "已确认")
check("验真确认不自动成为结论（仍需材料分析选择）",
      find(svc.list_readings("LAB-P1-2026"), 读数编号="RD-P1-002")["读数状态"] == READING_ADOPTABLE)

print("\n步骤8 从选择检测结果入口：材料分析正式选择恢复的正确读数")
r2 = find(svc.list_readings("LAB-P1-2026"), 读数编号="RD-P1-002")
selected = svc.select_reading(r2["id"], 2)
check("选择成功", selected["ok"], selected.get("message", ""))
check("读数成为分析报告#2结论依据",
      find(svc.list_readings("LAB-P1-2026"), 读数编号="RD-P1-002")["读数状态"] == READING_SELECTED)
check("待复核读数不能被选择",
      not svc.select_reading(r3["id"], 2)["ok"])
trace2 = svc.analysis_provenance(2)
check("分析报告#2出处回查：原报告+重投批次+校准出处",
      trace2["原报告编号"] == "LAB-P1-2026"
      and trace2["当前回执"] == pkg["重投批次号"]
      and "计量档案#2" in trace2["校准出处"])

print("\n步骤9 出处查询：回执校准出处、原出包与已确认原报告")
new_batch = pkg["重投批次号"]
cal_trace = svc.receipt_calibration_trace(new_batch)
check("重交回执可查真实校准出处",
      cal_trace["found"]
      and any(t["校准ID"] == 1 and t["设备校准档案"]["status"] == "合格"
              for t in cal_trace["calibration_traces"])
      and any(t["校准ID"] == 2 for t in cal_trace["calibration_traces"]))
origin_trace = svc.receipt_calibration_trace("RCV-H01-001")
check("历史回执校准出处可查",
      origin_trace["found"] and origin_trace["calibration_traces"][0]["校准ID"] == 1)
full_history = svc.package_history("LAB-P1-2026")
check("原出包、撤回、重交三类回执齐全",
      {r["回执类型"] for r in full_history["receipts"]}
      == {"导入回执", "撤回回执", "重交回执"})
check("外部验真链：包接收+读数验真均留痕",
      len(full_history["verifications"]) >= 3
      and any(v["验真状态"] == "已确认" for v in full_history["verifications"]))
prov = svc.reading_provenance(r1["id"])
check("单条读数完整出处链（回执+验真+校准）",
      prov["found"] and prov["calibration"]["id"] == 1
      and len(prov["receipts"]) == 2 and len(prov["verifications"]) >= 1)

print(f"\n验收结果：通过 {PASS} 项，失败 {FAIL} 项")
sys.exit(1 if FAIL else 0)
