@echo off
cd /d "D:\code\PA_Agent\PA_Agent-main"
.venv\Scripts\python.exe -m pa_agent.web.main > logs\webui.log 2>&1
