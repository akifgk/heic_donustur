@echo off
cd /d "%~dp0"
rem Tek dosyalik exe uretir: dist\HEIC-Donustur.exe
python -m pip install -q pillow pillow-heif tkinterdnd2 pyinstaller || goto hata
python -m PyInstaller --noconfirm --onefile --windowed --name HEIC-Donustur --collect-all pillow_heif --collect-all tkinterdnd2 arayuz.py || goto hata
echo.
echo Bitti: dist\HEIC-Donustur.exe
pause
exit /b 0

:hata
echo.
echo HATA: derleme basarisiz, yukaridaki mesaja bak.
pause
exit /b 1
