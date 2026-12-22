param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    python -m venv (Join-Path $Root ".venv")
}

& $Python -m pip install --disable-pip-version-check --quiet `
    -r (Join-Path $Root "requirements-dev.txt")
if (-not $SkipTests) {
    & $Python -B -m pytest (Join-Path $Root "tests")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Push-Location $Root
try {
    New-Item -ItemType Directory -Path (Join-Path $Root "build") -Force | Out-Null
    $Log = Join-Path $Root "build\pyinstaller-windows.log"
    $OldErrorPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $Python -m PyInstaller --noconfirm --clean `
        --distpath (Join-Path $Root "dist") `
        --workpath (Join-Path $Root "build\pyinstaller") `
        (Join-Path $Root "packaging\pyinstaller\spider_solitaire.spec") *> $Log
    $BuildExit = $LASTEXITCODE
    $ErrorActionPreference = $OldErrorPreference
    if ($BuildExit -ne 0) {
        Get-Content -LiteralPath $Log -Tail 80
        exit $BuildExit
    }
    Get-Content -LiteralPath $Log -Tail 8

    $Release = Join-Path $Root "release"
    New-Item -ItemType Directory -Path $Release -Force | Out-Null
    $PortableDir = Join-Path $Root "dist\SpiderSolitaire"
    Copy-Item -LiteralPath (Join-Path $Root "packaging\windows_portable_README.txt") `
        -Destination (Join-Path $PortableDir "README-PORTABLE.txt") -Force
    $Zip = Join-Path $Release "SpiderSolitaire-Windows-Portable-x64.zip"
    if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
    Compress-Archive -Path $PortableDir `
        -DestinationPath $Zip -CompressionLevel Optimal
    $Hash = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash
    Set-Content -LiteralPath (Join-Path $Release "SHA256SUMS.txt") `
        -Value "$Hash  SpiderSolitaire-Windows-Portable-x64.zip" -Encoding ASCII
    Write-Host "Windows portable package: $Zip"
}
finally {
    Pop-Location
}
