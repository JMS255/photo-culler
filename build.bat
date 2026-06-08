@echo off
echo Building Photo Culler executable...
echo.

if exist "dist\PhotoCuller" (
    echo Removing old dist\PhotoCuller...
    rmdir /s /q "dist\PhotoCuller"
)

python -m PyInstaller ^
  --onedir ^
  --windowed ^
  --name "PhotoCuller" ^
  --icon "icon.ico" ^
  --collect-data cv2 ^
  --collect-all rawpy ^
  --collect-all imagehash ^
  --collect-all google.generativeai ^
  --hidden-import PIL ^
  --hidden-import PIL.Image ^
  --hidden-import grpc ^
  --hidden-import google.auth ^
  --hidden-import google.auth.transport ^
  --clean ^
  gui.py

echo.
if exist "dist\PhotoCuller\PhotoCuller.exe" (
    echo Build successful!
    echo Executable is in: dist\PhotoCuller\PhotoCuller.exe
    echo.
    echo To share: zip the entire dist\PhotoCuller\ folder.
) else (
    echo Build may have failed. Check output above for errors.
)
