"""统一工具接口：所有业务工具必须实现的抽象基类。

让后续添加工具无需修改 Agent 核心代码，只需：
    1. 继承 BaseTool
    2. 实现 execute()
    3. 注册到 ToolManager
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolParam:
    """工具参数定义。"""
    name: str
    type: str          # "string" | "number" | "integer"
    description: str
    required: bool = False


class BaseTool(ABC):
    """工具抽象基类。

    子类必须实现:
        - name: str         工具名称（全局唯一）
        - description: str  工具描述（给 AI 看的）
        - execute(**kwargs) 执行逻辑

    可选覆盖:
        - params: list[ToolParam]  参数定义（用于 planner）
    """

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    @property
    def params(self) -> list[ToolParam]:
        """默认无参数（子类覆盖）。"""
        return []

    @abstractmethod
    def execute(self, **kwargs) -> dict: ...

    def to_openai_schema(self) -> dict:
        """转换为 OpenAI function calling 格式。"""
        properties = {}
        required = []
        for p in self.params:
            properties[p.name] = {
                "type": p.type,
                "description": p.description,
            }
            if p.required:
                required.append(p.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    def to_planner_schema(self) -> dict:
        """转换为 Planner 可理解的工具描述。"""
        return {
            "action": self.name,
            "description": self.description,
            "params": {p.name: f"({p.type}) {p.description}" for p in self.params},
        }
