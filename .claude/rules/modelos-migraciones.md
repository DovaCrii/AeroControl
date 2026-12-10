---
paths:
  - "apps/**/models.py"
  - "apps/**/migrations/*.py"
  - "apps/**/signals.py"
  - "apps/**/management/commands/seed_*.py"
  - "apps/core/navigation.py"
---

# Reglas de modelos, migraciones y sembrados

Aplica al tocar modelos, migraciones, señales, sembrados y navegación. Texto movido sin cambios desde `AGENTS.md` § Lecciones operativas (índice allí); tiene su misma autoridad.

**Señales: `post_save`, no `pre_save`, cuando el handler vuelve a guardar algo.** `Alert.resolve()` re-guarda la tarjeta enlazada; con `pre_save` esa escritura interna corre contra el guardado externo que aún no aterrizó y se pierde. Lo atrapó un test que falló (R6.1), no una revisión.

**Chequeos previos a una migración: `values_list`, nunca `.all()`.** Corren con el código nuevo sobre la base vieja, así que un `SELECT *` intenta leer columnas que la migración todavía no creó y falla antes de comprobar nada.

**Los sembrados son idempotentes *por nombre*, así que renombrar una regla sembrada crea otra y deja la vieja viva.** `seed_alert_rules` usa `get_or_create(name=...)` y `seed_document_types` usa `code`. En `LV-226` la tentación era renombrar "Permisos de vuelo por vencer" para que la cadena T-45/T-30/T-15 se leyera ordenada: eso habría dejado **cuatro** reglas activas y duplicado los avisos de todos los permisos. Al extender un sembrado, sumar filas alrededor de las que ya están y no tocarles la clave.

**Todo retiro "de pantalla y no de base" lleva su condición de cierre, escrita el mismo día.** El patrón se aplicó al menos seis veces —`LV-78`, `LV-103`, `LV-150`, `LV-155`, `LV-193`, `LV-221`— siempre con buen criterio y siempre como *paso 1*, y **el paso 2 no se decidió ninguna vez**. El saldo son vistas vivas sin puerta, valores retirados que los filtros deben seguir entendiendo, y columnas que nadie sabe si se pueden borrar. La causa no es descuido: cuando alguien vuelve a mirar la columna, ya nadie recuerda de qué dependía. Así que la fila (y el comentario del campo, si lo hay) tiene que decir **qué tiene que ser cierto para ejecutar el paso 2** — ver `max_altitude_ft` en `apps/operations/models.py` como ejemplo del formato. Un paso 1 sin condición de cierre es deuda con intereses.

**Las migraciones NO se squashean por el tiempo del gate: se midió y no pesan.** Esta lección decía lo contrario hasta el 2026-09-23 —*"el gate ya lo pidió, toca el squash"*, porque una corrida marcó 26 min contra un umbral de 25— y `MASTER_PLAN.md` § Migraciones la había retirado el 2026-09-03 sin que esta guía se enterara, así que durante tres semanas las dos fuentes de mayor autoridad se contradijeron. **La medida**: 158 migraciones desde cero tardan **4,3 s** de un gate de ~1560 (0,28 %), y se aplican **una vez por sesión de pruebas**, no por prueba. Lo que alargaba el gate era la suite, y se resolvió con paralelismo: `-n auto` (`pytest-xdist`, `LV-256`) lo bajó a **3 min** en el equipo de desarrollo. La única razón vigente para squashear es la **legibilidad** de `registry` si pasa de 50 archivos, y antes hay que marcar `elidable=True` en las `RunPython` ya consolidadas o el squash no compacta nada. Dos reglas que salen de ahí: **un disparador sólo vale si la causa que supone está medida**, y **al retirar una regla en el tablero, se retira también acá el mismo día**.
