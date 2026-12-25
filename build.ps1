# Bikin bundle GBF-TANI buat dibagiin: folder dist\GBF-TANI + dist\GBF-TANI.zip
# Penerima tidak perlu install Python. Jalankan dari folder project:
#     .\build.ps1
# Build ulang aman: setelan & data pribadi di dist\GBF-TANI ($keep) tidak disentuh, dan tidak masuk zip.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$out = "dist\GBF-TANI"            # yang kamu jalankan sendiri
$bundle = "build\bundle\GBF-TANI"  # hasil build bersih, isi zip
# Semua yang ditulis app di samping .exe. Kalau app punya file simpanan baru, tambahkan di sini.
$keep = "config.json", "manual.json", "gui_settings.json", "solomonis.json",
        "data", "fate_manual", "profiles", "debug"

# Exe yang masih jalan mengunci filenya: berhenti sekarang, bukan setelah separuh folder terganti
$exe = Join-Path $PSScriptRoot "$out\GBF-TANI.exe"
if (Get-Process GBF-TANI -ErrorAction SilentlyContinue | Where-Object { -not $_.Path -or $_.Path -eq $exe }) {
    throw "GBF-TANI masih jalan. Tutup dulu, lalu build lagi."
}

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -m pip install -r requirements.txt "pyinstaller>=6.10"
if ($LASTEXITCODE -ne 0) { throw "pip install gagal" }

& $py -m PyInstaller --noconfirm --clean --windowed --name GBF-TANI `
    --distpath build\bundle `
    --collect-data customtkinter `
    gui.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller gagal" }

# File data ditaruh di samping .exe supaya bisa diedit penerima (bukan dikunci di dalam _internal)
Copy-Item assets -Destination $bundle -Recurse -Force
# wiki data the Solomonis tab reads (character / weapon / summon names + pictures)
New-Item -ItemType Directory -Force "$bundle\docs\solomonis\data" | Out-Null
Copy-Item docs\solomonis\data\wiki -Destination "$bundle\docs\solomonis\data" -Recurse -Force
foreach ($f in "data.json", "config.example.json", "example.json", "README.md") {
    Copy-Item $f -Destination $bundle -Force
}
# manual.json versi contoh (bukan rotasi pribadimu).
Copy-Item example.json -Destination "$bundle\manual.json" -Force
# config.json pemula dari config.example.json (bukan config pribadimu), mode background dimatikan
# supaya penerima tidak langsung kena error port. Ditulis UTF-8 tanpa BOM (json Python menolak BOM).
$config = (Get-Content config.example.json -Raw) -replace '"background":\s*true', '"background": false'
[IO.File]::WriteAllText((Join-Path (Resolve-Path $bundle) "config.json"), $config)

New-Item -ItemType Directory -Force $out | Out-Null
Compress-Archive -Path $bundle -DestinationPath "dist\GBF-TANI.zip" -Force

# Perbarui dist\GBF-TANI: ganti semua kecuali $keep. Versi contoh cuma dipakai kalau filenya belum ada.
Get-ChildItem $out -Force | Where-Object { $_.Name -notin $keep } | Remove-Item -Recurse -Force
Get-ChildItem $bundle -Force | Where-Object { -not (Test-Path (Join-Path $out $_.Name)) } |
    Move-Item -Destination $out
Write-Host "Selesai: $out (setelan lama tetap) + dist\GBF-TANI.zip (setelan contoh)"
