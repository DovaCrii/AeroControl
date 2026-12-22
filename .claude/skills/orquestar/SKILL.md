---
name: orquestar
description: Reparte una ronda de trabajo de AeroControl entre subagentes - Opus planifica en solo lectura, Sonnet implementa, prueba y revisa - para no gastar tokens de más. Usar cuando una petición tenga varias partes independientes o mucho trabajo mecánico.
---

# Orquestar una ronda

## Quién hace qué

| Modelo | Rol | Ejemplos |
|---|---|---|
| **Opus** (esfuerzo medio) | Solo planifica, en solo lectura: no escribe ni ejecuta | Planes y propuestas de diseño (`architect`, modo Plan), replanificar ante un bloqueo de arquitectura |
| **Haiku** | Solo `explorer` (agente global, solo lectura): recopila contexto y responde consultas factuales; nunca implementa, revisa ni decide | Ubicar archivos, símbolos y documentación antes de repartir |
| **Sonnet** (esfuerzo medio) | Implementa, depura, prueba, revisa, publica y fusiona | Código y pruebas, documentos, un PR por worktree, revisión rutinaria (`reviewer`), inventarios (`pendientes-github`), buscar dónde está algo, `/verificar`, PR y fusión con el CI verde |

Al lanzar un subagente pasa siempre `model` explícito: `"opus"` solo con `subagent_type: "architect"` o `"auditor-remediacion"` (solo leen y proponen); `"haiku"` solo con `explorer`; `"sonnet"` en todo lo demás (`implementer`, `reviewer`). Regla de la persona: **Opus solo planifica, Sonnet implementa, prueba y revisa**; ante un bloqueo de arquitectura se vuelve a planificar con `architect`, no se escala a Opus para ejecutar. El cierre de PR, ramas y worktrees sigue `pendientes-github`.

## Orden

1. **Planificar (`architect` o modo Plan, Opus).** Separar el pedido en partes independientes; lo que dependa de una decisión de la persona se pregunta antes.
2. **Explorar (`explorer`, Haiku, opcional).** Ubicar archivos y dueños antes de repartir.
3. **Repartir (Sonnet, en paralelo).** Un agente por parte, con **dueños de archivos sin cruce**: el prompt dice qué edita y
   qué no toca. Si trabajan en el mismo repo, cada uno en su propio `git worktree`. Sin `git push` ni PR en los subagentes.
4. **Integrar (Sonnet, sesión principal).** Leer el informe, mirar el diff y correr `/verificar`.
5. **Verificar (`reviewer`, Sonnet).** Enlaces, inventarios y revisión del diff al final.
6. **Publicar (la sesión principal, Sonnet).** Rama `codex/<tema>`, PR, CI en verde. **La sesión principal fusiona** con el CI verde y sin conflictos
   (decisión del usuario, 2026-10-05, en `AGENTS.md`); la persona **sólo despliega** en `p340`. Nunca `push --force`.

## Ahorro de tokens

- No dupliques búsquedas entre agentes.
- Prompts autosuficientes y cortos: contexto, archivos dueños, criterios de aceptación, cómo verificar, qué reportar.
- Informes concisos (archivos, decisiones, pruebas); los detalles se leen del diff.
- Si un agente arrancó con el modelo equivocado y lleva poco, detenlo y relánzalo; descarta lo hecho a medias.

## Lecciones de la ronda del 2026-10-16 (rediseño de barra y panel)

Lo del agente cortado y del informe de subagentes está en `pendientes-github` (Trampas conocidas).

- Con la ventana del navegador oculta innerWidth da 0 y todo mide 0: `resize_window` antes de medir.
