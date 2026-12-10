# Sube la rama actual y abre su PR (o reconoce el que ya existe). La salida del push se muestra
# COMPLETA y se comprueba en el remoto contra HEAD: el 2026-10-05 diez commits "empujados" nunca
# llegaron porque `-q` y un `Select` escondieron un "Everything up-to-date".
param(
    [Parameter(Mandatory)][string]$Title,
    [Parameter(Mandatory)][string]$BodyFile,
    [string]$Branch
)
$ErrorActionPreference = "Stop"
$ProgressPreference = 'SilentlyContinue'
Set-Location (git rev-parse --show-toplevel)
if (-not $Branch) { $Branch = (git branch --show-current) }
if (-not $Branch -or $Branch -eq "main") { throw "No se abre un PR desde main ni sin rama (rama actual: '$Branch')." }
if (-not (Test-Path $BodyFile)) { throw "No existe el cuerpo del PR: $BodyFile" }

$pushOut = git push -u origin $Branch 2>&1
$pushCode = $LASTEXITCODE
$pushOut | ForEach-Object { "$_" }
if ($pushCode -ne 0) { throw "git push fallo (codigo $pushCode)." }
# La rama remota tiene que apuntar a lo mismo que HEAD: que exista no basta (una rama vieja pasa).
$local = (git rev-parse HEAD).Trim()
$remote = git ls-remote origin "refs/heads/$Branch"
if (-not $remote) { throw "La rama $Branch NO llegó a origin." }
$remoteHash = $remote.Split("`t")[0]
if ($remoteHash -ne $local) { throw "origin/$Branch ($($remoteHash.Substring(0, 7))) NO coincide con HEAD ($($local.Substring(0, 7)))." }
"Rama en origin: $($remoteHash.Substring(0, 7))  $Branch (= HEAD)"

# Si ya hay un PR abierto de la rama, no se crea otro: el push ya lo actualizo.
$existing = gh pr list -R DovaCrii/AeroControl --head $Branch --state open --json number --jq '.[0].number'
if ($LASTEXITCODE -ne 0) { throw "gh pr list fallo (codigo $LASTEXITCODE)." }
if ($existing) {
    "El PR ya existia (el push lo actualizo)."
    "PR numero: $existing"
    exit 0
}
$url = gh pr create -R DovaCrii/AeroControl --base main --head $Branch --title $Title --body-file $BodyFile
if ($LASTEXITCODE -ne 0) { throw "gh pr create fallo (codigo $LASTEXITCODE): $url" }
$url
$m = [regex]::Match(($url | Out-String), '/pull/(\d+)')
if (-not $m.Success) { throw "gh no devolvio el numero del PR." }
"PR numero: $($m.Groups[1].Value)"
