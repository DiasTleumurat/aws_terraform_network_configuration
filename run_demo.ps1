param(
    [ValidateSet('E05_a','E05_b','E11_a','E02_b','U01')]
    [string]$Scenario = 'E05_b',
    [ValidateSet('A','B')]
    [string]$Mode = 'B'
)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$bundledPython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
if (Test-Path -LiteralPath $bundledPython) {
    $studyPython = $bundledPython
} else {
    $studyPython = (Get-Command python -ErrorAction Stop).Source
}
$split = if ($Scenario -eq 'U01') { 'probe' } else { 'evaluation' }
$fixture = Join-Path $projectRoot "study\data\$split\$Scenario\main.tf"
Write-Host "Static analysis only: $Scenario, mode $Mode"
& $studyPython (Join-Path $projectRoot 'study\detector.py') $fixture --mode $Mode
if ($LASTEXITCODE -ne 0) { throw 'Demo failed. See START_HERE.txt for dependency setup.' }
