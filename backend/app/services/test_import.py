"""检测导入领域服务。

覆盖电子检测结果导入的完整业务规则：
- 按设备和试样核对电子检测结果，出具检测导入回执；
- 只有检测时存在适用校准凭据（同设备、校准合格且有效期覆盖检测时间）的读数才能正式采用，
  其余保存为待复核；部位错标的读数即使校准有效也只能待复核；
- 同一实验室报告同一读数重复导入不新增可核销记录（自然键：报告编号+读数编号）；
- 撤回误传只影响之后的采用：已作为成分结论依据的读数保持结论并可按原报告回查；
- 外部按原号重交签章后，内容及部位正确的读数可恢复可采用，是否成为结论仍由材料分析正式选择；
- 设备校准出处可从检测导入回执真实回查。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

PACKAGE_MODULE = "test_report_package"
READING_MODULE = "test_reading"
RECEIPT_MODULE = "test_import_receipt"
VERIFY_MODULE = "test_external_verify"
CALIB_MODULE = "equipment_calib"
ANALYSIS_MODULE = "material_analysis"

PACKAGE_IMPORTED = "已导入"
PACKAGE_WITHDRAWN = "已撤回"
PACKAGE_RESUBMITTED = "已重交"

READING_ADOPTABLE = "可采用"
READING_REVIEW = "待复核"
READING_WITHDRAWN = "撤回失效"
READING_SELECTED = "已选为结论"

RECEIPT_IMPORT = "导入回执"
RECEIPT_WITHDRAW = "撤回回执"
RECEIPT_RESUBMIT = "重交回执"
RECEIPT_CONFIRMED = "已确认"
RECEIPT_VOID = "已撤回"
RECEIPT_RESUBMIT_STATUS = "重交待确认"

VERIFY_PENDING = "待验真"
VERIFY_RECEIVED = "已接收"
VERIFY_PROCESSING = "验真中"
VERIFY_CONFIRMED = "已确认"
VERIFY_REJECTED = "验真驳回"

VERIFY_PACKAGE = "报告包"
VERIFY_READING = "读数验真"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _find(rows: list[dict[str, Any]], **criteria: Any) -> dict[str, Any] | None:
    for row in rows:
        if all(row.get(key) == value for key, value in criteria.items()):
            return row
    return None


def applicable_calibration(equipment: str, test_time: str) -> dict[str, Any] | None:
    """检测时适用的校准凭据：同一设备、校准状态合格、校准日期不晚于检测且有效期覆盖检测时间。"""
    test_day = str(test_time or "")[:10]
    for calib in store.rows(CALIB_MODULE):
        if calib.get("设备名称") != equipment:
            continue
        if calib.get("status") != "合格":
            continue
        cal_date = str(calib.get("校准日期") or "")
        valid_to = str(calib.get("有效期至") or "")
        if not cal_date or not valid_to:
            continue
        if cal_date <= test_day <= valid_to:
            return calib
    return None


def _calib_source(calib: dict[str, Any]) -> str:
    return (
        f"计量档案#{calib['id']} {calib.get('校准单位', '')} "
        f"校准日期{calib.get('校准日期', '')} 有效期至{calib.get('有效期至', '')}"
    )


def _is_adoptable(reading: dict[str, Any]) -> bool:
    return bool(reading.get("可采用")) and reading.get("读数状态") != READING_WITHDRAWN


class TestImportService:
    """检测导入工作流服务，所有写操作在跨模块事务内完成。"""

    # ── 查询 ────────────────────────────────────────────────────────

    def list_packages(self, status: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(PACKAGE_MODULE))
        if status:
            rows = [row for row in rows if row.get("当前状态") == status]
        return rows

    def list_readings(self, report_no: str | None = None,
                      status: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(READING_MODULE))
        if report_no:
            rows = [row for row in rows if row.get("报告编号") == report_no]
        if status:
            rows = [row for row in rows if row.get("读数状态") == status]
        return rows

    def list_receipts(self, report_no: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(RECEIPT_MODULE))
        if report_no:
            rows = [row for row in rows if row.get("报告编号") == report_no]
        return rows

    def list_verifications(self, status: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(VERIFY_MODULE))
        if status:
            rows = [row for row in rows if row.get("验真状态") == status]
        return rows

    def package_history(self, report_no: str) -> dict[str, Any]:
        """原出包、全部回执、全部外部验真、读数版本链一次查全。"""
        package = _find(store.rows(PACKAGE_MODULE), 报告编号=report_no)
        if package is None:
            return {"found": False, "message": f"报告 {report_no} 不存在"}
        readings = [r for r in store.rows(READING_MODULE) if r.get("报告编号") == report_no]
        receipts = [r for r in store.rows(RECEIPT_MODULE) if r.get("报告编号") == report_no]
        verifications = [
            v for v in store.rows(VERIFY_MODULE)
            if v.get("原报告编号") == report_no
        ]
        return {
            "found": True,
            "package": package,
            "readings": readings,
            "receipts": receipts,
            "verifications": verifications,
            "出处链": {
                "原出包批次": package.get("导入批次号"),
                "原外部接收单": package.get("接收单号"),
                "重投批次": package.get("重投批次号"),
                "原包重投号": package.get("原包重投号"),
            },
        }

    # ── 导入：核对设备与试样、判定校准适用性、出具回执 ───────────────

    def import_package(self, payload: dict[str, Any]) -> dict[str, Any]:
        report_no = str(payload.get("报告编号") or "").strip()
        sample_no = str(payload.get("样品编号") or "").strip()
        sample_name = str(payload.get("样品名称") or "").strip()
        readings_in = payload.get("readings") or []
        missing = [
            name for name, value in [
                ("报告编号", report_no), ("样品编号", sample_no),
                ("样品名称", sample_name), ("readings", readings_in),
            ]
            if not value
        ]
        if missing:
            return {"ok": False, "message": f"缺少必填字段：{'、'.join(missing)}"}

        modules = [PACKAGE_MODULE, READING_MODULE, RECEIPT_MODULE, VERIFY_MODULE, CALIB_MODULE]
        with store.edit_many(modules):
            packages = store.rows(PACKAGE_MODULE)
            readings = store.rows(READING_MODULE)
            receipts = store.rows(RECEIPT_MODULE)
            verifies = store.rows(VERIFY_MODULE)

            active = _find(packages, 报告编号=report_no)
            if active is not None and active.get("当前状态") != PACKAGE_WITHDRAWN:
                return {"ok": False,
                        "message": f"报告 {report_no} 已在批次 {active.get('导入批次号')} 导入，"
                                   f"重复导入不新增可核销记录；如需更正请先撤回或走原号重交。"}
            if active is not None:
                return {"ok": False,
                        "message": f"报告 {report_no} 已撤回，不能重新导入；"
                                   f"请由外部按原号重交签章后走「原号重交」恢复正确读数。"}

            batch_no = f"RCV-{len(receipts) + 1:03d}"
            external_receive = str(payload.get("外部接收单号") or f"EXT-RCV-{len(receipts) + 1:03d}")
            attachment_bad = bool(payload.get("附件异常"))

            package = active or {"id": _next_id(packages)}
            package.update({
                "报告编号": report_no,
                "实验室名称": payload.get("实验室名称", ""),
                "样品编号": sample_no,
                "样品名称": sample_name,
                "导入批次号": batch_no,
                "当前状态": PACKAGE_IMPORTED,
                "附件异常": attachment_bad,
                "撤回原因": "",
                "撤回时间": "",
                "接收单号": external_receive,
                "导入时间": _now(),
                "操作人": payload.get("操作人", "分析员"),
                "备注说明": payload.get("备注说明", ""),
            })
            if active is None:
                packages.append(package)

            details: list[dict[str, Any]] = []
            adopted = review = duplicated = 0
            for item in readings_in:
                reading_no = str(item.get("读数编号") or "").strip()
                equipment = str(item.get("检测设备") or "").strip()
                test_time = str(item.get("检测时间") or "").strip()
                position_ok = bool(item.get("部位标记正确", True))
                existing = _find(readings, 报告编号=report_no, 读数编号=reading_no)
                if existing is not None:
                    # 同一实验室报告同一读数：重复导入只回执留痕，不新增可核销记录
                    duplicated += 1
                    details.append({
                        "读数编号": reading_no, "结果": item.get("读数结果", ""),
                        "判定": "重复跳过", "设备": equipment,
                        "校准ID": existing.get("适用校准ID"),
                        "校准出处": existing.get("校准出处", ""),
                        "部位正确": position_ok, "重复": True,
                    })
                    continue

                calib = applicable_calibration(equipment, test_time)
                if calib is not None and position_ok:
                    status, adoptable, reason = READING_ADOPTABLE, True, ""
                    decision = "正式采用"
                elif calib is None:
                    status, adoptable, reason = (
                        READING_REVIEW, False, "检测时无适用校准凭据")
                    decision = "待复核"
                else:
                    status, adoptable, reason = (
                        READING_REVIEW, False, "附件错标检测部位")
                    decision = "待复核"

                reading = {
                    "id": _next_id(readings),
                    "读数编号": reading_no,
                    "报告编号": report_no,
                    "样品编号": sample_no,
                    "样品名称": sample_name,
                    "检测设备": equipment,
                    "检测时间": test_time,
                    "检测部位": item.get("检测部位", ""),
                    "部位标记正确": position_ok,
                    "读数结果": item.get("读数结果", ""),
                    "读数状态": status,
                    "可采用": adoptable,
                    "待复核原因": reason,
                    "适用校准ID": calib["id"] if calib else None,
                    "校准出处": _calib_source(calib) if calib else "",
                    "外部验真ID": None,
                    "来源回执编号": batch_no,
                    "当前回执编号": batch_no,
                    "关联分析报告": None,
                    "导入批次号": batch_no,
                    "重投批次号": "",
                    "版本": 1,
                    "历史出处": [batch_no],
                    "备注说明": item.get("备注说明", ""),
                }
                readings.append(reading)
                if adoptable:
                    adopted += 1
                else:
                    review += 1
                details.append({
                    "读数编号": reading_no, "结果": item.get("读数结果", ""),
                    "判定": decision, "设备": equipment,
                    "校准ID": calib["id"] if calib else None,
                    "校准出处": _calib_source(calib) if calib else "无适用校准",
                    "部位正确": position_ok, "重复": False,
                    "待复核原因": reason,
                })

            receipt = {
                "id": _next_id(receipts),
                "回执编号": batch_no,
                "报告编号": report_no,
                "回执类型": RECEIPT_IMPORT,
                "批次序号": len([r for r in receipts if r.get("报告编号") == report_no]) + 1,
                "原批次号": "",
                "导入时间": _now(),
                "操作人": payload.get("操作人", "分析员"),
                "读数总数": len(readings_in),
                "正式采用数": adopted,
                "待复核数": review,
                "重复跳过数": duplicated,
                # 可核销记录只统计真实新增且正式采用的读数，重复导入不增加
                "可核销读数计数": adopted,
                "外部接收单号": external_receive,
                "当前状态": RECEIPT_CONFIRMED,
                "读数明细": details,
                "备注说明": payload.get("备注说明", ""),
            }
            receipts.append(receipt)

            # 外部校验人员签收整个报告包（完整接收单），包内逐条读数的验真仍可继续处理
            verifies.append({
                "id": _next_id(verifies),
                "验真单号": f"VFY-{len(verifies) + 1:03d}",
                "原报告编号": report_no,
                "关联批次号": batch_no,
                "外部接收单号": external_receive,
                "验真类型": VERIFY_PACKAGE,
                "读数编号": "",
                "外部机构": payload.get("外部机构", "外部校验中心"),
                "验真状态": VERIFY_RECEIVED,
                "签章编号": "",
                "申请时间": _now(),
                "确认时间": "",
                "结论说明": "报告包完整接收单已签回，包内读数验真另行处理",
                "备注说明": "",
            })

            return {
                "ok": True,
                "message": (f"报告 {report_no} 导入完成：正式采用 {adopted} 条、"
                           f"待复核 {review} 条、重复跳过 {duplicated} 条"),
                "回执编号": batch_no,
                "receipt": receipt,
                "正式采用数": adopted,
                "待复核数": review,
                "重复跳过数": duplicated,
            }

    # ── 撤回误传：只影响之后的采用 ──────────────────────────────────

    def withdraw_package(self, report_no: str, reason: str, operator: str = "分析员") -> dict[str, Any]:
        modules = [PACKAGE_MODULE, READING_MODULE, RECEIPT_MODULE]
        with store.edit_many(modules):
            packages = store.rows(PACKAGE_MODULE)
            package = _find(packages, 报告编号=report_no)
            if package is None:
                return {"ok": False, "message": f"报告 {report_no} 不存在"}
            if package.get("当前状态") == PACKAGE_WITHDRAWN:
                return {"ok": False, "message": f"报告 {report_no} 已撤回，请勿重复操作"}

            readings = store.rows(READING_MODULE)
            affected: list[dict[str, Any]] = []
            protected: list[dict[str, Any]] = []
            for reading in readings:
                if reading.get("报告编号") != report_no:
                    continue
                if reading.get("读数状态") == READING_SELECTED:
                    # 已作为成分结论依据：结论与出处保留，仅阻止之后继续采用
                    protected.append(reading)
                    reading["备注说明"] = (
                        f"{reading.get('备注说明', '')}｜报告撤回不影响既成结论，"
                        f"仍可按原报告 {reading.get('来源回执编号')} 回查").strip("｜")
                    continue
                reading["读数状态"] = READING_WITHDRAWN
                reading["可采用"] = False
                if not reading.get("待复核原因"):
                    reading["待复核原因"] = "报告包撤回，停止后续采用"
                affected.append(reading)

            package["当前状态"] = PACKAGE_WITHDRAWN
            package["撤回原因"] = reason
            package["撤回时间"] = _now()
            for receipt in store.rows(RECEIPT_MODULE):
                if receipt.get("报告编号") == report_no and receipt.get("回执类型") == RECEIPT_IMPORT:
                    receipt["当前状态"] = RECEIPT_VOID

            withdraw_no = f"RCV-W{len(store.rows(RECEIPT_MODULE)) + 1:03d}"
            receipt = {
                "id": _next_id(store.rows(RECEIPT_MODULE)),
                "回执编号": withdraw_no,
                "报告编号": report_no,
                "回执类型": RECEIPT_WITHDRAW,
                "批次序号": len([r for r in store.rows(RECEIPT_MODULE)
                                 if r.get("报告编号") == report_no]) + 1,
                "原批次号": package.get("导入批次号", ""),
                "导入时间": _now(),
                "操作人": operator,
                "读数总数": len(affected) + len(protected),
                "正式采用数": 0,
                "待复核数": 0,
                "重复跳过数": 0,
                "可核销读数计数": 0,
                "外部接收单号": package.get("接收单号", ""),
                "当前状态": RECEIPT_CONFIRMED,
                "读数明细": [
                    {"读数编号": r.get("读数编号"), "结果": r.get("读数结果"),
                     "判定": "撤回失效" if r in affected else "结论保留",
                     "设备": r.get("检测设备"), "校准ID": r.get("适用校准ID"),
                     "校准出处": r.get("校准出处", ""),
                     "部位正确": r.get("部位标记正确"), "重复": False}
                    for r in [*affected, *protected]
                ],
                "备注说明": f"撤回原因：{reason}；结论保留 {len(protected)} 条，撤回失效 {len(affected)} 条",
            }
            store.rows(RECEIPT_MODULE).append(receipt)

            return {
                "ok": True,
                "message": (f"报告 {report_no} 已撤回：{len(affected)} 条读数停止后续采用，"
                           f"{len(protected)} 条已作结论依据的读数保留可回查"),
                "回执编号": withdraw_no,
                "撤回失效数": len(affected),
                "结论保留数": len(protected),
                "receipt": receipt,
            }

    # ── 外部按原号重交签章：恢复内容及部位均正确的读数 ───────────────

    def resubmit_package(self, payload: dict[str, Any]) -> dict[str, Any]:
        report_no = str(payload.get("报告编号") or "").strip()
        seal_no = str(payload.get("签章编号") or "").strip()
        modules = [PACKAGE_MODULE, READING_MODULE, RECEIPT_MODULE, VERIFY_MODULE, CALIB_MODULE]
        with store.edit_many(modules):
            packages = store.rows(PACKAGE_MODULE)
            package = _find(packages, 报告编号=report_no)
            if package is None:
                return {"ok": False, "message": f"报告 {report_no} 不存在"}
            if package.get("当前状态") != PACKAGE_WITHDRAWN:
                return {"ok": False, "message": "只有已撤回的报告包才能按原号重交"}
            if not seal_no:
                return {"ok": False, "message": "外部重交必须携带签章编号"}

            readings = store.rows(READING_MODULE)
            receipts = store.rows(RECEIPT_MODULE)
            verifies = store.rows(VERIFY_MODULE)
            new_batch = f"RCV-R{len(receipts) + 1:03d}"
            restored = still_review = 0
            details: list[dict[str, Any]] = []

            for reading in readings:
                if reading.get("报告编号") != report_no:
                    continue
                if reading.get("读数状态") == READING_SELECTED:
                    continue  # 既成结论不受撤回/重交影响
                calib = applicable_calibration(reading["检测设备"], reading["检测时间"])
                reading["版本"] = int(reading.get("版本", 1)) + 1
                reading["重投批次号"] = new_batch
                reading["当前回执编号"] = new_batch
                reading.setdefault("历史出处", []).append(new_batch)
                if calib is not None and reading.get("部位标记正确"):
                    reading["读数状态"] = READING_ADOPTABLE
                    reading["可采用"] = True
                    reading["待复核原因"] = ""
                    reading["适用校准ID"] = calib["id"]
                    reading["校准出处"] = _calib_source(calib)
                    restored += 1
                    decision = "恢复可采用"
                else:
                    reading["读数状态"] = READING_REVIEW
                    reading["可采用"] = False
                    reading["待复核原因"] = (
                        "附件错标检测部位" if calib is not None
                        else "检测时无适用校准凭据")
                    reading["适用校准ID"] = calib["id"] if calib else None
                    reading["校准出处"] = _calib_source(calib) if calib else ""
                    still_review += 1
                    decision = "维持待复核"
                details.append({
                    "读数编号": reading.get("读数编号"),
                    "结果": reading.get("读数结果"), "判定": decision,
                    "设备": reading.get("检测设备"),
                    "校准ID": reading.get("适用校准ID"),
                    "校准出处": reading.get("校准出处", "无适用校准"),
                    "部位正确": reading.get("部位标记正确"), "重复": False,
                    "待复核原因": reading.get("待复核原因", ""),
                })

            package["当前状态"] = PACKAGE_RESUBMITTED
            package["原包重投号"] = seal_no
            package["重投批次号"] = new_batch
            package["附件异常"] = False
            package["导入时间"] = _now()
            package["操作人"] = payload.get("操作人", "外部校验人员")
            package["备注说明"] = f"外部按原号重交，签章 {seal_no}"

            receipt = {
                "id": _next_id(receipts),
                "回执编号": new_batch,
                "报告编号": report_no,
                "回执类型": RECEIPT_RESUBMIT,
                "批次序号": len([r for r in receipts if r.get("报告编号") == report_no]) + 1,
                "原批次号": package.get("导入批次号", ""),
                "导入时间": _now(),
                "操作人": payload.get("操作人", "外部校验人员"),
                "读数总数": len(details),
                "正式采用数": restored,
                "待复核数": still_review,
                "重复跳过数": 0,
                "可核销读数计数": 0,  # 重交是恢复既有读数，不产生新的可核销记录
                "外部接收单号": package.get("接收单号", ""),
                "当前状态": RECEIPT_RESUBMIT_STATUS,
                "读数明细": details,
                "备注说明": f"外部按原号 {report_no} 重交签章 {seal_no}",
            }
            receipts.append(receipt)

            verify = {
                "id": _next_id(verifies),
                "验真单号": f"VFY-{len(verifies) + 1:03d}",
                "原报告编号": report_no,
                "关联批次号": new_batch,
                "外部接收单号": package.get("接收单号", ""),
                "验真类型": VERIFY_PACKAGE,
                "读数编号": "",
                "外部机构": payload.get("外部机构", "外部校验中心"),
                "验真状态": VERIFY_RECEIVED,
                "签章编号": seal_no,
                "申请时间": _now(),
                "确认时间": "",
                "结论说明": "原号重交签章已接收，待验真确认",
                "备注说明": "与收据重投同步进行",
            }
            verifies.append(verify)

            return {
                "ok": True,
                "message": (f"报告 {report_no} 已凭签章 {seal_no} 按原号重交："
                           f"恢复可采用 {restored} 条，维持待复核 {still_review} 条；"
                           f"是否成为结论仍需材料分析正式选择"),
                "回执编号": new_batch,
                "验真单号": verify["验真单号"],
                "恢复数": restored,
                "待复核数": still_review,
                "receipt": receipt,
            }

    # ── 外部验真：包内单条正确读数的验真接续 ────────────────────────

    def open_verification(self, report_no: str, reading_no: str,
                          external_org: str = "外部校验中心") -> dict[str, Any]:
        modules = [READING_MODULE, VERIFY_MODULE]
        with store.edit_many(modules):
            reading = _find(store.rows(READING_MODULE),
                            报告编号=report_no, 读数编号=reading_no)
            if reading is None:
                return {"ok": False, "message": f"读数 {reading_no} 不存在"}
            verifies = store.rows(VERIFY_MODULE)
            record = _find(verifies, 原报告编号=report_no,
                           读数编号=reading_no, 验真类型=VERIFY_READING)
            if record is None:
                record = {
                    "id": _next_id(verifies),
                    "验真单号": f"VFY-{len(verifies) + 1:03d}",
                    "原报告编号": report_no,
                    "关联批次号": reading.get("当前回执编号", ""),
                    "外部接收单号": "",
                    "验真类型": VERIFY_READING,
                    "读数编号": reading_no,
                    "外部机构": external_org,
                    "验真状态": VERIFY_PROCESSING,
                    "签章编号": "",
                    "申请时间": _now(),
                    "确认时间": "",
                    "结论说明": "外部验真处理中",
                    "备注说明": "",
                }
                verifies.append(record)
            else:
                record["验真状态"] = VERIFY_PROCESSING
            reading["外部验真ID"] = record["id"]
            return {"ok": True,
                    "message": f"读数 {reading_no} 外部验真已接续（{record['验真单号']}）",
                    "verification": record}

    def confirm_verification(self, verify_id: int, seal_no: str,
                             note: str = "内容及部位均正确") -> dict[str, Any]:
        with store.edit(VERIFY_MODULE):
            record = _find(store.rows(VERIFY_MODULE), id=verify_id)
            if record is None:
                return {"ok": False, "message": f"验真单 {verify_id} 不存在"}
            if record.get("验真状态") == VERIFY_CONFIRMED:
                return {"ok": False, "message": "该验真单已确认"}
            if not seal_no:
                return {"ok": False, "message": "验真确认必须登记签章编号"}
            record["验真状态"] = VERIFY_CONFIRMED
            record["签章编号"] = seal_no
            record["确认时间"] = _now()
            record["结论说明"] = note
            return {"ok": True,
                    "message": f"验真单 {record['验真单号']} 已确认；读数可在选择检测结果入口选用，"
                               f"是否成为结论仍由材料分析正式选择",
                    "verification": record}

    # ── 材料分析正式选择检测结果作为结论依据 ────────────────────────

    def select_reading(self, reading_id: int, analysis_id: int) -> dict[str, Any]:
        modules = [READING_MODULE, ANALYSIS_MODULE]
        with store.edit_many(modules):
            reading = _find(store.rows(READING_MODULE), id=reading_id)
            if reading is None:
                return {"ok": False, "message": f"读数 {reading_id} 不存在"}
            if not _is_adoptable(reading):
                return {"ok": False,
                        "message": f"读数 {reading.get('读数编号')} 当前不可采用："
                                   f"{reading.get('待复核原因') or reading.get('读数状态')}"}
            analysis = _find(store.rows(ANALYSIS_MODULE), id=analysis_id)
            if analysis is None:
                return {"ok": False, "message": f"分析报告 {analysis_id} 不存在"}

            reading["读数状态"] = READING_SELECTED
            reading["关联分析报告"] = analysis_id
            analysis["结论依据读数"] = reading["读数编号"]
            analysis["来源检测报告"] = reading["报告编号"]
            return {
                "ok": True,
                "message": (f"读数 {reading['读数编号']} 已由材料分析正式选为分析报告 "
                           f"#{analysis_id} 的成分结论依据"),
                "reading": reading,
                "analysis": analysis,
            }

    # ── 出处回查 ────────────────────────────────────────────────────

    def reading_provenance(self, reading_id: int) -> dict[str, Any]:
        reading = _find(store.rows(READING_MODULE), id=reading_id)
        if reading is None:
            return {"found": False, "message": f"读数 {reading_id} 不存在"}
        receipts = [
            r for r in store.rows(RECEIPT_MODULE)
            if r.get("回执编号") in reading.get("历史出处", [])
            or r.get("回执编号") == reading.get("当前回执编号")
        ]
        verifies = [
            v for v in store.rows(VERIFY_MODULE)
            if v.get("原报告编号") == reading.get("报告编号")
            and (not v.get("读数编号") or v.get("读数编号") == reading.get("读数编号"))
        ]
        analysis_id = reading.get("关联分析报告")
        analysis = _find(store.rows(ANALYSIS_MODULE), id=analysis_id) if analysis_id else None
        calib = _find(store.rows(CALIB_MODULE), id=reading.get("适用校准ID"))
        return {
            "found": True,
            "reading": reading,
            "calibration": calib,
            "校准出处": reading.get("校准出处"),
            "receipts": receipts,
            "verifications": verifies,
            "analysis": analysis,
            "历史出处": reading.get("历史出处", []),
        }

    def analysis_provenance(self, analysis_id: int) -> dict[str, Any]:
        analysis = _find(store.rows(ANALYSIS_MODULE), id=analysis_id)
        if analysis is None:
            return {"found": False, "message": f"分析报告 {analysis_id} 不存在"}
        reading_no = analysis.get("结论依据读数")
        reading = _find(store.rows(READING_MODULE), 读数编号=reading_no) if reading_no else None
        if reading is None:
            return {"found": True, "analysis": analysis, "reading": None,
                    "message": "该分析报告尚未选择检测读数作为结论依据"}
        return {
            "found": True,
            "analysis": analysis,
            "reading": reading,
            "原报告编号": reading.get("报告编号"),
            "来源回执": reading.get("来源回执编号"),
            "当前回执": reading.get("当前回执编号"),
            "校准出处": reading.get("校准出处"),
            "历史出处": reading.get("历史出处", []),
        }

    def receipt_calibration_trace(self, receipt_no: str) -> dict[str, Any]:
        """从检测导入回执查询真实采用的校准出处。"""
        receipt = _find(store.rows(RECEIPT_MODULE), 回执编号=receipt_no)
        if receipt is None:
            return {"found": False, "message": f"回执 {receipt_no} 不存在"}
        traces = []
        for detail in receipt.get("读数明细", []):
            calib_id = detail.get("校准ID")
            calib = _find(store.rows(CALIB_MODULE), id=calib_id) if calib_id else None
            traces.append({
                "读数编号": detail.get("读数编号"),
                "判定": detail.get("判定"),
                "设备": detail.get("设备"),
                "校准ID": calib_id,
                "回执记载校准出处": detail.get("校准出处"),
                "设备校准档案": calib,
            })
        return {"found": True, "receipt": receipt, "calibration_traces": traces}


test_import_service = TestImportService()
