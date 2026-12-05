param(
    [Parameter(Mandatory=$true)][string]$Pair,
    [Parameter(Mandatory=$true)][ValidateSet("authored","teacher")][string]$Arm,
    [ValidateRange(10,20)][int]$Steps = 10,
    [switch]$Resume
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')
$env:HF_HUB_OFFLINE = '1'
$python = '..\phase5-training\Scripts\python.exe'
$pairPath = (Resolve-Path -LiteralPath $Pair).Path
$revision = '093f9f388b31de276ce2de164bdc2081324b9767'
$out = Join-Path $pairPath ("qlora-{0}-{1}" -f $Arm, $Steps)
$options = @()
if ($Resume) { $options += '--resume' }
& $python -m training.qlora --revision $revision --dataset $pairPath --output $out --arm $Arm --steps $Steps @options
exit $LASTEXITCODE
