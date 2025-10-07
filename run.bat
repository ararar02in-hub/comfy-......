@echo off
REM Navigate to your workflows folder
cd /d "C:\AI\ComfyUI\workflows"

REM Run the first script and wait for it to finish
python llm_calling_4.py

REM After completion, run the second script
python testing_4.py

pause
