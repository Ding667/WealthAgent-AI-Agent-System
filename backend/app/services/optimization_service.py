"""Agent 优化配置服务：基于反馈报告生成 Agent 运行时优化规则。

从最新的 AgentFeedbackReport 中提取优化建议，
生成 AgentOptimizationConfig，用于动态增强 system prompt。
"""
import json

from app.core.logger import get_logger
from app.services.feedback_service import get_latest_report

logger = get_logger(__name__)


class AgentOptimizationConfig:
    """Agent 运行时优化配置。

    字段：
    - force_tools:      强制调用的工具名称列表
    - required_sections: 回答中必须包含的段落标题
    - prompt_appendix:   追加到 system prompt 的规则文本
    """

    def __init__(
        self,
        force_tools: list[str] | None = None,
        required_sections: list[str] | None = None,
        prompt_appendix: str = "",
    ):
        self.force_tools = force_tools or []
        self.required_sections = required_sections or []
        self.prompt_appendix = prompt_appendix

    @property
    def prompt_rules(self) -> str:
        """prompt_rules 别名，与 prompt_appendix 等价。"""
        return self.prompt_appendix

    def to_dict(self) -> dict:
        return {
            "force_tools": self.force_tools,
            "prompt_rules": self.prompt_appendix,
            "required_sections": self.required_sections,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AgentOptimizationConfig":
        return cls(
            force_tools=data.get("force_tools", []),
            required_sections=data.get("required_sections", []),
            prompt_appendix=data.get("prompt_rules", data.get("prompt_appendix", "")),
        )


def _derive_config_from_feedback(report: dict) -> AgentOptimizationConfig:
    """根据反馈报告的 issues/suggestions 推导优化配置。

    规则：
    - 如果 issues 包含"风险"关键词 → force_tools 加入 analyze_risk, required_sections 加入"风险提示"
    - 如果 issues 包含"数据"或"引用"关键词 → required_sections 加入"数据来源"
    - 取 suggestions 前 3 条作为 prompt_appendix
    """
    issues = report.get("issues", [])
    suggestions = report.get("suggestions", [])

    force_tools = []
    required_sections = []

    issues_text = " ".join(issues).lower()

    if any(kw in issues_text for kw in ["风险", "风险提示", "安全", "risk"]):
        if "analyze_risk" not in force_tools:
            force_tools.append("analyze_risk")
        if "风险提示" not in required_sections:
            required_sections.append("风险提示")

    if any(kw in issues_text for kw in ["数据", "引用", "来源", "幻觉"]):
        if "数据来源" not in required_sections:
            required_sections.append("数据来源")

    if any(kw in issues_text for kw in ["知识库", "rag", "检索"]):
        if "参考知识" not in required_sections:
            required_sections.append("参考知识")

    # 构建 prompt 追加规则
    appendix_lines = []
    if suggestions:
        appendix_lines.append("根据历史反馈，请特别注意以下优化规则：")
        for i, s in enumerate(suggestions[:3], 1):
            appendix_lines.append(f"{i}. {s}")

    prompt_appendix = "\n".join(appendix_lines)

    return AgentOptimizationConfig(
        force_tools=force_tools,
        required_sections=required_sections,
        prompt_appendix=prompt_appendix,
    )


def get_active_optimization_config() -> AgentOptimizationConfig:
    """获取当前活跃的优化配置（从最新全局报告中推导）。

    如果无报告，返回空配置（不影响正常行为）。

    Returns:
        AgentOptimizationConfig
    """
    report = get_latest_report(user_id=None)
    if not report:
        logger.info("[optimization] no feedback report found → empty config")
        return AgentOptimizationConfig()

    config = _derive_config_from_feedback(report)

    logger.info(
        "[optimization] active config: force_tools=%s required_sections=%s appendix_len=%d",
        config.force_tools, config.required_sections, len(config.prompt_appendix),
    )

    return config


def generate_optimization_config() -> dict | None:
    """手动生成并返回优化配置（供 API 调用）。

    Returns:
        {force_tools, required_sections, prompt_appendix, report_id}
    """
    report = get_latest_report(user_id=None)
    if not report:
        return None

    config = _derive_config_from_feedback(report)
    return {
        **config.to_dict(),
        "report_id": report["report_id"],
        "average_score": report["average_score"],
    }
