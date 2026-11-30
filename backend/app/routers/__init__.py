"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import cross_module, patrol, resource

# cross_module / patrol 必须在 resource 之前注册，
# 否则 /api/cross/summary、/api/patrol/board 会被 /api/{module} 动态路径抢先匹配
ROUTERS = [cross_module, patrol, resource]
