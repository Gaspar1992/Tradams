# Documentación Académica y Técnica — TradAms

Este directorio reúne la documentación histórica y actual del proyecto **TradAms** (*Dungeon Crawler / Roguelike* en ensamblador Z80 para Amstrad CPC 464/6128), organizada en dos etapas evolutivas.

| Edición | Documento | Formato | Descripción |
| :--- | :--- | :--- | :--- |
| **v1-original** (TFG 2017) | [Resumen_v1.pdf](v1-original/Resumen_v1.pdf) | PDF | Resumen original del Trabajo Fin de Grado (enero de 2017) |
| **v1-original** (TFG 2017) | [Memoria_v1.pdf](v1-original/Memoria_v1.pdf) | PDF | Memoria completa original del Trabajo Fin de Grado (enero de 2017) |
| **v2-ampliacion** (`v1.0.1`, 2026) | [Resumen_v2.md](v2-ampliacion/Resumen_v2.md) / [Resumen_v2.pdf](v2-ampliacion/Resumen_v2.pdf) | Markdown / PDF | Resumen ejecutivo de la reingeniería v2: mapa Z80, optimizaciones, Roguelike v2 y 187 tests |
| **v2-ampliacion** (`v1.0.1`, 2026) | [Memoria_v2.md](v2-ampliacion/Memoria_v2.md) / [Memoria_v2.pdf](v2-ampliacion/Memoria_v2.pdf) | Markdown / PDF | Memoria técnica en profundidad (9 capítulos): hardware CPC, ZX7B, patrones Flyweight/Observer, 40 objetos, 4 jefes 3×1, suite Z80 y CI/CD |

## Gobernanza del Workspace y Loops

- [Matriz de propiedad de dominios entre loops (`loop-ownership-matrix.md`)](loop-ownership-matrix.md) — Límites exclusivos de dominio, propiedad de métricas y protocolo de comprobación previa entre loops (`znVfSpVHVMQ`, `HdIOsViJOig`, `4n1EOkKEnrY`, `E3nZ7sv0y8Y`), referenciado también desde [`AGENTS.md`](../AGENTS.md).

## Flujo de trabajo y despacho por oleadas

| Documento | Formato | Descripción |
| :--- | :--- | :--- |
| [wave-dispatch-protocol.md](workflow/wave-dispatch-protocol.md) | Markdown | Protocolo de agrupación previa al despacho por superficies *hotspot*, límites de concurrencia y compuerta *post-wave* para `LOW_RAM_HEADROOM_MIN` |
| [hotspot-surfaces.json](workflow/hotspot-surfaces.json) | JSON | Registro versionado de superficies de alta contención (`web` y `z80`) utilizado por `scripts/wave_dispatch_planner.py` |
