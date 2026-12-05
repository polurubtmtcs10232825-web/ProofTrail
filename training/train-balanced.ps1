param(
    [Parameter(Mandatory=$true)][ValidateSet("authored","teacher")][string]$Arm,
    [ValidateRange(36,72)][int]$Steps=54,
    [switch]$Resume
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')
$pair='benchmark_runs/v2-claims-2/matched'
$out="benchmark_runs/v2-claims-2/qlora-${Arm}-${Steps}"
$options=@()
if ($Resume) { $options += '--resume' }
& '..\phase5-training\Scripts\python.exe' -m training.qlora --balanced --dataset $pair --output $out --arm $Arm --steps $Steps --revision 093f9f388b31de276ce2de164bdc2081324b9767 @options
exit $LASTEXITCODE
