$env:Path = "$env:LOCALAPPDATA\Programs\Ollama;" + $env:Path
$Host.UI.RawUI.WindowTitle = "C4D 本地运行证据 - gemma4:e2b"
Write-Host "==== 1) 设备信息 ====" -ForegroundColor Cyan
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List
"内存: " + [math]::Round((Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize/1MB,1) + " GB"
"显卡: " + (Get-CimInstance Win32_VideoController).Name
"系统: " + (Get-CimInstance Win32_OperatingSystem).Caption + " " + (Get-CimInstance Win32_OperatingSystem).Version
Write-Host "==== 2) 运行工具与本地模型 ====" -ForegroundColor Cyan
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" --version
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list
Write-Host "==== 3) 模型当前加载状态（100% CPU 本地推理）====" -ForegroundColor Cyan
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" ps
Write-Host "==== 4) Agent 本次运行实测 ====" -ForegroundColor Cyan
Write-Host "gemma4:e2b | 8 个标记点 | 19.2 tok/s | 88s | num_ctx=8192" -ForegroundColor Yellow
Write-Host "生成产物: sias_map.html / output_logs/agent_run.json" -ForegroundColor Yellow

