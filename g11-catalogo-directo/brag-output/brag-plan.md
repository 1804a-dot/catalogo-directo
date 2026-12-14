# Brag Plan: Catálogo Directo

Invocación: `/brag --full --duration 90 --tone polished` (video explicativo de 1 a 2 minutos para el Hackatón pey + CoDi® 2026, en español).

## What is this app?
Venta por catálogo sin efectivo: la vendedora arma el pedido en su celular y le manda a su clienta un cobro CoDi® (solicitud al celular, enlace por WhatsApp o QR). El dinero llega completo a la cuenta de la empresa y la comisión de la vendedora se registra en el mismo instante en que el banco confirma (API de pey: `POST /codi/pn`, `POST /codi/qr`, webhook firmado y consulta de respaldo).

## The angle
"Venta por catálogo sin efectivo." El video muestra a la vendedora (Ana Torres) cobrando un pedido de $1,207 sin tocar billetes: arma el pedido, la clienta autoriza en su banco y la comisión de $301.75 aparece en el celular de la vendedora. Cierra con el panel de la empresa: cobrado, comisiones por vendedora y bitácora de pey.

## Hook (first 2-3 seconds)
Fondo tinta (#2b1a33). Etiqueta rosa "El problema" y la línea: "La vendedora junta el efectivo de muchas clientas, va a depositarlo y espera su comisión." (palabra por palabra).

## Key moments (the middle)
- El pedido real: crema ×1 + perfume ×2 = $1,207, "Tú ganas $301.75 (25%)".
- La llamada real `POST /codi/pn` con el pedido y la vendedora en metadata.
- En 40.53 s la clienta ve "¡Pedido pagado!" y la tarjeta de comisión de la vendedora cuenta $0.00 → $301.75.
- Enlace por WhatsApp y QR CoDi® por el monto exacto (Lucía Gómez, $149).
- Panel de la empresa: $3,041 cobrado hoy, $827.05 en comisiones, $2,213.95 neto.

## Outro / punchline
"Catálogo Directo — Venta por catálogo sin efectivo." Chips de la API, URL en la nube y la nota de que no es un producto oficial de pey ni de Banxico.

## User flow worth showing
Ana arma el pedido de Ana Pérez → "Cobrar con CoDi®" → a la clienta le llega la solicitud → autoriza en su banco → "¡Pedido pagado!" y la comisión aparece en el celular de Ana.

## Tone
- Preset: polished
- Creative direction: película de producto cálida y ordenada, con la tinta ciruela y el rosa del catálogo.
- Interpretation: tomas largas de la UI real en marcos de celular, títulos que aterrizan y se quedan, pocos efectos.

## Format: landscape — 1920x1080
## Duration: 90 seconds (explícito: el encargo pide entre 1 y 2 minutos)

## Visual identity (from the project)
- Background: #2b1a33 (tinta) y #f7f3f5 (fondo claro)
- Accent: #f6b8d1 (rosa), degradado de la tarjeta de comisión #7a2e8e → #b03a72; éxito #12784a
- Text: #2b1a33 sobre claro, #ffffff sobre tinta; secundario #66586c / #4a3a52
- Display font: la app usa system-ui; en video, Open Sans 800. Mono: JetBrains Mono.
- Strongest visual element: la tarjeta morada "Comisión por cobrar a la empresa".

## Share copy (draft)
Catálogo Directo: venta por catálogo sin efectivo. La clienta paga con CoDi®, el dinero llega a la empresa y la comisión de la vendedora aparece al instante.

## Audio direction
- Role: warm bed con acentos escasos.
- Music: `happy-beats-business-moves-vol-9-by-ende-dot-app.mp3` (114.8 BPM, 113.6 s; distinta a la de Carga Lista).
- Music treatment: fade-in 0.4 s, volumen 0.30, fade-out 2.5 s.
- Music cue guidance: beats del preset; momentos grandes en 8.96 s (titular), 40.53 s (pedido pagado) y 76.32 s (logo).
- Audio-reactive treatment: none (polished; documentado).
- SFX posture: sparse, 7–9 acentos (impacto suave en el reveal, drops en los celulares, campana en el pago, card-slide en el panel, bong en el logo).
- Restraint rule: nunca más de un efecto por segundo.

## Storyboard

### Scene 1 — El problema — 7s (0–7)
Tinta. "El problema" → "La vendedora junta el efectivo de muchas clientas, va a depositarlo y espera su comisión." → "Riesgoso, lento y lleno de errores."

### Scene 2 — Catálogo Directo — 7s (7–14)
Ícono de bolsa + "Catálogo Directo". Titular en 8.96 s: "Venta por catálogo sin efectivo." Tarjeta de la portada: "Comisión por cobrar $1,284.50 · Hoy cobraste $3,412 · ganaste $853" y aviso verde "¡María pagó $459! Ganaste $114.75 · clave de rastreo confirmada por el banco." Flood a claro.

### Scene 3 — 1 · Arma el pedido — 10s (14–24)
"1 · Arma el pedido": "La vendedora elige productos de la campaña en su celular y ve cuánto va a ganar." Celular real: productos (crema ×1, perfume ×2) → datos de la clienta y "Solicitud a su celular". Chip: "$1,207 · Tú ganas $301.75 (25%)".

### Scene 4 — 2 · Manda el cobro — 14s (24–38)
"2 · Manda el cobro": "Solicitud CoDi® al celular de la clienta con la API de pey." Celular de la vendedora "Listo: Ana Pérez tiene la solicitud en su banco" y celular de la clienta "Abre la app de tu banco · $1,207". Panel `POST /codi/pn` (amount 1207, ••••••0003, concept, metadata pedido/vendedora).

### Scene 5 — 3 · Paga la clienta — 14s (38–52)
"3 · Paga la clienta": "Autoriza en su banco. El dinero llega completo a la cuenta de la empresa." En 40.53 s el celular de la clienta pasa a "¡Pedido pagado!" y la tarjeta de comisión recreada cuenta $0.00 → $301.75. "La comisión aparece en el mismo instante. Una sola vez, aunque lleguen el webhook y la consulta juntos."

### Scene 6 — Enlace y QR — 10s (52–62)
"¿La clienta no está contigo?": "Enlace por WhatsApp: paga con solicitud a su celular o con QR CoDi® por el monto exacto." Celulares: pedido guardado para Lucía Gómez ($149) y QR. Chip `POST /codi/qr · generateImage`.

### Scene 7 — Panel de la empresa — 14s (62–76)
Panel real con datos ficticios: $3,041 / $827.05 / $2,213.95; paneo a pedidos de hoy y bitácora. Notas: "Comisión congelada al crear el pedido y registrada al confirmarse el pago.", "Un pago repetido queda como alerta para devolverlo.", "pey no divide pagos: la empresa registra aquí cuándo pagó cada comisión."

### Scene 8 — Cierre — 14s (76–90)
Logo en 76.32 s, "Venta por catálogo sin efectivo." Chips: `POST /codi/pn`, `POST /codi/qr`, `Webhook firmado`, `GET /transaction/{id}`, `AWS Lambda + DynamoDB`. "En la nube: 0ne4rsfbe1.execute-api.us-east-2.amazonaws.com". Letra chica: no es producto oficial; grabado con el simulador local y datos ficticios.

**Music mood for this video:** warm, steady, upbeat-corporate.
**Audio summary:** cama estable, impacto en el reveal, campana en el pago, bong en el logo.

## Notas de datos
Capturas del simulador local con datos ficticios (55 0000 000X, clave DEMO, empresa "Catálogo Primavera" y vendedoras ficticias). Se ocultó el aviso del simulador; el video lo dice en la letra chica.
