<#
.SYNOPSIS
  Test planini secilen simulasyon senaryosuyla calistirir.

.DESCRIPTION
  Test plani ve kaynak kod DEGISMEZ. Betik yalnizca OpenTAP'teki "PSU Board Simulasyonu"
  ayarinin Senaryo degerini degistirir (Settings\PSU Board Test\PSU Board Simulasyonu.xml) - Editor'daki
  acilir menunun yaptiginin aynisi - ardindan "tap run" ile plani calistirir. Plan basinda
  PsuTest.simulation bu degere gore PythonVisa backend'ini "<repo>\sim\<senaryo>.yaml@sim"
  olarak ayarlar.

.EXAMPLE
  .\scripts\run_scenario.ps1 -Scenario fail_5v
  .\scripts\run_scenario.ps1 -Scenario all
  .\scripts\run_scenario.ps1 -Scenario pass -External "Limit5V_High=5.0","InputVoltage=11.5"
#>
param(
    [ValidateSet("pass", "fail_5v", "fail_3v3", "dmm_no_response", "psu_output_stuck", "all")]
    [string]$Scenario = "pass",
    [string]$TapDir = "$env:USERPROFILE\OpenTAP",
    [string[]]$External = @()
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$tap = Join-Path $TapDir "tap.exe"
$plan = Join-Path $repo "plans\PsuBoardTest.TapPlan"
# OpenTAP ayar dosyasi yolu: Settings\<Display grubu>\<Display adi>.xml
$simXml = Join-Path $TapDir "Settings\PSU Board Test\PSU Board Simulasyonu.xml"
New-Item -ItemType Directory -Force (Split-Path $simXml) | Out-Null
if (-not (Test-Path $tap)) { throw "tap.exe bulunamadi: $tap  (-TapDir ile OpenTAP klasorunu verin)" }

function Set-SimScenario([string]$name) {
    $yaml = Join-Path $repo "sim\$name.yaml"
    if (-not (Test-Path $yaml)) { throw "Senaryo dosyasi yok: $yaml" }
    if (-not (Test-Path $simXml)) {
        Set-Content -Path $simXml -Encoding ascii -Value @"
<?xml version="1.0" encoding="utf-8"?>
<SimulationSettings type="PsuTest.simulation.SimulationSettings">
  <UseSimulation>true</UseSimulation>
  <Scenario>pass</Scenario>
  <SimFolder></SimFolder>
  <ReloadEachRun>true</ReloadEachRun>
</SimulationSettings>
"@
    }
    [xml]$x = Get-Content $simXml -Raw
    $x.SimulationSettings.Scenario = $name
    $x.SimulationSettings.UseSimulation = "true"
    $x.Save($simXml)
}

$list = if ($Scenario -eq "all") { "pass", "fail_5v", "fail_3v3", "dmm_no_response", "psu_output_stuck" } else { @($Scenario) }
$summary = @()
foreach ($s in $list) {
    Write-Host "`n================ SENARYO: $s ================" -ForegroundColor Cyan
    Set-SimScenario $s
    $tapArgs = @("run", "--non-interactive", $plan)
    foreach ($e in $External) { $tapArgs += @("-e", $e) }
    Push-Location $repo
    # tap ERROR loglarini stderr'e yazar; Windows PowerShell 5 "Stop" modunda bunu
    # olumcul hata sayip ciktiyi yarida keser. tap calisirken "Continue" kullan.
    $ErrorActionPreference = "Continue"
    try { & $tap @tapArgs 2>&1 | ForEach-Object { "$_" }; $code = $LASTEXITCODE }
    finally { Pop-Location; $ErrorActionPreference = "Stop" }
    $summary += [pscustomobject]@{ Scenario = $s; TapExitCode = $code }
}
Set-SimScenario "pass"   # varsayilana geri don
if ($list.Count -gt 1) { Write-Host ""; $summary | Format-Table -AutoSize }
