param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$CommandArgs
)

$ErrorActionPreference = "Stop"

$scriptPath = Join-Path $PSScriptRoot "onedrive_handoff.py"
if (-not (Test-Path -LiteralPath $scriptPath)) {
  throw "Handoff Python script not found: $scriptPath"
}

function Use-Python {
  param(
    [string]$Executable,
    [string[]]$PrefixArgs = @()
  )

  if (-not $Executable) {
    return $false
  }

  try {
    $version = & $Executable @PrefixArgs --version 2>&1
    if ($LASTEXITCODE -eq 0 -and (($version -join "`n") -match "^Python \d+")) {
      $script:PythonExecutable = $Executable
      $script:PythonPrefixArgs = $PrefixArgs
      return $true
    }
  } catch {
    return $false
  }

  return $false
}

$script:PythonExecutable = $null
$script:PythonPrefixArgs = @()

if ($env:CODEX_HANDOFF_PYTHON -and (Test-Path -LiteralPath $env:CODEX_HANDOFF_PYTHON)) {
  [void](Use-Python -Executable $env:CODEX_HANDOFF_PYTHON)
}

if (-not $script:PythonExecutable) {
  $codexPython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
  if (Test-Path -LiteralPath $codexPython) {
    [void](Use-Python -Executable $codexPython)
  }
}

if (-not $script:PythonExecutable) {
  [void](Use-Python -Executable "py" -PrefixArgs @("-3"))
}

if (-not $script:PythonExecutable) {
  foreach ($candidate in @("python", "python3")) {
    if (Use-Python -Executable $candidate) {
      break
    }
  }
}

if (-not $script:PythonExecutable) {
  throw "No usable Python was found. Set CODEX_HANDOFF_PYTHON to python.exe or install Python 3."
}

& $script:PythonExecutable @script:PythonPrefixArgs $scriptPath @CommandArgs
exit $LASTEXITCODE
