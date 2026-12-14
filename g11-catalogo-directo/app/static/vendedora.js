/* App de la vendedora (/v/<codigo>?k=<llave>): arma el pedido, lo cobra con CoDi y ve su comision al instante. */
'use strict';

const CODIGO = segmento(1).toUpperCase();
const K = new URLSearchParams(location.search).get('k') || localStorage.getItem('catalogo:k:' + CODIGO) || '';
if (K) { try { localStorage.setItem('catalogo:k:' + CODIGO, K); } catch (e) { /* modo privado */ } }
const app = $('#app');
let CFG = null, DATOS = null, vista = '', sondeo = null, firma = '';
let pagadosVistos = null;
let carrito = {};

const llamar = (ruta, cuerpo) => api(ruta + (ruta.includes('?') ? '&' : '?') + 'k=' + encodeURIComponent(K), cuerpo !== undefined ? { body: cuerpo } : {});

function pintar(v, ...nodos) {
  vista = v;
  vaciar(app).append(...nodos.filter(Boolean));
}

function avisarPadre(msg) { try { if (window.parent !== window) window.parent.postMessage({ origen: 'catalogo', ...msg }, location.origin); } catch (e) { /* nada */ } }

// ------------------------------------------------------------------ inicio

async function cargar() {
  clearTimeout(sondeo);
  try {
    DATOS = await llamar(`/api/v/${encodeURIComponent(CODIGO)}`);
  } catch (e) {
    if (e.status === 401 || e.status === 404) return pintar('error', el('h2', { text: 'Este enlace no es válido' }), el('p', { text: e.message }));
    sondeo = setTimeout(cargar, 5000);
    return;
  }
  $('#hola').textContent = 'Hola, ' + DATOS.vendedora.nombre.split(' ')[0];
  $('#empresa').textContent = `${DATOS.empresa} · ${DATOS.campana}`;
  const pagados = new Set(DATOS.pedidos.filter(p => p.estado === 'pagado').map(p => p.id));
  if (pagadosVistos) {
    for (const p of DATOS.pedidos) if (p.estado === 'pagado' && !pagadosVistos.has(p.id)) {
      toast(`¡${p.clienta} pagó ${pesos(p.total)}! Ganaste ${pesos(p.comision, true)}.`);
      anunciar(`${p.clienta} pagó. Ganaste ${pesos(p.comision, true)} de comisión.`);
    }
  }
  pagadosVistos = pagados;
  const f = JSON.stringify(DATOS, (k, v) => (k === 'ahora' ? undefined : v));
  if ((vista === '' || vista === 'inicio') && f !== firma) { firma = f; vistaInicio(); }
  sondeo = setTimeout(cargar, 3000);
}

function tarjetaSaldo() {
  return el('section', { class: 'saldo', 'aria-label': 'Tu comisión' },
    el('div', { style: { fontSize: '.9rem', opacity: '.9' }, text: 'Comisión por cobrar a la empresa' }),
    el('div', { class: 'grande', text: pesos(DATOS.saldo.porPagar, true) }),
    el('div', { class: 'linea' }, el('span', { text: `Hoy cobraste ${pesos(DATOS.hoy.cobrado)}` }), el('span', { text: `ganaste ${pesos(DATOS.hoy.comision, true)}` })),
    el('div', { class: 'linea' }, el('span', { text: `Tu comisión: ${DATOS.vendedora.comision}%` }), el('span', { text: `Ya te pagaron ${pesos(DATOS.saldo.pagada, true)}` })));
}

function tarjetaPedido(p) {
  const acciones = [];
  if (p.estado === 'por_cobrar') {
    acciones.push(el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: 'Compartir enlace', onclick: () => compartir(p) }));
    acciones.push(el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: p.tel4 ? 'Reenviar a ••' + p.tel4 : 'Mandar a su celular', onclick: (ev) => reenviar(ev, p) }));
    acciones.push(el('button', { class: 'btn btn-peligro btn-chico', type: 'button', text: 'Cancelar', onclick: (ev) => cancelar(ev, p) }));
  }
  const chip = { pagado: 'chip-verde', por_cobrar: 'chip-ambar', cancelado: '' }[p.estado] || '';
  const esperando = p.estado === 'por_cobrar' && p.cobrosActivos.length;
  return el('article', { class: 'pedido ' + p.estado },
    el('div', { class: 'arriba' }, el('b', { text: p.clienta }), el('span', { class: 'cifra', style: { fontWeight: 750 }, text: pesos(p.total) })),
    el('div', { class: 'det', text: p.renglones.map(r => `${r.cantidad} × ${r.nombre}`).join(' · ') }),
    el('div', { class: 'det' }, el('span', { class: 'chip ' + chip }, esperando ? el('span', { class: 'punto vivo' }) : null, esperando ? 'Esperando a su banco' : ESTADOS_PEDIDO[p.estado]),
      ' ', p.estado === 'pagado' ? `Ganaste ${pesos(p.comision, true)} · clave ${p.rastreo || '—'}` : `Tu comisión al cobrarse: ${pesos(p.comision, true)}`),
    acciones.length ? el('div', { class: 'fila-btns' }, acciones) : null);
}

function vistaInicio() {
  const pedidos = DATOS.pedidos;
  pintar('inicio', tarjetaSaldo(),
    !CFG.peyConfigurado ? el('div', { class: 'aviso aviso-rojo', style: { marginTop: '1rem' }, text: 'La empresa todavía no configuró su API key de pey: por ahora no se puede cobrar.' }) : null,
    CFG.simulador ? el('div', { class: 'aviso aviso-ambar', style: { marginTop: '1rem' }, text: 'Simulador local: los cobros no son reales.' }) : null,
    el('div', { class: 'seccion' }, el('button', { class: 'btn btn-ancho', type: 'button', text: '+ Nuevo pedido', onclick: () => vistaNuevo() })),
    el('section', { class: 'seccion' }, el('h2', { text: 'Mis pedidos' }),
      pedidos.length ? el('div', { class: 'pedidos' }, pedidos.map(tarjetaPedido)) : el('p', { class: 'muted', text: 'Todavía no tienes pedidos. Arma el primero: tu clienta paga con CoDi® y tu comisión aparece aquí al instante.' })),
    DATOS.movimientos.length ? el('section', { class: 'seccion' }, el('h2', { text: 'Movimientos de comisión' }),
      DATOS.movimientos.map(m => el('div', { class: 'mov' },
        el('span', { text: m.tipo === 'comision' ? `Comisión · ${m.clienta || ''}` : `Te pagó la empresa · ${m.referencia || ''}` }),
        el('span', { class: 'cifra', style: { color: m.tipo === 'comision' ? 'var(--verde)' : 'var(--tinta-2)', fontWeight: 700 }, text: (m.tipo === 'comision' ? '+' : '−') + pesos(m.monto, true) })))) : null);
}

async function reenviar(ev, p) {
  const b = ev.currentTarget; b.disabled = true;
  try { await llamar(`/api/v/${CODIGO}/pedidos/${p.id}/cobrar`, {}); toast('Solicitud enviada a su banco.'); cargar(); }
  catch (e) { toast(e.message, 'error'); b.disabled = false; }
}

async function cancelar(ev, p) {
  const b = ev.currentTarget;
  if (b.dataset.confirmar !== '1') { b.dataset.confirmar = '1'; b.textContent = '¿Seguro? Toca otra vez'; setTimeout(() => { b.dataset.confirmar = ''; b.textContent = 'Cancelar'; }, 4000); return; }
  b.disabled = true;
  try { await llamar(`/api/v/${CODIGO}/pedidos/${p.id}/cancelar`, {}); toast('Pedido cancelado.'); cargar(); }
  catch (e) { toast(e.message, 'error'); b.disabled = false; }
}

function enlaceDe(p) { return `${location.origin}/p/${p.id}?k=${encodeURIComponent(p.llave)}`; }

function compartir(p) {
  const url = enlaceDe(p);
  const texto = `Hola ${p.clienta.split(' ')[0]}, tu pedido de ${DATOS.empresa} es de ${pesos(p.total)}. Págalo con CoDi® desde tu banco aquí: ${url}`;
  avisarPadre({ tipo: 'enlace', url });
  if (navigator.share) { navigator.share({ text: texto }).catch(() => {}); return; }
  window.open('https://wa.me/?text=' + encodeURIComponent(texto), '_blank', 'noopener');
}

// ------------------------------------------------------------------ nuevo pedido

function vistaNuevo() {
  carrito = {};
  const cats = {};
  for (const p of CFG.productos) (cats[p.categoria || 'Otros'] = cats[p.categoria || 'Otros'] || []).push(p);
  const totalNodo = el('div', { class: 'suma', text: '$0' });
  const comNodo = el('div', { class: 'gana' });
  const nombre = el('input', { type: 'text', id: 'clienta', maxlength: 40, autocomplete: 'off', placeholder: 'Ej. María López', required: true });
  const tel = el('input', { type: 'tel', id: 'tel', inputmode: 'tel', maxlength: 20, autocomplete: 'off', placeholder: '55 0000 0000', 'aria-describedby': 'tel-ayuda' });
  const err = el('div', { class: 'error-campo', role: 'alert' });
  const enviar = el('button', { class: 'btn btn-verde', type: 'submit', text: 'Cobrar con CoDi®' });
  const opPush = el('input', { type: 'radio', name: 'metodo', value: 'push', checked: true });
  const opEnlace = el('input', { type: 'radio', name: 'metodo', value: 'enlace' });
  tel.addEventListener('change', () => { const d = celular10(tel.value); if (d.length === 10) tel.value = telFmt(d); });

  function actualizar() {
    const total = CFG.productos.reduce((s, p) => s + (carrito[p.clave] || 0) * p.precio, 0);
    totalNodo.textContent = pesos(total);
    comNodo.textContent = `Tú ganas ${pesos(total * DATOS.vendedora.comision / 100, true)} (${DATOS.vendedora.comision}%)`;
    enviar.disabled = total <= 0;
  }
  function filaProducto(p) {
    const out = el('output', { 'aria-live': 'polite', text: '0' });
    const fila = el('div', { class: 'prod' },
      el('div', null, el('b', { text: p.nombre }), el('small', { text: pesos(p.precio) })),
      el('div', { class: 'cant', role: 'group', 'aria-label': 'Cantidad de ' + p.nombre },
        el('button', { type: 'button', 'aria-label': 'Quitar uno', text: '−', onclick: () => cambiar(-1) }), out,
        el('button', { type: 'button', 'aria-label': 'Agregar uno', text: '+', onclick: () => cambiar(1) })));
    function cambiar(d) {
      carrito[p.clave] = Math.max(0, Math.min(20, (carrito[p.clave] || 0) + d));
      out.textContent = carrito[p.clave];
      fila.classList.toggle('elegido', carrito[p.clave] > 0);
      actualizar();
    }
    return fila;
  }
  const form = el('form', { novalidate: true, onsubmit: async (ev) => {
    ev.preventDefault(); err.textContent = '';
    const items = Object.entries(carrito).filter(([, c]) => c > 0).map(([clave, cantidad]) => ({ clave, cantidad }));
    const metodo = opPush.checked ? 'push' : 'enlace';
    const d = celular10(tel.value);
    if (nombre.value.trim().length < 2) { err.textContent = 'Escribe el nombre de tu clienta.'; nombre.focus(); return; }
    if (metodo === 'push' && d.length !== 10) { err.textContent = 'Para mandarle la solicitud a su banco escribe su celular de 10 dígitos.'; tel.focus(); return; }
    if (d && d.length !== 10) { err.textContent = 'El celular debe tener 10 dígitos.'; tel.focus(); return; }
    enviar.disabled = true; enviar.textContent = metodo === 'push' ? 'Mandando la solicitud a su banco…' : 'Guardando…';
    try {
      const r = await llamar(`/api/v/${CODIGO}/pedidos`, { clienta: nombre.value, telefono: d, items, metodo });
      vistaCreado(r);
    } catch (e) { err.textContent = e.message; enviar.disabled = false; enviar.textContent = 'Cobrar con CoDi®'; }
  } },
  el('button', { class: 'volver', type: 'button', text: '← Mis pedidos', onclick: () => { vista = 'inicio'; firma = ''; vistaInicio(); } }),
  el('h2', { style: { marginTop: '.4rem' }, text: 'Nuevo pedido' }),
  el('section', { class: 'seccion' }, el('h2', { text: '1. Productos de la campaña' }),
    el('div', { class: 'lista-prod' }, Object.entries(cats).map(([cat, ps]) => [el('div', { class: 'cat', text: cat }), ps.map(filaProducto)]))),
  el('section', { class: 'seccion' }, el('h2', { text: '2. Tu clienta' }),
    el('label', { for: 'clienta', text: 'Nombre' }), nombre,
    el('label', { for: 'tel', style: { marginTop: '.7em' }, text: 'Celular (el de la app de su banco)' }), tel,
    el('div', { class: 'ayuda', id: 'tel-ayuda', text: 'Ahí le llega la solicitud de cobro CoDi®. Solo se guarda para este pedido.' })),
  el('section', { class: 'seccion' }, el('h2', { text: '3. ¿Cómo le cobras?' }),
    el('div', { class: 'opciones', role: 'radiogroup' },
      el('label', { class: 'opcion' }, opPush, el('span', null, el('b', { text: 'Solicitud a su celular' }), el('br'), el('small', { class: 'muted', text: 'Le llega a la app de su banco; autoriza y listo.' }))),
      el('label', { class: 'opcion' }, opEnlace, el('span', null, el('b', { text: 'Enlace por WhatsApp' }), el('br'), el('small', { class: 'muted', text: 'Ella abre el enlace y paga con su celular o con QR.' }))))),
  err,
  el('div', { class: 'total', 'aria-live': 'polite' }, el('div', null, totalNodo, comNodo), enviar));
  pintar('nuevo', form);
  actualizar();
  window.scrollTo(0, 0);
  $('h2', app).setAttribute('tabindex', '-1'); $('h2', app).focus();
}

function vistaCreado(r) {
  const p = r.pedido;
  avisarPadre({ tipo: 'enlace', url: r.enlace });
  const push = p.cobrosActivos.some(c => c.metodo === 'push');
  pintar('creado',
    el('div', { class: 'exito', style: { marginTop: '1rem' } },
      el('h2', { style: { fontSize: '1.2rem' }, text: push ? `Listo: ${p.clienta} tiene la solicitud en su banco` : `Pedido guardado para ${p.clienta}` }),
      el('p', { text: push ? `Le mandamos un cobro CoDi® por ${pesos(p.total)} a su celular ••${p.tel4}. En cuanto lo autorice, el dinero llega a ${DATOS.empresa} y tu comisión de ${pesos(p.comision, true)} aparece aquí.`
        : `Mándale el enlace para que pague ${pesos(p.total)} con CoDi®. Tu comisión de ${pesos(p.comision, true)} se acredita al confirmarse el pago.` })),
    r.aviso ? el('div', { class: 'aviso aviso-ambar', text: r.aviso }) : null,
    el('div', { class: 'fila-btns', style: { marginTop: '1rem' } },
      el('button', { class: 'btn btn-verde', type: 'button', text: 'Mandar enlace por WhatsApp', onclick: () => compartir(p) }),
      el('button', { class: 'btn btn-claro', type: 'button', text: 'Copiar enlace', onclick: async () => {
        try { await navigator.clipboard.writeText(r.enlace); toast('Enlace copiado.'); } catch (e) { toast(r.enlace); }
      } })),
    el('div', { class: 'seccion' }, el('button', { class: 'btn btn-ancho', type: 'button', text: 'Ver mis pedidos', onclick: () => { vista = 'inicio'; firma = ''; cargar(); } })));
  anunciar(push ? 'Solicitud enviada a tu clienta.' : 'Pedido guardado.');
}

// ------------------------------------------------------------------ inicio

(async function iniciar() {
  $('#logo').append(iconoBolsa(18));
  if (!K) return pintar('error', el('h2', { text: 'Falta tu enlace personal' }), el('p', { text: 'Abre el enlace que te mandó tu empresa.' }));
  try { CFG = await api('/api/config'); } catch (e) { return pintar('error', el('p', { class: 'aviso aviso-rojo', text: e.message })); }
  if (new URLSearchParams(location.search).get('k')) history.replaceState(null, '', location.pathname);
  cargar();
})();
