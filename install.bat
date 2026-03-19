@echo off
echo ============================================
echo  Almanya Emlak Toplayici - Kurulum
echo ============================================
echo.

REM Python'u bul
where python >nul 2>&1
if %ERRORLEVEL%==0 (
    set PYTHON=python
    goto :install
)

where py >nul 2>&1
if %ERRORLEVEL%==0 (
    set PYTHON=py
    goto :install
)

echo [HATA] Python bulunamadi!
echo Python'u https://python.org adresinden indirip kurun.
echo Kurulum sirasinda "Add Python to PATH" secenegini isaretleyin.
pause
exit /b 1

:install
echo Python bulundu: %PYTHON%
echo Gerekli paketler kuruluyor...
echo.

%PYTHON% -m pip install -r requirements.txt

if %ERRORLEVEL%==0 (
    echo.
    echo ============================================
    echo  Kurulum basarili!
    echo  Calistirmak icin: run.bat veya
    echo  python main.py
    echo ============================================
) else (
    echo.
    echo [HATA] Paket kurulumu basarisiz!
    echo pip guncelleme deneyin: python -m pip install --upgrade pip
)

pause
