# Catálogo Directo

Venta por catálogo sin efectivo: la clienta paga con CoDi® y la comisión de la vendedora aparece al instante.

Proyecto para el Hackatón pey + CoDi® 2026. Catálogo Directo no es un producto oficial de pey ni de Banxico; usa la API pública de pey.

## Ligas

- **Demo en AWS:** https://0ne4rsfbe1.execute-api.us-east-2.amazonaws.com (recorrido guiado para el jurado: https://0ne4rsfbe1.execute-api.us-east-2.amazonaws.com/demo)
- **Video explicativo (90 s), el mismo archivo en los dos lados:**
  - En el repo: https://github.com/1804a-dot/catalogo-directo/blob/main/g11-catalogo-directo/brag-output/brag.mp4
  - En Drive: https://drive.google.com/file/d/1z4Z8-chAWPjK0BBVEQ-KdPlzzJX5XSVV/view
- **Carpeta de Drive** (video, póster, este README y el texto para compartir): https://drive.google.com/drive/folders/1l9jmvs3rp-NvCe9pJyod-7umax0h5CRC
- **Repo** (privado): https://github.com/1804a-dot/catalogo-directo
- **Código, pruebas y documentación completa:** https://github.com/1804a-dot/catalogo-directo/blob/main/g11-catalogo-directo/README.md

## Estado de la entrega

- Desplegado en AWS (us-east-2) con Lambda, API Gateway, DynamoDB y SSM.
- Los cobros son reales con la API de pey: `POST /codi/pn` y confirmación consultando a pey cada 2 a 3 segundos (el webhook firmado es opcional).
- Mientras no se guarde la API key de pey en SSM, la demo en la nube está en modo demo: se recorren todas las pantallas y avisan que la empresa todavía no puede cobrar. El cobro completo se ve en el video y en el simulador local.
- Para activar los cobros: `bash g11-catalogo-directo/infra/configurar-catalogo.sh` en CloudShell (pide la key sin mostrarla y la guarda en SSM). Las reglas del hackatón piden una credencial por proyecto.

## Texto para compartir

Les presento Catálogo Directo: venta por catálogo sin efectivo. La clienta paga con CoDi® desde su banco, el dinero llega directo a la empresa y la comisión de la vendedora aparece al instante, con la API de pey.

## Probar en local

```
cd g11-catalogo-directo
python dev.py --simulador
```

Abre http://127.0.0.1:8311/demo. El simulador imita a pey y al banco, con datos ficticios.

## Desplegar en AWS (CloudShell, us-east-2)

```
python empaquetar.py paquete.zip g11-catalogo-directo
# En CloudShell: Acciones > Cargar archivo, y luego
mkdir -p ~/proyectos && cd ~/proyectos && unzip -oq ~/paquete.zip && bash desplegar.sh g11-catalogo-directo
```

La API key de pey nunca va en el repo: se guarda en SSM con `g11-catalogo-directo/infra/configurar-catalogo.sh`.

## Créditos del video

- Hecho con brag (versión completa) y HyperFrames; la composición editable está en https://github.com/1804a-dot/catalogo-directo/tree/main/g11-catalogo-directo/brag-output/composition
- Música: "Happy Beats / Business Moves" vol. 9, Sascha Ende, ende.app (CC BY 4.0).
- Efectos de sonido: Kenney (CC0).
- Capturas: simulador local del proyecto con datos ficticios.
