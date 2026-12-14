# TradAms — Memoria Técnica v2 (Ampliación de Ingeniería, 2026)

**Título:** Reingeniería de un Videojuego Roguelike de 8 bits para Amstrad CPC 464/6128: Optimización Z80, Patrones de Diseño en Ensamblador, Arquitectura Roguelike v2 y Verificación Automatizada  
**Versión de software documentada:** `v1.0.1`  
**Documento base precedente:** `docs/v1-original/Memoria_v1.pdf` (Trabajo Fin de Grado — Grado en Ingeniería Multimedia, Enero 2017)  
**Autor:** Gaspar Rodríguez Valero  
**Tutor de la memoria original (v1):** Francisco José Gallego Durán

---

## Índice de Contenidos

1. Introducción y Evolución del Proyecto (`v0.1.0` → `v1.0.1`)
2. Arquitectura Hardware Amstrad CPC 6128 y Mapa de Memoria Z80
3. Arquitectura Software Modular y Patrones de Diseño en Ensamblador
4. Motor Gráfico y Optimizaciones de Bajo Nivel Z80
5. Motor de Audio AY-3-8912 y Transiciones Dinámicas
6. Diseño Roguelike v2 y Mecánicas Avanzadas
7. Inteligencia Artificial, Jefes 3×1 y Escalado Asimétrico
8. Verificación Automatizada (*Headless* Z80), CI/CD y Emulador Web
9. Evolución Cuantitativa de Métricas, Conclusiones y Trabajo Futuro

---

## 1. Introducción y Evolución del Proyecto (`v0.1.0` → `v1.0.1`)

### 1.1. Continuidad con la Memoria v1 (TFG 2017)

La memoria original de **TradAms** (`Memoria_v1.pdf`, enero de 2017) sentó las bases de un *dungeon crawler* procedimental para Amstrad CPC desarrollado en lenguaje ensamblador Z80 sobre el *framework* **CPCtelera**. Aquel trabajo demostró cómo generar mazmorras conectadas en tiempo real, gestionar entradas de teclado y renderizar entidades básicas dentro de las restricciones de una máquina doméstica de 8 bits.

Tras consolidar la versión inicial (`v0.1.0`), el análisis técnico del sistema en ejecución evidenció cuatro cuellos de botella críticos que impedían escalar el juego hacia una experiencia *roguelike* completa comparable a referentes modernos como *The Binding of Isaac*:

1. **Saturación de CPU al superar tres enemigos:** El bucle de renderizado y cálculo de colisiones/IA consumía más ciclos de los disponibles en un cuadro de 50 Hz, provocando parpadeo severo y ralentización perceptible.
2. **Artefactos de redibujado (*ghosting* y borrado parcial):** La ausencia de sincronización precisa con el haz de electrones (*raster*) y el borrado no atómico provocaban que entidades en movimiento o proyectiles rebotados borraran parcialmente al jugador, a otros enemigos o a objetos del suelo.
3. **Techo de memoria de 64 KB:** Almacenar decenas de *sprites* sin compresión y salas complejas en RAM agotaba rápidamente el espacio disponible entre `0x0100` y la memoria de vídeo (`0xC000`).
4. **Ausencia de verificación automatizada:** Toda validación dependía de pruebas manuales en emulador (RVM / WinAPE), lo que dificultaba detectar regresiones en colisiones, generación de salas o máquinas de estado de jefes.

### 1.2. Objetivos de la versión v2 (`v1.0.1`)

La ampliación v2 aborda estas cuatro problemáticas mediante ingeniería de bajo nivel, patrones de diseño adaptados a ensamblador y prácticas modernas de calidad de software:

- Escalar el motor para soportar múltiples enemigos simultáneos y combates contra **jefes de proporción 3×1** respecto al protagonista sin degradación de fluidez.
- Rediseñar el **mapa de memoria Z80** incorporando compresión **ZX7B** y tablas de búsqueda alineadas a página de 256 bytes.
- Refactorizar los antiguos módulos monolíticos (*God Modules*) en **seis dominios independientes** con patrones **Flyweight** y **Observer**.
- Implementar un sistema **Roguelike v2** con progresión por *tiers* (`2 → 4 → 8 → 12 → 16`), **40 objetos**, **16 salas tácticas**, **4 jefes únicos** y **códigos secretos**.
- Construir una suite de **187 tests automatizados en emulador Z80 *headless***, integrada en **GitHub Actions** junto a un portal web jugable en **Astro 5**.

---

## 2. Arquitectura Hardware Amstrad CPC 6128 y Mapa de Memoria Z80

### 2.1. Especificaciones relevantes para el motor

El Amstrad CPC 6128 (retrocompatible con CPC 464 en el binario base de 64 KB) se articula en torno a los siguientes componentes clave:

- **CPU Zilog Z80A a 4 MHz:** Ciclo efectivo aproximado de 1 MHz en instrucciones de 4 *T-states* (con esperas de *Gate Array* que ajustan la cadencia real en accesos a memoria). Carece de multiplicación/división por hardware y de registros de punto flotante.
- **Controlador de vídeo CRTC 6845 + Gate Array (Modo 1):** Resolución de **320×200 píxeles** con **4 colores simultáneos** por paleta (2 bits por píxel, 4 píxeles por byte). La **VRAM ocupa 16.384 bytes (`0xC000–0xFFFF`)** con organización entrelazada por líneas de carácter de 8 píxeles de alto (`0x0800` bytes de salto entre líneas dentro de una banda de carácter).
- **PSG General Instrument AY-3-8912:** Tres canales de onda cuadrada (A, B, C), generador de ruido y envolvente.
- **Interrupción periódica de 300 Hz:** El *Gate Array* genera 6 interrupciones por cada cuadro de 50 Hz (PAL), lo que permite tanto multiplexar la ejecución musical a 50 Hz como estimar la posición vertical aproximada del haz de barrido (*raster*).

### 2.2. Mapa completo de memoria Z80 (`v1.0.1`)

En lugar de utilizar paginación compleja de bancos de 128 KB (que excluiría modelos de 64 KB y complicaría las rutinas de interrupción), TradAms v2 optimiza el espacio lineal de 64 KB con un particionado estricto:

```text
0x0000 - 0x00FF  [  256 B]  Vectores de interrupción y zona de sistema CPC
0x0100 - 0x727F  [29.056 B] Binario principal Release (DEBUG=0): código, datos, tablas
0x7280 - 0x7EFF  [~3.200 B] Margen libre de expansión antes de LUT
0x7F00 - 0x7FFF  [  256 B]  Mask LUT de Modo 1 alineada a página (ld h, #0x7F)
0x8000 - 0x88FF  [ 2.304 B] Búfer scratch compartido para descompresión ZX7B
0x8900 - 0x90FF  [ 2.048 B] Sprites de puertas de sala
0x9100 - 0x96FF  [ 1.536 B] 24 sprites extendidos de objetos (descomprimidos ZX7B)
0x9700 - 0xBFFF  [10.496 B] Pila (stack), buffers de sala y margen operativo
0xC000 - 0xFFFF  [16.384 B] VRAM entrelazada (Pantalla visible Modo 1)
```

| Dirección | Tamaño | Uso técnico | Justificación arquitectónica |
| :--- | :--- | :--- | :--- |
| `0x0100–0x727F` | `29.056 B` | Binario compilado (`DEBUG=0`) | Mantiene código y constantes contiguas con `~3,2 KB` de holgura bajo `0x7F00` |
| `0x7F00–0x7FFF` | `256 B` | **Mask LUT** | Alineación exacta a página para indexación directa con `ld h, #0x7F` |
| `0x8000–0x88FF` | `2.304 B` | **Scratch ZX7B** | Reutilizado al vuelo al cambiar de sala o descomprimir enemigos/jefes |
| `0x8900–0x90FF` | `2.048 B` | **Sprites de puertas** | Acceso inmediato en transiciones de habitación sin re-descomprimir |
| `0x9100–0x96FF` | `1.536 B` | **Objetos extendidos** | Aloja los 24 *sprites* adicionales descomprimidos mediante ZX7B |
| `0xC000–0xFFFF` | `16.384 B` | **VRAM Modo 1** | Búfer único de pantalla gestionado por zonas sucias |

### 2.3. Descarte del *Double Buffering* frente al renderizado por zonas sucias

Durante el diseño de la v2 se evaluó la viabilidad de implementar *Double Buffering* completo por hardware (alternando entre `0xC000–0xFFFF` y un segundo búfer de 16 KB en `0x4000–0x7FFF` o `0x8000–0xBFFF`). Se descartó por tres razones cuantitativas:

1. **Consumo de 16.384 bytes de RAM:** Restaría el 25% de todo el espacio direccionable del Z80, haciendo imposible alojar 40 objetos, 4 jefes 3×1, 16 salas y 3 pistas musicales en un binario único.
2. **Coste de sincronización de fondos:** En un juego de salas estáticas con paredes y obstáculos fijos, copiar o reconstruir 16 KB en cada cambio de búfer desperdicia miles de ciclos en píxeles negros invariantes.
3. **Alternativa superior (Observer + Mask LUT + Raster):** Mantener un único búfer en `0xC000` y redibujar exclusivamente las entidades sucias en el momento seguro del barrido ofrece mayor tasa de cuadros y libera 16 KB para contenido y lógica.

---

## 3. Arquitectura Software Modular y Patrones de Diseño en Ensamblador

### 3.1. División de *God Modules* en seis dominios

En versiones tempranas, la lógica de entidades, salas y dibujado tendía a concentrarse en ficheros extensos difíciles de mantener y probar. En la v2 se aplicó una separación estricta por responsabilidades bajo `TradAms/src/`:

| Dominio | Directorio | Responsabilidad principal |
| :--- | :--- | :--- |
| **Core** | `src/core/` | Bucle principal, RNG (`xsp40`), gestor de interrupciones, descompresión ZX7B, estado global |
| **Audio** | `src/audio/` | Controlador AY-3-8912, 3 temas musicales, SFX y transiciones *fade* |
| **UI** | `src/ui/` | Menú principal con *keycaps*, entrada de códigos `[C]`, HUD, mensajes de tienda y `draw_victory_screen` |
| **World** | `src/world/` | Generador procedural de niveles, 16 salas tácticas, puertas, muro secreto / *Glitch Room*, escotilla |
| **Entities** | `src/entities/` | Jugador, enemigos base, proyectiles, colisiones (`hazards.s`), catálogo de 40 objetos |
| **Bosses** | `src/bosses/` | Máquinas de estado de los 4 jefes (Jumper, Burrower, Snake, Mainframe Overlord) y `BOSS_CATALOG` |

Esta jerarquía permitió además espejar la estructura de pruebas unitarias en `TradAms/tests/<dominio>/`, facilitando la trazabilidad directa entre código ensamblador y cobertura de tests.

### 3.2. Patrón *Flyweight* (`ENEMY_ARCHETYPES`)

En lugar de duplicar atributos constantes (vida base, velocidad, dimensiones, puntero a rutina de IA y sprite) en cada instancia activa de enemigo, las instancias en RAM almacenan únicamente su estado mutable (coordenadas, estado de máquina, temporizadores y *dirty flag*). Toda propiedad compartida reside en la tabla inmutable `ENEMY_ARCHETYPES`. Esto reduce drásticamente el tamaño del vector de entidades y acelera el reinicio entre salas.

### 3.3. Patrón *Observer* (`dirty_groups` y *bitmask* por entidad)

Para evitar recorrer y redibujar entidades que no han cambiado de posición ni de fotograma, el motor introduce un registro de observación por grupos (`dirty_groups`):

- Cada dominio visual (jugador, enemigos, proyectiles, objetos) activa un bit en `dirty_groups` cuando modifica su estado visual.
- El subsistema de renderizado consulta primero `dirty_groups`: si el bit de un grupo está a cero, **omite por completo la iteración sobre ese grupo**, ahorrando decenas de instrucciones de bucle por cuadro.
- Adicionalmente, los enemigos disponen de un *bitmask* individual de suciedad, evitando redibujar enemigos estáticos cuando solo uno se ha desplazado.

### 3.4. Tablas de despacho $O(1)$ y compilación condicional

- **Despacho $O(1)$:** El acceso a propiedades de objetos (`ITEM_CATALOG`), parámetros de jefes (`BOSS_CATALOG`) y puntos seguros de aparición (`ENEMY_SPAWN_SLOTS`) utiliza tablas indexadas directamente por identificador, evitando cadenas `cp / jr z` lineales.
- **Compilación condicional (`DEBUG=0` vs. `DEBUG=1`):** La versión Release (`DEBUG=0`) omite utilidades de depuración y telemetría en pantalla (`Rxx Txx Exx Lxx` en el HUD), manteniendo el binario final en `29.056 B`. La versión `DEBUG=1` habilita atajos de desarrollo para validar niveles avanzados sin alterar las reglas del juego final.

---

## 4. Motor Gráfico y Optimizaciones de Bajo Nivel Z80

### 4.1. *Mask LUT* alineada a 256 bytes (`0x7F00`)

En Modo 1 del Amstrad CPC, cada byte de pantalla codifica 4 píxeles mediante planos de bits intercalados. Dibujar un *sprite* con transparencia exige calcular una máscara para conservar los píxeles de fondo allí donde el *sprite* tiene color 0 (transparente). Calcular esa máscara por desplazamientos y operaciones lógicas en tiempo real cuesta decenas de ciclos por byte.

La solución implementada consiste en precalcular una tabla de 256 entradas en la dirección exacta `0x7F00`:

- Para cualquier byte de *sprite* `B` (colocado en `L`), la dirección `0x7F00 + B` contiene la máscara exacta AND lista para aplicar sobre la VRAM.
- En el bucle interno del *blitter*, obtener la máscara se reduce a:
  ```asm
  ld h, #0x7F    ; 7 T-states — página fija de la LUT
  ld l, (ix)     ; Byte del sprite
  ld a, (de)     ; Byte actual en VRAM
  and (hl)       ; Enmascara los píxeles que el sprite va a sobrescribir
  or l           ; Combina con los píxeles opacos del sprite
  ld (de), a     ; Escribe resultado en VRAM
  ```
- Combinado con un **blitter desenrollado** (*loop unrolling*) por columnas/filas, se elimina la sobrecarga de contadores `djnz` en el núcleo más caliente del motor.

### 4.2. *Y-Sort* y *Fast-Path* sin máscara

Las entidades activas se ordenan según su coordenada vertical (`Y-sort`) para mantener coherencia visual de profundidad cuando dos *sprites* se solapan parcialmente. Por otro lado, entidades con cuerpo opaco o alta frecuencia de segmentos —como los eslabones del jefe **Snake**— emplean un **fast-path sin máscara** que copia bytes directamente a VRAM cuando no existe riesgo de corrupción de fondo, multiplicando el número de segmentos dibujables por cuadro.

### 4.3. Sincronización con el haz (*300 Hz `raster_zone`*)

El controlador de interrupciones de 300 Hz actualiza un contador `raster_zone` (`0..5`) dentro de cada cuadro de 50 Hz. Las rutinas pesadas de actualización lógica y borrado/dibujado consultan esta zona para evitar modificar regiones de VRAM justo en el instante en que el CRTC las está enviando al monitor, reduciendo el *tearing* y el parpadeo percibido sin necesidad de doble búfer.

### 4.4. Resolución de artefactos visuales reales

Durante las pruebas de juego sobre emulador real (RVM) se identificaron y resolvieron tres clases de defectos sutiles:

1. **Ghosting en enemigos estáticos (`_set_enemy_sprite_cleanly`):** Cuando un enemigo cambiaba de orientación sin desplazarse, ciertas rutas llamaban a `cpct_getRandom_lcg_u8_asm` dentro de `robot_state_machine` corrompiendo el registro `BC`, por lo que el borrado previo leía coordenadas erróneas. La solución preservó `BC` alrededor de las llamadas al PRNG y encapsuló la limpieza atómica en `_set_enemy_sprite_cleanly`.
2. **Borrado del protagonista por balas rebotadas (`mark_player_dirty_if_overlap_asm`):** Al borrar una bala con el modificador de rebote tras impactar o pasar cerca del jugador, su caja de borrado limpiaba píxeles del *sprite* del protagonista. Se añadió detección de solapamiento al borrar proyectiles para marcar al jugador como sucio inmediatamente.
3. **Curación del suelo (`floor_heal_needed`):** Los elementos decorativos de suelo (como el chip central o marcas de sala) se restauran selectivamente cuando una entidad abandona su área, evitando que queden «agujeros negros» permanentes. Asimismo, la escotilla de descenso entre niveles se rediseñó como **Cyber-Hatch** integrada en el estilo de circuito de la sala (omitiendo `_fa_emblem` cuando corresponde).

### 4.5. Compresión ZX7B bajo demanda

Los *sprites* de enemigos avanzados, jefes y los 24 objetos extendidos se almacenan comprimidos con el algoritmo **ZX7B** (variante óptima de LZ77 con codificación bit a bit optimizada para Z80). Al entrar en una sala o activar un jefe, solo los gráficos necesarios se descomprimen en el búfer *scratch* (`0x8000–0x88FF`) o en la zona extendida (`0x9100–0x96FF`). El impacto medido al introducir ZX7B en `v0.5.0` fue una reducción neta de **1.751 bytes** en el binario (`.bin`), pasando de `27.648 B` (`v0.4.0`) a `25.897 B` (`v0.5.0`) aun incrementando la funcionalidad total.

---

## 5. Motor de Audio AY-3-8912 y Transiciones Dinámicas

### 5.1. Arquitectura de interrupción 300 Hz → 50 Hz

El reproductor musical se acopla a la interrupción periódica de 300 Hz mediante un divisor por 6, ejecutando exactamente un *tick* musical cada **20 ms (50 Hz)** con independencia de la carga de CPU del bucle principal de juego. De este modo, incluso en salas densas, el ritmo de la música permanece estable.

### 5.2. Asignación de canales y temas contextuales

| Canal AY-3-8912 | Uso asignado | Características |
| :--- | :--- | :--- |
| **Canal A** | **Efectos de sonido (SFX)** | Disparos, impactos, recogida de objetos, explosiones y alertas de jefe |
| **Canales B y C** | **Música de fondo** | Melodía y acompañamiento armónico/bajo en 2 canales continuos |

Existen **tres composiciones diferenciadas** según el contexto de la habitación:
1. **Tema de salas normales:** Pulso rítmico de exploración y combate.
2. **Tema de salas especiales / tienda:** Tonalidad diferenciada para pausa táctica y compra.
3. **Tema de jefe:** Mayor tensión e intensidad rítmica durante los combates 3×1.

### 5.3. Transiciones suaves (`music_fade_to_theme_asm`)

Para evitar cortes abruptos al entrar en una sala especial o al derrotar a un jefe, se diseñó la rutina reutilizable `music_fade_to_theme_asm`. Esta atenúa progresivamente los registros de volumen del AY-3-8912 (*fade-out*), inicializa las tablas del nuevo tema en estado silenciado y ejecuta un *fade-in* gradual hasta el volumen nominal.

---

## 6. Diseño Roguelike v2 y Mecánicas Avanzadas

### 6.1. Progresión por *tiers* (`2 → 4 → 8 → 12 → 16`)

A diferencia de una estructura plana, TradAms v2 estructura su campaña en **16 niveles** con desbloqueo progresivo de profundidad máxima y *pool* de recompensas:

- **Tier 0 (Inicio):** Límite en nivel **2**.
- **Tier 1:** Desbloquea hasta el nivel **4** (código rápido `T1R4`).
- **Tier 2:** Desbloquea hasta el nivel **8** (código rápido `T2R8`).
- **Tier 3:** Desbloquea hasta el nivel **12** (código rápido `T312`).
- **Tier 4:** Desbloquea la campaña completa hasta el nivel **16** (código rápido `T416`).

Superar cada hito amplía tanto la profundidad de la mazmorra como el conjunto de objetos disponibles en las siguientes partidas, incentivando la rejugabilidad clásica del género *roguelite*.

### 6.2. Salas tácticas precalculadas, *spawn* seguro y *Glitch Room*

- **16 salas tácticas por dificultad:** En lugar de generar obstáculos puramente aleatorios que puedan bloquear puertas o crear trampas imposibles, el mundo selecciona salas precalculadas organizadas por *tier* de dificultad. Así, la dificultad crece mediante arquitectura táctica (coberturas, pasillos estrechos, obstáculos estratégicos) sin necesitar saturar la pantalla con demasiados enemigos móviles.
- **8 slots seguros (`ENEMY_SPAWN_SLOTS`):** Para erradicar la aparición superpuesta de dos enemigos en el mismo punto o dentro de un obstáculo, la inicialización de cada sala asigna posiciones desde 8 ranuras validadas con reinicio completo de temporizadores y variantes en `reset_enemies_room_asm`.
- **Muro destructible y *Glitch Room*:** Determinadas salas albergan un muro agrietado destructible que da acceso a una habitación secreta estilizada como un fallo del sistema (**Glitch Room**), recompensando la exploración sin consumir un presupuesto elevado de recursos gráficos adicionales.

### 6.3. Catálogo de 40 objetos y disparo componible

El sistema de objetos se gestiona mediante `ITEM_CATALOG` en tiempo constante $O(1)$:

- **23 objetos desbloqueables por *tier*** (mejoras de estadísticas, vida, velocidad, cadencia y modificadores especiales), seleccionados con el PRNG `xsp40` en `pick_unlocked_item_id_asm`.
- **12 reliquias exclusivas de jefe (`25..36`)**, barajadas al inicio de cada *run* para garantizar variedad sin requerir más espacio que una tabla de índices precalculada.
- **Modificadores de disparo componibles (`player_shot_flags`):** Cada bit activa una propiedad acumulable sobre los proyectiles del jugador (rebote contra muros, penetración de enemigos, trayectoria parabólica, disparo doble/múltiple, aumento de daño/alcance), permitiendo sinergias combinatorias entre objetos.

### 6.4. Interfaz, tienda y códigos secretos

- **Menú principal:** Presenta las teclas de control dibujadas como *keycaps* centrados y añade la opción interactiva **`[C] CODES`** para introducir códigos de 4 caracteres directamente desde el teclado del Amstrad (`T1R4`, `T2R8`, `T312`, `T416`), útil tanto para jugadores avanzados como para pruebas de niveles altos.
- **Tienda:** Los mensajes informativos permanecen centrados en la zona superior mientras el jugador está en la sala, evitando solapamientos o parpadeos sobre los precios de los objetos.
- **Victoria:** Al completar el umbral final aparece la pantalla dedicada `draw_victory_screen`.

---

## 7. Inteligencia Artificial, Jefes 3×1 y Escalado Asimétrico

### 7.1. Principio de diseño 3×1 e inspiración *Binding of Isaac*

Cada jefe ocupa una proporción aproximada de **3×1 respecto al tamaño del protagonista**, reforzando su presencia visual en pantalla mediante mecánicas basadas en lectura de patrones (*telegraphing*) y ventanas de vulnerabilidad:

| Jefe | Mecánica principal | Ventana de vulnerabilidad | Rasgo distintivo |
| :--- | :--- | :--- | :--- |
| **Jumper** | Realiza 3 saltos parabólicos consecutivos persiguiendo al jugador | Queda cansado e inmóvil tras el tercer salto | Presión aérea y esquiva rítmica |
| **Burrower** | Se entierra bajo el suelo y emerge para atacar | Telegrafía la salida antes de emerger; si falla queda en *stun* | Lectura anticipada del punto de aparición |
| **Snake** | Serpiente multi-segmento estilo *Nokia* clásica | Cabeza inmune; debe destruirse desde el último segmento de la cola | *Easter egg* de *instakill* si se pliega sobre sí misma; aceleración *Space Invaders* |
| **Mainframe Overlord** | Jefe final en niveles 8, 12 y 16 | Fases alternas de patrón ofensivo e invocación | Modo *Enrage* y limpieza automática de esbirros al morir |

### 7.2. Soluciones de ingeniería en el jefe Snake

El jefe **Snake** planteó el mayor reto de rendimiento y lógica en Z80 debido a sus múltiples segmentos simultáneos:

- **Navegación segura contra muros:** La máquina de estados evalúa las direcciones ortogonales libres para evitar quedar atrapada en bordes o contra sí misma de forma involuntaria. Si el jugador logra forzar que la serpiente colisione consigo misma, se dispara un *Easter egg* de eliminación instantánea (*instakill*).
- **Aceleración dinámica estilo *Space Invaders*:** En lugar de ocultar la limitación de ciclos del Z80 cuando quedan muchos segmentos, la cadencia de movimiento se vincula directamente a la longitud restante (`snake_move_cd = snake_tail_slot`, con `-1` adicional en niveles $\ge 9$). Cuantos más segmentos destruye el jugador, menos entidades debe procesar la CPU y **más rápido y peligroso se vuelve el jefe**, convirtiendo la restricción de hardware en mecánica jugable.

### 7.3. Escalado asimétrico (`BOSS_CATALOG`)

En lugar de aplicar un multiplicador lineal idéntico a todos los jefes al subir de nivel, `BOSS_CATALOG` define coeficientes específicos por arquetipo: la vida, velocidad, daño o duración de estados (como el cansancio del *Jumper* o la cadencia de la *Snake*) escalan de forma asimétrica para preservar la identidad jugable de cada combate en niveles avanzados.

---

## 8. Verificación Automatizada (*Headless* Z80), CI/CD y Emulador Web

### 8.1. Suite de 187 tests *headless* Z80 en Python

Para validar código ensamblador sin depender de ejecución manual, la carpeta `TradAms/tests/` integra un emulador Z80 en Python controlado por `pytest`. Cada test carga el binario compilado y la tabla de símbolos (`.noi`/`.map`), inicializa registros o posiciones de RAM concretas, ejecuta rutinas reales en Z80 durante un número acotado de ciclos y verifica aserciones sobre RAM, registros o VRAM.

La suite completa alcanza **187 tests ejecutados en 0,21 segundos**, estructurados por dominio:

- **Tests unitarios por módulo:** `core`, `audio`, `ui`, `world`, `entities`, `bosses`.
- **Matriz de 37 casos de colisión (`tests/entities/test_collisions_matrix.py`):** Cubre todas las combinaciones de jugador, enemigos, balas normales, balas rebotadas, balas enemigas y obstáculos en los cuatro ejes. Durante su creación detectó un **bug real en `hazards.s`**: las balas enemigas horizontales saltaban a `_eh_check_player` omitiendo `check_obstacle_collision_asm`, por lo que atravesaban muros laterales (`jr nz, _eh_chk_obs` corrigió el fallo).
- **Tests de combinaciones de modificadores de disparo:** Verifican que activar múltiples bits en `player_shot_flags` simultáneamente no corrompe punteros ni desborda la pila.
- **Tests *End-to-End* (E2E) multi-run:** Simulan transiciones completas entre salas, cambios de nivel, desbloqueo de *tiers* y combates contra jefes.

### 8.2. Integración continua, Releases históricas y Portal Web en Astro 5

- **Pipelines en GitHub Actions:** Flujos automatizados en `.github/workflows/` (`ci.yml`, `release.yml`, `pages.yml`) para compilar con CPCtelera, ejecutar los 187 tests y publicar artefactos `.bin`, `.cdt` y `.dsk`.
- **Releases históricas (`v0.1.0` a `v1.0.1`):** Se reconstruyeron y publicaron los hitos históricos del repositorio con sus tamaños reales de binario y cinta.
- **Sitio web educativo y jugable (`web/`):** Desarrollado con **Astro 5** y desplegado en GitHub Pages (`https://gaspar1992.github.io/Tradams/`), integra el emulador **RVMPlayer** (Amstrad CPC 6128) ejecutando la ROM directamente en el navegador junto a un registro evolutivo (*devlog*) de cada versión.

---

## 9. Evolución Cuantitativa de Métricas, Conclusiones y Trabajo Futuro

### 9.1. Tabla comparativa de evolución (`v0.1.0` → `v1.0.1`)

| Versión | Descripción del hito | Dirección máx. | `.bin` (bytes) | `.cdt` (bytes) | Tests Z80 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `v0.1.0` | Núcleo inicial jugable | `0x5892` | `22.419` | `23.329` | 28 |
| `v0.2.0` | Motor de audio AY-3-8912 y primer jefe | `0x61FF` | `24.832` | `25.651` | 38 |
| `v0.3.0` | Mask LUT `0x7F00`, Observer y *raster* 300 Hz | `0x67AD` | `26.286` | `27.199` | 52 |
| `v0.4.0` | Patrón Flyweight y jefe Burrower | `0x6CFF` | `27.648` | `28.489` | 60 |
| `v0.5.0` | Compresión **ZX7B** (`-1.751 B`) y Roguelike v2 | `0x6628` | `25.897` | `26.941` | 78 |
| `v0.6.0` | División en 6 dominios y jefe Snake | `0x6660` | `25.953` | `26.941` | 105 |
| `v1.0.1` | 40 objetos, Overlord, códigos y matriz 37× | `0x727F` | `29.056` | `30.037` | **187** |

### 9.2. Conclusiones de ingeniería

1. **Los patrones de diseño clásicos son viables y rentables en 8 bits:** Lejos de ser exclusivos de lenguajes orientados a objetos, *Flyweight*, *Observer* y las tablas de despacho $O(1)$ aportan ganancias directas de memoria y ciclos de CPU en Z80.
2. **Medir y probar vence a la intuición:** La suite *headless* en Python transformó el ciclo de desarrollo de ensamblador, permitiendo refactorizar módulos completos con seguridad y detectar errores reales invisibles a simple vista (como las colisiones horizontales en `hazards.s` o el *clobber* de `BC` en enemigos estáticos).
3. **Las restricciones de hardware pueden inspirar diseño jugable:** La aceleración progresiva de la *Snake* al reducir entidades activas y las 16 salas tácticas precalculadas demuestran que los límites de RAM y CPU pueden convertirse en virtudes de diseño.

### 9.3. Líneas de trabajo futuro

- **Carga multicapa desde cinta/disco (`.dsk` / `.cdt`):** Aprovechar la lectura por bloques para desacoplar datos de niveles avanzados o cinemáticas sin consumir los 64 KB base.
- **Expansión a bancos de 128 KB en CPC 6128:** Uso opcional de paginación para añadir pistas musicales adicionales o variantes gráficas por bioma manteniendo la compatibilidad base de 64 KB.
- **Telemetría automatizada de balanceo:** Ejecutar miles de partidas simuladas en el emulador *headless* para ajustar automáticamente probabilidades de *drop* y curvas de dificultad de `BOSS_CATALOG`.
