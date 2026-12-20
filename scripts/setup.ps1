<#
.SYNOPSIS
  Projeyi bir Windows bilgisayara kurar (yonetici izni gerekmez).

.DESCRIPTION
  1. Python paketlerini kurar (requirements.txt: pyvisa, pyvisa-py, pyvisa-sim)
  2. OpenTAP yoksa resmi paket deposundan indirip -TapDir klasorune acar (tasinabilir kurulum)
  3. OpenTAP paketlerini kurar: Python eklentisi (+ istege bagli TUI / Editor)
  4. OpenTAP Python eklentisini bu Python'a baglar (tap python set-path)
  5. third_party\PythonVisa'yi paketleyip kurar
  6. Repo klasorunu Python eklenti arama yoluna ekler (PsuTest eklentisi)
  7. settings\ sablonlarini ({REPO} -> repo yolu) OpenTAP Settings klasorune kopyalar
  8. Duman testi: PASS senaryosunu calistirir

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -WithEditor -WithTui
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -TapDir D:\OpenTAP -PythonExe C:\Python311\python.exe
#>
param(
    [string]$TapDir = "$env:USERPROFILE\OpenTAP",
    [string]$PythonExe = "",
    [string]$OpenTapVersion = "9.35.3",
    [string]$PythonPluginVersion = "3.2.2",
    [switch]$WithEditor,      # Keysight grafik Editor (Community/ticari lisans ister)
    [switch]$WithTui,         # terminal arayuzu (lisanssiz)
    [switch]$SkipTest
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$tap = Join-Path $TapDir "tap.exe"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Write-Step([string]$m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

# tap/pip gibi yerel programlar stderr'e yazdiginda PowerShell 5 bunu hata sanmasin
function Invoke-Native([string]$exe, [string[]]$arguments) {
    $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try { & $exe @arguments 2>&1 | ForEach-Object { "   $_" }; $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $old }
    if ($code -ne 0) { throw "'$exe $($arguments -join ' ')' cikis kodu $code" }
}

# --- 1. Python ---------------------------------------------------------------
Write-Step "Python kontrolu"
if (-not $PythonExe) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "python bulunamadi. Python 3.8-3.12 (64 bit) kurun veya -PythonExe verin." }
    $PythonExe = $cmd.Source
}
$pyInfo = & $PythonExe -c "import sys,struct;print(sys.version_info[0],sys.version_info[1],struct.calcsize('P')*8,sys.prefix)"
$maj, $min, $bits, $pyHome = $pyInfo -split " ", 4
if ([int]$maj -ne 3 -or [int]$min -lt 8 -or [int]$min -gt 12) { throw "Python 3.8-3.12 gerekli, bulunan: $maj.$min" }
if ($bits -ne "64") { throw "64 bit Python gerekli." }
Write-Host "   Python $maj.$min ($bits bit) - $pyHome"
Invoke-Native $PythonExe @("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", (Join-Path $repo "requirements.txt"))

# --- 2. OpenTAP ----------------------------------------------------------------
Write-Step "OpenTAP ($TapDir)"
if (-not (Test-Path $tap)) {
    New-Item -ItemType Directory -Force $TapDir | Out-Null
    $pkg = Join-Path $env:TEMP "OpenTAP.$OpenTapVersion.TapPackage"
    $url = "https://packages.opentap.io/3.0/DownloadPackage/OpenTAP?version=$OpenTapVersion&os=Windows&architecture=x64"
    Write-Host "   indiriliyor: $url"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $url -OutFile $pkg -UseBasicParsing
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($pkg, $TapDir)
    Remove-Item $pkg
}
Invoke-Native $tap @("package", "list", "--installed")

# --- 3. OpenTAP paketleri ------------------------------------------------------
Write-Step "OpenTAP paketleri"
$pkgs = @("Python:$PythonPluginVersion")
if ($WithTui) { $pkgs += "TUI" }
if ($WithEditor) { $pkgs += "Editor:$OpenTapVersion" }
foreach ($p in $pkgs) {
    $name, $ver = $p -split ":"
    $a = @("package", "install", $name, "-y")
    if ($ver) { $a += @("--version", $ver) }
    Invoke-Native $tap $a
}

# --- 4. Python eklentisini bu Python'a bagla -------------------------------------
Write-Step "tap python set-path"
Invoke-Native $tap @("python", "set-path", $pyHome)

# --- 5. PythonVisa -------------------------------------------------------------
Write-Step "PythonVisa (third_party, yamali)"
$pvDir = Join-Path $repo "third_party\PythonVisa"
$pvPkg = Join-Path $env:TEMP "PythonVisa.TapPackage"
Push-Location $pvDir
try { Invoke-Native $tap @("package", "create", "package.xml", "-o", $pvPkg) }
finally {
    Pop-Location
    $junk = Join-Path $pvDir "Packages"; if (Test-Path $junk) { Remove-Item -Recurse -Force $junk }
}
Invoke-Native $tap @("package", "install", $pvPkg, "-y")
Remove-Item $pvPkg

# --- 6. PsuTest eklentisi --------------------------------------------------------
Write-Step "Python arama yolu: $repo"
$current = & $tap python search-path --get 2>$null | Out-String
if ($current -notmatch [regex]::Escape($repo)) { Invoke-Native $tap @("python", "search-path", "--add", $repo) }

# --- 7. Ayarlar ----------------------------------------------------------------
Write-Step "OpenTAP ayarlari (settings\ -> $TapDir\Settings)"
$src = Join-Path $repo "settings"
Get-ChildItem $src -Recurse -File -Filter *.xml | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length + 1)
    $dst = Join-Path $TapDir "Settings\$rel"
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    if (Test-Path $dst) { Copy-Item $dst "$dst.bak" -Force }
    $text = [IO.File]::ReadAllText($_.FullName).Replace("{REPO}", $repo)
    [IO.File]::WriteAllText($dst, $text, $utf8)
    Write-Host "   $rel"
}

# --- 8. Duman testi -----------------------------------------------------------
if (-not $SkipTest) {
    Write-Step "Duman testi: PASS senaryosu"
    & (Join-Path $PSScriptRoot "run_scenario.ps1") -Scenario pass -TapDir $TapDir
}
Write-Host "`nKurulum tamam. Senaryolar: .\scripts\run_scenario.ps1 -Scenario all -TapDir `"$TapDir`"" -ForegroundColor Green
if ($WithEditor) { Write-Host "Editor: `"$TapDir\Editor.exe`" (ilk acilista lisans istenir)" -ForegroundColor Green }
