param(
    [Parameter(Mandatory = $true)][string]$InputPath,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [ValidateRange(320, 7680)][int]$Width = 1600
)
# Read-only native PowerPoint rendering; requires Windows and PowerPoint.
$ErrorActionPreference = 'Stop'
$sourcePath = (Resolve-Path -LiteralPath $InputPath).Path
if ([IO.Path]::GetExtension($sourcePath) -ine '.pptx') {
    throw 'InputPath must be a .pptx file.'
}
$renderPath = [IO.Path]::GetFullPath($OutputDir)
if (Test-Path -LiteralPath $renderPath) {
    if (-not (Get-Item -LiteralPath $renderPath).PSIsContainer) {
        throw 'OutputDir must be a directory.'
    }
    if (@(Get-ChildItem -LiteralPath $renderPath -Force).Count -gt 0) {
        throw 'OutputDir must be empty; choose a new folder to preserve previous renders.'
    }
} else {
    New-Item -ItemType Directory -Path $renderPath -Force | Out-Null
}
$pptApp = $null
$deck = $null
$initialCount = -1
try {
    $pptApp = New-Object -ComObject PowerPoint.Application
    $initialCount = $pptApp.Presentations.Count
    $deck = $pptApp.Presentations.Open($sourcePath, -1, 0, 0)
    $height = [int][Math]::Round($Width * $deck.PageSetup.SlideHeight / $deck.PageSetup.SlideWidth)
    foreach ($slide in $deck.Slides) {
        $imagePath = Join-Path $renderPath ('slide-{0:D2}.png' -f $slide.SlideIndex)
        $slide.Export($imagePath, 'PNG', $Width, $height)
        Write-Output $imagePath
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($slide)
    }
} finally {
    if ($null -ne $deck) {
        $deck.Close()
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($deck)
    }
    if ($null -ne $pptApp) {
        if ($initialCount -eq 0 -and $pptApp.Presentations.Count -eq 0) { $pptApp.Quit() }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($pptApp)
    }
}
