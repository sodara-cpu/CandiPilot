# CandiPilot : installe l'extension dans %USERPROFILE%\CandiPilot\extension et la tient à jour toute seule (toutes les 30 min).
# Usage (PowerShell) : irm __BASE__/install/windows.ps1 | iex
$ErrorActionPreference = 'Stop'
$Dir = Join-Path $env:USERPROFILE 'CandiPilot'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Set-Content -Path (Join-Path $Dir 'base_url') -Value '__BASE__' -Encoding ASCII

$update = @'
$ErrorActionPreference = 'Stop'
$Dir = Join-Path $env:USERPROFILE 'CandiPilot'
$Base = (Get-Content (Join-Path $Dir 'base_url') -Raw).Trim()
$Tmp = Join-Path $env:TEMP ('candipilot-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $Tmp | Out-Null
try {
  Invoke-WebRequest "$Base/extension.zip" -OutFile "$Tmp\e.zip" -UseBasicParsing
  Expand-Archive "$Tmp\e.zip" -DestinationPath $Tmp -Force
  $Src = Join-Path $Tmp 'candipilot-extension'; $Dst = Join-Path $Dir 'extension'
  $New = (Get-Content "$Src\manifest.json" -Raw | ConvertFrom-Json).version
  $Old = ''; if (Test-Path "$Dst\manifest.json") { $Old = (Get-Content "$Dst\manifest.json" -Raw | ConvertFrom-Json).version }
  if ($New -and $New -ne $Old) {
    New-Item -ItemType Directory -Force -Path $Dst | Out-Null
    Get-ChildItem $Src -Exclude 'manifest.json' | Copy-Item -Destination $Dst -Recurse -Force
    Copy-Item "$Src\manifest.json" $Dst -Force      # en dernier : l'extension se recharge avec tous ses fichiers
    Add-Content (Join-Path $Dir 'update.log') "$(Get-Date -Format s) extension $Old -> $New"
  }
} finally { Remove-Item $Tmp -Recurse -Force -ErrorAction SilentlyContinue }
'@
$UpdatePath = Join-Path $Dir 'update.ps1'
Set-Content -Path $UpdatePath -Value $update -Encoding UTF8
& powershell -NoProfile -ExecutionPolicy Bypass -File $UpdatePath

$Action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$UpdatePath`""
$Every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 30)
$Logon = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName 'CandiPilot - mise a jour' -Action $Action -Trigger @($Every, $Logon) -Force | Out-Null

Write-Host ""
Write-Host "CandiPilot est installe dans : $Dir\extension"
Write-Host "Mises a jour automatiques : toutes les 30 minutes."
Write-Host "Derniere etape, une seule fois : dans Chrome, chrome://extensions, Mode developpeur, retire l'ancienne CandiPilot,"
Write-Host "puis « Charger l'extension non empaquetee » et choisis ce dossier."
Start-Process explorer.exe "$Dir\extension"
