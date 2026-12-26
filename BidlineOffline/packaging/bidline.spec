# PyInstaller spec: freezes Bidline Offline into one self-contained BidlineOffline.exe.
#
#   - It bundles Python, every library and all of Bidline's own files (the data catalogs, the web pages and the Excel
#     template) inside the single .exe. The end user installs nothing else; a digital-PDF takeoff needs no internet.
#   - One file: at run time it unpacks to a temporary folder. Bidline is under the GNU AGPL, so its license, notices and
#     source travel inside the exe (served on the About & licenses page) and installer.iss puts them beside it too.
#   - The program's own entry point is app/desktop.py, which opens Bidline in its own window.
#
# Build it with packaging\build.bat (which installs PyInstaller and runs this), or by hand:
#   pyinstaller --noconfirm --clean packaging\bidline.spec     ->     dist\BidlineOffline.exe
import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.dirname(os.path.abspath(SPECPATH))   # SPECPATH is the packaging\ dir -> BidlineOffline\
APP = os.path.join(ROOT, "app")

# Bidline's own read-only files, kept under app\... inside the bundle so store.py finds them (see store._res_root).
datas = [(os.path.join(APP, "data"), "app/data"),
         (os.path.join(APP, "static"), "app/static")]
# The license, the notices and the source (GNU AGPL: they go with every copy). build.bat writes source/bidline-source.zip
# first, since the frozen program has no .py files left to zip; the About & licenses page serves all of them.
datas += [(os.path.join(ROOT, f), ".") for f in ("LICENSE.txt", "NOTICE.txt", "THIRD-PARTY-NOTICES.txt") if os.path.exists(os.path.join(ROOT, f))]
if os.path.isdir(os.path.join(ROOT, "source")):
    datas.append((os.path.join(ROOT, "source"), "source"))
# The Takeoff Workbench's agent server (Node.js): its own files only. Its libraries are installed on the PC by Set up.
for sub in ("", "agent", "src"):
    d = os.path.join(ROOT, "workbench-agent", sub)
    if os.path.isdir(d):
        datas += [(os.path.join(d, f), os.path.join("workbench-agent", sub)) for f in os.listdir(d)
                  if os.path.isfile(os.path.join(d, f))]
binaries = []
# Bidline's own modules: desktop.py imports server at run time, which imports the rest; list them so they are always in.
hiddenimports = ["server", "engine", "export", "gc_tools", "geometry", "ml", "plantext", "roomsense", "symbolsense", "wallsense", "woodwalls", "hourfix", "pricefix", "submarkup", "store", "vision", "walls", "wallenv", "wallstrips", "workbench", "agentserver",
                 "checksetup", "modelmarks", "refmarks", "bimretain", "restaurant", "clinic", "drawkitchen", "drawclinic", "drawgas", "bimunits", "bimlot", "smalltwo", "underlay", "drawnotes", "drawexit", "drawhard", "drawstair", "drawwell", "drawwhole", "drawcounter", "bimrevs", "bimlists", "bimmetal", "bimedge", "bimtrace", "bimopened", "cellar", "scanlines", "elevations", "finish", "curvewalls", "openair", "bimpaper", "bimsite", "drawmodel", "drawdetail", "publiccost", "hvacsystem", "windowsin", "bimlook", "cadlayers", "usualparts", "drawhomefire", "drawinside", "doorscale", "secondlook", "newfill", "schedgrid", "scheddoubt", "drawgrade", "schedfix", "drawold", "drawfire", "drawbelow", "drawroof", "drawsite", "bimcolor", "bimdetail", "bimjoist", "bimaccess", "drawair", "drawclear", "planfix", "planfix_routes", "wallask", "schedtable", "schedpic", "schedules", "schedules_routes", "proof", "drawmep", "openings", "bimphase", "bimshape", "bimjoin", "bimframe", "bimfix", "bimceil", "bimflow", "oldwalls", "surety", "docintel", "docexport", "docqa", "lookup", "drawgen", "drawlearn", "drawserver", "drawsheets", "twostory", "fitout", "fitsheets", "forecast", "framing", "controls", "controls_seed", "measure", "scope", "billing", "biditems", "sourcezip", "knowledge", "devfinance", "devmodel", "finmodules", "labor", "names", "learnlab", "learngen", "readers", "ufgs", "trades", "plansources", "bim", "bimadopt", "bimruns", "bimlayout", "bimcut", "bimtags", "bimgeom", "bimroof", "bimifc", "bimnotes", "bimarc", "bimmep", "bimstair", "bimsteps", "bimserver", "bimsheets", "rvtfile", "tradebid", "tradebid_routes", "wallquote", "wallquote_routes", "structqty", "planmarks", "clientpack", "clientpack_routes", "pagesort", "planchecks", "plancollection", "readapart",
                 "fitz", "clr"]

# The libraries whose data files and submodules PyInstaller does not find on its own.
for pkg in ("sklearn", "scipy", "numpy", "joblib", "threadpoolctl", "PIL",
            "pymupdf", "webview", "clr_loader", "proxy_tools", "bottle", "onnxruntime"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as e:   # a package absent at build time (e.g. a dry run on another OS) is skipped
        print(f"bidline.spec: skipping {pkg}: {e}")

a = Analysis(
    [os.path.join(APP, "desktop.py")],
    pathex=[APP],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "PyQt5", "PySide2", "PySide6", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="BidlineOffline",
    icon=os.path.join(APP, "static", "bidline.ico"),
    console=False,          # a windowed app; the AI-setup step opens its own console when needed
    disable_windowed_traceback=False,
    debug=False,
    strip=False,
    upx=True,
    bootloader_ignore_signals=False,
    runtime_tmpdir=None,
    version=os.path.join(os.path.dirname(os.path.abspath(SPECPATH)), "version_info.txt"),
)
