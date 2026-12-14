/* Catalogo Directo · utilidades compartidas. Todo texto variable entra con textContent (nunca innerHTML). */
'use strict';

const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));
const SVG_NS = 'http://www.w3.org/2000/svg';

function el(tag, props, ...hijos) {
  const nodo = tag.startsWith('svg:') ? document.createElementNS(SVG_NS, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') nodo.setAttribute('class', v);
    else if (k === 'text') nodo.textContent = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(nodo.style, v);
    else if (k.startsWith('on') && typeof v === 'function') nodo.addEventListener(k.slice(2), v);
    else if (k === 'value') nodo.value = v;
    else nodo.setAttribute(k, v === true ? '' : v);
  }
  for (const h of hijos.flat(Infinity)) {
    if (h === null || h === undefined || h === false) continue;
    nodo.append(h instanceof Node ? h : document.createTextNode(String(h)));
  }
  return nodo;
}

function vaciar(nodo) { while (nodo.firstChild) nodo.removeChild(nodo.firstChild); return nodo; }

function pesos(n, siempreCentavos = false) {
  const v = Number(n) || 0;
  const cent = siempreCentavos || Math.round(v * 100) % 100 !== 0;
  return '$' + v.toLocaleString('es-MX', { minimumFractionDigits: cent ? 2 : 0, maximumFractionDigits: 2 });
}

function litros(n) {
  return (Number(n) || 0).toLocaleString('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' L';
}

function mmss(seg) {
  const s = Math.max(0, Math.floor(seg));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}

function hora(ts) {
  return new Date(ts * 1000).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Mexico_City' });
}

/** Los 10 digitos del celular: quita +52 o +52 1; cualquier otro largo se deja igual para que la validacion lo rechace. */
function celular10(texto) {
  const d = String(texto || '').replace(/[^0-9]/g, '');
  if (d.length === 12 && d.startsWith('52')) return d.slice(2);
  if (d.length === 13 && d.startsWith('521')) return d.slice(3);
  return d;
}

function telFmt(d) {
  d = String(d || '');
  if (d.length !== 10) return d;
  return d.slice(0, 2) + ' ' + d.slice(2, 6) + ' ' + d.slice(6);
}

/** fetch JSON con mensaje de error legible. Lanza Error(mensaje) con .status y .datos. */
async function api(ruta, opciones = {}) {
  const o = { method: opciones.method || (opciones.body ? 'POST' : 'GET'), headers: { ...(opciones.headers || {}) } };
  if (opciones.body !== undefined) { o.body = JSON.stringify(opciones.body); o.headers['Content-Type'] = 'application/json'; }
  let r;
  try { r = await fetch(ruta, o); } catch (e) {
    const err = new Error('Sin conexión. Revisa tu internet e inténtalo de nuevo.'); err.status = 0; throw err;
  }
  let datos = null;
  try { datos = await r.json(); } catch (e) { datos = null; }
  if (!r.ok) {
    const err = new Error((datos && datos.error) || 'Algo salió mal. Inténtalo de nuevo.');
    err.status = r.status; err.datos = datos; throw err;
  }
  return datos;
}

/** QR en SVG con qrcode-generator 1.4.4 (MIT), servido por esta misma Lambda en /vendor/. */
function qrSvg(texto, margen = 2) {
  if (typeof qrcode !== 'function') return el('p', { class: 'muted', text: texto });
  const q = qrcode(0, 'M'); q.addData(texto); q.make();
  const n = q.getModuleCount(), t = n + margen * 2;
  let d = '';
  for (let f = 0; f < n; f++) for (let c = 0; c < n; c++) if (q.isDark(f, c)) d += `M${c + margen} ${f + margen}h1v1h-1z`;
  return el('svg:svg', { viewBox: `0 0 ${t} ${t}`, role: 'img', 'aria-label': 'Código QR', 'shape-rendering': 'crispEdges' },
    el('svg:rect', { width: t, height: t, fill: '#fff' }), el('svg:path', { d, fill: '#111' }));
}

let _toastT = null;
function toast(texto, tipo = '') {
  let t = $('#toast');
  if (!t) { t = el('div', { id: 'toast', role: 'status', 'aria-live': 'polite' }); document.body.append(t); }
  t.className = 'toast visible ' + tipo;
  t.textContent = texto;
  clearTimeout(_toastT);
  _toastT = setTimeout(() => { t.className = 'toast'; }, 4200);
}

/** Region sr-only para anunciar cambios de estado sin leer toda la pantalla. */
function anunciar(texto) {
  let v = $('#voz');
  if (!v) { v = el('div', { id: 'voz', class: 'sr-only', role: 'status', 'aria-live': 'polite' }); document.body.append(v); }
  v.textContent = '';
  setTimeout(() => { v.textContent = texto; }, 60);
}

/** Icono de bolsa de compras (SVG en linea). */
function iconoBolsa(tam = 28) {
  return el('svg:svg', { viewBox: '0 0 32 32', width: tam, height: tam, 'aria-hidden': 'true' },
    el('svg:path', { d: 'M7 10h18l-1.6 17.2a2 2 0 0 1-2 1.8H10.6a2 2 0 0 1-2-1.8z', fill: 'currentColor' }),
    el('svg:path', { d: 'M11.5 13V9a4.5 4.5 0 0 1 9 0v4', fill: 'none', stroke: 'currentColor', 'stroke-width': 2.2, 'stroke-linecap': 'round' }),
    el('svg:path', { d: 'M12 19.5l2.6 2.6 5.4-5.6', fill: 'none', stroke: '#fff', 'stroke-width': 2.4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
}

/** Segmento n de la ruta (/v/<codigo> -> segmento(1)). */
function segmento(n) { return decodeURIComponent(location.pathname.split('/').filter(Boolean)[n] || ''); }

function fechaHora(ts) {
  return new Date(ts * 1000).toLocaleString('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'America/Mexico_City' });
}

const ESTADOS_PEDIDO = { por_cobrar: 'Por cobrar', pagado: 'Pagado', cancelado: 'Cancelado' };
