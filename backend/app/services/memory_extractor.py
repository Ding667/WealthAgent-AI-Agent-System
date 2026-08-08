"""记忆提取器：调用 DeepSeek 判断用户消息是否值得长期记忆。

复用现有 chat_with_deepseek()，通过 System Prompt 让 AI 扮演记忆分析师。
不修改 deepseek.py / chat.py / memory_service.py。
"""
import json

from app.services.deepseek import chat_with_deepseek

# ===== 记忆提取 System Prompt =====
EXTRACTOR_PROMPT = """你是一个记忆提取系统。分析用户的每条消息，判断是否包含值得长期记住的个人信息。

## 需要记住的信息（should_remember = true）

以下类型的用户个人信息需要记住：

### 投资画像类
- profile: 用户基本画像（如"用户年龄30岁"、"用户在上海工作"）
- preference: 投资偏好与风险偏好（如"用户风险偏好稳健"、"用户偏好指数基金"、"用户投资期限5年"）
- goal: 投资目标（如"用户目标是退休储蓄"、"用户想买房首付"）

### 个人信息类
- name: 用户姓名（如"我叫张三"、"我是李四"）
- profession: 职业（如"我是程序员"、"我在做设计"）
- general: 其他值得长期记住的信息

### 对话摘要类
- conversation_summary: 当用户表达了明确的投资需求或决策意图时，总结为短期记忆（如"用户咨询了新能源基金的投资风险，关注光伏行业"）

## 不需要记住的信息（should_remember = false）

- 普通问候（"你好"、"早上好"）
- 一般性知识问题（"什么是基金"、"解释一下ETF"）
- 纯功能性请求（"帮我算一下"、"翻译这句话"）

## 输出格式（严格按以下 JSON，不要输出其他内容）

{
    "should_remember": true,
    "memory_type": "profile",
    "content": "用户年龄30岁，风险偏好稳健，投资期限5年"
}

content 字段要求：用第三人称完整描述，如"用户风险偏好稳健"而不是"稳健"。

如果不需要记住，返回：
{
    "should_remember": false,
    "memory_type": "none",
    "content": ""
}

## 用户消息
"""


def extract_memory(user_message: str) -> dict:
    """分析用户消息，判断是否需要保存为记忆。

    Args:
        user_message: 用户原始输入

    Returns:
        {"should_remember": bool, "memory_type": str, "content": str}
        无论成功与否，总会返回合法 dict，不会抛异常。
    """
    try:
        prompt = EXTRACTOR_PROMPT + user_message
        response, _usage = chat_with_deepseek(prompt)

        # 清洗 AI 输出：去掉可能的 markdown 代码块标记
        response = response.strip()
        if response.startswith("```"):
            # 去掉 ```json 和结尾 ```
            lines = response.split("\n")
            response = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        result = json.loads(response)

        # 校验必要字段
        return {
            "should_remember": result.get("should_remember", False),
            "memory_type": result.get("memory_type", "none"),
            "content": result.get("content", ""),
        }

    except (json.JSONDecodeError, KeyError, Exception):
        # AI 返回格式异常时，不做记忆保存（安全兜底）
        return {
            "should_remember": False,
            "memory_type": "none",
            "content": "",
        }
