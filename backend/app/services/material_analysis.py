"""材料分析领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MaterialAnalysisService(BaseModuleService):
    MODULE = "material_analysis"
    ENTITY = "分析报告"
    OPERATION_TERM = "送样登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["分析样品", "分析方法", "成分结果", "结构特征", "工艺判断", "分析人", "分析日期", "结论依据读数", "来源检测报告", "备注说明"]
    REQUIRED_FIELDS = ["分析样品", "分析方法", "成分结果"]
    STATUS_ORDER = ["待分析", "分析中", "已完成", "需复核"]
    ACTION_RULES = {"送样登记": "分析中", "开始分析": "已完成", "完成报告": "需复核", "复核确认": "待分析"}
    NEGATIVE_ACTIONS = []
