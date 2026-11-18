# Voix off provisoire : un WAV par segment de docs/video/narration.json (voix Windows « Hortense »).
#   powershell -ExecutionPolicy Bypass -File data\prepare\video\narration.ps1
# Sortie : livrables/video/audio/<id>.wav + durees.json (durée réelle de chaque segment).
param([string]$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$script = Get-Content -Raw -Encoding UTF8 (Join-Path $Racine "docs\video\narration.json") | ConvertFrom-Json
$sortie = Join-Path $Racine "livrables\video\audio"
New-Item -ItemType Directory -Force $sortie | Out-Null
$voix = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $voix.SelectVoice($script.voix) } catch { Write-Host "Voix $($script.voix) absente : voix par défaut." -ForegroundColor Yellow }
$voix.Rate = [int]$script.debit
$durees = [ordered]@{}
foreach ($s in $script.segments) {
  $wav = Join-Path $sortie "$($s.id).wav"
  $voix.SetOutputToWaveFile($wav)
  $voix.Speak($s.texte)
  $voix.SetOutputToNull()
  $octets = (Get-Item $wav).Length
  # En-tête WAV de 44 octets ; PCM 16 bits mono 22,05 kHz par défaut → 44 100 octets/s.
  $f = [IO.File]::OpenRead($wav); $b = New-Object byte[] 44; [void]$f.Read($b, 0, 44); $f.Close()
  $parSeconde = [BitConverter]::ToInt32($b, 28)
  $d = [math]::Round(($octets - 44) / $parSeconde, 2)
  $durees[$s.id] = $d
  $alerte = if ($d -gt $s.duree_s) { "  ⚠ plus long que la cible ($($s.duree_s) s)" } else { "" }
  Write-Host ("{0,-14} {1,6:N1} s{2}" -f $s.id, $d, $alerte)
}
$voix.Dispose()
$durees | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $sortie "durees.json")
$total = ($durees.Values | Measure-Object -Sum).Sum
Write-Host ("Total voix : {0:N1} s" -f $total)
