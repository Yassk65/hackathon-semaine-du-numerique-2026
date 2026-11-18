# Montage de la vidéo de démonstration (≤ 3 min) à partir de :
#   docs/video/narration.json           segments, durées cibles, légendes
#   livrables/video/audio/*.wav         voix off (narration.ps1)
#   livrables/video/brut/*.mp4 + marqueurs.json   écrans (enregistrer.mjs)
#   docs/video/telephone.mp4 (facultatif) : vraie vidéo de téléphone, remplace le segment PWA simulé
# Sortie : livrables/demo-3min.mp4 + livrables/demo-3min.srt
#   powershell -ExecutionPolicy Bypass -File data\prepare\video\monter.ps1
param([string]$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path)
$ErrorActionPreference = "Stop"
$video = Join-Path $Racine "livrables\video"
$tmp = Join-Path $video "tmp"
New-Item -ItemType Directory -Force $tmp | Out-Null
$script = Get-Content -Raw -Encoding UTF8 (Join-Path $Racine "docs\video\narration.json") | ConvertFrom-Json
$marq = Get-Content -Raw (Join-Path $video "brut\marqueurs.json") | ConvertFrom-Json
$telephone = Join-Path $Racine "docs\video\telephone.mp4"
$police = "C\:/Windows/Fonts/segoeui.ttf"
$policeGras = "C\:/Windows/Fonts/segoeuib.ttf"
$fond = "0x0f3d2e"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Duree-Wav($chemin) {
  $f = [IO.File]::OpenRead($chemin); $b = New-Object byte[] 44; [void]$f.Read($b, 0, 44); $f.Close()
  return ((Get-Item $chemin).Length - 44) / [BitConverter]::ToInt32($b, 28)
}
function Fmt([double]$s) { return $s.ToString("0.###", [Globalization.CultureInfo]::InvariantCulture) }
function Srt-Temps([double]$s) { $t = [TimeSpan]::FromSeconds($s); return "{0:00}:{1:00}:{2:00},{3:000}" -f [int][math]::Floor($t.TotalHours), $t.Minutes, $t.Seconds, $t.Milliseconds }

$liste = @(); $srt = @(); $horloge = 0.0; $n = 0
Push-Location $tmp
try {
  foreach ($s in $script.segments) {
    $n++
    $wav = Join-Path $video "audio\$($s.id).wav"
    $voix = Duree-Wav $wav
    $D = [math]::Max([double]$s.duree_s, $voix + 0.8)
    [IO.File]::WriteAllText((Join-Path $tmp "leg_$n.txt"), $s.legende, $utf8)
    $bandeau = "drawbox=x=0:y=ih-74:w=iw:h=74:color=black@0.62:t=fill," +
               "drawtext=fontfile='$police':textfile=leg_$n.txt:fontcolor=white:fontsize=26:x=(w-text_w)/2:y=h-50"
    $sortie = "seg_$n.mp4"
    $commun = @("-y", "-loglevel", "error")
    if ($s.ecran -eq "carton") {
      [IO.File]::WriteAllText((Join-Path $tmp "titre.txt"), "Assainissement de Ouaga", $utf8)
      [IO.File]::WriteAllText((Join-Path $tmp "sous.txt"), "Signaler · vérifier · planifier · simuler · décider", $utf8)
      $vf = "drawtext=fontfile='$policeGras':textfile=titre.txt:fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h/2-90," +
            "drawtext=fontfile='$police':textfile=sous.txt:fontcolor=0xa7f3d0:fontsize=30:x=(w-text_w)/2:y=h/2+10,$bandeau"
      & ffmpeg @commun -f lavfi -i "color=c=$($fond):s=1280x720:r=30:d=$(Fmt $D)" -i $wav `
        -filter_complex "[0:v]$vf[v];[1:a]apad,atrim=0:$(Fmt $D)[a]" -map "[v]" -map "[a]" `
        -c:v libx264 -pix_fmt yuv420p -preset veryfast -crf 22 -c:a aac -b:a 128k -ar 44100 -ac 2 $sortie
    } else {
      $source = if ($s.ecran -eq "pwa") { Join-Path $video "brut\pwa.mp4" } else { Join-Path $video "brut\dashboard.mp4" }
      $m = $marq.($s.id)
      $debut = [double]$m.debut; $fin = [double]$m.fin
      if ($s.ecran -eq "pwa" -and (Test-Path $telephone)) { $source = $telephone; $debut = 0; $fin = 99999 }
      $longueur = [math]::Max($fin - $debut, 0.5)
      $facteur = [math]::Max($longueur / $D, 1.0)   # > 1 : on accélère pour tenir la durée
      $cadre = if ($s.ecran -eq "pwa") {
        "scale=-2:640,pad=1280:720:(ow-iw)/2:18:color=$fond"
      } else { "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=$fond" }
      $vitesse = if ($facteur -gt 1.02) { "setpts=(PTS-STARTPTS)/$(Fmt $facteur)," } else { "setpts=PTS-STARTPTS," }
      $vf = "[0:v]trim=start=$(Fmt $debut):duration=$(Fmt $longueur),$vitesse$cadre,fps=30,tpad=stop_mode=clone:stop_duration=$(Fmt $D),trim=duration=$(Fmt $D),$bandeau[v]"
      & ffmpeg @commun -i $source -i $wav -filter_complex "$vf;[1:a]apad,atrim=0:$(Fmt $D)[a]" -map "[v]" -map "[a]" `
        -c:v libx264 -pix_fmt yuv420p -preset veryfast -crf 22 -c:a aac -b:a 128k -ar 44100 -ac 2 $sortie
      if ($facteur -gt 1.02) { Write-Host ("  {0} accéléré ×{1:N1}" -f $s.id, $facteur) }
    }
    if ($LASTEXITCODE -ne 0) { throw "ffmpeg a échoué sur $($s.id)" }
    $liste += "file '$sortie'"
    $srt += "$n`r`n$(Srt-Temps $horloge) --> $(Srt-Temps ($horloge + $voix))`r`n$($s.texte)`r`n"
    Write-Host ("{0,-14} {1,5:N1} s (voix {2:N1} s)" -f $s.id, $D, $voix)
    $horloge += $D
  }
  [IO.File]::WriteAllLines((Join-Path $tmp "liste.txt"), $liste, $utf8)
  $final = Join-Path $Racine "livrables\demo-3min.mp4"
  & ffmpeg -y -loglevel error -f concat -safe 0 -i liste.txt -c copy -movflags +faststart $final
  if ($LASTEXITCODE -ne 0) { throw "concaténation échouée" }
  [IO.File]::WriteAllText((Join-Path $Racine "livrables\demo-3min.srt"), ($srt -join "`r`n"), $utf8)
} finally { Pop-Location }
$d = & ffprobe -v error -show_entries format=duration -of csv=p=0 $final
Write-Host ("Vidéo : {0}  ({1:N1} s)" -f $final, [double]::Parse($d, [Globalization.CultureInfo]::InvariantCulture))
