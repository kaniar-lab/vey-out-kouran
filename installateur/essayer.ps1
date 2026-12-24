# Essai complet sur un Windows neuf : installer, lancer, mesurer, réinstaller, désinstaller.
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$exe = (Get-ChildItem "$(Split-Path $PSScriptRoot)\sortie\Installer-*.exe").FullName
$app = "$env:LOCALAPPDATA\Programs\VeyOutKouran"; $u = 'http://127.0.0.1:47615/'; $h = @{ 'X-Kouran' = '1' }
function Verifier($ok, $quoi) { if (-not $ok) { Get-Content "$env:LOCALAPPDATA\VeyOutKouran\journal.log" -EA SilentlyContinue; throw "ECHEC : $quoi" }; "ok  $quoi" }
function Actifs { @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object CommandLine -like '*VeyOutKouran*').Count }
function Lancer { Start-Process "$app\python\pythonw.exe" "`"$app\app\VeyOutKouran.pyw`" --discret"; Start-Sleep 12 }
function Lire($p) { (Invoke-WebRequest -UseBasicParsing ($u + $p) -TimeoutSec 10).Content | ConvertFrom-Json }
function Envoyer($p, $o) { Invoke-WebRequest -UseBasicParsing -Method Post -Headers $h -Body ($o | ConvertTo-Json) ($u + $p) | Out-Null }

Start-Process $exe '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
Verifier (Test-Path "$app\python\pythonw.exe") 'fichiers installés'
Verifier (@(Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Filter '*out kouran.lnk').Count -eq 1) 'raccourci du menu Démarrer'
Lancer
Verifier ((Actifs) -eq 1) 'logiciel lancé'
Verifier ((Invoke-WebRequest -UseBasicParsing $u).StatusCode -eq 200) 'tableau de bord'
foreach ($p in 'favicon.ico', 'logo-ecran.png', 'logo-ecran-nuit.png', 'polices/barlow-latin-400-normal.woff2') { Verifier ((Invoke-WebRequest -UseBasicParsing ($u + $p)).StatusCode -eq 200) $p }
$r = Lire 'api/reglages'; Verifier (-not $r.pret) "accueil proposé ($($r.type_pc), $($r.cpu))"
Verifier ((Lire 'api/direct').watts -gt 5) 'puissance estimée'
Envoyer 'api/reglages' @{ pret = $true; type_pc = 'portable'; offre = 'edf-reunion'; demarrage = $true }
$r = Lire 'api/reglages'; Verifier ($r.pret -and $r.cpu_max -le 60 -and $r.demarrage) 'premier réglage enregistré'
$t = Lire 'api/tarifs'; "sources : $($t.sources | ConvertTo-Json -Compress)"
$avant = (Lire 'api/periode?genre=jour').periode.sec

Start-Process $exe '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
Verifier ((Actifs) -eq 0) 'mise à jour : ancien arrêté proprement'
Lancer
Verifier ((Lire 'api/periode?genre=jour').periode.sec -ge $avant -and (Lire 'api/reglages').pret) 'mise à jour : historique et réglages gardés'

$d = (Get-ChildItem "$app\unins*.exe").FullName
Start-Process $d '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait; Start-Sleep 5
Verifier ((Actifs) -eq 0 -and -not (Test-Path "$app\python\pythonw.exe")) 'désinstallé'
Verifier (-not (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -EA SilentlyContinue).VeyOutKouran) 'démarrage automatique retiré'
Verifier (Test-Path "$env:LOCALAPPDATA\VeyOutKouran\consommation.db") 'historique conservé'
