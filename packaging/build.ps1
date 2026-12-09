# BackgroundRemover - fabrique l'application .exe et son installeur (BackgroundRemover-Setup-<version>.exe).
#
# Utilisé automatiquement par GitHub (.github/workflows/release.yml) à chaque nouvelle version publiée.
# Peut aussi être lancé à la main sur un PC Windows avec Python 3.12 :
#     powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0 -Repo proprietaire/BackgroundRemover
# Résultat : build\output\BackgroundRemover-Setup-<version>.exe
param(
    [string]$Version = '0.0.0',
    [string]$Repo = '',
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Build = Join-Path $Root 'build'
$Version = $Version.TrimStart('v', 'V')
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Version invalide : '$Version' (attendu : 1.2.3)" }
function Step([string]$t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Run([string]$exe, [string[]]$argv) {
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { throw "Échec : $exe $($argv -join ' ')" }
}
New-Item -ItemType Directory -Force -Path $Build | Out-Null

# ---------------------------------------------------------------------------
Step "Version $Version (mises à jour : $Repo)"
$verPy = Join-Path $Root 'app\version.py'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($verPy, "# -*- coding: utf-8 -*-`n# Écrit par packaging/build.ps1`n__version__ = `"$Version`"`nREPO = `"$Repo`"`n", $utf8)
$v4 = "$Version.0" -replace '\.', ', '
$info = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($v4), prodvers=($v4), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040C04B0', [
      StringStruct('CompanyName', 'OSG'),
      StringStruct('FileDescription', 'BackgroundRemover'),
      StringStruct('FileVersion', '$Version'),
      StringStruct('InternalName', 'BackgroundRemover'),
      StringStruct('OriginalFilename', 'BackgroundRemover.exe'),
      StringStruct('ProductName', 'BackgroundRemover'),
      StringStruct('ProductVersion', '$Version')])]),
    VarFileInfo([VarStruct('Translation', [1036, 1200])])
  ]
)
"@
[IO.File]::WriteAllText((Join-Path $Build 'file_version_info.txt'), $info, $utf8)

# ---------------------------------------------------------------------------
Step 'Bibliothèques Python + PyInstaller'
Run $Python @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', (Join-Path $PSScriptRoot 'requirements.txt'))

# ---------------------------------------------------------------------------
Step 'Modèles fournis avec l''application'
$models = Join-Path $Build 'models'
New-Item -ItemType Directory -Force -Path $models | Out-Null
$src = Join-Path $Root 'models'
# fichiers entiers
Get-ChildItem -LiteralPath $src -File | Where-Object { $_.Name -notmatch '\.part\d+$' } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $models -Force }
# fichiers en morceaux (.part00, .part01...) réassemblés
Get-ChildItem -LiteralPath $src -File | Where-Object { $_.Name -match '\.part\d+$' } |
    Group-Object { $_.Name -replace '\.part\d+$', '' } | ForEach-Object {
        $t = Join-Path $models $_.Name
        $out = [IO.File]::Create($t)
        try {
            foreach ($p in ($_.Group | Sort-Object Name)) {
                $in = [IO.File]::OpenRead($p.FullName)
                try { $in.CopyTo($out) } finally { $in.Close() }
            }
        } finally { $out.Close() }
    }
# modèle de détourage par défaut (« Équilibré ») : inclus pour une installation qui marche hors ligne
$isnet = Join-Path $models 'isnet-general-use.onnx'
if (-not (Test-Path -LiteralPath $isnet)) {
    Write-Host 'Téléchargement de isnet-general-use.onnx (170 Mo)...'
    Invoke-WebRequest -UseBasicParsing -OutFile $isnet `
        -Uri 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx'
}
Get-ChildItem -LiteralPath $models | ForEach-Object { Write-Host ("  {0,-40} {1,8:N1} Mo" -f $_.Name, ($_.Length / 1MB)) }

# ---------------------------------------------------------------------------
Step 'Application (PyInstaller)'
$dist = Join-Path $Build 'dist'
if (Test-Path -LiteralPath $dist) { Remove-Item -LiteralPath $dist -Recurse -Force }
Run $Python @('-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', $dist, '--workpath', (Join-Path $Build 'work'),
              (Join-Path $PSScriptRoot 'BackgroundRemover.spec'))
$exe = Join-Path $dist 'BackgroundRemover\BackgroundRemover.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'BackgroundRemover.exe introuvable après PyInstaller' }

# Vérification : l'application démarre et trouve ses bibliothèques (sans ouvrir de fenêtre)
Step 'Vérification de l''application'
$env:BGREMOVER_SELFTEST = '1'
$p = Start-Process -FilePath $exe -PassThru -Wait -NoNewWindow
Remove-Item Env:\BGREMOVER_SELFTEST
if ($p.ExitCode -ne 0) {
    $log = Join-Path $env:LOCALAPPDATA 'BackgroundRemover\selftest.log'
    if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log | Write-Host }
    throw "Le test de démarrage a échoué (code $($p.ExitCode))"
}
Write-Host 'OK'

# ---------------------------------------------------------------------------
Step 'Installeur (Inno Setup)'
$iscc = @(
    (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
    (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe')
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $iscc) {
    Write-Host 'Inno Setup absent : installation (gratuite, jrsoftware.org)...'
    $is = Join-Path $env:TEMP 'innosetup.exe'
    Invoke-WebRequest -UseBasicParsing -OutFile $is -Uri 'https://jrsoftware.org/download.php/is.exe'
    Start-Process -FilePath $is -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER' -Wait
    $iscc = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
    if (-not (Test-Path -LiteralPath $iscc)) { throw 'Inno Setup n''a pas pu être installé' }
}
$output = Join-Path $Build 'output'
Run $iscc @("/DAppVersion=$Version", "/DSourceDir=$(Join-Path $dist 'BackgroundRemover')", "/DOutputDir=$output",
            (Join-Path $PSScriptRoot 'installer.iss'))
$setup = Join-Path $output "BackgroundRemover-Setup-$Version.exe"
Write-Host ''
Write-Host ("Terminé : {0}  ({1:N0} Mo)" -f $setup, ((Get-Item -LiteralPath $setup).Length / 1MB)) -ForegroundColor Green
