from __future__ import annotations

from app.tools.library_tools import register_library_tools
from app.tools.note_tools import register_note_tools
from app.tools.paper_tools import register_paper_tools
from app.tools.registry import ToolRegistry
from app.tools.report_tools import register_report_tools
from app.tools.task_tools import register_task_tools
from app.tools.verify_tools import register_verify_tools


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_paper_tools(registry)
    register_library_tools(registry)
    register_note_tools(registry)
    register_task_tools(registry)
    register_report_tools(registry)
    register_verify_tools(registry)
    return registry

