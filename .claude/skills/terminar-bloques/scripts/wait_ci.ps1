# Espera el CI de un PR hasta MaxSeconds (por omisión 540 s, bajo el tope de 10 min de una
# llamada). Código de salida: 0 todo en verde, 1 algo falló, 2 sigue en curso (volver a llamarlo).
# Si falla, imprime los checks fallidos y las líneas FAILED/Error del log (máx. 15).
param(
    [Parameter(Mandatory)][int]$Number,
    [int]$MaxSeconds = 540,
    [int]$PollSeconds = 30
)
$ErrorActionPreference = "Stop"
$ProgressPreference = 'SilentlyContinue'
Set-Location (git rev-parse --show-toplevel)
$deadline = (Get-Date).AddSeconds($MaxSeconds)
while ($true) {
    $pr = gh pr view $Number -R DovaCrii/AeroControl --json state,mergeStateStatus,statusCheckRollup,headRefName | ConvertFrom-Json
    $checks = @($pr.statusCheckRollup)
    $running = @($checks | Where-Object { $_.status -ne "COMPLETED" })
    # Sin comprobaciones registradas todavía no es "verde": el CI aun no arranco.
    if ($checks.Count -gt 0 -and $running.Count -eq 0) { break }
    if ((Get-Date) -gt $deadline) {
        "SIGUE EN CURSO: PR #$Number ($($pr.headRefName)) - volver a llamar a wait_ci.ps1"
        exit 2
    }
    Start-Sleep -Seconds $PollSeconds
}
$bad = @($checks | Where-Object { $_.conclusion -ne "SUCCESS" })
$line = ($checks | ForEach-Object { "{0}:{1}" -f $_.name, $_.conclusion }) -join ", "
"PR #{0} [{1}] merge={2}  {3}" -f $Number, $pr.state, $pr.mergeStateStatus, $line
if ($bad.Count -gt 0) {
    "FALLO: checks no verdes: $((($bad | ForEach-Object { $_.name }) -join ', '))"
    # Mejor esfuerzo: si no se puede leer el log, el FALLO ya esta dicho.
    try {
        $id = gh run list -R DovaCrii/AeroControl --branch $pr.headRefName -L 1 --json databaseId --jq '.[0].databaseId'
        if ($LASTEXITCODE -eq 0 -and $id) {
            $failed = @(gh run view $id -R DovaCrii/AeroControl --log-failed 2>&1 |
                    ForEach-Object { "$_" } |
                    Where-Object { $_ -match 'FAILED|Error|##\[error\]' } |
                    ForEach-Object { if ($_.Length -gt 220) { $_.Substring(0, 220) } else { $_ } } |
                    Select-Object -First 15)
            if ($failed.Count -gt 0) { "Pruebas/pasos que fallaron (run $id):"; $failed }
            else { "(sin lineas FAILED/Error en el log; ver: gh run view $id --log-failed)" }
        }
    }
    catch { "(no pude leer el log: $($_.Exception.Message); ver: gh run view <id> --log-failed)" }
    exit 1
}
exit 0
