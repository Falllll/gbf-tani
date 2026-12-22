# Bikin bundle GBF-TANI buat dibagiin: folder dist\GBF-TANI + dist\GBF-TANI.zip
# Penerima tidak perlu install Python. Jalankan dari folder project:
#     .\build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -m pip install -r requirements.txt "pyinstaller>=6.10"
if ($LASTEXITCODE -ne 0) { throw "pip install gagal" }

& $py -m PyInstaller --noconfirm --clean --windowed --name GBF-TANI `
    --collect-data customtkinter `
    gui.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller gagal" }

# File data ditaruh di samping .exe supaya bisa diedit penerima (bukan dikunci di dalam _internal)
$out = "dist\GBF-TANI"
Copy-Item assets -Destination $out -Recurse -Force
foreach ($f in "data.json", "config.example.json", "example.json", "README.md") {
    Copy-Item $f -Destination $out -Force
}
# manual.json versi contoh (bukan rotasi pribadimu); config.json sengaja tidak ikut —
# GUI pakai config.example.json lalu bikin config.json sendiri saat Simpan / Start.
Copy-Item example.json -Destination "$out\manual.json" -Force
Remove-Item "$out\config.json" -ErrorAction SilentlyContinue

Compress-Archive -Path $out -DestinationPath "dist\GBF-TANI.zip" -Force
Write-Host "Selesai: dist\GBF-TANI.zip"
