# TradAms | Roguelike de 8 bits para Amstrad CPC 464/6128

- **Genre:** Roguelike, Dungeon Crawl, Shooter, Action-Adventure
- **Language:** Z80 Assembly & Machine Language (ASXXXX)
- **Framework:** CPCtelera `v1.4.2`

## Enlaces del proyecto

- **Jugar en el navegador (Astro + RVMPlayer CPC 6128) y Devlog:** https://gaspar1992.github.io/Tradams/
- **Releases históricas y binarios (`.bin`, `.cdt`, `.dsk`):** https://github.com/Gaspar1992/Tradams/releases
- **Documentación académica y técnica (`v1-original` y `v2-ampliacion`):** [docs/README.md](docs/README.md)
- **Guía de contribución y guardrails de Low-RAM:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Vídeos originales del proyecto:**
  - Demo inicial: https://www.youtube.com/watch?v=Xv-AejgvziU
  - Demo con enemigos: https://www.youtube.com/watch?v=a5fIzhD71VM

## Compilación y tests rápidos

```bash
# Compilar versión Release (DEBUG=0) usando contenedor CPCtelera
cd TradAms && podman run --rm -v "$PWD":/work:Z -w /work localhost/cpctelera:dev sh -c "make clean && make"

# Ejecutar suite de 187 tests headless Z80
cd TradAms && pytest -q tests
```
