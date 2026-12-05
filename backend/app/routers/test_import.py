"""检测导入专用接口：导入/撤回/原号重交/外部验真/选择结果/出处回查。

通用资源路由只承载逐笔登记；本路由承载检测导入工作流的全部领域动作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.test_import import test_import_service as service

router = APIRouter(prefix="/api/test-import", tags=["检测导入"])


class ImportPayload(BaseModel):
    报告编号: str
    实验室名称: str | None = None
    样品编号: str
    样品名称: str
    外部接收单号: str | None = None
    外部机构: str | None = None
    操作人: str | None = None
    附件异常: bool = False
    备注说明: str | None = None
    readings: list[dict[str, Any]] = Field(default_factory=list)


class WithdrawPayload(BaseModel):
    报告编号: str
    撤回原因: str
    操作人: str | None = None


class ResubmitPayload(BaseModel):
    报告编号: str
    签章编号: str
    操作人: str | None = None
    外部机构: str | None = None


class VerifyOpenPayload(BaseModel):
    报告编号: str
    读数编号: str
    外部机构: str | None = None


class VerifyConfirmPayload(BaseModel):
    签章编号: str
    结论说明: str | None = None


class SelectPayload(BaseModel):
    reading_id: int
    analysis_id: int


def _wrap(result: dict[str, Any]) -> dict[str, Any]:
    return result


@router.get("/packages")
def packages(status: str | None = None) -> dict[str, Any]:
    rows = service.list_packages(status)
    return {"items": rows, "total": len(rows)}


@router.get("/readings")
def readings(report_no: str | None = None, status: str | None = None) -> dict[str, Any]:
    rows = service.list_readings(report_no, status)
    return {"items": rows, "total": len(rows)}


@router.get("/receipts")
def receipts(report_no: str | None = None) -> dict[str, Any]:
    rows = service.list_receipts(report_no)
    return {"items": rows, "total": len(rows)}


@router.get("/verifications")
def verifications(status: str | None = None) -> dict[str, Any]:
    rows = service.list_verifications(status)
    return {"items": rows, "total": len(rows)}


@router.get("/packages/{report_no}/history")
def package_history(report_no: str) -> dict[str, Any]:
    return _wrap(service.package_history(report_no))


@router.post("/import")
def import_package(payload: ImportPayload) -> dict[str, Any]:
    return _wrap(service.import_package(payload.model_dump()))


@router.post("/withdraw")
def withdraw_package(payload: WithdrawPayload) -> dict[str, Any]:
    return _wrap(service.withdraw_package(
        payload.报告编号, payload.撤回原因, payload.操作人 or "分析员"))


@router.post("/resubmit")
def resubmit_package(payload: ResubmitPayload) -> dict[str, Any]:
    return _wrap(service.resubmit_package(payload.model_dump()))


@router.post("/verifications/open")
def open_verification(payload: VerifyOpenPayload) -> dict[str, Any]:
    return _wrap(service.open_verification(
        payload.报告编号, payload.读数编号, payload.外部机构 or "外部校验中心"))


@router.post("/verifications/{verify_id}/confirm")
def confirm_verification(verify_id: int, payload: VerifyConfirmPayload) -> dict[str, Any]:
    return _wrap(service.confirm_verification(
        verify_id, payload.签章编号, payload.结论说明 or "内容及部位均正确"))


@router.post("/select-result")
def select_result(payload: SelectPayload) -> dict[str, Any]:
    return _wrap(service.select_reading(payload.reading_id, payload.analysis_id))


@router.get("/readings/{reading_id}/provenance")
def reading_provenance(reading_id: int) -> dict[str, Any]:
    return _wrap(service.reading_provenance(reading_id))


@router.get("/analysis/{analysis_id}/provenance")
def analysis_provenance(analysis_id: int) -> dict[str, Any]:
    return _wrap(service.analysis_provenance(analysis_id))


@router.get("/receipts/{receipt_no}/calibration")
def receipt_calibration(receipt_no: str) -> dict[str, Any]:
    return _wrap(service.receipt_calibration_trace(receipt_no))
