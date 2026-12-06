@echo off
echo Instalando as bibliotecas necessarias...
pip install pywebview pillow pyinstaller
echo.
set ICONE=
if exist icon.ico set ICONE=--icon icon.ico
echo Gerando o programa Tia Lu...
pyinstaller --onefile --windowed --name "Tia Lu" --add-data "tia_lu.html;." %ICONE% tia_lu.py
echo.
echo Pronto! O programa esta na pasta "dist".
pause
