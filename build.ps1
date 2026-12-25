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
# wiki data the Solomonis tab reads (character / weapon / summon names + pictures)
New-Item -ItemType Directory -Force "$out\docs\solomonis\data" | Out-Null
Copy-Item docs\solomonis\data\wiki -Destination "$out\docs\solomonis\data" -Recurse -Force
foreach ($f in "data.json", "config.example.json", "example.json", "README.md") {
    Copy-Item $f -Destination $out -Force
}
# manual.json versi contoh (bukan rotasi pribadimu).
Copy-Item example.json -Destination "$out\manual.json" -Force
# config.json pemula dari config.example.json (bukan config pribadimu), mode background dimatikan
# supaya penerima tidak langsung kena error port. Ditulis UTF-8 tanpa BOM (json Python menolak BOM).
$config = (Get-Content config.example.json -Raw) -replace '"background":\s*true', '"background": false'
[IO.File]::WriteAllText((Join-Path (Resolve-Path $out) "config.json"), $config)

Compress-Archive -Path $out -DestinationPath "dist\GBF-TANI.zip" -Force
Write-Host "Selesai: dist\GBF-TANI.zip"
