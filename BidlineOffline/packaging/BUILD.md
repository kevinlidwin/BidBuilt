# Building Bidline Offline into a single .exe

This turns Bidline into one self-contained program: **BidlineOffline.exe**. It bundles Python, every library and all of
Bidline's own files inside the exe, so the person you give it to installs nothing else and a digital-PDF takeoff needs no
internet. Because it is built as "one file", it unpacks to a temporary folder when it runs, so none of the source or data
sits readable in the install folder.

## You need a Windows PC to build it

PyInstaller makes a Windows .exe only when it runs on Windows - it cannot be cross-built from a Mac or Linux. Everything
here is ready; you just run it on a Windows machine.

## One build

1. Install **Python 3.10 or newer** from python.org (tick "Add python.exe to PATH").
2. Optional, for the polished one-click installer: install **Inno Setup** from https://jrsoftware.org/isdl.php .
3. Double-click **build.bat** in this `packaging` folder. It installs PyInstaller and the libraries into a private
   `.buildvenv`, then builds:
   - `packaging\dist\BidlineOffline.exe` - the program on its own. Double-click to run; copy it anywhere.
   - `packaging\Output\BidlineOffline-Setup.exe` - a single installer (only if Inno Setup is installed) that installs
     the exe to Program Files and makes Start-menu and Desktop shortcuts.

That's it. Give someone either file; neither needs Python or any of these source files.

## What the finished program does

- Opens Bidline in its own window (plan reading, takeoff, the wall estimator), same as before.
- Writes its projects, trained models and settings to `%LOCALAPPDATA%\Bidline Offline`, not the install folder, so it
  works even when installed read-only in Program Files.
- On the **first run** it asks, in a Yes/No window, whether to download and set up the local AI model (Ollama, about
  6 GB) used to read scanned drawings and photos. Digital PDF plans do not need it. You can also do this any time from the
  **Local AI setup** page, or tick it during install.
- The window uses Microsoft Edge WebView2 (built into Windows). If it is missing, Bidline opens in an Edge app window
  instead - still no tabs or address bar.

## Files here

| File | What it is |
|---|---|
| `build.bat` | One-click build: makes the exe, and the Setup.exe if Inno Setup is present. |
| `bidline.spec` | The PyInstaller recipe: what to bundle and how. |
| `version_info.txt` | The version and name shown on the exe's Properties. |
| `installer.iss` | The Inno Setup recipe for Setup.exe (shortcuts and the optional AI setup). |

## If the build reports an error

Paste the last lines here and I'll adjust the recipe. The two libraries most likely to need a tweak are PyMuPDF (plan
reading) and pywebview (the window) - and even if the window library misbehaves, the exe still runs, because it falls back
to the Edge app window.
