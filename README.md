# C4D 本地大模型 Agent 技能：SIAS 校园周边交互地图生成器

一个**完全离线**的 Agent 技能：由本机运行的 Gemma 4（Ollama，4-bit 量化）通过
**function calling** 自主收集地点数据，再由 Python 渲染成 Leaflet 交互式地图。
全程不访问任何云端大模型 API。

## 目录

| 文件 | 作用 |
|---|---|
| `agent.py` | Agent 主循环：调用本地模型、执行工具、回灌结果、多步纠错、收尾 |
| `tools.py` | 工具实现：`geocode_place` / `add_landmark` / `list_landmarks` / `finalize_map`，含坐标校验与去重 |
| `render.py` | 把模型输出的 JSON 渲染成 Leaflet 地图（不生成任何内容数据） |
| `run.ps1` | 一键运行脚本（Windows） |

## 依赖

- Ollama（≥ 0.22），本机实测 0.40.19
- 模型 `gemma4:e2b`（4-bit 量化，约 5 GB）
- Python 3.9+（仅用标准库，无第三方包）

## 运行

```powershell
# 1. 确认模型在本地
ollama list

# 2. 生成地图（产物：sias_map.html + output_logs/agent_run.json）
python agent.py --model gemma4:e2b --out sias_map.html --log output_logs/agent_run.json

# 3. 打开地图
start sias_map.html
```

## Agent 能力点

1. **函数调用**：模型自己决定何时 `geocode_place` 查坐标、何时 `add_landmark` 提交标记点。
2. **多步推理 + 自我纠错**：坐标越界、字段缺失、地点重复时工具返回结构化错误，
   模型读取错误信息后重新调用（日志里可见完整往返）。
3. **短期记忆**：`LandmarkStore` 保存已提交标记点，`list_landmarks` 让模型随时检查进度。
4. **结构化输出兜底**：工具参数以 JSON schema 约束，模型返回非法参数时脚本容错解析。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--model` | `gemma4:e2b` | Ollama 模型名 |
| `--out` | `sias_map.html` | 地图输出路径 |
| `--log` | `output_logs/agent_run.json` | 完整对话/工具调用日志 |
| `--max-turns` | 12 | 最大 Agent 轮数 |
| `--num-ctx` | 8192 | 上下文长度（Ollama 默认 4K，Agent 场景需放大） |

## 已验证结果

见 `../刘衡慧_C4D_验证报告.md`：E2B 在本机（Ryzen 5 7535U / 16 GB / 核显 / CPU 推理）
上的实际 tok/s 与一次完整任务的轮数、耗时。
