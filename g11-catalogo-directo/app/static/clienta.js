/* Pagina de la clienta (/p/<pedido>?k=<llave>): ve su pedido y lo paga con CoDi (solicitud a su celular o QR). */
'use strict';

const PID = segmento(1);
const K = new URLSearchParams(location.search).get('k') || '';
const app = $('#app');
let CFG = null, P = null, sondeo = null, firma = '', desfase = 0;

const ruta = (r) => `${r}?k=${encodeURIComponent(K)}`;

async function cargar() {
  clearTimeout(sondeo);
  try {
    P = await api(ruta(`/api/p/${encodeURIComponent(PID)}`));
  } catch (e) {
    if (e.status === 404) return render('error', [el('h2', { style: { marginTop: '1rem' }, text: 'No encontramos este pedido' }), el('p', { text: e.message })]);
    sondeo = setTimeout(cargar, 4000);
    return;
  }
  desfase = P.ahora - Date.now() / 1000;
  $('#empresa').textContent = P.empresa;
  $('#titulo').textContent = `Pedido con ${P.vendedora}`;
  const f = JSON.stringify([P.estado, P.cobrosActivos.map(c => c.id + c.estado), P.rastreo]);
  if (f !== firma) { firma = f; pintarPedido(); }
  if (P.estado === 'por_cobrar') sondeo = setTimeout(cargar, 2000);
}

function render(v, nodos) { vaciar(app).append(...nodos.filter(Boolean)); }

function ticket() {
  return el('section', { class: 'ticket', 'aria-label': 'Detalle del pedido' }, el('table', null, el('tbody', null,
    P.renglones.map(r => el('tr', null, el('td', { text: `${r.cantidad} × ${r.nombre}` }), el('td', { class: 'num', text: pesos(r.precio * r.cantidad) }))),
    el('tr', { class: 'tot' }, el('td', { text: 'Total' }), el('td', { class: 'num', text: pesos(P.total, true) })))));
}

function pintarPedido() {
  if (P.estado === 'pagado') return vistaPagado();
  if (P.estado === 'cancelado') return render('cancelado', [ticket(), el('div', { class: 'aviso aviso-ambar', style: { marginTop: '1rem' }, text: `${P.vendedora} canceló este pedido. Si quieres comprar, pídele uno nuevo.` })]);
  const push = P.cobrosActivos.filter(c => c.metodo === 'push').pop();
  const qr = P.cobrosActivos.filter(c => c.metodo === 'qr').pop();
  const nodos = [el('p', { style: { marginTop: '1rem' }, text: `Hola ${P.clienta.split(' ')[0]}. Paga tu pedido con CoDi® desde la app de tu banco: el dinero llega directo a ${P.empresa}.` }), ticket()];
  if (CFG && CFG.simulador && (push || qr)) nodos.push(el('div', { class: 'aviso aviso-ambar', style: { marginTop: '1rem' } }, el('b', { text: 'Simulador local: ' }), 'no es un cobro real. ',
    el('button', { class: 'btn btn-ambar btn-chico', type: 'button', text: 'Simular pago del banco', onclick: async (ev) => {
      ev.target.disabled = true; try { await api(ruta(`/api/simulador/${PID}/pagar`), { body: {} }); cargar(); } catch (e) { toast(e.message, 'error'); ev.target.disabled = false; }
    } })));
  if (push) {
    nodos.push(el('section', { class: 'seccion centro' },
      el('h2', { text: 'Abre la app de tu banco' }),
      el('p', null, 'Te mandamos una solicitud de cobro CoDi® al celular ', el('b', { text: '••' + push.telefono.slice(-4) }), '.'),
      el('div', { class: 'grande', text: pesos(P.total) }),
      el('p', null, el('span', { class: 'chip chip-ambar' }, el('span', { class: 'punto vivo' }), 'Esperando a tu banco'), ' ',
        el('span', { class: 'muted' }, 'vence en ', el('span', { class: 'cifra', 'data-vence': push.vence, text: mmss(push.vence - Date.now() / 1000 - desfase) })))));
  }
  if (qr) {
    nodos.push(el('section', { class: 'seccion centro' }, el('h2', { text: 'Escanea con la app de tu banco' }),
      el('div', { class: 'qr-caja' }, qr.qrImagen ? el('img', { src: qr.qrImagen, alt: `QR CoDi por ${pesos(P.total)}` }) : qrSvg(qr.qrString || '', 2)),
      el('p', { class: 'muted' }, 'QR CoDi® por el monto exacto · vence en ', el('span', { class: 'cifra', 'data-vence': qr.vence, text: mmss(qr.vence - Date.now() / 1000 - desfase) }))));
  }
  nodos.push(opciones(!!push, !!qr));
  render('pagar', nodos);
}

function opciones(hayPush, hayQr) {
  const tel = el('input', { type: 'tel', id: 'tel', inputmode: 'tel', maxlength: 20, autocomplete: 'tel-national', placeholder: '55 0000 0000' });
  const err = el('div', { class: 'error-campo', role: 'alert' });
  const pedir = async (metodo, boton) => {
    err.textContent = ''; boton.disabled = true;
    const d = celular10(tel.value);
    if (metodo === 'push' && tel.value.trim() && d.length !== 10) { err.textContent = 'Escribe un celular de 10 dígitos.'; boton.disabled = false; tel.focus(); return; }
    try {
      P = await api(ruta(`/api/p/${PID}/cobro`), { body: { metodo, telefono: d || undefined } });
      firma = ''; cargar();
      anunciar(metodo === 'push' ? 'Solicitud enviada. Abre la app de tu banco.' : 'QR listo. Escanéalo con la app de tu banco.');
    } catch (e) { err.textContent = e.message; boton.disabled = false; }
  };
  const bPush = el('button', { class: 'btn btn-verde btn-ancho', type: 'button', text: hayPush ? 'Mandar la solicitud otra vez' : 'Mandar la solicitud a mi celular', onclick: (ev) => pedir('push', ev.currentTarget) });
  const bQr = el('button', { class: 'btn btn-claro btn-ancho', type: 'button', text: 'Pagar con QR (desde otra pantalla)', onclick: (ev) => pedir('qr', ev.currentTarget) });
  return el('section', { class: 'seccion' },
    el('h2', { style: { fontSize: '1.05rem' }, text: hayPush || hayQr ? '¿No te llegó o prefieres otra forma?' : '¿Cómo quieres pagar?' }),
    el('label', { for: 'tel', text: P.tel4 ? `Tu celular (déjalo vacío para usar el ••${P.tel4})` : 'Tu celular (el de la app de tu banco)' }), tel, err,
    el('div', { style: { display: 'grid', gap: '.6em', marginTop: '.8em' } }, bPush, hayQr ? null : bQr),
    el('p', { class: 'muted', style: { fontSize: '.85rem', marginTop: '.8em' }, text: 'No compartimos tu número. La solicitud vence en 6 minutos; si no la autorizas, no se te cobra nada.' }));
}

function vistaPagado() {
  const filas = [['Pagaste', pesos(P.total, true)], ['A', P.empresa], ['Tu vendedora', P.vendedora]];
  if (P.pagadoEn) filas.push(['Fecha', fechaHora(P.pagadoEn)]);
  filas.push(['Clave de rastreo', P.rastreo || '—']);
  render('pagado', [
    el('div', { class: 'centro', style: { marginTop: '1rem' } },
      el('div', { class: 'ok', 'aria-hidden': 'true' }, el('svg:svg', { viewBox: '0 0 24 24', width: 46, height: 46 }, el('svg:path', { d: 'M5 12.5l4.5 4.5L19 7.5', fill: 'none', stroke: '#fff', 'stroke-width': 3, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }))),
      el('h2', { text: '¡Pedido pagado!' }), el('p', { text: `Tu pedido ya entró a la campaña. ${P.vendedora} te avisa cuando llegue.` })),
    el('section', { class: 'ticket recibo' }, el('dl', null, filas.map(([k, v]) => [el('dt', { text: k }), el('dd', { text: v })]))),
    ticket()]);
  anunciar('Pedido pagado.');
}

setInterval(() => { for (const n of $$('[data-vence]')) n.textContent = mmss(Number(n.dataset.vence) - Date.now() / 1000 - desfase); }, 1000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && P && P.estado === 'por_cobrar') cargar(); });

(async function () {
  $('#logo').append(iconoBolsa(20));
  try { CFG = await api('/api/config'); } catch (e) { CFG = null; }
  if (!K) return render('error', [el('h2', { style: { marginTop: '1rem' }, text: 'Falta el enlace completo' }), el('p', { text: 'Abre el enlace que te mandó tu vendedora.' })]);
  cargar();
})();
