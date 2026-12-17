@echo off
rem Inicia el tablero Olist en http://localhost:5000 y abre el navegador.
rem Requiere uv instalado. Cerrar esta ventana detiene el servidor.
setlocal
cd /d "%~dp0"
start "" /b cmd /c "timeout /t 3 /nobreak >nul & explorer http://localhost:5000"
uv run python tablero\iniciar_local.py
endlocal
