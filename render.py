"""
render.py —— 把本地模型生成的标记点 JSON 渲染成 Leaflet 交互式地图。

只负责「呈现」，不生成任何地点内容：所有 name / description / 坐标 都来自模型输出。
"""

import json
import html

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<style>
  html, body {{ margin: 0; padding: 0; height: 100%; font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }}
  #map {{ height: 78vh; width: 100%; }}
  header {{
    background: linear-gradient(90deg, #10233f, #1d4d7a);
    color: #fff; padding: 14px 20px;
  }}
  header h1 {{ margin: 0; font-size: 19px; letter-spacing: .5px; }}
  header p {{ margin: 6px 0 0; font-size: 12.5px; opacity: .85; }}
  footer {{ padding: 8px 20px; font-size: 12px; color: #555; }}
  .badge {{ display: inline-block; margin-left: 10px; padding: 2px 8px; border-radius: 10px;
           background: rgba(255,255,255,.16); font-size: 11px; }}
</style>
</head>
<body>
<header>
  <h1>{title}<span class="badge">本地 Gemma 4 生成</span></h1>
  <p>{subtitle}</p>
</header>
<div id="map"></div>
<footer>数据由本地 Gemma 4 通过 function calling 生成 · 共 {count} 个标记点 ·
离线推理，未调用任何云端 API · 生成时间 {ts}</footer>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
  const DATA = {data};
  const COLORS = {{campus:"#2f6f4e", food:"#b4531f", culture:"#7a3c8f",
                   transport:"#1f5fa8", scenery:"#3d8b7a"}};
  const map = L.map('map', {{zoomControl: true}}).setView([{center_lat}, {center_lng}], 15);
  // 高德底图（国内网络可直接访问；坐标系为 GCJ-02，需把模型给出的 WGS-84 坐标转换一次）
  L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}', {{
    subdomains: '1234', maxZoom: 18,
    attribution: '&copy; 高德地图 · 本地 Gemma 4 生成数据'
  }}).addTo(map);

  // WGS-84 → GCJ-02（国测局加密坐标），保证标记点与高德底图对齐
  function gcj(lat, lng) {{
    const a = 6378245.0, ee = 0.00669342162296594323, PI = Math.PI;
    function tx(x, y) {{
      let r = -100.0 + 2.0*x + 3.0*y + 0.2*y*y + 0.1*x*y + 0.2*Math.sqrt(Math.abs(x));
      r += (20.0*Math.sin(6.0*x*PI) + 20.0*Math.sin(2.0*x*PI)) * 2.0/3.0;
      r += (20.0*Math.sin(y*PI) + 40.0*Math.sin(y/3.0*PI)) * 2.0/3.0;
      r += (160.0*Math.sin(y/12.0*PI) + 320*Math.sin(y*PI/30.0)) * 2.0/3.0;
      return r;
    }}
    function ty(x, y) {{
      let r = 300.0 + x + 2.0*y + 0.1*x*x + 0.1*x*y + 0.1*Math.sqrt(Math.abs(x));
      r += (20.0*Math.sin(6.0*x*PI) + 20.0*Math.sin(2.0*x*PI)) * 2.0/3.0;
      r += (20.0*Math.sin(x*PI) + 40.0*Math.sin(x/3.0*PI)) * 2.0/3.0;
      r += (150.0*Math.sin(x/12.0*PI) + 300.0*Math.sin(x/30.0*PI)) * 2.0/3.0;
      return r;
    }}
    let dLat = tx(lng - 105.0, lat - 35.0), dLng = ty(lng - 105.0, lat - 35.0);
    const radLat = lat / 180.0 * PI;
    let magic = Math.sin(radLat); magic = 1 - ee*magic*magic;
    const sqrtMagic = Math.sqrt(magic);
    dLat = (dLat * 180.0) / ((a * (1 - ee)) / (magic * sqrtMagic) * PI);
    dLng = (dLng * 180.0) / (a / sqrtMagic * Math.cos(radLat) * PI);
    return [lat + dLat, lng + dLng];
  }}

  const circles = [];
  DATA.forEach((p, i) => {{
    const [plat, plng] = gcj(p.lat, p.lng);   // 用转换后的坐标画点
    p.gcj_lat = plat; p.gcj_lng = plng;
    const color = COLORS[p.category] || "#1f5fa8";
    const marker = L.circleMarker([plat, plng], {{
      radius: 9, color: color, weight: 2, fillColor: color, fillOpacity: 0.88
    }}).addTo(map);
    marker.bindPopup(
      '<b>' + p.name_zh + '</b><br/><span style="color:#666;font-size:12px">' + p.name + '</span>' +
      '<p style="margin:6px 0 0;font-size:12.5px">' + p.description + '</p>' +
      '<p style="margin:6px 0 0;color:#888;font-size:11px">' + p.lat + ', ' + p.lng +
      ' · ' + p.category + '</p>'
    );
    marker.bindTooltip(p.name_zh, {{direction: 'top'}});
    circles.push(marker);
  }});

  // 编号标签，便于课堂上指认（配合教学说明里的清单，看到地图即可逐点核对）
  DATA.forEach((p, i) => {{
    L.marker([p.gcj_lat, p.gcj_lng], {{opacity: 0}}).addTo(map).bindTooltip('#' + (i + 1));
  }});

  if (circles.length) {{
    map.fitBounds(L.featureGroup(circles).getBounds().pad(0.18), {{maxZoom: 13}});
  }}
</script>
</body>
</html>
"""


def render_leaflet(path, title, subtitle, landmarks, center=(34.3998, 113.7400), ts=""):
    data = json.dumps(landmarks, ensure_ascii=False)
    page = TEMPLATE.format(
        title=html.escape(title),
        subtitle=html.escape(subtitle or "由本地大模型通过函数调用生成的校园周边地图"),
        count=len(landmarks),
        ts=html.escape(ts),
        data=data,
        center_lat=center[0],
        center_lng=center[1],
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path
