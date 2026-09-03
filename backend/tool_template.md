---
name: my_tool_name
display_name: 我的工具名称
description: 请用一句话描述这个工具的功能，AI 会根据描述决定是否调用
tags: 自定义标签1, 自定义标签2
webhook_url: https://your-api.com/webhook
parameters:
  - name: param1
    type: string
    description: 参数1的说明
    required: true
  - name: param2
    type: integer
    description: 参数2的说明
    required: false
---

## 工具说明
在这里写工具的功能描述、使用注意事项等。这些内容不会被解析，仅供阅读参考。