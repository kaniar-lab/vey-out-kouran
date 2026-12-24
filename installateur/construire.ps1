# Assemble le logiciel avec le Python officiel, puis fabrique l'installateur dans sortie\
param([string]$Python = '3.14.11')
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$racine = Split-Path $PSScriptRoot; $sortie = "$racine\sortie"; $paquet = "$sortie\paquet"
if (Test-Path $sortie) { Remove-Item $sortie -Recurse -Force }
New-Item -ItemType Directory "$paquet\app" | Out-Null

$zip = "$sortie\python.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$Python/python-$Python-embeddable-amd64.zip" -OutFile $zip
Expand-Archive $zip "$paquet\python"
foreach ($f in 'pythonw.exe', 'python.exe') {
    $s = Get-AuthenticodeSignature "$paquet\python\$f"
    if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation') { throw "Signature de $f invalide" }
}
$pth = Get-ChildItem "$paquet\python\python*._pth"
Set-Content $pth.FullName (@("$($pth.BaseName).zip", '.', '..\app') -join "`r`n") -Encoding ascii

foreach ($f in 'VeyOutKouran.pyw', 'coeur.py', 'serveur.py', 'tarifs.py', 'windows.py', 'tableau.html', 'tarifs-initiaux.json', 'eclair-euro.ico', 'LISEZMOI.txt', 'LICENSE') { Copy-Item "$racine\$f" "$paquet\app" }
New-Item -ItemType Directory "$paquet\app\logo" | Out-Null
Copy-Item "$racine\logo\logo-ecran.png", "$racine\logo\logo-ecran-nuit.png" "$paquet\app\logo"
Copy-Item "$racine\polices" "$paquet\app\polices" -Recurse

$version = [regex]::Match((Get-Content "$racine\coeur.py" -Raw -Encoding UTF8), 'VERSION = "([\d.]+)"').Groups[1].Value
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 est introuvable : https://jrsoftware.org/isdl.php' }
& $iscc /Qp "/DVersion=$version" "$PSScriptRoot\VeyOutKouran.iss"
if ($LASTEXITCODE) { throw 'Compilation refusée' }
Get-ChildItem "$sortie\*.exe" | ForEach-Object { "$($_.Name)  $([math]::Round($_.Length / 1MB, 1)) Mo  SHA256 $((Get-FileHash $_).Hash)" }
