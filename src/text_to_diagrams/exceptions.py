"""库内异常类型。"""


class TextToDiagramsError(Exception):
    """所有库异常的基类。"""


class PlanningError(TextToDiagramsError):
    """规划阶段失败(LLM 输出无效 / 锚点校验失败超过重试)。"""


class RenderingError(TextToDiagramsError):
    """单张图渲染失败。通常被 pipeline 吞掉装进 RenderOutput.error。"""


class SvgValidationError(RenderingError):
    """LLM 返回的 SVG 不合法或违反设计约束。"""


class AssemblyError(TextToDiagramsError):
    """组装阶段失败(锚点解析、文件写入等)。"""
