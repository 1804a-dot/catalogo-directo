/* Panel de la empresa: lo cobrado con CoDi, comisiones generadas y por pagar por vendedora, cortes, alertas y bitacora. */
'use strict';

const app = $('#app');
let CFG = null, token = sessionStorage.getItem('catalogo:token') || '', sondeo = null, firma = '';
let abiertos = new Set();
const auth = () => ({ authorization: 'Bearer ' + token });

function salir(msg) { token = ''; sessionStorage.removeItem('catalogo:token'); clearTimeout(sondeo); $('#salir').classList.add('oculto'); vistaLogin(msg); }

async function llamar(r, cuerpo) {
  try { return await api(r, { headers: auth(), ...(cuerpo !== undefined ? { body: cuerpo } : {}) }); }
  catch (e) { if (e.status === 401) salir('Tu sesión terminó. Vuelve a entrar.'); throw e; }
}

function vistaLogin(msg) {
  const pin = el('input', { type: 'password', id: 'pin', inputmode: 'numeric', autocomplete: 'current-password', maxlength: 8, 'aria-describedby': 'pin-err' });
  const err = el('div', { class: 'error-campo', id: 'pin-err', role: 'alert', text: msg || '' });
  const b = el('button', { class: 'btn btn-ancho', type: 'submit', text: 'Entrar' });
  vaciar(app).append(el('form', { class: 'tarjeta login', onsubmit: async (ev) => {
    ev.preventDefault(); err.textContent = ''; b.disabled = true;
    try { token = (await api('/api/empresa/login', { body: { pin: pin.value } })).token; sessionStorage.setItem('catalogo:token', token); $('#salir').classList.remove('oculto'); cargar(); }
    catch (e) { err.textContent = e.message; b.disabled = false; pin.select(); }
  } },
  el('h1', { style: { fontSize: '1.4rem' }, text: 'Panel de la empresa' }),
  el('p', { class: 'muted', text: 'Lo que cobran tus vendedoras con CoDi®, sus comisiones y lo que falta pagarles.' }),
  CFG && CFG.pinPrueba ? el('div', { class: 'aviso aviso-ambar' }, CFG.simulador ? 'Simulador local' : 'Demo del jurado', ' · PIN de prueba: ', el('b', { text: CFG.pinPrueba })) : null,
  el('label', { for: 'pin', text: 'PIN' }), pin, err, el('div', { style: { marginTop: '.8em' } }, b)));
  pin.focus();
}

async function cargar() {
  clearTimeout(sondeo);
  try { pintar(await llamar('/api/empresa')); } catch (e) { if (e.status !== 401) { toast(e.message, 'error'); sondeo = setTimeout(cargar, 5000); } return; }
  sondeo = setTimeout(cargar, 3000);
}

const kpi = (v, e) => el('div', { class: 'kpi' }, el('div', { class: 'v', text: v }), el('div', { class: 'e', text: e }));

function itemFeed(e) {
  const k = e.ts + e.texto;
  return el('li', null, el('div', { class: 'cuando', text: hora(e.ts) }),
    el('div', null, e.api ? el('span', { class: 'metodo-api' + (e.api.metodo === 'WEBHOOK' ? ' wh' : ''), text: e.api.metodo + ' ' + e.api.ruta }) : null, e.texto),
    e.api ? el('details', { 'data-k': k, open: abiertos.has(k) }, el('summary', { text: 'Ver la llamada' }), el('pre', { text: JSON.stringify(e.api, null, 2) })) : null);
}

function pintar(r) {
  const f = JSON.stringify(r, (k, v) => (k === 'ahora' ? undefined : v));
  if (f === firma) return;
  firma = f;
  abiertos = new Set($$('details[open]', app).map(d => d.dataset.k));
  $('#empresa').textContent = `${r.empresa} · ${r.campana}`;
  vaciar($('#wh')).append(r.webhookConfigurado
    ? el('span', { class: 'chip chip-verde' }, el('span', { class: 'punto' }), r.webhookUltimo ? 'Webhook de pey · último ' + hora(r.webhookUltimo) : 'Webhook de pey listo')
    : el('span', { class: 'chip chip-ambar', text: 'Webhook sin secreto: se confirma por consulta' }));
  const nombre = el('input', { type: 'text', id: 'a-nombre', maxlength: 40, placeholder: 'Nombre de la vendedora' });
  const com = el('input', { type: 'number', id: 'a-com', min: 0, max: 60, step: '0.5', value: CFG.comisionDefecto });
  const nodos = [
    !r.peyConfigurado ? el('div', { class: 'aviso aviso-rojo', text: 'La empresa no tiene API key de pey: no se puede cobrar. Configúrala con infra/configurar-catalogo.sh.' }) : null,
    el('div', { class: 'kpis' }, kpi(pesos(r.cobrado), `Cobrado hoy con CoDi® · ${r.pagos} pagos`), kpi(pesos(r.comisiones, true), 'Comisiones generadas hoy'),
      kpi(pesos(r.neto, true), 'Neto para la empresa hoy'), kpi(pesos(r.porPagarComisiones, true), 'Comisiones por pagar (todas)')),
        el('section', { class: 'bloque' }, el('h2', { text: 'Vendedoras y comisiones' }),
          el('div', { class: 'tabla-env' }, el('table', null,
            el('thead', null, el('tr', null, el('th', { text: 'Vendedora' }), el('th', { class: 'num', text: '%' }), el('th', { class: 'num', text: 'Cobrado hoy' }),
              el('th', { class: 'num', text: 'Comisión hoy' }), el('th', { class: 'num', text: 'Por pagar' }), el('th', { text: '' }))),
            el('tbody', null, r.vendedoras.map(v => el('tr', null,
              el('td', null, el('b', { text: v.nombre }), el('div', { class: 'muted', style: { fontSize: '.8rem' }, text: v.codigo })),
              el('td', { class: 'num', text: v.comision + '%' }), el('td', { class: 'num', text: pesos(v.cobrado) }),
              el('td', { class: 'num', text: pesos(v.comisionHoy, true) }), el('td', { class: 'num', style: { fontWeight: 750 }, text: pesos(v.saldo.porPagar, true) }),
              el('td', { class: 'acciones' }, el('div', { class: 'fila-btns' },
                el('button', { class: 'btn btn-verde btn-chico', type: 'button', disabled: v.saldo.porPagar <= 0, text: 'Registrar pago', onclick: () => dialogoCorte(v) }),
                el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: 'Enlace', onclick: () => copiarEnlace(v) })))))))),
          el('form', { class: 'alta', style: { marginTop: '1em' }, onsubmit: async (ev) => {
            ev.preventDefault();
            try { const x = await llamar('/api/empresa/vendedoras', { nombre: nombre.value, comision: Number(com.value) }); toast(`Alta de ${x.nombre} (${x.codigo}). Copia su enlace con el botón Enlace.`); firma = ''; cargar(); }
            catch (e) { toast(e.message, 'error'); }
          } }, el('div', null, el('label', { for: 'a-nombre', text: 'Nueva vendedora' }), nombre),
            el('div', null, el('label', { for: 'a-com', text: 'Comisión %' }), com), el('button', { class: 'btn btn-chico', type: 'submit', text: 'Dar de alta' }))),
    el('div', { class: 'cols' },
      el('div', null,
        el('section', { class: 'bloque' }, el('h2', null, 'Alertas ', el('span', { class: 'chip ' + (r.alertas.length ? 'chip-rojo' : 'chip-verde'), text: String(r.alertas.length) })),
          r.alertas.length ? r.alertas.map(a => el('div', { class: 'alerta' }, el('b', { text: pesos(a.monto || 0, true) + ' · ' + hora(a.creado) }), el('div', { text: a.texto }),
            el('div', { class: 'fila-btns', style: { marginTop: '.4em' } }, el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: 'Ya lo devolví', onclick: async (ev) => {
              ev.currentTarget.disabled = true; try { await llamar(`/api/empresa/alertas/${encodeURIComponent(a.id)}/devuelto`, {}); toast('Devolución registrada.'); cargar(); } catch (e) { toast(e.message, 'error'); }
            } }))))
            : el('p', { class: 'muted', text: 'Sin pendientes. Aquí aparece un pago repetido (p. ej. la clienta pagó el push y también el QR) para devolverlo.' })),
        el('section', { class: 'bloque' }, el('h2', { text: 'Pedidos de hoy' }),
          r.pedidos.length ? el('div', { class: 'tabla-env' }, el('table', null,
            el('thead', null, el('tr', null, ['Hora', 'Vendedora', 'Clienta', 'Total', 'Comisión', 'Banco', 'Estado'].map((t, i) => el('th', { class: i >= 3 && i <= 5 ? 'num' : null, text: t })))),
            el('tbody', null, r.pedidos.map(p => el('tr', null, el('td', { text: hora(p.creado) }), el('td', { text: p.vendedora }), el('td', { text: p.clienta }),
              el('td', { class: 'num', text: pesos(p.total, true) }), el('td', { class: 'num', text: pesos(p.comision, true) }),
              el('td', { class: 'num', text: p.tiempoPago !== null && p.tiempoPago !== undefined ? p.tiempoPago + ' s' : '—' }),
              el('td', { text: ESTADOS_PEDIDO[p.estado] || p.estado }))))))
            : el('p', { class: 'muted', text: 'Todavía no hay pedidos hoy.' }))),
      el('section', { class: 'bloque' }, el('h2', { text: 'Bitácora de la API de pey' }),
        el('p', { class: 'muted', style: { fontSize: '.88rem' }, text: 'Cada cobro, pago y comisión, con la llamada que lo provocó.' }),
        el('ul', { class: 'feed' }, r.feed.map(itemFeed)))),
  ];
  vaciar(app).append(...nodos.filter(Boolean));
}

async function copiarEnlace(v) {
  try {
    const r = await llamar(`/api/empresa/vendedoras/${v.codigo}/enlace`);
    try { await navigator.clipboard.writeText(r.enlace); toast(`Enlace de ${v.nombre} copiado. Mándaselo por WhatsApp.`); } catch (e) { toast(r.enlace); }
  } catch (e) { toast(e.message, 'error'); }
}

function dialogoCorte(v) {
  const dlg = el('dialog', { 'aria-labelledby': 'dc-t' });
  const origen = document.activeElement;
  const cerrar = () => { if (dlg.open) dlg.close(); dlg.remove(); if (origen && origen.focus) origen.focus(); };
  const ref = el('input', { type: 'text', id: 'dc-ref', maxlength: 40, placeholder: 'Clave de rastreo del SPEI', required: true });
  const err = el('div', { class: 'error-campo', role: 'alert' });
  const b = el('button', { class: 'btn btn-verde', type: 'submit', text: `Registrar ${pesos(v.saldo.porPagar, true)}` });
  dlg.append(el('form', { onsubmit: async (ev) => {
    ev.preventDefault(); b.disabled = true;
    try { await llamar(`/api/empresa/vendedoras/${v.codigo}/corte`, { referencia: ref.value }); toast(`Pago de comisiones a ${v.nombre} registrado.`); cerrar(); firma = ''; cargar(); }
    catch (e) { err.textContent = e.message; b.disabled = false; }
  } },
  el('h2', { id: 'dc-t', style: { fontSize: '1.2rem' }, text: `Pagar comisiones a ${v.nombre}` }),
  el('p', { class: 'muted', text: `La API de pey no hace pagos salientes: transfiere ${pesos(v.saldo.porPagar, true)} desde tu banco y registra aquí la referencia. La vendedora lo ve en su app.` }),
  el('label', { for: 'dc-ref', text: 'Referencia del pago' }), ref, err,
  el('div', { class: 'fila-btns', style: { marginTop: '1em' } }, b, el('button', { class: 'btn btn-claro', type: 'button', text: 'Cancelar', onclick: cerrar }))));
  dlg.addEventListener('cancel', (ev) => { ev.preventDefault(); cerrar(); });
  document.body.append(dlg); dlg.showModal(); ref.focus();
}

(async function () {
  $('#logo').append(iconoBolsa(22));
  $('#salir').addEventListener('click', () => salir());
  try { CFG = await api('/api/config'); } catch (e) { CFG = { comisionDefecto: 25 }; }
  if (token) { $('#salir').classList.remove('oculto'); cargar(); } else vistaLogin();
})();
