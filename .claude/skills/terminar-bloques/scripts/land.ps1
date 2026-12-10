param(
    [Parameter(Mandatory)][string]$Worktree,
    [Parameter(Mandatory)][string]$Title,
    [Parameter(Mandatory)][string]$BodyFile
)
# Pone al dia una rama con origin/main (conservando ambos lados en CHANGELOG, MASTER_PLAN y .po),
# recompila el .mo, empuja y abre el PR. Si queda otro conflicto, se detiene y lo dice (codigo != 0).
# Lo llama land_branch.ps1; no hace falta llamarlo a mano.
# OJO: la resolucion automatica conserva AMBOS lados; si dos ramas editaron la MISMA fila,
# revisar el resultado (y HANDOFF.md no se resuelve solo: un conflicto ahi detiene el script).
$ErrorActionPreference = "Stop"
$ProgressPreference = 'SilentlyContinue'
Set-Location $Worktree
$branch = git branch --show-current
"rama: $branch"
$po = 'locale/es/LC_MESSAGES/django.po'
$mo = 'locale/es/LC_MESSAGES/django.mo'
function Assert-Ok([string]$what) { if ($LASTEXITCODE -ne 0) { throw "FALLO ($what): codigo de salida $LASTEXITCODE" } }
git fetch origin 2>&1 | Out-Null
$mergeOut = git merge origin/main 2>&1
$mergeCode = $LASTEXITCODE
@($mergeOut) | Select-Object -Last 2
$unmerged = @(git diff --name-only --diff-filter=U)
# `git merge` fallo y no es por conflictos (arbol sucio, rama inexistente...): no se sigue.
if ($mergeCode -ne 0 -and $unmerged.Count -eq 0) { throw "git merge origin/main fallo sin conflictos (codigo $mergeCode): $(@($mergeOut) -join ' | ')" }
$auto = @('CHANGELOG.md', 'MASTER_PLAN.md', $po)
foreach ($f in $unmerged) {
    if ($auto -contains $f) {
        $t = [IO.File]::ReadAllText((Resolve-Path $f))
        $t = [regex]::Replace($t, '(?m)^(<<<<<<< [^\r\n]*|=======|>>>>>>> [^\r\n]*)\r?\n', '')
        if ($f -like '*.po') { $t = [regex]::Replace($t, '(?m)^((?:msgstr |")[^\r\n]*)(\r?\n)(?=msgid |msgctxt |#)', '$1$2$2') }
        [IO.File]::WriteAllText((Resolve-Path $f), $t, [Text.UTF8Encoding]::new($false))
        git add $f
    }
    elseif ($f -like '*.mo') { "(.mo se regenera)" }
    else { throw "CONFLICTO SIN RESOLVER AUTOMATICO: $f" }
}
# Catalogo: si el .po trae conflicto se deduplica (dedupe_po.py, que tambien recompila el .mo); si el
# .po cambia respecto de main, ademas se recompila el .mo con polib y corre la prueba del catalogo
# (entradas pegadas, msgid duplicados, fuzzy) ANTES de empujar. Cualquier fallo detiene todo.
if ($unmerged -contains $po) {
    uv run python (Join-Path $PSScriptRoot 'dedupe_po.py')
    Assert-Ok 'dedupe_po.py'
}
$poChanged = ($unmerged -contains $po) -or ($unmerged -contains $mo) -or (@(git diff --name-only origin/main HEAD) -contains $po)
if ($poChanged) {
    uv run python -c "import polib;p=polib.pofile('$po');p.save_as_mofile('$mo')"
    Assert-Ok 'recompilar el .mo con polib'
    git add $po $mo
    if (Test-Path 'apps/core/test_translations.py') {
        uv run pytest apps/core/test_translations.py -q -p no:cacheprovider
        Assert-Ok 'apps/core/test_translations.py (entradas pegadas o msgid duplicados en el .po)'
    }
    else { throw "No existe apps/core/test_translations.py: no se puede comprobar el catalogo." }
}
# Nada sin resolver: ni archivos en conflicto ni marcadores en lo que cambia la rama.
if (@(git diff --name-only --diff-filter=U).Count -gt 0 -or @(git ls-files -u).Count -gt 0) { throw "quedan conflictos sin resolver" }
$changed = @(git diff --name-only --diff-filter=AM origin/main HEAD)
$markers = @($changed | Where-Object { Test-Path $_ -PathType Leaf } | ForEach-Object { git grep -l -E '^(<<<<<<< |>>>>>>> )' -- $_ } | Where-Object { $_ })
if ($markers.Count -gt 0) { throw "MARCADORES DE CONFLICTO en: $($markers -join ', ')" }
if (git status --short | Select-String '^(M|A|D|R)') {
    if (Test-Path (git rev-parse --git-path MERGE_HEAD)) { git commit -q -m "merge: main en $branch" }
    else { git commit -q -m "chore(i18n): recompila el .mo en $branch" }
    Assert-Ok 'git commit'
}
# Guardia contra reversiones silenciosas (LV-409): ningun PR borra migraciones ni pruebas de main.
$gone = @(git diff --diff-filter=D --name-only origin/main HEAD | Where-Object { $_ -match '/migrations/\d|/test[^/]*\.py$' })
if ($gone.Count -gt 0) { throw "REVERSION: el PR borraria $($gone -join ', ')" }
# Guardia contra filas fantasma: ningun PR puede borrar un LV-N que ya esta en main.
$lvRe = 'LV-\d+'
foreach ($doc in 'MASTER_PLAN.md', 'CHANGELOG.md') {
    $before = @([regex]::Matches((git show "origin/main:$doc" | Out-String), $lvRe) | ForEach-Object Value | Sort-Object -Unique)
    $after = @([regex]::Matches((Get-Content $doc -Raw), $lvRe) | ForEach-Object Value | Sort-Object -Unique)
    $lost = @($before | Where-Object { $after -notcontains $_ })
    if ($lost.Count -gt 0) { throw "FILA FANTASMA: $doc perderia $($lost -join ', ')" }
}
$pr = pwsh -NoProfile -File (Join-Path $PSScriptRoot 'open_pr.ps1') -Title $Title -BodyFile $BodyFile 2>&1
$prCode = $LASTEXITCODE
$pr
if ($prCode -ne 0) { throw "open_pr.ps1 fallo (codigo $prCode)" }
