# =============================================================================
#  ios-ia pour Windows — l'installation en une seule commande
#
#    iex ((irm https://raw.githubusercontent.com/alexmarceauprevost812-source/ia-system/main/install.ps1) -replace '^\uFEFF','')
#
#  ou, depuis une copie du dépôt :
#    powershell -ExecutionPolicy Bypass -File install.ps1
#
#  Ce que ça fait (tout dans TON compte, sans droits d'administrateur) :
#  ou, depuis le kit USB : double-clic sur INSTALLER.cmd (marche sans Internet).
#
#  Ce que ça fait (tout dans TON compte, sans droits d'administrateur) :
#    1. vérifie Python 3.11+ ; s'il manque, l'installe avec winget, ou sinon
#       avec l'installateur officiel de python.org (signature vérifiée) ;
#    2. télécharge ios-ia (git s'il est là, sinon l'archive ZIP de GitHub) ;
#    3. l'installe dans son propre dossier : %LOCALAPPDATA%\ios-ia ;
#    4. ajoute ios-ia au menu Démarrer, l'îlot au démarrage de Windows, et la
#       commande « ios-ia » dans le terminal.
#  Relancer la même commande = mettre ios-ia à jour.
#  Pour tout enlever :  & "$env:LOCALAPPDATA\ios-ia\app\install.ps1" -Desinstaller
#
#  Rien n'est envoyé nulle part. Tes réglages et ton journal restent dans
#  %APPDATA%\ios-ia. ios-ia demande toujours ta permission avant une action
#  sensible.
#
#  (Pas de « exit » dans ce fichier : lancé par « irm … | iex », il fermerait
#  la fenêtre PowerShell de la personne. On utilise « return » et « throw ».)
# =============================================================================
param(
    [switch]$Desinstaller,
    [switch]$SansIlot,
    [switch]$DejaRelance,
    [string]$Branche = "main",
    #  Dossier du kit USB (INSTALLER.cmd le donne) : Python, code et paquets
    #  sont pris sur la clé, sans Internet.
    [string]$Kit = ""
)
#  Lancé par « irm … | iex », ce script tourne DANS la session de la personne :
#  ses préférences sont remises comme avant à la fin (bloc finally).
$AncienErreurs = $ErrorActionPreference
$AncienneProgression = $ProgressPreference
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try {

$Depot   = "https://github.com/alexmarceauprevost812-source/ia-system"
$Base    = Join-Path $env:LOCALAPPDATA "ios-ia"
$App     = Join-Path $Base "app"
$Venv    = Join-Path $Base "env"
$Bin     = Join-Path $Base "bin"
$Menu    = Join-Path ([Environment]::GetFolderPath("Programs")) "ios-ia.lnk"
$MenuIlot = Join-Path ([Environment]::GetFolderPath("Programs")) "ios-ia (ilot).lnk"
$Demarre = Join-Path ([Environment]::GetFolderPath("Startup")) "ios-ia (ilot).lnk"
$Bureau  = Join-Path ([Environment]::GetFolderPath("Desktop")) "ios-ia.lnk"

function Titre($t) { Write-Host "`n» $t" -ForegroundColor DarkYellow }
function Ok($t)    { Write-Host "  ✓ $t" -ForegroundColor Green }
function Info($t)  { Write-Host "  $t" -ForegroundColor Gray }
function Erreur($t) { Write-Host "erreur : $t" -ForegroundColor Red; throw "ios-ia : $t" }

Write-Host ""
Write-Host "  ios-ia  ·  ton ordi, avec l'IA au centre  ·  Produit du Québec" -ForegroundColor DarkYellow
Write-Host ""

# --- Désinstaller ------------------------------------------------------------
if ($Desinstaller) {
    $ok = Read-Host "Enlever ios-ia de cet ordinateur ? (o/N)"
    if ($ok -notmatch '^(o|oui|y|yes)$') { Info "Rien n'a été changé."; return }
    Get-Process pythonw, python -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -like "$Venv*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    foreach ($f in @($Menu, $MenuIlot, $Demarre, $Bureau)) { if (Test-Path $f) { Remove-Item $f -Force } }
    $chemin = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($chemin) {
        $nouveau = ($chemin -split ';' | Where-Object { $_ -and ($_ -ne $Bin) }) -join ';'
        [Environment]::SetEnvironmentVariable("Path", $nouveau, "User")
    }
    if (Test-Path $Base) { Remove-Item $Base -Recurse -Force }
    Ok "ios-ia est enlevé."
    Info "Tes réglages et ton journal sont gardés dans $env:APPDATA\ios-ia (supprime ce dossier si tu n'en veux plus)."
    return
}

# --- 1. Python 3.11 ou plus récent ------------------------------------------
Titre "Python"
function Trouver-Python {
    $essais = @(
        @("py", "-3.13"), @("py", "-3.12"), @("py", "-3.11"), @("py", "-3"),
        @("python", $null),
        @((Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"), $null),
        @((Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"), $null)
    )
    foreach ($e in $essais) {
        $exe, $opt = $e
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue) -and -not (Test-Path $exe)) { continue }
        # Le faux « python » de Windows ouvre le Microsoft Store : on l'évite.
        $vrai = (Get-Command $exe -ErrorAction SilentlyContinue).Source
        if ($vrai -like "*WindowsApps*") { continue }
        $opts = @(); if ($opt) { $opts += $opt }
        $opts += @("-c", "import sys,tkinter;print(sys.executable if sys.version_info>=(3,11) else '')")
        try { $sortie = (& $exe @opts 2>$null | Select-Object -Last 1) } catch { continue }
        if ($sortie -and (Test-Path $sortie)) { return $sortie }
    }
    return $null
}
#  Installateur officiel de python.org, utilisé si winget manque ou est brisé
#  (ex. erreur 0x8a15000f), ou pris directement sur la clé USB du kit.
$PythonVersion = "3.13.17"
$PythonUrl     = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-amd64.exe"
function Installer-Python-Officiel {
    $exe = $null
    if ($Kit) {
        $exe = Get-ChildItem (Join-Path $Kit "python") -Filter "python-*-amd64.exe" -ErrorAction SilentlyContinue |
            Select-Object -First 1 -ExpandProperty FullName
        if ($exe) { Info "Installateur Python trouvé sur la clé : $exe" }
    }
    if (-not $exe) {
        $exe = Join-Path $env:TEMP "python-$PythonVersion-amd64.exe"
        Info "Téléchargement de Python $PythonVersion depuis python.org…"
        try { Invoke-WebRequest $PythonUrl -OutFile $exe -UseBasicParsing }
        catch { Info "Téléchargement impossible : $($_.Exception.Message)"; return }
    }
    $sig = Get-AuthenticodeSignature $exe
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        Info "L'installateur Python n'est pas signé par la Python Software Foundation : on ne le lance pas."
        return
    }
    Info "Installation de Python $PythonVersion pour ton compte (1 à 2 minutes)…"
    $p = Start-Process $exe -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_tcltk=1", "Include_launcher=1", "Include_test=0" -Wait -PassThru
    if ($p.ExitCode -ne 0) { Info "L'installateur Python a terminé avec le code $($p.ExitCode)." }
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
}
$Python = Trouver-Python
if (-not $Python) {
    Info "Python 3.11 ou plus récent est nécessaire (gratuit, open source)."
    $ok = Read-Host "L'installer maintenant, pour ton compte seulement ? (o/N)"
    if ($ok -match '^(o|oui|y|yes)$') {
        if (-not $Kit -and (Get-Command winget -ErrorAction SilentlyContinue)) {
            winget install -e --id Python.Python.3.12 --scope user --source winget --accept-package-agreements --accept-source-agreements
            $Python = Trouver-Python
            if (-not $Python) { Info "winget n'a pas réussi : on passe par l'installateur officiel de python.org." }
        }
        if (-not $Python) { Installer-Python-Officiel; $Python = Trouver-Python }
    }
    if (-not $Python) { Erreur "Installe Python 3.12 depuis https://www.python.org/downloads/ (coche « Add python.exe to PATH »), puis relance cette commande." }
}
Ok "Python trouvé : $Python"

# --- 2. Le code d'ios-ia -----------------------------------------------------
Titre "ios-ia"
New-Item -ItemType Directory -Force -Path $Base | Out-Null
$git = Get-Command git -ErrorAction SilentlyContinue
$KitZip = if ($Kit) { Join-Path $Kit "ia-system.zip" } else { "" }
if ($KitZip -and (Test-Path $KitZip)) {
    $tmp = Join-Path $env:TEMP "ios-ia-kit"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $KitZip -DestinationPath $tmp -Force
    $racine = Get-ChildItem $tmp -Recurse -Filter "pyproject.toml" | Select-Object -First 1
    if (-not $racine) { Erreur "ia-system.zip sur la clé ne contient pas ios-ia." }
    if (Test-Path $App) { Remove-Item $App -Recurse -Force }
    Move-Item $racine.DirectoryName $App
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Ok "Code copié depuis la clé USB"
} elseif ($git -and (Test-Path (Join-Path $App ".git"))) {
    $avant = git -C $App rev-parse HEAD
    # Le dépôt a changé de nom (ios-ia → ia-system) : on suit la nouvelle adresse.
    git -C $App remote set-url origin $Depot 2>$null
    git -C $App pull --ff-only --quiet
    if ($LASTEXITCODE -ne 0) { Erreur "mise à jour impossible (git pull)." }
    Ok "Code mis à jour"
    #  L'installateur lui-même a changé : on relance la NOUVELLE version, une fois,
    #  pour que la mise à jour soit complète du premier coup.
    $apres = git -C $App rev-parse HEAD
    if (-not $DejaRelance -and $avant -ne $apres) {
        $changes = git -C $App diff --name-only $avant $apres
        if ($changes -contains "install.ps1") {
            Info "L'installateur a été mis à jour : on continue avec sa nouvelle version."
            $relance = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $App "install.ps1"), "-DejaRelance")
            if ($SansIlot) { $relance += "-SansIlot" }
            & powershell @relance
            return
        }
    }
} elseif ($git) {
    if (Test-Path $App) { Remove-Item $App -Recurse -Force }
    git clone --depth 1 --branch $Branche --quiet $Depot $App
    if ($LASTEXITCODE -ne 0) { Erreur "téléchargement impossible (git clone)." }
    Ok "Code téléchargé"
} else {
    $zip = Join-Path $env:TEMP "ios-ia.zip"
    $tmp = Join-Path $env:TEMP "ios-ia-zip"
    Invoke-WebRequest "$Depot/archive/refs/heads/$Branche.zip" -OutFile $zip -UseBasicParsing
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip -DestinationPath $tmp -Force
    if (Test-Path $App) { Remove-Item $App -Recurse -Force }
    Move-Item (Get-ChildItem $tmp | Select-Object -First 1).FullName $App
    Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Ok "Code téléchargé (archive ZIP)"
}

# --- 3. Son propre environnement Python --------------------------------------
Titre "Installation"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Erreur "impossible de créer l'environnement Python." }
}
$Py  = Join-Path $Venv "Scripts\python.exe"
$Pyw = Join-Path $Venv "Scripts\pythonw.exe"
#  Avec le kit USB : les paquets (Pillow, psutil, setuptools) viennent du dossier
#  « roues » de la clé. Sinon, ou s'il en manque un, ils viennent d'Internet.
$Roues = if ($Kit) { Join-Path $Kit "roues" } else { "" }
$HorsLigne = @()
if ($Roues -and (Test-Path $Roues)) { $HorsLigne = @("--no-index", "--find-links", $Roues) }
if (-not $HorsLigne) { & $Py -m pip install --upgrade pip --quiet --disable-pip-version-check }
& $Py -m pip install @HorsLigne --upgrade --force-reinstall --no-deps --quiet --disable-pip-version-check $App
& $Py -m pip install @HorsLigne --quiet --disable-pip-version-check $App
if ($LASTEXITCODE -ne 0 -and $HorsLigne) {
    Info "Un paquet manque sur la clé : on essaie avec Internet."
    & $Py -m pip install --quiet --disable-pip-version-check $App
}
if ($LASTEXITCODE -ne 0) { Erreur "l'installation d'ios-ia a échoué (pip)." }
& (Join-Path $Venv "Scripts\ios-ia.exe") --maj-permissions | Out-Null
Ok "ios-ia installé dans $Base"

# --- 4. Menu Démarrer, îlot au démarrage, commande « ios-ia » ----------------
Titre "Raccourcis"
# L'icône est copiée sous un nom qui change avec son contenu : Windows garde les
# icônes en mémoire par chemin, alors un nouveau logo prend un nouveau nom.
$Source = Join-Path $App "src\ios_ia\icones\ios-ia.ico"
$Icone = $Source
if (Test-Path $Source) {
    $empreinte = (Get-FileHash $Source -Algorithm SHA256).Hash.Substring(0, 8).ToLower()
    $Icone = Join-Path $Base "ios-ia-$empreinte.ico"
    if (-not (Test-Path $Icone)) {
        Get-ChildItem $Base -Filter "ios-ia-*.ico" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Copy-Item $Source $Icone -Force
    }
}
$Shell = New-Object -ComObject WScript.Shell
function Raccourci($fichier, $arguments, $description, $touche = "") {
    $l = $Shell.CreateShortcut($fichier)
    $l.TargetPath = $Pyw
    $l.Arguments = $arguments
    $l.WorkingDirectory = $env:USERPROFILE
    $l.Description = $description
    if ($touche) { $l.Hotkey = $touche }
    if (Test-Path $Icone) { $l.IconLocation = $Icone }
    $l.Save()
}
# --execute : les actions sont réelles, mais chaque action sensible demande ta permission.
Raccourci $Menu "-m ios_ia.gui --provider hybride --execute" "ios-ia — ton ordi, avec l'IA au centre"
Ok "ios-ia est dans le menu Démarrer"
Raccourci $Bureau "-m ios_ia.gui --provider hybride --execute" "ios-ia — ton ordi, avec l'IA au centre"
Ok "ios-ia est sur le bureau, avec son logo"
if (-not $SansIlot) {
    Raccourci $Demarre "-m ios_ia.gui --provider hybride --execute --ilot" "L'îlot ios-ia, en haut au centre"
    Ok "L'îlot ios-ia s'ouvrira au démarrage de Windows"
    # Ctrl+Alt+I, n'importe où : ouvre la pastille, prête pour écrire (une seule
    # pastille : la 2e passe la main à la première).
    Raccourci $MenuIlot "-m ios_ia.gui --provider hybride --execute --ilot" "Ouvrir la pastille ios-ia (Ctrl+Alt+I)" "CTRL+ALT+I"
    Ok "Ctrl+Alt+I ouvre la pastille ios-ia (et « ios-ia (îlot) » est dans le menu Démarrer)"
} else {
    foreach ($f in @($Demarre, $MenuIlot)) { if (Test-Path $f) { Remove-Item $f -Force } }
}

New-Item -ItemType Directory -Force -Path $Bin | Out-Null
Set-Content -Encoding ASCII (Join-Path $Bin "ios-ia.cmd") "@`"%LOCALAPPDATA%\ios-ia\env\Scripts\ios-ia.exe`" --provider hybride %*"
Set-Content -Encoding ASCII (Join-Path $Bin "ios-ia-maj.cmd") "@powershell -NoProfile -ExecutionPolicy Bypass -File `"%LOCALAPPDATA%\ios-ia\app\install.ps1`" %*"
$chemin = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not $chemin) { $chemin = "" }
if (($chemin -split ';') -notcontains $Bin) {
    [Environment]::SetEnvironmentVariable("Path", ($chemin.TrimEnd(';') + ";" + $Bin).TrimStart(';'), "User")
}
Ok "Commandes « ios-ia » et « ios-ia-maj » (dans un nouveau terminal)"

# Demande à Windows de relire les icônes (sinon l'ancien logo reste jusqu'au redémarrage).
try { Start-Process "ie4uinit.exe" -ArgumentList "-show" -WindowStyle Hidden -ErrorAction Stop } catch { }

# --- Le cerveau -------------------------------------------------------------
Titre "Cerveau de l'IA"
if (Get-Command claude -ErrorAction SilentlyContinue) { Ok "Claude Code trouvé : ios-ia l'utilisera en premier" }
else { Info "Claude Code absent : ios-ia utilisera l'IA locale (Ollama) ou ses règles hors ligne." }
#  Kit USB : installe Ollama (IA locale) et copie le modèle depuis la clé, si besoin.
$OllamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
function Ollama-Trouve { return ((Get-Command ollama -ErrorAction SilentlyContinue) -or (Test-Path $OllamaExe)) }
if ($Kit -and (Test-Path (Join-Path $Kit "ollama"))) {
    $KitOllama = Join-Path $Kit "ollama"
    $setup = Join-Path $KitOllama "OllamaSetup.exe"
    if (-not (Ollama-Trouve) -and (Test-Path $setup)) {
        $sig = Get-AuthenticodeSignature $setup
        if ($sig.Status -eq "Valid" -and $sig.SignerCertificate.Subject -match "Ollama") {
            Info "Installation d'Ollama (IA locale) depuis la clé (1 à 3 minutes)…"
            #  On attend seulement l'installateur (pas Ollama, qu'il lance à la fin et qui reste ouvert).
            $p = Start-Process $setup -ArgumentList "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES" -PassThru
            $p.WaitForExit()
            $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
            if (Ollama-Trouve) { Ok "Ollama installé" } else { Info "Ollama ne s'est pas installé." }
        } else { Info "OllamaSetup.exe sur la clé n'est pas signé par Ollama : on ne le lance pas." }
    }
    $modelesKit = Join-Path $KitOllama "models"
    if (Test-Path $modelesKit) {
        $modelesPc = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $env:USERPROFILE ".ollama\models" }
        Info "Copie du modèle d'IA locale depuis la clé (quelques minutes, ~2 Go)…"
        New-Item -ItemType Directory -Force -Path $modelesPc | Out-Null
        #  /XC /XN /XO : ne recopie pas ce qui est déjà là ; robocopy renvoie < 8 si tout va bien.
        robocopy $modelesKit $modelesPc /E /XC /XN /XO /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -lt 8) { Ok "Modèle llama3.2:3b copié" } else { Info "La copie du modèle a échoué (robocopy $LASTEXITCODE)." }
        $global:LASTEXITCODE = 0
    }
    if (Ollama-Trouve) {
        try { Invoke-WebRequest "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 2 | Out-Null }
        catch {
            $o = if (Test-Path $OllamaExe) { $OllamaExe } else { "ollama" }
            Start-Process $o -ArgumentList "serve" -WindowStyle Hidden
            Start-Sleep -Seconds 4
        }
    }
}
try {
    Invoke-WebRequest "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 2 | Out-Null
    Ok "Ollama (IA locale) répond"
} catch { Info "Ollama absent : facultatif (https://ollama.com) pour une IA 100 % sur ton PC." }

# --- C'est prêt ---------------------------------------------------------------
if (-not $SansIlot) {
    Get-Process pythonw -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -like "$Venv*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Process $Pyw -ArgumentList "-m ios_ia.gui --provider hybride --execute --ilot"
}
Write-Host ""
Write-Host "  ios-ia est prêt." -ForegroundColor Green
Info "• Ctrl+Alt+I ouvre la pastille ios-ia, n'importe où. Ou ouvre ios-ia dans le menu Démarrer."
Info "• Mettre à jour : ios-ia-maj   ·   Tout enlever : ios-ia-maj -Desinstaller"
Write-Host ""

} finally {
    $ErrorActionPreference = $AncienErreurs
    $ProgressPreference = $AncienneProgression
}
