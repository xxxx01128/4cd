"""
tools.py —— 本地 Agent 可调用的工具集合（全部离线可用，零第三方依赖）

设计原则：
1. 工具只做「验证 / 补全 / 记忆」，不负责创作内容。地点名称、描述、坐标均由
   本地 Gemma 4 模型在 function calling 中给出，工具负责把关，避免硬编码地图数据。
2. 每个工具都返回人类/模型可读的 JSON，便于模型根据错误信息自我修正。
"""

import platform
import subprocess
import unicodedata
import json

# ----------------------------------------------------------------------------
# 设备信息（用于截图与验证报告，不含任何模型数据）
# ----------------------------------------------------------------------------

def _wmic(query):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", query],
                             capture_output=True, text=True, timeout=15).stdout
        return " ".join(out.split())
    except Exception:
        return ""

def get_device_info():
    cpu = _wmic("(Get-CimInstance Win32_Processor).Name")
    cores = _wmic("(Get-CimInstance Win32_Processor).NumberOfCores")
    threads = _wmic("(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors")
    ram_kb = _wmic("(Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize")
    gpu = _wmic("(Get-CimInstance Win32_VideoController).Name")
    os_name = platform.platform()
    ram_gb = round(int(ram_kb) / 1024 / 1024, 1) if ram_kb.strip().isdigit() else None
    return {
        "cpu": cpu,
        "cores": cores,
        "logical_cores": threads,
        "gpu": gpu,
        "ram_gb": ram_gb,
        "os": os_name,
        "python": platform.python_version(),
        "gpu_vram_note": "集成显卡，无独立显存；推理完全走 CPU",
    }


# ----------------------------------------------------------------------------
# 地点名参考索引（仅用于 geocode 工具给出「可选坐标候选」，不是地图数据来源）
# 坐标来自 OpenStreetMap 对郑州西亚斯学院周边的粗略定位，允许 ±300m 误差。
# ----------------------------------------------------------------------------

REFERENCE_GAZETTEER = {
    "西亚斯": (34.3998, 113.7400),
    "sias": (34.3998, 113.7400),
    "图书馆": (34.4006, 113.7409),
    "行政楼": (34.3988, 113.7389),
    "体育场": (34.3948, 113.7445),
    "游泳馆": (34.3962, 113.7451),
    "学生活动中心": (34.3991, 113.7428),
    "城堡餐厅": (34.4004, 113.7395),
    "新郑": (34.3950, 113.7400),
    "黄帝故里": (34.3822, 113.7317),
    "新郑机场": (34.5197, 113.8408),
    "龙湖": (34.4290, 113.7190),
}

# 允许的地图范围（新郑市与西亚斯周边），用于经纬度合理性校验
BOUNDS = {"lat_min": 34.30, "lat_max": 34.55, "lng_min": 113.60, "lng_max": 113.90}


def _normalize(text):
    return unicodedata.normalize("NFKC", str(text)).strip().lower()


def geocode_place(query):
    """给出地点坐标候选（本地参考索引）。"""
    q = _normalize(query)
    best, best_score = None, 0
    for key, coord in REFERENCE_GAZETTEER.items():
        if key in q or q in key:
            score = len(key)
            if score > best_score:
                best, best_score = coord, score
    if best:
        return {"ok": True, "query": query, "lat": best[0], "lng": best[1],
                "accuracy": "约 ±300m",
                "hint": "坐标来自本地参考索引，模型可在此基础上微调"}
    return {"ok": False, "query": query,
            "hint": "本地索引无此地点，请模型依据地理常识估计坐标，并保持在允许范围内"}


def check_coordinates(lat, lng):
    """校验坐标是否落在西亚斯周边合理范围内，返回误差说明。"""
    try:
        lat, lng = float(lat), float(lng)
    except Exception:
        return {"ok": False, "reason": "经纬度不是数字"}
    if not (BOUNDS["lat_min"] <= lat <= BOUNDS["lat_max"]):
        return {"ok": False, "reason": f"纬度 {lat} 超出允许范围 "
                f"[{BOUNDS['lat_min']}, {BOUNDS['lat_max']}]，请修正"}
    if not (BOUNDS["lng_min"] <= lng <= BOUNDS["lng_max"]):
        return {"ok": False, "reason": f"经度 {lng} 超出允许范围 "
                f"[{BOUNDS['lng_min']}, {BOUNDS['lng_max']}]，请修正"}
    return {"ok": True}


class LandmarkStore:
    """Agent 的短期记忆：收集模型提交的标记点，支持去重与数量统计。"""

    REQUIRED_FIELDS = ("name", "name_zh", "lat", "lng", "category", "description")

    def __init__(self):
        self.items = []

    def add(self, **kwargs):
        missing = [f for f in self.REQUIRED_FIELDS if not kwargs.get(f)]
        if missing:
            return {"ok": False, "reason": f"缺少字段: {', '.join(missing)}，请补齐后重新提交"}
        coord = check_coordinates(kwargs["lat"], kwargs["lng"])
        if not coord["ok"]:
            return {"ok": False, "reason": coord["reason"]}
        name_zh = str(kwargs["name_zh"]).strip()
        for it in self.items:
            if _normalize(it["name_zh"]) == _normalize(name_zh):
                return {"ok": False,
                        "reason": f"「{name_zh}」已存在，不能重复提交",
                        "next_action": ("请提交一个尚未收录的不同地点，例如图书馆、体育馆、"
                                        "学生活动中心、校园餐厅、宿舍区、校门广场、周边公园，"
                                        "每个地点都要有自己的坐标和介绍")}
        item = {k: kwargs[k] for k in self.REQUIRED_FIELDS}
        item["lat"] = round(float(item["lat"]), 5)
        item["lng"] = round(float(item["lng"]), 5)
        self.items.append(item)
        return {"ok": True, "added": item, "total": len(self.items)}

    def listing(self):
        return {"count": len(self.items), "items": self.items,
                "note": "已有标记点数量达到 5 个以上即可 finalize_map"}


# ----------------------------------------------------------------------------
# 工具 schema（传给 Ollama 的 tools 字段，标准 OpenAI function calling 格式）
# ----------------------------------------------------------------------------

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "geocode_place",
            "description": "查询某个地点在西亚斯学院周边的参考经纬度。需要坐标时先调用它。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "地点名称，例如 图书馆、黄帝故里"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_landmark",
            "description": ("向地图添加一个标记点。坐标必须在西亚斯周边范围内，"
                            "名称与描述要具体、有信息量。"),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "英文名称"},
                    "name_zh": {"type": "string", "description": "中文名称"},
                    "lat": {"type": "number", "description": "纬度，如 34.3998"},
                    "lng": {"type": "number", "description": "经度，如 113.7400"},
                    "category": {"type": "string",
                                 "description": "类别：campus / food / culture / transport / scenery"},
                    "description": {"type": "string", "description": "一到两句话的地点介绍"},
                },
                "required": ["name", "name_zh", "lat", "lng", "category", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_landmarks",
            "description": "查看目前已收集的标记点数量与内容，用于检查是否够 5 个。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finalize_map",
            "description": "标记点收集完成后调用，结束任务并给出地图标题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "地图标题（中文）"},
                    "subtitle": {"type": "string", "description": "副标题（中文，一句说明）"},
                },
                "required": ["title"],
            },
        },
    },
]


if __name__ == "__main__":
    print(json.dumps(get_device_info(), ensure_ascii=False, indent=2))
