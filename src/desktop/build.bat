@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM ============================================================
REM  Novu Builder Desktop build (C++20 / Qt 6.12 / MSVC)
REM ============================================================
REM
REM  build.bat            configure, build (Release), deploy, licence gate, release zip
REM  build.bat nodeploy   configure and build only
REM
REM Output (everything inside src\desktop):
REM   build\                          CMake/Ninja Release build, NovuBuilder.exe
REM   build\temp\                     TEMP and TMP of the whole build
REM   build\deploy\NovuBuilder\       clean deployment (exe, Qt, CRT, licenses\)
REM   build\license-check.txt         licence gate report
REM   dist\release\novubuilder-desktop-<version>-windows.zip  (+ .sha256)
REM
REM The version is version.json's. A release zip of that version is never
REM overwritten: bump version.json for a new release.
REM
REM The toolchain is the Novusion baseline: Qt 6.12.0 msvc2022_64 from a stock
REM Qt Online Installer layout, Qt's own CMake and Ninja, and the MSVC of the
REM newest Visual Studio with the C++ tools (found with vswhere). Set any of
REM these first to use another location:  QT_DIR  VCVARS  CMAKE_BIN  NINJA_BIN
REM PYTHON_CMD names the Python the licence tool runs with (PATH otherwise).
REM
REM This is the only desktop build path. do_build.bat, _rebuild.bat and
REM scripts\build-debug.* / scripts\Package-Pilot.ps1 are older helpers for a
REM Qt Creator Debug tree (Qt 6.10.x); they are not used for a release.

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "BUILD_DIR=%ROOT%\build"
set "DEPLOY_DIR=%BUILD_DIR%\deploy\NovuBuilder"
set "DIST_DIR=%ROOT%\dist\release"

if not defined QT_DIR     set "QT_DIR=C:\Qt\6.12.0\msvc2022_64"
if not defined QT_TOOLS   set "QT_TOOLS=C:\Qt\Tools"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not defined VCVARS if exist "%VSWHERE%" for /f "usebackq delims=" %%I in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VCVARS=%%I\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS     set "VCVARS=vcvars64.bat of a Visual Studio with the C++ tools"
if not defined CMAKE_BIN  set "CMAKE_BIN=%QT_TOOLS%\CMake_64\bin\cmake.exe"
if not defined NINJA_BIN  set "NINJA_BIN=%QT_TOOLS%\Ninja\ninja.exe"
set "WINDEPLOYQT=%QT_DIR%\bin\windeployqt.exe"
if not exist "%BUILD_DIR%" mkdir "%BUILD_DIR%"
set "TEMP=%BUILD_DIR%\temp"
set "TMP=%BUILD_DIR%\temp"
if not exist "%TEMP%" mkdir "%TEMP%"

set "DO_DEPLOY=1"
if /I "%~1"=="nodeploy" set "DO_DEPLOY=0"
if not "%~1"=="" if /I not "%~1"=="nodeploy" (
    echo [error] Unknown command "%~1". Use: build.bat ^| nodeploy
    exit /b 1
)

for %%T in ("%VCVARS%" "%QT_DIR%" "%CMAKE_BIN%" "%NINJA_BIN%") do (
    if not exist "%%~T" (
        echo [error] Not found: %%~T
        exit /b 1
    )
)

REM The licence tool is Python; the Microsoft Store alias is not a Python.
if "%DO_DEPLOY%"=="1" if not defined PYTHON_CMD (
    for /f "delims=" %%P in ('where python.exe 2^>nul') do (
        echo %%P | findstr /I /C:"\Microsoft\WindowsApps\python.exe" >nul
        if errorlevel 1 if not defined PYTHON_CMD set PYTHON_CMD="%%P"
    )
)
if "%DO_DEPLOY%"=="1" if not defined PYTHON_CMD (
    echo [error] Python was not found. Install Python or set PYTHON_CMD; build.bat nodeploy needs none.
    exit /b 1
)

set "VERSION="
for /F "usebackq delims=" %%V in (`powershell -NoProfile -NonInteractive -Command "(Get-Content -Raw '%ROOT%\version.json' | ConvertFrom-Json).version"`) do set "VERSION=%%V"
if not defined VERSION (
    echo [error] No version in %ROOT%\version.json
    exit /b 1
)
set "ZIP=%DIST_DIR%\novubuilder-desktop-!VERSION!-windows.zip"

echo ============================================
echo  Novu Builder Desktop build !VERSION!
echo ============================================
if "%DO_DEPLOY%"=="1" if exist "!ZIP!" (
    echo [error] !ZIP! already exists. Bump version.json for a new release.
    exit /b 1
)

call "%VCVARS%" >nul
if errorlevel 1 (
    echo [error] vcvars64.bat failed.
    exit /b 1
)
echo       MSVC %VCToolsVersion%, Qt %QT_DIR%

echo [1/4] Configuring...
REM A cache made with another Qt, compiler or build type cannot be reused:
REM configure it afresh (CMake replaces CMakeCache.txt and CMakeFiles\ only).
set "FRESH="
set "QT_DIR_FWD=%QT_DIR:\=/%"
if exist "%BUILD_DIR%\CMakeCache.txt" (
    findstr /I /L /C:"%QT_DIR_FWD%/lib/cmake/Qt6" "%BUILD_DIR%\CMakeCache.txt" >nul || set "FRESH=--fresh"
    findstr /I /L /C:"/%VCToolsVersion%/" "%BUILD_DIR%\CMakeCache.txt" >nul || set "FRESH=--fresh"
    findstr /I /L /C:"CMAKE_BUILD_TYPE:STRING=Release" "%BUILD_DIR%\CMakeCache.txt" >nul || set "FRESH=--fresh"
)
if defined FRESH echo       Qt, compiler or build type changed: fresh configure
"%CMAKE_BIN%" %FRESH% -S "%ROOT%" -B "%BUILD_DIR%" -G Ninja ^
    -DCMAKE_MAKE_PROGRAM="%NINJA_BIN%" ^
    -DCMAKE_BUILD_TYPE=Release ^
    -DCMAKE_PREFIX_PATH="%QT_DIR%"
if errorlevel 1 (
    echo [error] Configure failed.
    exit /b 1
)

echo [2/4] Building...
"%CMAKE_BIN%" --build "%BUILD_DIR%" --target NovuBuilder --parallel
if errorlevel 1 (
    echo [error] Build failed.
    exit /b 1
)

if "%DO_DEPLOY%"=="0" (
    echo.
    echo Done. Executable: %BUILD_DIR%\NovuBuilder.exe
    exit /b 0
)

echo [3/4] Deploying to build\deploy\NovuBuilder...
if exist "%DEPLOY_DIR%" rmdir /S /Q "%DEPLOY_DIR%"
mkdir "%DEPLOY_DIR%"
for %%F in (NovuBuilder.exe version.json install.manifest) do (
    copy /Y "%BUILD_DIR%\%%F" "%DEPLOY_DIR%\" >nul
    if errorlevel 1 (
        echo [error] %%F was not produced.
        exit /b 1
    )
)
REM Only what the desktop uses (Widgets + Network, no QTranslator):
REM   imageformats  qjpeg, qwebp, qtiff  (local photos: jpg/png/webp/bmp/tiff;
REM                 server images: JPEG/PNG/WEBP; PNG and BMP are built into QtGui)
REM   tls           qschannelbackend     (https to the server)
REM   platforms     qwindows, styles qmodernwindowsstyle
REM No PDF plugin (and with it no Qt6Pdf), no SVG (no Qt6Svg), no TUIO touch,
REM no network-information plugin (QNetworkAccessManager does not load it),
REM no translations, no run-time shader compiler or software OpenGL.
"%WINDEPLOYQT%" --release --no-translations --no-system-d3d-compiler --no-system-dxc-compiler ^
    --no-opengl-sw --no-compiler-runtime --skip-plugin-types generic,iconengines,networkinformation ^
    --exclude-plugins qpdf,qsvg,qgif,qico,qicns,qtga,qwbmp,qcertonlybackend,qopensslbackend ^
    "%DEPLOY_DIR%\NovuBuilder.exe" >nul
if errorlevel 1 (
    echo [error] windeployqt failed.
    exit /b 1
)
REM The MSVC runtime beside the executable, from the toolset's redist folder.
set "CRT_DIR="
if defined VCToolsRedistDir for /d %%D in ("%VCToolsRedistDir%x64\Microsoft.VC14*.CRT") do if exist "%%~D\msvcp140.dll" set "CRT_DIR=%%~D"
if not defined CRT_DIR (
    echo [error] No Microsoft.VC14x.CRT folder under "%VCToolsRedistDir%x64".
    exit /b 1
)
echo       CRT source: !CRT_DIR!
for %%F in (msvcp140.dll msvcp140_1.dll msvcp140_2.dll vcruntime140.dll vcruntime140_1.dll) do (
    if not exist "!CRT_DIR!\%%F" (
        echo [error] CRT file missing: !CRT_DIR!\%%F
        exit /b 1
    )
    copy /Y "!CRT_DIR!\%%F" "%DEPLOY_DIR%\" >nul
    if errorlevel 1 (
        echo [error] Copying %%F failed.
        exit /b 1
    )
)

REM The licence package (licenses\) from the files actually deployed, and the
REM licence gate: it stops the build on a GPL-only Qt file or an unaccounted file.
%PYTHON_CMD% "%ROOT%\tools\licensing\make_licenses.py" --deploy-dir "%DEPLOY_DIR%" --app NovuBuilder ^
    --version "!VERSION!" --registry "%ROOT%\tools\licensing\registry.json" --qt-dir "%QT_DIR%" ^
    --gate fail --report "%BUILD_DIR%\license-check.txt"
if errorlevel 1 (
    echo [error] Licence check failed, see %BUILD_DIR%\license-check.txt
    exit /b 1
)

echo [4/4] Packaging the full release...
if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"
powershell -NoProfile -NonInteractive -Command "Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::CreateFromDirectory('%DEPLOY_DIR%', '!ZIP!', [IO.Compression.CompressionLevel]::Optimal, $false); $h = (Get-FileHash '!ZIP!' -Algorithm SHA256).Hash.ToLower(); Set-Content -Encoding ascii -NoNewline -Path ('!ZIP!' + '.sha256') -Value ($h + '  ' + [IO.Path]::GetFileName('!ZIP!'))"
if errorlevel 1 (
    echo [error] Packaging failed.
    if exist "!ZIP!" del /Q "!ZIP!"
    exit /b 1
)

echo.
echo ============================================
echo  Done. Release: !ZIP!
echo        Run:     %DEPLOY_DIR%\NovuBuilder.exe
echo ============================================
endlocal
exit /b 0
