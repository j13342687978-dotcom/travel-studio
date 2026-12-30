@echo off
setlocal
pushd "%~dp0.agents\kit" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  uv venv --python 3.12 .venv || exit /b 1
)
if not exist ".venv\personal-ready" (
  uv pip install --python .venv\Scripts\python.exe "numpy>=2,<3" "pillow>=11,<13" "playwright>=1.55,<2" || exit /b 1
  type nul > .venv\personal-ready
)
.venv\Scripts\python.exe -X utf8 -m travelkit %*
set "code=%errorlevel%"
popd
exit /b %code%
