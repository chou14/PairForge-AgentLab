param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Args)
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = Join-Path $root "src"
python -m pairforge_lab @Args
