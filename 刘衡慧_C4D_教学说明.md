# 刘衡慧 · C4D 教学说明：从零复现（非计算机专业也能跟着做）

> 目标：在**没有独立显卡**的 16 GB 笔记本上，把 Gemma 4 跑起来，并让它用 function calling
> 生成一张可交互的校园地图。全程约 40 分钟（其中 25 分钟是下载模型，可以去干别的）。

## 0. 你需要准备什么

- Windows 10/11 笔记本，内存 ≥ 8 GB（8 GB 也能跑 E2B，只是慢）
- 磁盘空余 ≥ 12 GB（模型 5 GB + 安装包 2 GB + 余量）
- Python 3.9+（本机 3.15，只用到标准库，不需要 pip install 任何东西）
- 网络（只有下载模型和地图底图需要用；推理完全离线）

## 1. 安装 Ollama（约 5 分钟）

1. 打开 https://ollama.com/download ，下载 Windows 版 `OllamaSetup.exe`（本机约 1.8 GB）。
2. 双击安装，**不需要管理员权限**，默认装到 `C:\Users\<你>\.AppData\Local\Programs\Ollama`。
3. 装完托盘会出现 Ollama 图标，服务自动监听 `127.0.0.1:11434`。

验证：

```powershell
ollama --version
# 本机输出：ollama version is 0.40.19
```

> 命令行找不到 `ollama` 时，把它加进 PATH：
> `$env:Path = "$env:LOCALAPPDATA\Programs\Ollama;" + $env:Path`

## 2. 下载 Gemma 4（约 25 分钟，看网速）

```powershell
ollama pull gemma4:e2b
```

- 本机实测：3.5 GB 主分片 + 视觉/词表分片，合计约 5 GB，4–6 MB/s 时约 15–25 分钟。
- **常见坑：国内网络会偶发 `max retries exceeded / wsarecv: connection forcibly closed`。**
  不用重装，直接重复执行同一条 `ollama pull gemma4:e2b` 即可断点续传（本机就断过 1 次）。
- 想要更大型号：把 `e2b` 换成 `e4b`（6.6 GB，速度约减半）、`12b`、`26b`、`31b`（需要 ≥16 GB 显存）。

验证：

```powershell
ollama list
# NAME           ID              SIZE     MODIFIED
# gemma4:e2b     xxxx            5.x GB   ...
```

## 3. 跑一次对话，确认模型能思考（1 分钟）

```powershell
ollama run gemma4:e2b "用三句话介绍郑州西亚斯学院，并说明它在哪个城市。"
```

## 4. 运行本地 Agent（约 3–6 分钟，CPU 推理）

```powershell
cd 刘衡慧_C4D_agent-skill
python agent.py --model gemma4:e2b --out sias_map.html --log output_logs/agent_run.json
```

或者直接：

```powershell
.\run.ps1
```

你会看到模型一轮一轮地调工具，像这样：

```
[model] {"turn": 1, "eval_tokens": 120, "tok_s": 8.x, "tool_calls": [{"function": {"name": "geocode_place", ...}}]}
[tool]  {"name": "geocode_place", "result": {"ok": true, "lat": 34.3998, ...}}
[tool]  {"name": "add_landmark", "result": {"ok": true, "total": 1}}
...
[summary] {"model": "gemma4:e2b", "landmarks": 6, "avg_tok_s": ..., "wallclock_s": ...}
```

## 5. 看地图

```powershell
start sias_map.html
```

浏览器里可缩放、可点击圆点看弹窗（中文名 + 英文名 + 介绍 + 坐标 + 类别）。

## 6. 换一个地点 / 换一张地图

改 `agent.py` 里的 `SYSTEM_PROMPT` 和首条 user 消息（比如换成"你所在城市的五个地标"），
同时把 `tools.py` 里的 `BOUNDS` 改成新城市的经纬度范围，其他不用动。

## 7. 常见报错

| 报错 | 原因 | 解决 |
|---|---|---|
| `connection refused 127.0.0.1:11434` | Ollama 服务没启动 | 从开始菜单启动 Ollama，或 `ollama serve` |
| `model "gemma4:e2b" not found` | 没拉完 | 重新 `ollama pull gemma4:e2b` |
| Agent 一直重复同一个工具调用 | 小模型陷入循环 | 已是兜底逻辑：超过 12 轮自动停；可把温度降到 0.1 |
| 地图空白但标题在 | 底图瓦片被墙 | 交互与标记点仍可用；换网络或用离线瓦片 |
| 内存吃满、风扇狂转 | 型号选大了 | 回退到 E2B，关掉浏览器再跑 |

## 8. 复现清单（照这个顺序做就不会卡）

1. 装 Ollama → `ollama --version`
2. `ollama pull gemma4:e2b` → `ollama list`（断线就重跑同一条命令）
3. `ollama run gemma4:e2b "你好"` → 有回复即 Level 1 达成
4. `python agent.py ...` → 看 tool 日志 → 生成 `sias_map.html`
5. 浏览器打开 → 截图/录屏
