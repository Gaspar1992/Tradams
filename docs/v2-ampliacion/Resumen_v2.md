# TradAms — Resumen Ejecutivo v2 (Ampliación 2026)

**Proyecto:** TradAms (*Dungeon Crawler / Roguelike* de 8 bits para Amstrad CPC 464/6128)  
**Versión documentada:** `v1.0.1` (Ampliación técnica sobre el Trabajo Fin de Grado original de enero de 2017)  
**Autor:** Gaspar Rodríguez Valero  
**Linaje académico:** Grado en Ingeniería Multimedia (Tutor original: Francisco José Gallego Durán)  
**Lenguaje y entorno:** Ensamblador Z80 (ASXXXX), CPCtelera `v1.4.2`, verificación *headless* en Python y emulación web en Astro 5

---

## 1. Síntesis y propósito de la ampliación

La primera edición de **TradAms** (`v1-original`, enero de 2017) demostró la viabilidad de implementar un videojuego de mazmorras procedimentales inspirado en *The Binding of Isaac* íntegramente en ensamblador Z80 para Amstrad CPC 464/6128. Sin embargo, dicha base presentaba limitaciones estructurales propias de un desarrollo inicial en hardware de 8 bits: caída de rendimiento al superar tres enemigos simultáneos, parpadeo y artefactos visuales (*ghosting*) durante el redibujado, ausencia de compresión de activos gráficos, un catálogo reducido de objetos, jefes poco diferenciados y carencia total de pruebas automatizadas.

La versión **TradAms v2 (`v1.0.1`)** constituye una reingeniería integral del motor, la arquitectura de software y el diseño jugable. El objetivo ha sido transformar el prototipo original en una obra completa, escalable y verificable de ingeniería de sistemas restringidos (CPU Z80A a 4 MHz y 64 KB de RAM direccionable), manteniendo compatibilidad total con hardware real y emuladores estándar mediante imágenes `.dsk` y `.cdt`.

---

## 2. Arquitectura Hardware y Mapa de Memoria Z80

TradAms se ejecuta en **Modo 1** (320×200 píxeles, 4 colores simultáneos por paleta) sobre el microprocesador Zilog Z80A de 4 MHz y el chip de sonido **AY-3-8912**. Para evitar el coste prohibitivo de un *Double Buffering* completo (16 KB adicionales de VRAM), la memoria de 64 KB se ha particionado con precisión determinista:

| Rango de direcciones | Tamaño | Contenido y función |
| :--- | :--- | :--- |
| `0x0100 – 0x727F` | `29.056 B` | Binario principal Release (`DEBUG=0`): código Z80, datos y tablas |
| `0x7280 – 0x7EFF` | `~3.200 B` | Margen libre de crecimiento antes de la tabla de máscaras |
| `0x7F00 – 0x7FFF` | `256 B` | **Mask LUT** alineada a página de 256 bytes (`ld h, #0x7F`) |
| `0x8000 – 0x88FF` | `2.304 B` | Búfer *scratch* compartido para descompresión **ZX7B** bajo demanda |
| `0x8900 – 0x90FF` | `2.048 B` | Sprites de puertas de sala |
| `0x9100 – 0x96FF` | `1.536 B` | 24 sprites extendidos descomprimidos mediante ZX7B |
| `0xC000 – 0xFFFF` | `16.384 B` | Memoria de vídeo (**VRAM** entrelazada de Modo 1) |

La adopción de compresión **ZX7B** en `v0.5.0` permitió reducir el binario compilado en **1.751 bytes** respecto a `v0.4.0` pese a incorporar más contenido, habilitando la expansión posterior hasta 40 objetos y 4 jefes completos.

---

## 3. Subsistemas Técnicos Clave

### 3.1. Motor gráfico y optimización Z80
- **Mask LUT (`0x7F00`):** Tabla de 256 bytes alineada a frontera de página que calcula la máscara de transparencia de Modo 1 en $O(1)$ mediante `ld h, #0x7F`, evitando operaciones aritméticas costosas en el bucle crítico de dibujado.
- **Patrón Observer (`dirty_groups`) y *bitmask* por enemigo:** Los grupos de entidades (jugador, enemigos, proyectiles, objetos) solo invocan su rutina de renderizado si el grupo o entidad concreta está marcado como sucio.
- **Ordenación por coordenada Y (*Y-sort*) y *fast-path* sin máscara:** El jefe Serpiente y sprites específicos omiten el enmascarado cuando no hay solapamiento crítico, maximizando el *framerate*.
- **Sincronización con raster a 300 Hz (`raster_zone`):** Planificación de actualizaciones fuera de la zona activa del haz para minimizar *tearing* y parpadeo.
- **Corrección de artefactos:** Restauración de suelo (`floor_heal_needed`), limpieza de rastro en enemigos estáticos (`_set_enemy_sprite_cleanly` preservando `BC` frente al PRNG) y redibujado del jugador ante balas rebotadas (`mark_player_dirty_if_overlap_asm`).

### 3.2. Motor de audio AY-3-8912
- **Multiplexación por interrupción (300 Hz → 50 Hz):** Música de fondo en los canales **B y C**, reservando el canal **A** para efectos de sonido (SFX) sin interrumpir la melodía.
- **Tres temas contextuales:** Tema para salas normales, tema para salas especiales/tienda y tema para combates contra jefes.
- **Transiciones suaves:** Rutina reutilizable `music_fade_to_theme_asm` que ejecuta *fade-out*, cambio de pista y *fade-in* entre cambios de sala o tras derrotar a un jefe.

### 3.3. Diseño Roguelike v2, Catálogo y Jefes 3×1
- **Arquitectura modular y patrones:** División de antiguos *God Modules* en 6 dominios (`core`, `audio`, `ui`, `world`, `entities`, `bosses`), patrón **Flyweight** (`ENEMY_ARCHETYPES`) y compilación condicional (`DEBUG=0` / `DEBUG=1`).
- **Progresión por *tiers* y salas tácticas:** Campaña progresiva de 16 niveles organizada en umbrales (`2 → 4 → 8 → 12 → 16`), con 16 salas tácticas precalculadas por dificultad, 8 puntos seguros de aparición (`ENEMY_SPAWN_SLOTS`) y una **Glitch Room** oculta tras un muro destructible.
- **Catálogo de 40 objetos:** Acceso $O(1)$ mediante `ITEM_CATALOG`, con 23 objetos desbloqueables por *tier*, 12 reliquias de jefe barajadas al inicio de cada partida y modificadores de disparo componibles (`player_shot_flags`: rebote, penetración, parabólico, múltiple, etc.).
- **Cuatro jefes con proporción 3×1 y escalado asimétrico (`BOSS_CATALOG`):**
  1. **Jumper:** Secuencia de 3 saltos con ventana de cansancio vulnerable.
  2. **Burrower:** Excavación subterránea, telegrafiado previo de salida, ataque y estado *stun*.
  3. **Snake:** Navegación segura contra muros estilo *Nokia*, cabeza inmune, destrucción progresiva desde la cola, *Easter egg* de *instakill* por auto-colisión y aceleración dinámica estilo *Space Invaders* (`snake_move_cd = snake_tail_slot`).
  4. **Mainframe Overlord:** Jefe final en los niveles 8, 12 y 16 con fase *Enrage*, invocación de esbirros y limpieza automática al ser derrotado, dando paso a la pantalla de victoria (`draw_victory_screen`).
- **Interfaz y accesibilidad:** Menú principal con *keycaps* centrados y entrada por teclado `[C] CODES` (`T1R4`, `T2R8`, `T312`, `T416`) para desbloquear *tiers* directamente.

---

## 4. Verificación Automatizada, Evolución y Despliegue

Para garantizar la fiabilidad del código ensamblador sin depender exclusivamente de pruebas manuales en emulador, se construyó una suite de **187 tests unitarios, de integración y *end-to-end*** sobre un emulador Z80 *headless* en Python (`pytest`), ejecutables en **0,21 segundos**:
- **Matriz de 37 casos de colisión** (`tests/entities/test_collisions_matrix.py`), que permitió detectar y corregir un error real en `hazards.s` donde las balas horizontales omitían la comprobación contra obstáculos.
- **Pruebas de combinaciones de modificadores de disparo** y simulaciones **E2E multi-run**.
- **CI/CD, Releases históricas y Portal Web:** Flujos en GitHub Actions para compilación y tests, publicación de versiones `v0.1.0` a `v1.0.1` y un sitio web en **Astro 5** con emulador **RVMPlayer** integrado en `https://gaspar1992.github.io/Tradams/`.

| Versión | Hito técnico principal | Dirección máx. | Binario (`.bin`) | Cinta (`.cdt`) | Tests Z80 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `v0.1.0` | Base jugable inicial | `0x5892` | `22.419 B` | `23.329 B` | 28 |
| `v0.2.0` | Audio AY-3-8912 y primer jefe | `0x61FF` | `24.832 B` | `25.651 B` | 38 |
| `v0.3.0` | Mask LUT, Observer y *raster* 300 Hz | `0x67AD` | `26.286 B` | `27.199 B` | 52 |
| `v0.4.0` | Patrón Flyweight y jefe Burrower | `0x6CFF` | `27.648 B` | `28.489 B` | 60 |
| `v0.5.0` | Compresión ZX7B y arquitectura Roguelike v2 | `0x6628` | `25.897 B` | `26.941 B` | 78 |
| `v0.6.0` | Modularización en 6 dominios y jefe Snake | `0x6660` | `25.953 B` | `26.941 B` | 105 |
| `v1.0.1` | 40 objetos, Overlord, códigos y matriz 37× | `0x727F` | `29.056 B` | `30.037 B` | **187** |
