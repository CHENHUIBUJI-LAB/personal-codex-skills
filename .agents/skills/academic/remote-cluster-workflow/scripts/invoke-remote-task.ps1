[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Profile,

    [Parameter(Mandatory = $true)]
    [string]$Command,

    [string]$Node,

    [int]$Cores,

    [string[]]$Vars,

    [switch]$SkipEnvironment,

    [switch]$SkipWorkdir,

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function ConvertTo-BashSingleQuoted {
    param([AllowNull()][string]$Text)

    if ($null -eq $Text) {
        return "''"
    }

    return "'" + ($Text -replace "'", "'""'""'") + "'"
}

function ConvertTo-StringArray {
    param($Value)

    if ($null -eq $Value) {
        return @()
    }

    if ($Value -is [string]) {
        return @([string]$Value)
    }

    return @($Value | ForEach-Object { [string]$_ })
}

function Get-OptionalPropertyValue {
    param(
        [object]$Object,
        [string]$PropertyName,
        $Default = $null
    )

    if ($null -eq $Object) {
        return $Default
    }

    $property = $Object.PSObject.Properties[$PropertyName]
    if ($null -eq $property) {
        return $Default
    }

    return $property.Value
}

function Parse-KeyValuePairs {
    param([string[]]$Pairs)

    $result = [ordered]@{}
    foreach ($pair in $Pairs) {
        if ([string]::IsNullOrWhiteSpace($pair)) {
            continue
        }

        $index = $pair.IndexOf("=")
        if ($index -lt 1) {
            throw "Invalid -Vars entry '$pair'. Use key=value."
        }

        $key = $pair.Substring(0, $index)
        $value = $pair.Substring($index + 1)
        $result[$key] = $value
    }

    return $result
}

function Expand-Template {
    param(
        [string]$Template,
        [hashtable]$Values
    )

    $expanded = $Template
    foreach ($key in $Values.Keys) {
        $pattern = "\{" + [regex]::Escape([string]$key) + "\}"
        $replacement = [string]$Values[$key]
        $expanded = [regex]::Replace($expanded, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{
            param($match)
            return $replacement
        })
    }

    $remaining = [regex]::Matches($expanded, "\{[A-Za-z0-9_-]+\}")
    if ($remaining.Count -gt 0) {
        $names = $remaining | ForEach-Object { $_.Value } | Select-Object -Unique
        throw "Unresolved placeholders in resource.template: $($names -join ', ')"
    }

    return $expanded
}

if (-not (Test-Path -LiteralPath $Profile)) {
    throw "Profile not found: $Profile"
}

$profileData = Get-Content -LiteralPath $Profile -Raw | ConvertFrom-Json

$sshTarget = [string](Get-OptionalPropertyValue -Object $profileData -PropertyName "sshTarget")
if ([string]::IsNullOrWhiteSpace($sshTarget)) {
    throw "Profile is missing sshTarget."
}

$remoteWorkdir = [string](Get-OptionalPropertyValue -Object $profileData -PropertyName "remoteWorkdir")
if ([string]::IsNullOrWhiteSpace($remoteWorkdir)) {
    throw "Profile is missing remoteWorkdir."
}

$profileNameValue = [string](Get-OptionalPropertyValue -Object $profileData -PropertyName "profileName")
$profileName = if ([string]::IsNullOrWhiteSpace($profileNameValue)) { [System.IO.Path]::GetFileNameWithoutExtension($Profile) } else { $profileNameValue }
$remoteShellValue = [string](Get-OptionalPropertyValue -Object $profileData -PropertyName "remoteShell")
$remoteShell = if ([string]::IsNullOrWhiteSpace($remoteShellValue)) { "bash" } else { $remoteShellValue }
$sshOptions = ConvertTo-StringArray (Get-OptionalPropertyValue -Object $profileData -PropertyName "sshOptions")
$preCommands = ConvertTo-StringArray (Get-OptionalPropertyValue -Object $profileData -PropertyName "preCommands")
$activateCommand = ""
$environmentConfig = Get-OptionalPropertyValue -Object $profileData -PropertyName "environment"
$environmentActivate = [string](Get-OptionalPropertyValue -Object $environmentConfig -PropertyName "activate")
if (-not [string]::IsNullOrWhiteSpace($environmentActivate)) {
    $activateCommand = $environmentActivate
}

$scriptParts = New-Object System.Collections.Generic.List[string]
$scriptParts.Add("set -e")

foreach ($line in $preCommands) {
    if (-not [string]::IsNullOrWhiteSpace($line)) {
        $scriptParts.Add($line)
    }
}

if (-not $SkipWorkdir) {
    $scriptParts.Add("cd $(ConvertTo-BashSingleQuoted $remoteWorkdir)")
}

if (-not $SkipEnvironment -and -not [string]::IsNullOrWhiteSpace($activateCommand)) {
    $scriptParts.Add($activateCommand)
}

$scriptParts.Add($Command)
$joinedScript = [string]::Join("`n", $scriptParts)
$joinedScriptWithHeader = "#!/bin/bash`n" + $joinedScript + "`n"

$template = "$remoteShell -lc {command_quoted}"
$resourceDefaults = [ordered]@{}
$resourceConfig = Get-OptionalPropertyValue -Object $profileData -PropertyName "resource"
if ($null -ne $resourceConfig) {
    $resourceTemplate = [string](Get-OptionalPropertyValue -Object $resourceConfig -PropertyName "template")
    if (-not [string]::IsNullOrWhiteSpace($resourceTemplate)) {
        $template = $resourceTemplate
    }

    $resourceDefaultsConfig = Get-OptionalPropertyValue -Object $resourceConfig -PropertyName "defaults"
    if ($null -ne $resourceDefaultsConfig) {
        $resourceDefaultsConfig.PSObject.Properties | ForEach-Object {
            $resourceDefaults[$_.Name] = [string]$_.Value
        }
    }
}

$templateValues = [ordered]@{}
foreach ($key in $resourceDefaults.Keys) {
    $templateValues[$key] = [string]$resourceDefaults[$key]
}

if ($PSBoundParameters.ContainsKey("Node")) {
    $templateValues["node"] = $Node
}

if ($PSBoundParameters.ContainsKey("Cores")) {
    $templateValues["cores"] = [string]$Cores
}

$extraValues = Parse-KeyValuePairs $Vars
foreach ($key in $extraValues.Keys) {
    $templateValues[$key] = [string]$extraValues[$key]
}

$templateValues["command"] = $joinedScript
$templateValues["command_quoted"] = ConvertTo-BashSingleQuoted $joinedScript
$templateValues["script"] = $joinedScriptWithHeader
$templateValues["script_quoted"] = ConvertTo-BashSingleQuoted $joinedScriptWithHeader
$templateValues["workdir"] = $remoteWorkdir
$templateValues["workdir_quoted"] = ConvertTo-BashSingleQuoted $remoteWorkdir
$templateValues["profile"] = $profileName
$templateValues["profile_quoted"] = ConvertTo-BashSingleQuoted $profileName

$remoteCommand = Expand-Template -Template $template -Values $templateValues

$sshArgs = @()
$sshArgs += $sshOptions
$sshArgs += $sshTarget
$sshArgs += $remoteCommand

if ($DryRun) {
    Write-Output ("Profile: " + $profileName)
    Write-Output ("SSH target: " + $sshTarget)
    Write-Output ("Remote command: " + $remoteCommand)
    exit 0
}

Write-Output ("[remote-cluster-workflow] profile=" + $profileName)
Write-Output ("[remote-cluster-workflow] target=" + $sshTarget)

& ssh @sshArgs
exit $LASTEXITCODE
