"""
agent.py —— 本地 Gemma 4 驱动的 Agent 主循环（function calling + 多步推理 + 短期记忆）

流程：
    用户指令 → 本地模型（Ollama /api/chat + tools）
             → 模型发起 tool_calls（geocode_place / add_landmark / list_landmarks）
             → 本脚本执行工具，把结果回灌给模型
             → 模型继续推理、修正错误坐标、补足标记点
             → finalize_map 收尾
             → render.py 渲染 Leaflet 交互地图

全程只访问 http://127.0.0.1:11434，没有任何云端 API 调用。
"""

import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error

import tools
import render

OLLAMA_URL = "http://127.0.0.1:11434"

SYSTEM_PROMPT = """你是一个地理信息助手，运行在用户本机，通过工具调用来绘制地图。

你**自己就是地点知识的来源**：用户不会给你地点清单，你必须依据自己对郑州西亚斯学院
（SIAS University，河南省新郑市）的了解，自主决定放哪些地点、自己估计坐标。
禁止向用户索取信息，禁止以「请提供地点」为由停下。

任务规则：
1. 必须只通过工具（geocode_place、add_landmark、list_landmarks、finalize_map）来完成任务。
2. 目标是郑州西亚斯学院及其周边，至少提交 6 个不同的标记点。
3. 每个标记点都需要：英文名 name、中文名 name_zh、lat、lng、category、description。
   描述要具体，写这个地点对学生的意义。
4. 坐标依据校园中心 (34.3998, 113.7400) 估算，只要落在这个范围即可：
   纬度 34.30–34.55，经度 113.60–113.90。
5. 收齐标记点后调用 finalize_map 结束，不要自己编造 HTML。
6. 一次只提交一个地点，提交完马上提交下一个，不要重复，不要原地打转。"""


def call_ollama(model, messages, tools_schema, num_ctx=8192, temperature=0.25, num_predict=420):
    payload = {
        "model": model,
        "messages": messages,
        "tools": tools_schema,
        "stream": False,
        "think": False,          # 关闭思考块，工具调用只输出结构化参数，速度提升明显
        "options": {"temperature": temperature, "num_ctx": num_ctx,
                    "num_predict": num_predict, "repeat_penalty": 1.25, "repeat_last_n": 256},
    }
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_agent(model, out_html, log_path, max_turns=12, num_ctx=8192, verbose=True):
    store = tools.LandmarkStore()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content":
         "请为我生成一张「郑州西亚斯学院周边」的交互式地图，"
         "至少 6 个有代表性的标记点，每个点要有中文名、英文名、坐标和一句介绍。"},
    ]
    transcript = []
    total_eval_tokens = 0
    total_eval_ns = 0

    def log(kind, payload):
        transcript.append({"t": round(time.time() - t0, 2), "kind": kind, "payload": payload})
        if verbose:
            print(f"[{kind}] {json.dumps(payload, ensure_ascii=False)[:300]}", flush=True)

    t0 = time.time()
    title, subtitle, finished = "郑州西亚斯学院周边地图", "", False
    call_history = []          # 已执行过的 (工具名, 参数签名)，用于拦截重复调用
    submit_nudges = 0          # 已发出的「去提交标记点」提醒次数
    prev_count, stall, stall_nudges = 0, 0, 0

    for turn in range(1, max_turns + 1):
        t = time.time()
        resp = call_ollama(model, messages, tools.TOOL_SCHEMAS, num_ctx=num_ctx)
        msg = resp.get("message", {})
        ec, ed = resp.get("eval_count", 0), resp.get("eval_duration", 0)
        total_eval_tokens += ec
        total_eval_ns += ed
        tps = (ec / (ed / 1e9)) if ed else 0.0
        log("model", {"turn": turn, "latency_s": round(time.time() - t, 2),
                      "eval_tokens": ec, "tok_s": round(tps, 1),
                      "content": msg.get("content", ""),
                      "tool_calls": msg.get("tool_calls", [])})

        if msg.get("content"):
            messages.append({"role": "assistant", "content": msg.get("content")})

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            # 模型没调工具：提醒它按规则办事（真实 Agent 的兜底逻辑）
            messages.append({"role": "user", "content":
                             "请继续：如果标记点不足 6 个，请用 add_landmark 补充；"
                             "够了就调用 finalize_map。"})
            if turn >= max_turns:
                break
            continue

        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}

            # 重复调用拦截：同一工具 + 同一参数第二次出现时，不再执行，直接回灌纠错信号。
            # 小模型（E2B）容易在原地打转地反复 geocode，这一步把它推向 add_landmark。
            sig = (name, json.dumps(args, ensure_ascii=False, sort_keys=True))
            if name in ("geocode_place", "list_landmarks") and sig in call_history:
                result = {"ok": False,
                          "reason": f"{name} 的这个参数已经调用过了，重复查询不会得到新信息。"
                                    "请立即改用 add_landmark 提交标记点（坐标用你已查到的值）。",
                          "already_called": True}
                log("tool", {"name": name, "args": args, "result": result, "intercepted": True})
                messages.append({"role": "tool", "name": name,
                                 "content": json.dumps(result, ensure_ascii=False)})
                continue
            if name == "add_landmark" and sig in call_history:
                result = {"ok": False, "loop_detected": True,
                          "reason": "你已经提交过完全相同的地点，已跳过。请换一个不同的地点。",
                          "next_action": "换一个尚未收录的地点（如图书馆、体育馆、学生活动中心、"
                                         "校园餐厅、宿舍区、校门广场、周边公园），坐标可在此基础上微调",
                          "collected": [it["name_zh"] for it in store.items]}
                log("tool", {"name": name, "args": args, "result": result, "intercepted": True})
                messages.append({"role": "tool", "name": name,
                                 "content": json.dumps(result, ensure_ascii=False)})
                continue
            call_history.append(sig)

            if name == "geocode_place":
                result = tools.geocode_place(args.get("query", ""))
            elif name == "add_landmark":
                result = store.add(**{k: args.get(k) for k in tools.LandmarkStore.REQUIRED_FIELDS})
            elif name == "list_landmarks":
                result = store.listing()
            elif name == "finalize_map":
                title = args.get("title") or title
                subtitle = args.get("subtitle") or subtitle
                finished = True
                result = {"ok": True, "title": title, "count": len(store.items)}
            else:
                result = {"ok": False, "reason": f"未知工具 {name}"}

            log("tool", {"name": name, "args": args, "result": result})
            messages.append({"role": "tool", "name": name,
                             "content": json.dumps(result, ensure_ascii=False)})

        if not finished and len(store.items) == 0 and submit_nudges < 3:
            submit_nudges += 1
            messages.append({"role": "user", "content":
                             "坐标已经确认了。请现在直接调用 add_landmark 提交第 1 个标记点，"
                             "不要再调用 geocode_place；之后继续提交，直到满 6 个再 finalize_map。"})
            log("nudge", {"count": submit_nudges})

        # 进度停滞保护：连续两轮没有新增标记点，就明确指出「缺第 N 个」，把模型拉出死循环
        if not finished:
            if len(store.items) <= prev_count:
                stall += 1
            else:
                stall = 0
            prev_count = len(store.items)
            if stall >= 2 and stall_nudges < 6:
                stall_nudges += 1
                stall = 0
                have = "、".join(it["name_zh"] for it in store.items) or "（暂无）"
                idx = len(store.items) + 1
                # 关键：小模型会把「重复的调用历史」当成模式去模仿，越纠正越死循环。
                # 这里直接把上下文重置成一个干净的状态摘要，让它从零开始提交下一个地点。
                messages = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content":
                     f"已经收录的标记点：{have}。\n"
                     f"现在请调用 add_landmark 提交第 {idx} 个**全新的**地点：由你自己判断该写哪个，"
                     f"不需要问我。给出中文名、英文名、你估算的坐标、类别和一句介绍。"},
                ]
                call_history = []
                log("reset_context", {"stall_nudges": stall_nudges, "have": have})

        if finished:
            break

    elapsed = round(time.time() - t0, 2)
    avg_tps = round(total_eval_tokens / (total_eval_ns / 1e9), 1) if total_eval_ns else 0.0

    if len(store.items) < 5:
        print(f"!! 只收集到 {len(store.items)} 个标记点，未达到 5 个")
        return None

    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    render.render_leaflet(out_html, title, subtitle, store.items, ts=ts)

    report = {
        "model": model,
        "device": tools.get_device_info(),
        "landmarks": len(store.items),
        "turns_used": turn,
        "wallclock_s": elapsed,
        "total_eval_tokens": total_eval_tokens,
        "avg_tok_s": avg_tps,
        "num_ctx": num_ctx,
        "map_html": out_html,
        "started_at": ts,
    }
    log("summary", report)
    if log_path:
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump({"meta": report, "transcript": transcript}, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("MODEL", "gemma4:e2b"))
    ap.add_argument("--out", default="sias_map.html")
    ap.add_argument("--log", default="output_logs/agent_run.json")
    ap.add_argument("--max-turns", type=int, default=12)
    ap.add_argument("--num-ctx", type=int, default=8192)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.log) or ".", exist_ok=True)
    run_agent(a.model, a.out, a.log, a.max_turns, a.num_ctx)


if __name__ == "__main__":
    main()

