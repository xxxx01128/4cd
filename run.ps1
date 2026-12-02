# run.ps1 —— 一键运行本地 Gemma 4 Agent，生成西亚斯周边交互地图
$ErrorActionPreference = "Stop"
$env:Path = "$env:LOCALAPPDATA\Programs\Ollama;" + $env:Path

Write-Host "== 1. 检查本地模型 ==" -ForegroundColor Cyan
ollama list

Write-Host "== 2. 运行 Agent（本地 function calling）==" -ForegroundColor Cyan
python agent.py --model gemma4:e2b --out sias_map.html --log output_logs/agent_run.json

Write-Host "== 3. 打开地图 ==" -ForegroundColor Cyan
Start-Process (Resolve-Path sias_map.html).Path
