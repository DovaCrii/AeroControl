param(
    [Parameter(Mandatory)][string]$Branch,
    [Parameter(Mandatory)][string]$Title,
    [string]$Note = '',
    # Rama cuyo PR tiene que estar ya en origin/main antes de sincronizar (encadenar ramas).
    [string]$WaitBranch = '',
    [double]$WaitMinutes = 60,
    [int]$PollSeconds = 60
)
# Integra una rama de punta a punta: la pone al dia con origin/main (land.ps1), abre su PR,
# espera el CI y fusiona. Se detiene al primer fallo y dice donde.
#
# Uso, desde cualquier carpeta del repo (-NoProfile: un perfil de PowerShell sin consola, p. ej.
# oh-my-posh, falla con SetValueInvocationException sobre $RawUI.CursorPosition):
#   pwsh -NoProfile -File .claude/skills/terminar-bloques/scripts/land_branch.ps1 -Branch codex/x -Title "feat(x): ... (LV-N)" -Note "Sin migracion."
#   ... -WaitBranch codex/y   # espera (tope -WaitMinutes, 60 por omision) a que origin/codex/y este en origin/main;
#                             # si se agota el tiempo, SALE CON ERROR sin sincronizar ni empujar nada.
#
# Requisitos: la rama tiene que estar abierta en un worktree propio (git worktree add) y con
# todo commiteado. Si dos ramas comparten worktree, crear uno: git worktree add .claude/worktrees/land-x codex/x
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$scripts = $PSScriptRoot
$repo = (git -C $scripts rev-parse --path-format=absolute --git-common-dir) -replace '[\\/]\.git$', ''
Set-Location $repo
$wt = git worktree list --porcelain | Select-String 'worktree (.*)' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Where-Object { (git -C $_ branch --show-current) -eq $Branch } | Select-Object -First 1
"worktree: $wt"
if (-not $wt) { "DETENIDO: no hallo el worktree de $Branch"; "FIN"; exit 1 }
Set-Location $wt
git fetch origin 2>&1 | Out-Null

if ($WaitBranch) {
    $deadline = (Get-Date).AddMinutes($WaitMinutes)
    "espero a que origin/$WaitBranch este en origin/main (tope $WaitMinutes min)"
    $ready = $false
    while ($true) {
        git fetch origin --prune 2>&1 | Out-Null
        $tip = git rev-parse --verify --quiet "refs/remotes/origin/$WaitBranch"
        if ($tip) {
            git merge-base --is-ancestor $tip origin/main
            if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        }
        else {
            # Sin rama remota: o se fusiono y se borro (--delete-branch) o nunca se subio. Solo vale lo primero.
            $merged = gh pr list -R DovaCrii/AeroControl --head $WaitBranch --state merged --json number --jq 'length' 2>$null
            if ($LASTEXITCODE -eq 0 -and [int]$merged -gt 0) { $ready = $true; break }
        }
        if ((Get-Date) -gt $deadline) { break }
        Start-Sleep -Seconds $PollSeconds
    }
    if (-not $ready) {
        "DETENIDO: tras $WaitMinutes min origin/$WaitBranch no esta en origin/main. No se sincronizo ni se empujo nada."
        "FIN"; exit 1
    }
    "origin/$WaitBranch ya esta en origin/main"
}

$body = Join-Path ([IO.Path]::GetTempPath()) ('pr_body_' + ($Branch -replace '/', '_') + '.md')
$log = git log origin/main..HEAD --format='- %s%n%n%b'
Set-Content -Path $body -Value ("# $Title`n`n" + ($log -join "`n") + "`n`n$Note") -Encoding utf8

# land.ps1: salida completa a un log; se muestra la cola. Si sale con error (guardia de REVERSION,
# FILA FANTASMA, conflicto sin resolver, prueba del catalogo) NO se sigue: ni espera de CI ni fusion.
$landLog = Join-Path ([IO.Path]::GetTempPath()) ('land_' + ($Branch -replace '/', '_') + '.log')
$out = pwsh -NoProfile -File (Join-Path $scripts 'land.ps1') -Worktree $wt -Title $Title -BodyFile $body 2>&1
$landCode = $LASTEXITCODE
$out | Out-File -FilePath $landLog -Encoding utf8
@($out) | Select-Object -Last 8
"(salida completa de land.ps1: $landLog)"
if ($landCode -ne 0) {
    "DETENIDO: land.ps1 termino con codigo $landCode (guardia o conflicto). No se espera el CI ni se fusiona. Leer: $landLog"
    "FIN"; exit 1
}
Set-Location $wt
$n = [int](gh pr list -R DovaCrii/AeroControl --head $Branch --state open --json number --jq '.[0].number')
if (-not $n) { "DETENIDO: no hay PR abierto para $Branch"; "FIN"; exit 1 }
"PR $n"
Start-Sleep 25
$code = 2
for ($i = 0; $i -lt 6 -and $code -eq 2; $i++) {
    $r = pwsh -NoProfile -File (Join-Path $scripts 'wait_ci.ps1') -Number $n 2>&1
    $code = $LASTEXITCODE
}
@($r) | Select-Object -Last 20
if ($code -ne 0) {
    "DETENIDO en #$n (wait_ci codigo $code; 1 = fallo, 2 = sigue en curso). Detalle arriba; completo: gh pr checks $n"
    "FIN"; exit 1
}
Start-Sleep 20
$m = pwsh -NoProfile -File (Join-Path $scripts 'merge_pr.ps1') -Number $n 2>&1
$mergeCode = $LASTEXITCODE
@($m) | Select-Object -Last 3
if ($mergeCode -ne 0) { "DETENIDO: merge_pr.ps1 codigo $mergeCode"; "FIN"; exit 1 }
"FIN"
