@echo off
chcp 65001 >nul
echo [1/3] تثبيت PyInstaller...
py -m pip install --upgrade pyinstaller || goto :err
echo [2/3] بناء OmniSearch.exe ...
py -m PyInstaller --onefile --name OmniSearch --add-data "omnisearch.html;." app.py || goto :err
echo [3/3] تم. الملف: dist\OmniSearch.exe
echo ضعه في مجلد وحده؛ فهرس البحث يُحفظ بجانبه.
pause & exit /b 0
:err
echo فشل البناء. تأكد من تثبيت Python 3 (py -V) ثم أعد المحاولة.
pause & exit /b 1
