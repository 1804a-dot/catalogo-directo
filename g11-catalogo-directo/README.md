# Catálogo Directo · venta por catálogo sin efectivo

La vendedora de catálogo le manda el cobro CoDi® a su clienta desde su celular. El dinero llega directo a la cuenta de la empresa (la de la API key de pey) y la comisión de la vendedora se acredita en el mismo instante en que el banco confirma.

- **Carpeta:** `proyectos/g11-catalogo-directo` · **Pila:** `G11CatalogoDirecto` · **Parámetros SSM:** `/g11-catalogo-directo/...`
- **Local:** `python dev.py --simulador` → http://127.0.0.1:8311/demo (PIN de la empresa en el simulador: 2580)
- **Pruebas:** `python -m unittest discover -s tests` → 30 pruebas, sin red (pey falso).

## 1. Descripción para la postulación

En la venta por catálogo, la vendedora cobra en efectivo casa por casa, junta el dinero de muchas clientas, va a depositarlo y espera a que la empresa le calcule su comisión. Es riesgoso para ella, lento para la empresa y deja errores en las cuentas. **Catálogo Directo** cambia el efectivo por CoDi®, que ya viene en la app de los bancos:

1. **La vendedora arma el pedido** en `/v/<código>` (su enlace personal): elige productos de la campaña y ve cuánto va a ganar.
2. **Manda el cobro con la API de pey.** `POST /codi/pn` envía la solicitud CoDi® al celular de la clienta por el total exacto, con `metadata` de pedido y vendedora. O le manda por WhatsApp el enlace `/p/<pedido>`, donde la clienta paga con la solicitud a su celular o con un QR CoDi® (`POST /codi/qr` con `generateImage`).
3. **La clienta autoriza en su banco.** El dinero llega a la cuenta de la empresa: la vendedora nunca toca el dinero.
4. **Comisión al instante.** pey avisa con el webhook `codi.pn.payment_received` / `codi.qr.payment_received`; se verifica la firma Standard Webhooks y se descarta el `webhook-id` repetido. Si el webhook tarda, se consulta `GET /transaction/{id}` (o `GET /transaction/codi/qr/{id}`). Una escritura condicional en DynamoDB marca el pedido pagado **una sola vez** y acredita la comisión (porcentaje congelado al crear el pedido) en el saldo de la vendedora, que lo ve en su app.

El pedido entra a la campaña ya pagado: no se entrega primero para cobrar después.

La empresa ve en `/empresa` lo cobrado con CoDi® en el día, las comisiones generadas, el neto, lo que falta pagar a cada vendedora y una bitácora con la llamada a pey detrás de cada evento. Ahí da de alta vendedoras (cada una con su enlace y su porcentaje) y registra el pago de comisiones.

**Uso de la API de pey:** `POST /codi/pn`, `POST /codi/qr`, webhook firmado (`codi.pn.payment_received`, `codi.qr.payment_received`), `GET /transaction/{id}` y `GET /transaction/codi/qr/{id}`. Sin la API key configurada la empresa **no cobra** (no hay pagos simulados en la versión publicada).

## 2. Instrucciones de prueba para el jurado

URL pública: la salida `Url` del despliegue (ver §5).

1. Abre **`/demo`**: a la izquierda el celular de la vendedora (Ana, Lupita o Rocío, datos ficticios), al centro el de la clienta y a la derecha las llamadas a pey en vivo.
2. En el celular de la vendedora toca **+ Nuevo pedido**, agrega el producto **“Prueba del jurado” ($1)**, escribe un nombre y **tu celular** (el registrado con CoDi® en tu banco), deja “Solicitud a su celular” y toca **Cobrar con CoDi®**. En la bitácora aparece `POST /codi/pn` y el celular de la clienta se abre solo.
3. Autoriza **$1** en la notificación CoDi® de tu banco. En segundos la bitácora muestra el webhook firmado, la clienta ve **“¡Pedido pagado!”** con la clave de rastreo y la vendedora recibe el aviso **“Ganaste $0.25”** en su saldo.
4. Opción QR: en el celular de la clienta toca **“Pagar con QR”** y escanéalo con la app de tu banco.
5. Panel: **`/empresa`**. Con la demo del jurado activa y sin PIN propio, el PIN de prueba aparece en la pantalla de entrada; si la empresa configuró su PIN, va en la postulación. Ahí ves cobrado, comisiones y neto, registras el pago de comisiones y das de alta vendedoras.

Casos que puedes provocar: paga el push y también el QR del mismo pedido (el segundo pago no da otra comisión y aparece como alerta para devolverlo); cancela un pedido y luego autoriza la solicitud (el pago se registra igual y la comisión se gana, porque el dinero sí llegó).

## 3. Guion del video (1 a 2 min)

1. (0:00) Problema: la vendedora de catálogo carga efectivo, deposita y espera su comisión; la empresa concilia a mano.
2. (0:15) La vendedora arma el pedido en su celular (perfume + labial) y ve cuánto gana. Toca “Cobrar con CoDi®”. Corte a la bitácora: `POST /codi/pn`.
3. (0:35) La notificación CoDi® llega a la clienta; autoriza.
4. (0:45) Webhook firmado → “¡Pedido pagado!” con clave de rastreo; la vendedora recibe “¡María pagó! Ganaste $147”.
5. (1:05) Enlace por WhatsApp: la clienta paga desde `/p/<pedido>` con push o QR.
6. (1:15) Panel de la empresa: cobrado, comisiones, neto, por pagar a cada vendedora, registro del pago de comisiones y la llamada a pey detrás de cada evento.
7. (1:35) Cierre: AWS (Lambda, API Gateway, DynamoDB, CDK) + API de pey; “el dinero va directo a la empresa y la comisión aparece cuando el banco confirma”.

## 4. Componentes previos y de terceros

- `app/peycore/` y `infra/pila_base.py`: núcleo propio compartido por los proyectos de este repositorio (cliente de pey, webhooks firmados, almacén DynamoDB/JSON, enrutador HTTP para Lambda).
- `app/static/vendor/qrcode-generator-1.4.4.js`: qrcode-generator 1.4.4 de Kazuhiko Arase, licencia MIT (respaldo para dibujar el QR si pey no manda imagen).
- Sin otras dependencias: Python estándar + `boto3` (incluido en Lambda). Sin CDN.
- Empresa, campaña, productos y vendedoras de ejemplo son ficticios (se configuran en `infra/app.py`).

## 5. Despliegue

Desde AWS CloudShell (us-east-2), con el repositorio en `~/proyectos`:

```bash
bash desplegar.sh g11-catalogo-directo                 # crea la pila G11CatalogoDirecto y muestra la Url
bash g11-catalogo-directo/infra/configurar-catalogo.sh  # API key de pey, secreto del webhook y PIN de la empresa (los escribe una persona)
```

En el portal de pey registra el webhook `https://<Url>/webhooks/pey` (eventos de CoDi) y usa su secreto en el paso anterior. En el hackatón la API key de prueba se comparte con Carga Lista (G10) y pey admite un solo webhook por key: el webhook apunta a Carga Lista, que reenvía intacto a `https://<Url de Catálogo>/webhooks/pey` (variable `REENVIAR_WEBHOOK` de G10). La firma se verifica aquí con el mismo secreto. La Lambda toma las claves nuevas en menos de un minuto: `GET /api/salud` debe responder `"peyConfigurado": true`.

Variables (en `infra/app.py`): `EMPRESA_NOMBRE`, `CAMPANA`, `PRODUCTOS` (JSON), `COMISION_DEFECTO`, `PRUEBA_JURADO` (producto de $1, vendedoras de ejemplo y bitácora pública en `/demo`).

## 6. Pendientes y riesgos conocidos

- **La comisión no se divide en pey:** la API cobra el total a la cuenta de la empresa y no hace pagos salientes. La comisión se calcula y se registra al confirmarse el pago; la empresa la paga por fuera (SPEI) y registra la referencia en el panel. La vendedora ve ambos movimientos.
- **Devoluciones:** la API de pey no devuelve dinero. Un pago repetido (push y QR del mismo pedido, o un QR pagado dos veces) queda como alerta para devolverlo por fuera y registrarlo.
- **Una solicitud push no se puede retirar:** si la vendedora cancela el pedido y la clienta autoriza después, el pago se registra y la comisión se gana.
- **Prueba real:** no hay sandbox en pey; la prueba con dinero la hace una persona con su propia API key ($1 o menos).
- **Demo pública:** con `PRUEBA_JURADO=1` los enlaces de las vendedoras de ejemplo y la bitácora (celular enmascarado) son públicos en `/demo`, y el PIN de prueba se muestra si no hay PIN propio. Las solicitudes tienen freno por celular (3 cada 10 min) y por vendedora (30 por hora). En una empresa real se apaga.
