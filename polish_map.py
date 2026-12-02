"""
polish_map.py —— Agent 的第二阶段：让本地模型审阅自己的产出，去重并改写介绍。

第一阶段（agent.py）证明了 function calling 能跑通，但 E2B 这类小模型会产出
「主校区 / 主校区建筑群 / 主校区大楼」这种同义重复。这一阶段把已有列表回灌给同一个
本地模型，要求它输出 8 个互不相同、类别分散的地点；脚本仍然做同样的字段/坐标/近似重名校验。
"""

import json
import os
import re
import sys

import agent as agent_mod
import tools
import render

PROMPT = """下面是我已经收集的标记点，其中存在同义重复（例如「主校区」「主校区建筑群」其实是同一个地方）。

{current}

请重新给出 8 个**互不相同**的郑州西亚斯学院及周边地点，要求：
1. 类别尽量分散：campus / food / culture / transport / scenery 至少覆盖 4 类；
2. 不要出现名字里带同一个核心词的重复项（不要再来一串「主校区…」「图书馆…」）；
3. 每个地点给一句 20-40 字的介绍，写清楚它对学生的具体用途，不要套话；
4. 坐标围绕 (34.3998, 113.7400) 附近，纬度 34.30-34.55，经度 113.60-113.90。

只输出 JSON 数组，不要解释，不要代码块：
[{{"name":"...","name_zh":"...","lat":34.xx,"lng":113.xx,"category":"...","description":"..."}}]"""


def extract_json(text):
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        return None


def similar(a, b):
    a, b = a.strip(), b.strip()
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return short in long_ if len(short) >= 3 else False


def main(src_map_root):
    d = json.load(open(os.path.join(src_map_root, "output_logs", "agent_run.json"), encoding="utf-8"))
    items = [t["payload"]["result"]["added"] for t in d["transcript"]
             if t["kind"] == "tool" and t["payload"]["result"].get("added")]
    current = "\n".join(f"- {it['name_zh']} ({it['category']}) {it['description']}" for it in items)

    messages = [
        {"role": "system", "content": "你是严谨的地理信息编辑，只输出 JSON 数组。"},
        {"role": "user", "content": PROMPT.format(current=current)},
    ]
    resp = agent_mod.call_ollama("gemma4:e2b", messages, [], num_ctx=6144, temperature=0.35, num_predict=1600)
    msg = resp.get("message", {})
    raw = msg.get("content", "")
    print("模型输出前 300 字：", raw[:300].replace("\n", " "))

    data = extract_json(raw)
    if not data:
        print("!! 模型没有给出合法 JSON")
        sys.exit(1)

    store = tools.LandmarkStore()
    for cand in data:
        if not isinstance(cand, dict):
            continue
        if any(similar(cand.get("name_zh", ""), it["name_zh"]) for it in store.items):
            print("跳过近似重复：", cand.get("name_zh"))
            continue
        res = store.add(**{k: cand.get(k) for k in tools.LandmarkStore.REQUIRED_FIELDS})
        print(("加入 " if res.get("ok") else "拒绝 ") + str(cand.get("name_zh")), res.get("reason", ""))

    if len(store.items) < 5:
        print("!! 有效地点不足 5 个：", len(store.items))
        sys.exit(1)

    out = os.path.join(src_map_root, "sias_map.html")
    render.render_leaflet(out, "郑州西亚斯学院周边地图",
                          "本地 Gemma 4 · function calling + 自我审阅去重", store.items,
                          ts=__import__("time").strftime("%Y-%m-%d %H:%M:%S"))
    log = {"model": "gemma4:e2b", "stage": "polish", "landmarks": len(store.items),
           "items": store.items,
           "eval_tokens": resp.get("eval_count"), "tok_s": round(resp.get("eval_count", 0) / (resp.get("eval_duration", 1) / 1e9), 1),
           "raw_output": raw}
    with open(os.path.join(src_map_root, "output_logs", "polish_run.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print(json.dumps({"landmarks": len(store.items), "tok_s": log["tok_s"]}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")

