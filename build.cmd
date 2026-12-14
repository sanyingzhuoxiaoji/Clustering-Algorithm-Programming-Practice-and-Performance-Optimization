@echo off
setlocal
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set PYINSTALLER_CONFIG_DIR=%CD%\build\cache
if not exist build\env\Scripts\python.exe (
  python -m venv build\env || exit /b 1
)
set PY=build\env\Scripts\python.exe
%PY% -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt || exit /b 1
%PY% -m PyInstaller --noconfirm --onefile --windowed --noupx --name ClusterLab --specpath build --workpath build\work --distpath dist --add-data "%CD%\sample;sample" --add-data "%CD%\src\*.js;." --add-data "%CD%\src\index.html;." --add-data "%CD%\src\style.css;." --hidden-import sklearn.utils._typedefs --hidden-import sklearn.utils._cython_blas --hidden-import sklearn.utils._weight_vector --hidden-import sklearn.neighbors._partition_nodes --hidden-import scipy.special._cdflib --exclude-module sklearn.datasets.tests --exclude-module pytest --exclude-module tkinter src\app.py || exit /b 1
endlocal
