# 刘衡慧 · C4D 拿来说明（用了什么、参考了什么）

## 一、软件与工具

| 工具 | 版本 | 用途 | 授权/来源 |
|---|---|---|---|
| Ollama | 0.40.19 | 本地推理服务，提供 `127.0.0.1:11434` 的 `/api/chat`（支持 tools 字段） | MIT，ollama.com |
| Gemma 4 E2B | `gemma4:e2b`（4-bit 量化，约 5 GB） | 本地模型本体 | Apache 2.0，Google DeepMind，经 Ollama 分发 |
| Python | 3.15.0 | Agent 脚本运行环境 | PSF |
| Leaflet.js | 1.9.4（CDN） | 前端交互地图渲染 | BSD-2，unpkg |
| OpenStreetMap 瓦片 | — | 地图底图 | ODbL |
| Windows 11 / PowerShell 7.6.4 | — | 运行环境与截图 | — |

**第三方 Python 包：零。** `agent.py` / `tools.py` / `render.py` 只用标准库
（`urllib`、`json`、`subprocess`、`platform`、`unicodedata`），别人复现不需要 `pip install`。

## 二、代码分工

| 文件 | 行数级 | 说明 |
|---|---|---|
| `agent.py` | ~200 | Agent 主循环：拼消息、发请求、解析 `tool_calls`、执行工具、回灌结果、记录 tok/s、收尾渲染 |
| `tools.py` | ~180 | 工具实现 + 设备信息采集 + 坐标边界校验 + `LandmarkStore` 记忆 |
| `render.py` | ~100 | Leaflet 模板，只做渲染，不含任何地点内容 |

## 三、参考的资料

1. `C4D` 挑战说明与 `C4D 补充说明.pdf`（本次挑战的任务书与评分 rubric）—— 决定了
   交付物清单和「截图必须含模型名 + 设备 + tok/s」的硬要求。
2. Ollama 官方文档 `/api/chat` 接口（tools 字段、`eval_count`/`eval_duration` 字段）
   —— tok/s 就是用这两项算的：`eval_count / (eval_duration / 1e9)`。
3. Ollama Library `gemma4` 页面（https://ollama.com/library/gemma4）—— 确认 E2B/E4B/12B/26B/31B
   各档体积与内存要求，用来做本机的型号选型。
4. 一篇第三方 Gemma 4 + Ollama 指南提到：**Ollama 对 Gemma 4 默认上下文只有 4K**，
   必须显式覆盖 `num_ctx` —— 这条直接影响了 `agent.py` 的默认参数（8192）。
5. Leaflet 官方 quick-start（circleMarker + bindPopup + fitBounds 的写法）。

## 四、AI 使用声明

- 本项目的代码由 AI 助手（豆包桌面端，办公任务 / 本地电脑模式）协助编写与调试，
  **模型推理部分（Gemma 4）完全跑在本机 Ollama 上，未调用任何云端大模型 API**。
- 过程记录见 `刘衡慧_C4D_AI日志.md`（多轮迭代、报错、修正），复盘见 `刘衡慧_C4D_AAR.md`。
- 地图上的 6 个标记点由本地模型输出了名称/描述/坐标，工具层只做了范围校验与去重，
  没有手写任何地点内容。

## 五、没做什么（诚实说明）

- 没做 uncensored 模型对比：本机内存只够跑 E2B，再加载一份变体会直接 OOM，不划算。
- 没做多设备对比：本次只有一台笔记本可用。
- 公众号文章由本地素材写成（见 `刘衡慧_C4D_公众号文章.html`），发布链接需本人在
  公众号后台确认后填入 `刘衡慧_C4D_公众号链接.txt`。
