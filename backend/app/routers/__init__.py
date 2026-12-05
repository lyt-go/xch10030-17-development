"""业务路由汇总：通用资源路由 + 检测导入专用工作流路由。"""
from __future__ import annotations

from app.routers import resource, test_import

# 检测导入专用路由需在通用 /api/{module} 动态路由之前注册，避免路径被抢先匹配。
ROUTERS = [test_import, resource]
