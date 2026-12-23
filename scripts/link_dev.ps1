param(
    [string]$BlenderVersion = "5.3"
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$extParent = Join-Path $env:APPDATA "Blender Foundation\Blender\$BlenderVersion\extensions\user_default"
$target = Join-Path $extParent "tame_toolkit"

if (-not (Test-Path $extParent)) {
    New-Item -ItemType Directory -Force -Path $extParent | Out-Null
}

if (Test-Path $target) {
    $item = Get-Item $target -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        Write-Host "Removing existing junction: $target"
        cmd /c rmdir "$target"
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to remove existing junction at $target"
        }
    } else {
        Write-Host "Removing existing installed folder: $target"
        Remove-Item -Recurse -Force $target
    }
}

New-Item -ItemType Junction -Path $target -Target $repoRoot | Out-Null
Write-Host "Linked Blender $BlenderVersion extension:"
Write-Host "  $target -> $repoRoot"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Open Blender $BlenderVersion and enable 'Tame Toolkit' in Preferences > Get Extensions / Add-ons."
Write-Host "  2. After editing any .py file in this repo, press F3 > Reload Scripts in Blender (no reinstalling needed)."
