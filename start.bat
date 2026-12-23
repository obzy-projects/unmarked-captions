@echo off
setlocal
cd /d "%~dp0"
title Unmarked - captions without the tax

echo ============================================
echo  Unmarked - captions without the tax
echo  No credits. No watermark. Runs on your PC.
echo ============================================
echo.

rem --- Find Python ---
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
  python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo [X] Python was not found.
  echo     Install Python 3.9 or newer from https://www.python.org/downloads/
  echo     IMPORTANT: tick "Add python.exe to PATH" in the installer.
  echo     Then double-click start.bat again.
  pause
  exit /b 1
)
for /f "tokens=*" %%v in ('%PY% --version 2^>^&1') do echo [OK] %%v

rem --- Check ffmpeg ---
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [X] ffmpeg was not found - Unmarked needs it to export video.
  echo     Easiest install: open a terminal and run:
  echo         winget install Gyan.FFmpeg
  echo     Then CLOSE this window and double-click start.bat again.
  echo     ^(Or download from https://ffmpeg.org/download.html and add it to PATH.^)
  pause
  exit /b 1
)
echo [OK] ffmpeg found

rem --- Local transcription engine ---
rem Everything below uses the same %PY% that will run the app, so the
rem engine is installed into the exact Python Unmarked runs on.
rem NOTE: keep this as goto flow, not a parenthesised if-block - inside
rem a block, %INSTALL% is expanded before set /p runs, so the answer
rem would never be seen.
%PY% -c "import faster_whisper" >nul 2>&1
if not errorlevel 1 goto engine_ready_fw
%PY% -c "import whisper" >nul 2>&1
if not errorlevel 1 goto engine_ready_whisper

echo.
echo Automatic transcription is not installed yet.
echo It is free, runs 100%% on your PC, and downloads a ~140 MB speech
echo model the first time you caption a video. Without it you can still
echo use Unmarked by importing an .srt file with your video.
echo.
set "INSTALL="
set /p "INSTALL=Press Enter to install (recommended), or type N to skip: "
if /i "%INSTALL%"=="n" goto engine_skipped
if /i "%INSTALL%"=="no" goto engine_skipped

echo.
echo Installing the transcription engine using %PY% ...
echo This can take a few minutes. Please wait...
%PY% -m pip --version >nul 2>&1
if errorlevel 1 (
  echo pip was not found for this Python - trying to add it first...
  %PY% -m ensurepip --upgrade
)
rem av<19 pin: faster-whisper 1.2.1 breaks with PyAV 19+ (verified 2026-12-22)
%PY% -m pip install faster-whisper "av<19"
if errorlevel 1 goto engine_failed

rem Verify the engine really loads in this Python before claiming OK.
%PY% -c "from faster_whisper import WhisperModel"
if errorlevel 1 goto engine_failed_verify
echo.
echo [OK] Transcription engine installed and verified - automatic transcription ready.
goto engine_done

:engine_failed
echo.
echo [FAILED] The transcription engine could not be installed.
echo          The reason is in the messages above ^(usually no internet
echo          connection, or pip missing from this Python install^).
echo          No problem: Unmarked will start anyway - click the
echo          "Install transcription engine" button in the app to retry,
echo          or import an .srt file with your video.
goto engine_done

:engine_failed_verify
echo.
echo [FAILED] The install finished, but the engine could not be loaded
echo          by %PY%. Unmarked will start anyway - click the
echo          "Install transcription engine" button in the app to retry,
echo          or import an .srt file with your video.
goto engine_done

:engine_skipped
echo.
echo Skipped for now. You can install it later with the
echo "Install transcription engine" button inside Unmarked,
echo or import an .srt file with your video instead.
goto engine_done

:engine_ready_fw
echo [OK] faster-whisper found - automatic transcription ready
goto engine_done

:engine_ready_whisper
echo [OK] openai-whisper found - automatic transcription ready
goto engine_done

:engine_done
echo.
echo Starting Unmarked at http://127.0.0.1:8765
echo Your browser will open in a few seconds. Keep this window open
echo while you use Unmarked. Press Ctrl+C here to stop it.
echo.

rem Open the browser once the server has had a moment to start
start /min cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8765"

%PY% app.py

echo.
echo Unmarked stopped.
pause
