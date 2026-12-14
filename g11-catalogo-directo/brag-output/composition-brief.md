# Hyperframes Composition Brief: Catálogo Directo

## Objective
Video explicativo de 90 s (estilo brag, tono polished) de Catálogo Directo para el Hackatón pey + CoDi® 2026.

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080, 30 fps
- Duration: 90 s (el usuario pidió entre 1 y 2 minutos)

## Source Material
- Project root: `proyectos/g11-catalogo-directo`
- Primary files read: `app/static/index.html`, `catalogo.css`, `comun.js`, `vendedora.js`, `pedido.js`, `empresa.js`, `README.md`
- Product name: Catálogo Directo
- Tagline: "Venta por catálogo sin efectivo."
- Key UI to recreate: la tarjeta morada "Comisión por cobrar a la empresa" (cuenta $0.00 → $301.75).
- Copy that must appear verbatim:
  - "Venta por catálogo sin efectivo."
  - "La vendedora elige productos de la campaña en su celular y ve cuánto va a ganar."
  - "El pedido entra a la campaña ya pagado: no se entrega primero y se cobra después."
  - "Catálogo Directo no es un producto oficial de pey ni de Banxico; usa la API pública de pey."
- Real screenshots (simulador local, datos ficticios) in `assets/img/`: ven-pedido, ven-pedido-abajo, ven-creado, cli-push, cli-pagado, ven-comision, ven-enlace, cli-qr, empresa (recortado a empresa-rec).

## Creative Direction
- Tone preset: polished
- Creative direction: película de producto cálida con la tinta ciruela y el rosa del catálogo.
- Interpretation: tomas largas de la UI real en marcos de celular, títulos que aterrizan y se quedan, transiciones con causa (blur swap, colour flood), pocos efectos.
- Avoid: lenguaje SaaS genérico, relleno abstracto, rediseñar la app, anillos de clic, rebotes en UI.

## Visual Identity
- Background: #2b1a33 / #f7f3f5
- Text: #2b1a33 / #ffffff / #66586c
- Accent: #f6b8d1 (rosa); tarjeta de comisión #7a2e8e → #b03a72; éxito #12784a
- Display font: Open Sans 800; mono JetBrains Mono
- LOOK: tinta #2b1a33 con rosa #f6b8d1 como acento; tarjetas blancas radio 14 px; celular con marco #1d1222 radio 46 px. BANNED: gradientes a pantalla completa, partículas, ecualizadores.

## Storyboard
Ver `brag-plan.md`. Resumen:
1. El problema — 7s
2. Catálogo Directo (reveal + tarjeta de comisión) — 7s
3. 1 · Arma el pedido — 10s
4. 2 · Manda el cobro (vendedora + clienta + POST /codi/pn) — 14s
5. 3 · Paga la clienta (pedido pagado + comisión contando) — 14s
6. Enlace y QR — 10s
7. Panel de la empresa — 14s
8. Cierre — 14s

## Audio
- Audio role: warm bed, acentos escasos.
- Music: `assets/music/happy-beats-business-moves-vol-9-by-ende-dot-app.mp3`, volumen 0.30, fade-in 0.4 s, fade-out 2.5 s.
- Music cue guidance: `<brag>/assets/music/cues/happy-beats-business-moves-vol-9-by-ende-dot-app.music-cues.json`; locks en 8.96, 40.53 y 76.32 s.
- Audio-reactive treatment: none (decisión de tono; documentado).
- SFX: `assets/sfx/` — impactSoft_medium_001/004, impactBell_heavy_000, bong_001, drop_001/002, card-slide-1.

## Hyperframes Instructions
Composición en `index.html` con una escena por bloque cronometrado; `check` es la puerta antes de renderizar. Mostrar UI real; todo texto legible; 90 s.
