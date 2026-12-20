<#
.SYNOPSIS
  Test planini secilen simulasyon senaryosuyla calistirir.

.DESCRIPTION
  Test plani ve kaynak kod DEGISMEZ. Betik yalnizca OpenTAP'in PythonVisa ayarindaki
  pyvisa-sim backend'ini (Settings\PythonVisa.xml -> Backend) secilen YAML'a yonlendirir,
  ardindan "tap run" ile plani calistirir.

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
$pvXml = Join-Path $TapDir "Settings\PythonVisa.xml"
if (-not (Test-Path $tap)) { throw "tap.exe bulunamadi: $tap  (-TapDir ile OpenTAP klasorunu verin)" }

function Set-SimScenario([string]$name) {
    $yaml = Join-Path $repo "sim\$name.yaml"
    if (-not (Test-Path $yaml)) { throw "Senaryo dosyasi yok: $yaml" }
    [xml]$x = Get-Content $pvXml -Raw
    $x.PyVisaSettings.Backend = "$yaml@sim"
    $x.PyVisaSettings.LoadFirst = "true"
    $x.Save($pvXml)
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
