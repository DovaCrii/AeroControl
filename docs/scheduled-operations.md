# Operación programada

AeroControl tiene tres trabajos que deben ejecutarse solos. Cada ejecución
queda registrada en el modelo `JobRun` (comando, inicio, fin, resultado y un
resumen corto), así que después se puede comprobar si realmente corrieron.

| Comando | Qué hace | Frecuencia sugerida |
| --- | --- | --- |
| `generate_alerts` | Genera alertas de vencimiento y sus tareas de seguimiento en el tablero | Diario, temprano |
| `send_alert_digest` | Envía por correo el resumen de vencimientos a cada responsable de centro de costo; a Dirección, lo de aeronaves y operadores sin centro de costo y, el día 4, el recordatorio del informe mensual sin aprobar (LV-658) | Diario, después de las alertas |
| `backup` | Crea un respaldo de la base con manifiesto y checksum | Diario, fuera de horario |
| `backup_documents` (LV-401) | Crea un `tar.gz` completo de los **PDF de `DOCUMENTS_DIR`** con manifiesto (archivos, bytes, `sha256`); excluye `workshop-intake-pending/`. Aplica la retención: conserva los **14** últimos (`--keep N` / `BACKUP_KEEP`), por cantidad, sin borrar el más reciente ni respaldos sin manifiesto válido. `backup` aplica la misma retención a las bases. Timer `aerocontrol-docbackup`; instalarlo con `mkjob docbackup "backup_documents" "*-*-* 22:15:00"` | Diario, después de `backup` |
| `send_executive_report` | Envía el informe ejecutivo con KPIs del período vs el anterior y el XLSX adjunto | Semanal (lunes) |
| `notify_expiring_credentials` (opcional, LV-29) | Avisa por correo a **cada operador** de sus vigencias DGAC por vencer o ya vencidas (credencial + habilitaciones, ≤30 días) | Diario o semanal, si se quiere el aviso directo al operador |
| `check_monthly_records` (LV-30) | El último día del mes, crea la **revisión de cumplimiento** pendiente por cada centro de costo que voló y avisa al grupo Dirección (vuelos vs registros del mes) | Diario (actúa solo el último día 28/29/30/31) |
| `check_monthly_review_deadline` (R6.5) | El día 15, revisa las revisiones del mes anterior que sigan **pendientes** (nadie las marcó) y las escala al grupo Dirección en un segundo correo. No crea ni cambia ninguna revisión, solo persigue lo que quedó sin firmar | Diario (actúa solo el día 15) |
| `sync_batteries` (X.4b, programado desde LV-294) | Espeja el inventario de baterías de AeroLink en `registry.Battery` (ciclos, salud, firmware) para la evidencia ISO 7.1.3. El endpoint existe y está desplegado en `p340` desde el 2026-10-08; falta el timer y las variables `AEROLINK_*` (ver «Baterías de AeroLink» abajo). Nunca borra: una batería ausente del feed se reporta, no se elimina. **Si AeroLink no responde falla con ruido y deja un `JobRun` en error con el motivo**, que `check_scheduled_jobs` reporta en su siguiente pasada: un inventario vacío y una pasarela caída no se parecen en el registro | Diario, **antes** de `generate_alerts` (05:45) |
| `sync_current_assignments` (LV-630, **sin timer instalado**) | Recalcula el centro de costo vigente de operadores y aeronaves desde sus asignaciones: las que terminan o empiezan por fecha no guardan nada ese día. Idempotente; `--dry-run` informa sin escribir (sólo identificadores y códigos de centro, sin nombres). Ver «Asignaciones vigentes» abajo | Diario, **antes** de `generate_alerts` (05:15) |
| `check_flight_duty_limit` (R7.5) | Reporta al grupo Dirección los pilotos cuya **jornada de vuelo del día anterior** superó las **8 horas** (control de fatiga, ISO 45001 6.1.2). Sólo reporta: nunca edita ni rechaza un registro de vuelo | Diario |
| `check_alert_effectiveness` (R7.6) | Escala al grupo Dirección las acciones correctivas resueltas hace **30 días** cuya eficacia **nadie confirmó**. Nunca resuelve, reabre ni verifica por su cuenta: una máquina declarando que una acción correctiva fue eficaz es lo contrario de la evidencia que pide ISO 10.2 | Diario |
| `expire_permissions` (LV-83) | Marca como **Caducado** todo permiso de vuelo cuya vigencia terminó y que sigue en *Solicitado* o *Aprobado*. **No completa nada**: completar exige el PDF firmado de la DGAC (R2.4) y un permiso puede caducar sin haber volado nunca. No toca los denegados ni los completados. Cada cierre queda en el historial del permiso con `expire_permissions` como autor | Diario, temprano (antes de `generate_alerts`, para que un permiso ya cerrado no genere alerta ese mismo día) |
| `verify_backup` (LV-115) | Comprueba que el **último respaldo** esté, coincida con su manifiesto y **se abra como base de datos** con `PRAGMA integrity_check` más una consulta real. Un `sha256` sólo prueba que el archivo no cambió; una copia hecha mientras la app escribía puede estar rota **y tener el checksum correcto**. Avisa a Dirección con los pasos a seguir; calla si el respaldo es restaurable. **No reemplaza el ensayo completo de restauración**, que sigue siendo humano | Diario, **después** del respaldo |
| `check_scheduled_jobs` (LV-114) | Avisa al grupo Dirección cuando **otro trabajo programado** está atrasado o terminó en error — incluido el que nunca corrió porque su timer no se instaló. **Calla cuando todo está al día**: un vigilante que escribe a diario se archiva sin leer. No arregla nada ni reintenta: sólo cuenta lo que el centro de administración ya sabía y nadie miraba | Diario, después de los trabajos de la mañana |
| `generate_monthly_report` (R5, programado desde LV-250) | **Congela el borrador del informe mensual RPA** del mes recién cerrado, con sus cifras fijas, para que quien lo firma llegue a una pantalla que no se mueve mientras escribe los hallazgos. **Congela, no aprueba**: aprobar es de una persona. Idempotente: si el mes ya tiene informe, no hace nada y lo dice | **Mensual, el día 1** (a partir de las 04:00 UTC — ver abajo) |
| `check_client_letters` (LV-226, con correo desde LV-267) | El escalamiento que el informe mensual promete a la DGAC: permisos que vencen en **15 días o menos sin la carta del mandante en ficha** se avisan por correo al grupo Dirección. Los de 45 días siguen siendo trabajo del ADC en la bandeja (ya hay una alerta) y no se repiten por correo. **Calla cuando no hay nada que escalar**; `--dry-run` informa sin enviar. Lo supervisa `check_scheduled_jobs` | Diario, después de `generate_alerts` |
| `snapshot_compliance` (R7.7) | Guarda los totales documentales del día (una fila por centro de costo más una consolidada). **Sin esto el reporte no puede mostrar tendencia**: los contadores se evalúan siempre "a hoy", así que comparar período contra período marca "sin cambio" por construcción. Idempotente: repetir la misma fecha la sobrescribe, no duplica | Diario, al final del día |

El orden importa: `send_alert_digest` reporta lo que `generate_alerts` acaba de
detectar, así que conviene dejar un margen entre ambos. Por la misma razón
`expire_permissions` va **antes** que `generate_alerts` (05:30 → 06:00): un
permiso que caducó anoche queda cerrado antes de que el motor de alertas lo mire,
y así no se anuncia como pendiente algo que ya se cerró esa misma mañana.

`send_executive_report` va a los usuarios del grupo **Dirección** que tengan
correo, o a los que se indiquen con `--to`. Si no hay ninguno, el comando falla
con un mensaje claro en vez de enviar a nadie en silencio.

> **En `p340` el timer lleva `--to <correo-del-responsable>`** (decisión del usuario,
> 2026-08-20): mientras las revisiones las hace una sola persona, el informe va
> sólo a ella. Se hizo en el timer y **no** sacando al otro destinatario del
> grupo *Dirección*, porque ese grupo también recibe los avisos de
> infraestructura (`check_scheduled_jobs`, `verify_backup`) y el escalamiento
> del día 15 — sacarlo habría silenciado tres cosas para conseguir una. Cuando
> haya un ADC por centro de costo, esto se revierte quitando el `--to`.

## Windows (Programador de tareas)

```powershell
./scripts/schedule_tasks.ps1 -EnvFile "C:/AeroControl_Data/.env"
```

El script registra `GenerateAlerts`, `AlertDigest`, `Backup`, `ExecutiveReport`,
`MonthlyRecords` (LV-30, cierre mensual: corre a diario y actúa solo el último
día del mes) y `MonthlyReviewDeadline` (R6.5, recordatorio del día 15: corre a
diario y actúa solo ese día). El aviso por operador `CredentialNotice` (LV-29)
es **opcional** y queda apagado salvo que se pase `-WithCredentialNotice`.

Horas personalizables, trabajo opcional y desregistro:

```powershell
./scripts/schedule_tasks.ps1 -AlertsAt "06:30" -DigestAt "07:15" -BackupAt "22:00" `
  -ExecutiveReportDay Monday -ExecutiveReportAt "07:30" -MonthlyRecordsAt "23:30" `
  -MonthlyReviewDeadlineAt "08:00"
# Activar además el aviso opcional de vigencias a cada operador (LV-29):
./scripts/schedule_tasks.ps1 -WithCredentialNotice -CredentialNoticeAt "07:30"
# Quitar todas las tareas (incluye las opcionales):
./scripts/schedule_tasks.ps1 -Unregister
```

**`-EnvFile` es importante:** una tarea programada no hereda las variables de
tu sesión interactiva. Sin ese parámetro los trabajos usan los valores por
defecto del repositorio y pueden no encontrar la base de datos real ni la
configuración de correo.

Verificación:

```powershell
Get-ScheduledTask -TaskName 'AeroControl-*'
uv run python manage.py shell -c "from apps.core.models import JobRun; print(*JobRun.objects.all()[:10], sep=chr(10))"
```

El respaldo semanal completo (base + documentos a un disco externo) se registra
aparte con `scripts/register-backup-task.ps1`; ver `docs/dev/local-backup.md`.

## Linux (cron)

Con el repositorio en `/opt/aerocontrol` y las variables en
`/etc/aerocontrol.env`:

```cron
# m  h  dom mon dow  comando
  0  6   *   *   *   cd /opt/aerocontrol && set -a && . /etc/aerocontrol.env && set +a && uv run python manage.py generate_alerts >> /var/log/aerocontrol/cron.log 2>&1
  0  7   *   *   *   cd /opt/aerocontrol && set -a && . /etc/aerocontrol.env && set +a && uv run python manage.py send_alert_digest >> /var/log/aerocontrol/cron.log 2>&1
  0 21   *   *   *   cd /opt/aerocontrol && set -a && . /etc/aerocontrol.env && set +a && uv run python manage.py backup >> /var/log/aerocontrol/cron.log 2>&1
 30  7   *   *   1   cd /opt/aerocontrol && set -a && . /etc/aerocontrol.env && set +a && uv run python manage.py send_executive_report --period week >> /var/log/aerocontrol/cron.log 2>&1
```

`set -a` exporta las variables del archivo al entorno del comando, que es el
equivalente de `-EnvFile` en Windows. Igual que allá, cron arranca con un
entorno mínimo: si se omite, los trabajos no encontrarán la configuración.

## Linux (systemd — la VM p340)

En la VM el servicio ya corre bajo systemd con `User=example` +
`EnvironmentFile=/etc/aerocontrol.env` (systemd lee el archivo como root y luego
baja al usuario, así los trabajos reciben los secretos sin poder leer el
archivo). Los trabajos programados usan el mismo patrón con *timers*, más
robustos que cron para esto (`Persistent=true` recupera una corrida perdida si
la VM estaba apagada, y `journalctl` guarda la salida).

Crear los `.service` (oneshot) y `.timer` — un par por trabajo. Ejecutar como
root (pide `sudo`):

```bash
sudo bash -c '
mkjob() {  # $1=nombre  $2=comando manage.py  $3=OnCalendar
  cat >/etc/systemd/system/aerocontrol-$1.service <<EOF
[Unit]
Description=AeroControl $1
After=network.target

[Service]
Type=oneshot
User=example
WorkingDirectory=/opt/aerocontrol
EnvironmentFile=/etc/aerocontrol.env
ExecStart=/home/example/.local/bin/uv run python manage.py $2
EOF
  cat >/etc/systemd/system/aerocontrol-$1.timer <<EOF
[Unit]
Description=AeroControl $1 (scheduled)

[Timer]
OnCalendar=$3
Persistent=true

[Install]
WantedBy=timers.target
EOF
}
mkjob expire "expire_permissions"       "*-*-* 05:30:00"
mkjob alerts "generate_alerts"          "*-*-* 06:00:00"
mkjob digest "send_alert_digest"        "*-*-* 07:00:00"
mkjob backup "backup"                   "*-*-* 22:00:00"
mkjob watchdog "check_scheduled_jobs"   "*-*-* 09:00:00"
mkjob verifybak "verify_backup"         "*-*-* 22:30:00"
mkjob docbackup "backup_documents"      "*-*-* 22:15:00"
systemctl daemon-reload
systemctl enable --now aerocontrol-expire.timer aerocontrol-alerts.timer aerocontrol-digest.timer aerocontrol-backup.timer aerocontrol-watchdog.timer aerocontrol-verifybak.timer aerocontrol-docbackup.timer
'
```

> ⚠️ **Estado real de `p340` el 2026-10-05 (`list-timers`): faltan tres de los de
> arriba — `watchdog`, `verifybak` y, desde `LV-267`, `letters`.** Los otros nueve
> corren. El vigilante no corría desde el 17 de agosto (un `--dry-run` a mano) y el
> respaldo se verificaba sólo cuando alguien se acordaba. Para instalar **sólo
> esos tres**, sin tocar los que ya funcionan:
>
> ```bash
> sudo bash -c '
> mkjob() {
>   cat >/etc/systemd/system/aerocontrol-$1.service <<EOF
> [Unit]
> Description=AeroControl $1
> After=network.target
>
> [Service]
> Type=oneshot
> User=example
> WorkingDirectory=/opt/aerocontrol
> EnvironmentFile=/etc/aerocontrol.env
> ExecStart=/home/example/.local/bin/uv run python manage.py $2
> EOF
>   cat >/etc/systemd/system/aerocontrol-$1.timer <<EOF
> [Unit]
> Description=AeroControl $1 (scheduled)
>
> [Timer]
> OnCalendar=$3
> Persistent=true
>
> [Install]
> WantedBy=timers.target
> EOF
> }
> mkjob letters "check_client_letters"  "*-*-* 06:30:00"
> mkjob watchdog "check_scheduled_jobs" "*-*-* 09:00:00"
> mkjob verifybak "verify_backup"       "*-*-* 22:30:00"
> systemctl daemon-reload
> systemctl enable --now aerocontrol-letters.timer aerocontrol-watchdog.timer aerocontrol-verifybak.timer
> '
> ```
>
> `letters` va a las 06:30, después de `generate_alerts` (06:00) y antes del
> resumen (07:00). Con el correo sin configurar, los tres terminan en «NO ENVIADO»
> pero **dejan registro**, que es lo que el centro de administración lee.

> **`check_scheduled_jobs` (`LV-114`) va a las 09:00 a propósito**: después de
> los trabajos de la mañana (05:30–07:00), para que lo que reporte sea el estado
> del día y no una foto tomada antes de que corrieran. Y **es el único que hay
> que instalar con prioridad**, porque es el que avisa cuando cualquiera de los
> otros deja de correr — sin él, un timer caído se descubre entrando a mirar el
> centro de administración, que es lo que nadie hace cuando todo parece bien.
>
> Lo que **no** puede hacer, y conviene tenerlo claro: si la VM está apagada,
> este trabajo tampoco corre y nadie avisa. Ningún vigilante interno cubre ese
> caso; para eso hace falta algo fuera de la máquina.

> **Las horas de arriba son las del reloj del sistema operativo, que en `p340`
> está en UTC** — no en hora de Chile. Descubierto el 2026-08-17: el respaldo de
> las `22:00` corre en realidad a las **18:00 hora chilena**, y el archivo lo
> delata (`aero_ops_20260816_180037` para un timer que systemd registra a las
> `22:00:37`). La causa es que Django fija `TZ` desde `TIME_ZONE`
> (`America/Santiago`), así que **el nombre del archivo va en hora local y el
> timer en UTC**; los segundos idénticos son la prueba.
>
> Para las alertas y el digest esto no molesta —06:00 y 07:00 UTC son las 02:00 y
> 03:00 en Chile, todavía fuera de horario—, pero el respaldo cae **en plena
> jornada**. Desde `LV-116` eso ya no arriesga la integridad de la copia (se toma
> con la API de respaldo de SQLite, consistente aunque haya escritores), así que
> corregir la hora es ordenar, no urgente. Si se quiere que "22:00" signifique
> las 22:00 chilenas: `mkjob backup "backup" "*-*-* 02:00:00"`.

Verificar y ver la próxima corrida:

```bash
systemctl list-timers 'aerocontrol-*' --all
```

Salida de la última ejecución de cualquiera de ellos:

```bash
journalctl -u aerocontrol-alerts.service -n 30 --no-pager
```

El informe ejecutivo semanal se agrega igual, con
`OnCalendar=Mon *-*-* 07:30:00`. En `p340` está instalado como
`mkjob executive "send_executive_report --period week --to <correo-del-responsable>"
"Mon *-*-* 07:30:00"` — ver la nota de arriba sobre por qué el destinatario va
en el timer y no en el grupo. Sin `--to` va a quienes tengan correo en
*Dirección*.

**Para cambiar el destinatario** basta reescribir ese par y recargar; no hace
falta tocar el bloque completo:

```bash
sudo bash -c '
cat >/etc/systemd/system/aerocontrol-executive.service <<EOF
[Unit]
Description=AeroControl executive
After=network.target

[Service]
Type=oneshot
User=example
WorkingDirectory=/opt/aerocontrol
EnvironmentFile=/etc/aerocontrol.env
ExecStart=/home/example/.local/bin/uv run python manage.py send_executive_report --period week --to <correo-del-responsable>
EOF
systemctl daemon-reload
systemctl restart aerocontrol-executive.timer
'
```

`daemon-reload` no basta por sí solo si el `.timer` ya estaba activo: sin el
`restart` systemd sigue con la unidad vieja en memoria y el cambio se aplicaría
recién al próximo arranque.

El aviso opcional de vigencias al operador (LV-29) se agrega con el mismo patrón
cuando se quiera activar —`mkjob credentials "notify_expiring_credentials"
"*-*-* 07:30:00"`—; solo avisa a operadores con correo en su ficha (los demás se
reportan y se omiten). Acepta `--dry-run` y `--days N` (ventana, 30 por defecto).

El cierre de cumplimiento mensual (LV-30) se agrega con `mkjob monthly
"check_monthly_records" "*-*-* 23:30:00"`: corre a diario y **actúa solo el
último día del mes** (crea las revisiones pendientes y avisa a Dirección). Acepta
`--period YYYY-MM` (mes puntual), `--force` (correr fuera del último día) y
`--dry-run`. La revisión pendiente queda como alerta viva (regla "Cumplimiento
mensual de registros") hasta que Dirección la marca Cumple/No cumple.

El recordatorio del día 15 (R6.5) se agrega con `mkjob monthly-deadline
"check_monthly_review_deadline" "*-*-* 08:00:00"`: corre a diario y **actúa solo
el día 15**, escalando a Dirección en un segundo correo las revisiones del mes
anterior que sigan pendientes. No crea ni cambia revisiones -- solo reporta lo
que `check_monthly_records` ya dejó pendiente. Acepta los mismos flags
(`--period YYYY-MM`, `--force`, `--dry-run`).

El límite de jornada de vuelo (R7.5) se agrega con `mkjob duty-limit
"check_flight_duty_limit" "*-*-* 07:45:00"`. **Reporta el día anterior**, no el
de hoy: una jornada sólo está completa cuando terminó, y correrlo sobre el día
en curso daría un total parcial que se lee como "todo en orden". `--date
YYYY-MM-DD` apunta a un día puntual y `--dry-run` reporta sin enviar. El límite
es `selectors.DAILY_FLIGHT_LIMIT` (8 horas, decidido con el usuario el
2026-08-12). **Cuenta tiempo de vuelo, no jornada real** — el día del piloto
incluye traslados, montaje y espera de ventana meteorológica — así que es un
**piso**: superarlo es con certeza exceso; no superarlo no prueba que la jornada
estuvo dentro del límite.

La verificación de eficacia (R7.6) se agrega con `mkjob alert-effectiveness
"check_alert_effectiveness" "*-*-* 08:30:00"`: corre a diario y escala lo que
lleva **30 días resuelto sin que nadie confirme que la acción sirvió**. El plazo
es `Alert.EFFECTIVENESS_DAYS` (decidido con el usuario el 2026-08-12, alineado
con el ciclo mensual de R6.5); `--days N` lo cambia para una corrida puntual sin
tocar el modelo, y `--dry-run` reporta sin enviar. **Las alertas resueltas antes
de que este campo existiera no vencen nunca** — no hay fecha honesta que
inventarles, y ponerlas todas en "vencidas hoy" habría estrenado la función con
un atraso que nadie causó.

El registro histórico de cumplimiento (R7.7) se agrega con `mkjob snapshot
"snapshot_compliance" "*-*-* 23:00:00"`. **Conviene activarlo cuanto antes**: la
tendencia que exige ISO 9.1.1 solo puede calcularse sobre los días que ya
quedaron guardados, así que cada día que pasa sin este trabajo es un día de
historia que no se puede recuperar después. Acepta `--date YYYY-MM-DD` (para
rellenar un día puntual, aunque **rellenar el pasado guarda los números de hoy**,
no los de ese día — sirve para inicializar, no para reconstruir historia) y
`--dry-run`.

### El borrador del informe mensual (LV-250)

Pedido del usuario: *"borrador automático el día 1"*. El comando existe desde R5
y se corría a mano; esto lo programa. Deja el informe del mes cerrado **congelado
como borrador** —cifras fijas, narrativa por escribir— y **no lo aprueba**: la
firma es de una persona. El informe se emite el día 5, así que quedan cuatro días
para los hallazgos.

```bash
sudo bash -c '
mkjob() {  # la misma función de arriba
  cat >/etc/systemd/system/aerocontrol-$1.service <<EOF
[Unit]
Description=AeroControl $1
After=network.target

[Service]
Type=oneshot
User=example
WorkingDirectory=/opt/aerocontrol
EnvironmentFile=/etc/aerocontrol.env
ExecStart=/home/example/.local/bin/uv run python manage.py $2
EOF
  cat >/etc/systemd/system/aerocontrol-$1.timer <<EOF
[Unit]
Description=AeroControl $1 (scheduled)

[Timer]
OnCalendar=$3
Persistent=true

[Install]
WantedBy=timers.target
EOF
}
mkjob monthly-report "generate_monthly_report" "*-*-01 06:30:00"
systemctl daemon-reload
systemctl enable --now aerocontrol-monthly-report.timer
'
```

> ⚠️ **La hora no es libre, y es por el reloj en UTC de `p340`.** El comando
> congela "el mes recién cerrado" según la fecha **local** (`America/Santiago`),
> y el timer dispara en **UTC**. A las `02:00 UTC` del día 1, en Chile todavía es
> el **último día del mes anterior** —22:00 o 23:00 según el horario—, así que el
> comando creería que el mes no cerró y congelaría **el mes equivocado**. Por eso
> `06:30 UTC`: son las 02:30 o 03:30 del día 1 en Chile en cualquier época del año.
> **Nunca antes de las 04:00 UTC.**
>
> `Persistent=true` importa acá más que en ningún otro: si la VM estaba apagada el
> día 1, el borrador se congela al encender en vez de perderse hasta el mes
> siguiente.

Comprobar antes de dejarlo solo:

```bash
uv run python manage.py generate_monthly_report --dry-run
systemctl list-timers aerocontrol-monthly-report.timer
```

**Aviso por correo (LV-658).** Cuando el trabajo congela un borrador, escribe a
los correos del grupo *Dirección* con el enlace al informe. El **día 4**, si la
última revisión del mes cerrado sigue en borrador, lo recuerda; ese recordatorio
no tiene timer propio: va dentro de `send_alert_digest` (diario). Si la VM no
corrió el resumen el día 4, no hay recordatorio ese mes.

**Lo cargado después del cierre no entra solo.** El borrador congelado no cambia.
`generate_monthly_report --period YYYY-MM --force` emite otra revisión (la
anterior queda *reemplazada* y la narrativa viaja a la nueva, `LV-247`), pero con
**el mismo corte**, el último día del mes: lo que se cuenta por fecha de carga
(permisos, solicitudes SIGO y lo demás que filtra por `created_at`) y se cargó en
el mes siguiente **tampoco entra en la revisión**. Lo que se cuenta por fecha del
hecho (por ejemplo, incidentes) sí puede entrar.

`check_scheduled_jobs` lo vigila **por mes calendario** (`LV-658`): desde el día 2
tiene que haber una corrida correcta y real en el mes (las `--dry-run` no
cuentan); si no, avisa a Dirección.

### Baterías de AeroLink (X.4b, LV-294)

AeroLink publica el inventario de baterías en `GET /api/v1/devices/?kind=battery`
(`AL-107`) y `sync_batteries` lo espeja en `registry.Battery`. **Estuvo roto en `p340`
ocho semanas sin que nadie lo supiera**: el despliegue de AeroLink era anterior al
arreglo de un `Enum` y respondía `500`, y como `sync_batteries` no tenía timer ni
estaba en el vigilante, no había nada que lo mirara. Corregido el 2026-10-08; esto lo
programa y lo vigila.

**El camino corto: un script, en la VM, después de desplegar AeroControl.**

```bash
cd /opt/aerocontrol && bash scripts/activar-sync-baterias.sh
```

Hace los cinco pasos de abajo, pide `sudo` cuando lo necesita, es **idempotente** (se
puede repetir) y **sólo instala el timer si la simulación salió bien**. Nunca imprime
el token. Los pasos siguientes son lo que hace, por si hay que hacerlo a mano o algo
falla a medias.

**Los pasos, en orden.** Lo que lleva `sudo` lo corre quien lo tenga.

> **Por qué `systemd-run` y no `sudo -u example bash -c '. /etc/aerocontrol.env'`.**
> `/etc/aerocontrol.env` lo lee **sólo root** (así lo carga systemd, y por eso los
> trabajos reciben los secretos sin poder leer el archivo). `example` no puede
> hacer `source` de él, así que ese comando fallaría por permisos. `systemd-run` con
> `EnvironmentFile=` reproduce exactamente cómo corren los timers.

**Paso 1 — las variables.** `/etc/aerocontrol.env` necesita `AEROLINK_API_URL` y
   `AEROLINK_API_TOKEN`. El token es el `SERVICE_TOKEN` de `/opt/aerolink/.env`, y
   **no se teclea ni se imprime**: se copia de un archivo al otro.

   ```bash
   sudo sh -c 'printf "AEROLINK_API_URL=http://127.0.0.1:8081/api/v1\nAEROLINK_API_TOKEN=%s\n" \
     "$(grep -E "^SERVICE_TOKEN=" /opt/aerolink/.env | cut -d= -f2-)" >> /etc/aerocontrol.env'
   sudo grep -c "^AEROLINK_" /etc/aerocontrol.env      # debe decir 2, sin mostrar los valores
   ```

   La URL es loopback: los dos sistemas comparten la VM y esto nunca sale a internet.

**Paso 2 — `audit_serial_case`, antes del primer sync real** (sólo lectura): cambiar
   `save()` no reescribe las filas ya guardadas, y si dos seriales difieren sólo por
   mayúsculas la migración `0032` se niega a correr.

   ```bash
   sudo systemd-run --quiet --wait --pipe --collect --uid=example \
     -p WorkingDirectory=/opt/aerocontrol -p EnvironmentFile=/etc/aerocontrol.env \
     /home/example/.local/bin/uv run python manage.py audit_serial_case
   ```

**Paso 3 — simular, y leer el resultado**, antes de escribir nada:

   ```bash
   sudo systemd-run --quiet --wait --pipe --collect --uid=example \
     -p WorkingDirectory=/opt/aerocontrol -p EnvironmentFile=/etc/aerocontrol.env \
     /home/example/.local/bin/uv run python manage.py sync_batteries --dry-run
   ```

   Con el inventario de AeroLink todavía vacío dice `0 created, 0 updated`, y eso es
   **correcto** pero no prueba que el sync funcione: se prueba con baterías cargadas
   (en AeroLink, `python -m aerolink.devices import`).

**Paso 4 — el timer**, a las 05:45 UTC: antes de `generate_alerts` (06:00), para que
cualquier regla que mire baterías lea el inventario del día. Este bloque va **sin
sangría** a propósito: el `EOF` de un heredoc indentado no cierra, y copiarlo desde el
archivo crudo lo rompería.

```bash
sudo bash -c '
mkjob() {  # la misma función de arriba
  cat >/etc/systemd/system/aerocontrol-$1.service <<EOF
[Unit]
Description=AeroControl $1
After=network.target

[Service]
Type=oneshot
User=example
WorkingDirectory=/opt/aerocontrol
EnvironmentFile=/etc/aerocontrol.env
ExecStart=/home/example/.local/bin/uv run python manage.py $2
EOF
  cat >/etc/systemd/system/aerocontrol-$1.timer <<EOF
[Unit]
Description=AeroControl $1 (scheduled)

[Timer]
OnCalendar=$3
Persistent=true

[Install]
WantedBy=timers.target
EOF
}
mkjob sync-batteries "sync_batteries" "*-*-* 05:45:00"
systemctl daemon-reload
systemctl enable --now aerocontrol-sync-batteries.timer
'
```

**Paso 5 — comprobar** que quedó y a qué hora corre:
`systemctl list-timers 'aerocontrol-sync*'`.

**Mientras el timer no exista**, `check_scheduled_jobs` lee `sync_batteries` como
«nunca corrió», igual que pasó con `check_client_letters`: es lo que debe decir. Por
eso conviene hacer los cinco pasos **en la misma sesión** en que se despliega esto, y
no dejar el vigilante escribiendo a Dirección por un trabajo que todavía no se
programó.

**Qué ve el vigilante si AeroLink se cae.** El comando registra la falla **dentro** de
su `JobRun` (antes la registraba fuera y no quedaba nada): `check_scheduled_jobs` la
reporta en su siguiente pasada —09:00 UTC— con el motivo, por ejemplo
`CommandError: AeroLink unavailable: HTTP 500`. El correo sólo sale si `EMAIL_HOST`
está configurado; si no, queda en el centro de administración, que es donde se mira.

## Prueba antes de programar

`send_alert_digest` acepta `--dry-run`, que imprime destinatarios y conteos sin
enviar nada:

```powershell
uv run python manage.py send_alert_digest --dry-run
```

Si un centro de costo tiene vencimientos pero nadie a quien avisar, el comando
lo informa y continúa con los demás. El destinatario se configura en el
centro de costo: **Operador responsable** si es alguien del padrón de
operadores, o **Contacto externo** (nombre y correo) si es una persona ajena
al sistema RPA — un administrador, secretaría o un SSO. Si ambos están
configurados, se prefiere el operador; el contacto externo se usa cuando el
operador no tiene correo o quedó archivado.

## Correo

Sin `EMAIL_HOST` configurado se usa el backend de consola: el correo se imprime
en lugar de enviarse (útil en desarrollo, y evita que un despliegue a medio
configurar pierda avisos en silencio). Las variables están documentadas en
`.env.example`; nunca se versionan credenciales reales.

## Asignaciones vigentes (`sync_current_assignments`, LV-630)

**El timer no está instalado.** Antes de instalarlo, la persona dueña revisa la salida en seco
en la VM y decide. La primera pasada puede corregir datos antiguos que quedaron desalineados (una
ficha editada a mano que dice otra faena que su asignación abierta): el comando hace mandar a
la asignación.

```bash
cd /opt/aerocontrol
sudo systemd-run --pty -p User=example -p EnvironmentFile=/etc/aerocontrol.env \
     -p WorkingDirectory=/opt/aerocontrol \
     /home/example/.local/bin/uv run python manage.py sync_current_assignments --dry-run
```

Cada línea es `tipo identificador: faena actual -> faena calculada` (`-` = sin faena). Los
registros sin ninguna asignación no se tocan. Con la salida revisada, el timer se instala con la
misma función `mkjob` de arriba:

```bash
mkjob sync-assignments "sync_current_assignments" "*-*-* 05:15:00"
systemctl daemon-reload
systemctl enable --now aerocontrol-sync-assignments.timer
```

Pendiente al instalarlo: sumar el comando a `WATCHED_JOBS` (`apps/core/jobs.py`) para que el
vigilante avise si deja de correr. No está ahí todavía porque avisaría «nunca corrió» a
Dirección mientras el timer no exista.
