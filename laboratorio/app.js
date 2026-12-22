const $ = id => document.getElementById(id);
const miles = x => Math.round(x).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const eur = x => (x < 0 ? '−' : '') + miles(Math.abs(x)) + ' €';
const dec = (x, n) => x.toLocaleString('es-ES', { minimumFractionDigits: n, maximumFractionDigits: n });
const meur = x => (Math.abs(x) >= 100 ? miles(x) : dec(x, 1)) + ' M€';
const pct = x => dec(100 * x, 2) + ' %';
const sig = x => (x > 0 ? '+' : x < 0 ? '−' : '');
const smeur = x => Math.abs(x) < 0.05 ? '0 M€' : sig(x) + meur(Math.abs(x));
function interp(xs, ys, x) {
  if (x <= xs[0]) return ys[0];
  for (let i = 1; i < xs.length; i++) if (x <= xs[i]) { const t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]); return ys[i - 1] + t * (ys[i] - ys[i - 1]); }
  return ys[ys.length - 1];
}
function redondo(x) { const m = x < 1e6 ? 1e4 : x < 1e7 ? 5e4 : 5e5; return Math.round(x / m) * m; }
function seg(id, fn) { $(id).querySelectorAll('button').forEach(b => b.addEventListener('click', () => { $(id).querySelectorAll('button').forEach(o => o.setAttribute('aria-pressed', o === b)); fn(b.dataset.v); })); }
// Barra con signo. modo: 'pos' (todo suma: desde la izquierda), 'neg' (todo resta: desde la derecha) o 'mix' (eje en
// el centro, las restas hacia la izquierda y las sumas hacia la derecha). escala: el mayor recorrido de una barra.
const EPS = 0.05;                         // M€: por debajo, el panel muestra «0 M€»
function modoSigno(valores) {
  const p = valores.some(v => v >= EPS), n = valores.some(v => v <= -EPS);
  return p && n ? 'mix' : n ? 'neg' : 'pos';
}
function trazos(partes, escala, modo) {
  const ancho = modo === 'mix' ? 50 : 100, e = escala > 0 ? ancho / escala : 0;
  let der = modo === 'mix' ? 50 : 0, izq = modo === 'mix' ? 50 : 100, h = '';
  for (const [cl, v] of partes) {
    if (v >= EPS && modo !== 'neg') { const w = v * e; h += `<i class="${cl}" style="left:${der}%;width:${w}%"></i>`; der += w; }
    else if (v <= -EPS && modo !== 'pos') { const w = -v * e; izq -= w; h += `<i class="${cl} neg" style="left:${izq}%;width:${w}%"></i>`; }
  }
  return h;
}
function recorrido(partes, modo) {
  const p = partes.reduce((s, x) => s + (x[1] >= EPS ? x[1] : 0), 0), n = partes.reduce((s, x) => s + (x[1] <= -EPS ? -x[1] : 0), 0);
  return modo === 'pos' ? p : modo === 'neg' ? n : Math.max(p, n);
}
function filaS(nom, partes, escala, modo, val) {
  return `<div class="fila"><span class="nom" title="${nom}">${nom}</span><span class="pista s ${modo}">${trazos(partes, escala, modo)}</span><span class="val">${val}</span></div>`;
}
function fila(nom, partes, max, val, sub) {
  const anch = partes.map(p => `<i class="${p[0]}" style="width:${max > 0 ? Math.max(0, 100 * p[1] / max) : 0}%"></i>`).join('');
  return `<div class="fila"><span class="nom" title="${nom}">${nom}</span><span class="pista">${anch}</span><span class="val">${val}${sub ? `<small>${sub}</small>` : ''}</span></div>`;
}

/* ================= Calculadora ================= */
const C = { imp: 'ip' };
function limites() { const g = C.imp === 'ip' ? D.P : D.B; return [g[0], g[g.length - 1]]; }
function importe() { const [a, b] = limites(); return redondo(a * Math.pow(b / a, $('c-rango').value / 1000)); }
function calc() {
  const x = importe(), anio = $('c-anio').value, esIP = C.imp === 'ip';
  $('c-importe').textContent = eur(x);
  $('c-etq-imp').textContent = esIP ? 'Patrimonio neto sujeto' : 'Importe que recibe el heredero';
  $('c-bloque-rend').hidden = !esIP; $('c-bloque-gr').hidden = esIP; $('c-ley-e').hidden = !esIP || anio < 2022;
  const filas = D.ccaa.map(cc => {
    if (esIP) { const [c, e] = D.ip[cc][anio][$('c-rend').value]; return { cc, c: interp(D.P, c, x), e: interp(D.P, e, x) }; }
    return { cc, c: interp(D.B, D.isd[cc][anio][$('c-gr').value], x), e: 0 };
  }).sort((a, b) => (b.c + b.e) - (a.c + a.e));
  const max = Math.max(...filas.map(f => f.c + f.e), 1), tot = filas.map(f => f.c + f.e);
  $('c-titulo').textContent = esIP ? `Cuota anual por un patrimonio de ${eur(x)} en ${anio}` : `Impuesto por una herencia de ${eur(x)} en ${anio}`;
  $('c-resumen').innerHTML =
    `<div class="dato t"><b>${eur(tot[0])}</b><span>Máximo: ${D.nombres[filas[0].cc]}</span></div>` +
    `<div class="dato t"><b>${eur(tot[tot.length - 1])}</b><span>Mínimo: ${D.nombres[filas[filas.length - 1].cc]}</span></div>` +
    `<div class="dato"><b>${tot.filter(t => t < 1).length} de 15</b><span>comunidades sin cuota</span></div>`;
  $('c-barras').innerHTML = filas.map(f => fila(D.nombres[f.cc], [['c', f.c], ['e', f.e]], max, eur(f.c + f.e), pct((f.c + f.e) / x))).join('');
  $('c-ayuda').textContent = esIP
    ? 'Patrimonio ya descontada la vivienda habitual exenta. Con poca renta, el límite conjunto con el IRPF reduce la cuota hasta un 80 %.'
    : 'Herencia sin vivienda habitual ni empresa familiar, y heredero sin patrimonio previo.';
  $('c-nota').textContent = esIP
    ? (anio >= 2022 ? 'Desde 2022, lo que la comunidad deja de cobrar por encima de 3 M€ lo cobra el Estado con el Impuesto de Grandes Fortunas.' : 'Antes de 2022 no existía el Impuesto de Grandes Fortunas.') + ' El porcentaje es el tipo medio sobre el patrimonio.'
    : 'El porcentaje es el tipo medio sobre lo heredado. Las reglas para hermanos y sobrinos están pendientes de revisión.';
}

/* ================= Configurador ================= */
const VIG = [[3.7, 1.7], [6.04799803, 2.1], [11.39599606, 3.5]];
const VIGA = D.aho_vig;                   // escala total del ahorro vigente: [[desde en €, tipo en %]]
const UMB_A = [0, 6000, 50000, 200000, 300000, 600000, 1000000, 3000000];
const VIGT = D.tra_vig;                   // escala general estatal vigente: [[desde en €, tipo en %]]
const UMB_T = [0, 12450, 20200, 35200, 60000, 300000, 600000, 1000000];
const G = { pest: 'pat', lim: 'vig', arm: false, tabla: VIG.map(r => r.slice()), nucleo: VIG.map(r => r.slice()), aho: VIGA.map(r => r.slice()), tra: VIGT.map(r => r.slice()),
  au: { tar: 0, min: 0, sinbon: false }, suelo: false, resp: true, dist: 'ief', rmax: 0, zt: 0, zu: 1e8, zrep: 'mid', zf: 'micro', zd: 'todo', qg: 'piketty', isd: D.isd_estatal.tarifa.map(r => [r[0], Math.round(r[1] * 1e4) / 100]), smin: 0, sdef: false };    // palancas autonómicas: tarifas (%), mínimo exento (miles de €), bonificaciones
const esIEF = () => G.dist === 'ief' && !!D.ief;
const patND = () => !D.pat_nd ? null : (esIEF() && D.pat_nd_ief ? D.pat_nd_ief : D.pat_nd);
function tarifa(tabla, base) {            // tabla: [[desde en M€, tipo en %]] sobre el patrimonio sujeto
  let q = 0;
  for (let i = 0; i < tabla.length; i++) {
    const d = tabla[i][0] * 1e6, h = i + 1 < tabla.length ? tabla[i + 1][0] * 1e6 : Infinity;
    if (base > d) q += (Math.min(base, h) - d) * tabla[i][1] / 100;
  }
  return q;
}
function proponer() {                      // valores propuestos: umbrales que se duplican, tipos lineales
  const m = +$('p-min').value, top = +$('p-top').value, k = +$('p-k').value;
  G.tabla = Array.from({ length: k }, (_, i) => [Math.round((m + (Math.pow(2, i) - 1)) * 100) / 100, Math.round(top * (i + 1) / k * 100) / 100]);
  fijaNucleo();
}
// Número de tramos: los tramos de arriba (G.nucleo; de partida, los tres del ITSGF vigente) no se tocan. Los que se
// añaden van por debajo, con umbrales entre 1 M€ y el primero del núcleo (progresión geométrica) y tipos por debajo
// del primero (lineales). Con menos de tres tramos se quitan los de abajo.
function fijaNucleo() {
  const n = G.tabla.length;
  G.nucleo = n >= 3 ? G.tabla.slice(n - 3).map(r => r.slice()) : G.nucleo.slice(0, 3 - n).concat(G.tabla.map(r => r.slice()));
}
function tramosK() {
  const k = +$('p-k').value, N = G.nucleo;
  if (k <= N.length) G.tabla = N.slice(N.length - k).map(r => r.slice());
  else {
    const e = k - N.length, [d0, t0] = N[0], F = Math.min(1, d0 / 2);
    G.tabla = Array.from({ length: e }, (_, j) => [Math.round(F * Math.pow(d0 / F, j / e) * 100) / 100,
      Math.round(t0 * (j + 1) / (e + 1) * 100) / 100]).concat(N.map(r => r.slice()));
  }
  $('p-min').value = G.tabla[0][0];
}
function pintaTabla() {
  $('p-tabla').innerHTML = G.tabla.map((r, i) => `<tr><td><input id="p-d${i}" inputmode="decimal" value="${dec(r[0], 2)}" aria-label="Tramo ${i + 1}: desde"></td><td><input id="p-t${i}" inputmode="decimal" value="${dec(r[1], 2)}" aria-label="Tramo ${i + 1}: tipo"></td></tr>`).join('');
  G.tabla.forEach((_, i) => ['d', 't'].forEach((c, j) => $(`p-${c}${i}`).addEventListener('change', e => {
    const v = parseFloat(e.target.value.replace(/\./g, '').replace(',', '.'));
    if (isFinite(v) && v >= 0) G.tabla[i][j] = v;
    G.tabla.sort((a, b) => a[0] - b[0]); fijaNucleo(); pintaTabla(); balance();
  })));
}
// Escala del mínimo de Sucesiones: G.isd = [[desde €, tipo %]] (de partida, la tarifa estatal). El tipo aplicado a cada
// tramo es tipo × nivel × (1 + reparto × posición del tramo respecto al centro, entre −1 y 1).
// G.smin: mínimo exento estatal adicional (€) restado a la base liquidable estatal; G.sdef: deflactación IPC 2000–2023.
const VIGS = D.isd_estatal.tarifa.map(r => [r[0], Math.round(r[1] * 1e4) / 100]);
const IPC_ISD = D.isd_estatal.ipc_2000_2023 || 1.7337;
const RP_G2 = D.isd_estatal.rp_g2 || 15956.87, RP_G3 = D.isd_estatal.rp_g3 || 7993.46;
const factorIsd = (i, n, niv, inc) => niv * Math.max(0, 1 + (n > 1 ? inc * (i - (n - 1) / 2) / ((n - 1) / 2) : 0));
function tarifaISD(bl, niv, inc) {
  const b = Math.max(0, bl - G.smin), f = G.sdef ? IPC_ISD : 1;
  const t = G.isd, n = t.length; let q = 0;
  for (let i = 0; i < n; i++) {
    const d = t[i][0] * f, h = i + 1 < n ? t[i + 1][0] * f : Infinity;
    if (b > d) q += (Math.min(b, h) - d) * t[i][1] / 100 * factorIsd(i, n, niv, inc);
  }
  return q;
}
function proponerIsd() {                   // umbrales tomados de la tarifa estatal; tipos lineales
  const t0 = +$('s-ini').value, top = +$('s-top').value, k = +$('s-k').value, N = VIGS.length;
  G.isd = Array.from({ length: k }, (_, i) => [VIGS[k === 1 ? 0 : Math.round(i * (N - 1) / (k - 1))][0],
    Math.round((k === 1 ? top : t0 + (top - t0) * i / (k - 1)) * 100) / 100]);
}
function pintaTablaIsd() {
  const niv = $('s-niv').value / 100, inc = $('s-inc').value / 100, n = G.isd.length, f = G.sdef ? IPC_ISD : 1;
  $('s-tabla').innerHTML = G.isd.map((r, i) => `<tr><td><input id="s-d${i}" inputmode="decimal" value="${miles(Math.round(r[0] * f))}" aria-label="Tramo ${i + 1}: desde"${i ? '' : ' disabled'}></td><td><input id="s-t${i}" inputmode="decimal" value="${dec(r[1], 2)}" aria-label="Tramo ${i + 1}: tipo"></td><td>${niv ? dec(r[1] * factorIsd(i, n, niv, inc), 2) : '—'}</td></tr>`).join('');
  if ($('s-red-n')) $('s-red-n').textContent = `Reducción por parentesco${G.sdef ? ' deflactada' : ''} (hijos/cónyuge): ${miles(Math.round(RP_G2 * f))} € (grupo III: ${miles(Math.round(RP_G3 * f))} €). Vivienda habitual (plantilla Cataluña 2023): 95 % hasta 500.000 € (ya en euros de 2023).`;
  G.isd.forEach((_, i) => ['d', 't'].forEach((c, j) => $(`s-${c}${i}`).addEventListener('change', e => {
    const v = parseFloat(e.target.value.replace(/\./g, '').replace(',', '.'));
    if (isFinite(v) && v >= 0 && (j || i)) G.isd[i][j] = j === 0 ? v / f : v;
    G.isd.sort((a, b) => a[0] - b[0]); activaIsd(); pintaTablaIsd(); balance();
  })));
}
// tocar la escala sin nivel no haría nada: se activa el mínimo al 100 %
function activaIsd() { if (!+$('s-niv').value) $('s-niv').value = 100; }
function bonif(spec, base, tl, g) {       // réplica de motor.ip._bonificacion con el impuesto estatal vigente
  const t = spec.tipo || 'ninguna';
  if (t === 'ninguna') return 0;
  if (t === 'porcentaje') return spec.pct * tl;
  if (t === 'diferencia_itsgf') return Math.max(0, tl - g);
  if (t === 'umbral') return bonif(base <= spec.umbral ? spec.debajo : spec.encima, base, tl, g);
  if (t === 'porcentaje_menos_itsgf') return Math.max(0, Math.min(spec.pct * tl, tl - g));
  throw new Error('bonificación desconocida: ' + t);
}
function pagos(cc, base, tl, g) {          // [comunidad, Estado]: el estatal descuenta lo pagado a la comunidad
  const c = tl - Math.min(tl, bonif(D.bonif[cc], base, tl, g));
  return [c, Math.max(0, g - c)];
}
// con armonización completa o sin bonificaciones, la comunidad cobra su cuota y el Estado, el exceso de la suya
const pg = (cc, base, c, g) => G.arm || G.au.sinbon ? [c, Math.max(0, g - c)] : pagos(cc, base, c, g);
function tarifaE(filas, base) {            // filas: [[desde en €, tipo en tanto por uno]]
  let q = 0;
  for (let i = 0; i < filas.length; i++) {
    const d = filas[i][0], h = i + 1 < filas.length ? filas[i + 1][0] : Infinity;
    if (base > d) q += (Math.min(base, h) - d) * filas[i][1];
  }
  return q;
}
// Cuota de la comunidad con las palancas autonómicas: [tras el límite (cota superior), tras el límite (cota inferior),
// sin límite]. Réplica de motor.ponderar: la cota superior mantiene la fracción absorbida por el límite; la inferior
// supone que el límite absorbe todo el aumento de quienes ya lo tienen activo.
// Con armonización completa, la cuota es la mayor entre la propia (con las palancas) y la estatal (motor.armonizacion).
function propia(cc, m, f, tlL, tlNL) {
  const u = G.au;
  if (!u.tar && !u.min && !G.arm) return [tlL, tlL, tlNL];
  const r = D.reg[cc];
  let ci = u.tar || u.min ? (1 + u.tar / 100) * tarifaE(r.filas, Math.max(0, m - Math.max(0, r.min + u.min * 1000))) : tlNL;
  if (G.arm) ci = Math.max(ci, tarifaE(D.reg_est.filas, Math.max(0, m - D.reg_est.min)));
  const sup = ci * (1 - f);
  return [sup, ci >= tlNL ? tlL + (ci - tlNL) * (1 - Math.min(1, f / 0.8)) : sup, ci];
}
// Rebaja máxima del límite conjunto (0 = sin límite; 0,8 = vigente). En cada tramo el límite absorbe hoy una fracción
// r de la cuota (la del IP es f; la del ITSGF, min(0,8; MU·f)). Con una rebaja máxima intermedia R no se sabe cuántos
// contribuyentes del tramo están en el tope: 'sup' (más recaudación) baja la rebaja de todos en proporción, r·R/0,8;
// 'inf', solo la de quienes superan el nuevo tope, min(r, R). Por encima del 80 %, 'sup' es la norma vigente e 'inf'
// añade la rebaja que hoy impide el tope, sin pasar del exceso declarado que no se absorbe (D.exceso_libre).
const RV = 0.8, rebajaMax = () => G.lim === 'vig' ? RV : G.rmax;
// Tasa Zucman (impuesto mínimo estatal, con o sin límite conjunto): quien tenga un patrimonio sujeto de G.zu o más y pague
// entre IRPF, Patrimonio y Grandes Fortunas menos de G.zt × patrimonio abona la diferencia; si paga más, no se aplica.
// Exacta en los contribuyentes tipo. En el agregado es una ESTIMACIÓN: (1) la AEAT publica la cuota del IRPF de los
// declarantes del IP de cada comunidad (D.irpf_ip), pero no por tramo de patrimonio; se reparte entre los tramos de dos
// maneras extremas: 'prop', en proporción al patrimonio (exagera el IRPF de las grandes fortunas), y 'cap', por igual
// entre declarantes (lo infravalora); 'mid' (central) es la media de los dos repartos; (2) se aplica a la media de cada
// tramo, con el tipo que paga esa media; (3) si el umbral cae dentro de un tramo (30 M€, en el de 25 a 50 M€), se supone
// una cola de Pareto con la media del tramo; (4) la base es, como en la propuesta de Zucman, el patrimonio total: la base
// imponible más los bienes exentos, con su proporción en cada tramo de base (D.exentos: reparto entre los 20 tramos de la
// DGT de 2022, con el nivel de cada tramo de la AEAT de 2024). Los exentos se concentran en quienes tienen participaciones
// no cotizadas exentas (D.exentos_tit: su parte del tramo); el resto del tramo no tiene exentos. Es una cota baja:
// valores fiscales, no de mercado.
// zucTramo devuelve, por declarante del tramo: [tasa (€), parte que la paga, parte por encima del umbral, patrimonio total,
// IP + ITSGF pagado, IP + ITSGF pagado hoy, IRPF] de los que están por encima del umbral (los cinco últimos, para la
// fuente de microdatos).
function zucTramo(cc, i, m, pagado, pagadoHoy) {
  const h = D.exentos_tit ? D.exentos_tit[i] : 1, x = D.exentos[i];
  const grupos = h > 0 && h < 1 ? [[h, 1 + x / h], [1 - h, 1]] : [[1, 1 + x]];
  const r = [0, 0, 0, 0, 0, 0, 0, 0];
  for (const [w, f] of grupos) zucGrupo(cc, i, m, pagado, pagadoHoy, f).forEach((v, k) => { r[k] += w * v; });
  return r;
}
function zucGrupo(cc, i, m, pagado, pagadoHoy, f) {   // un grupo del tramo con patrimonio total = f × base
  const a = D.pat_lim[i], b = i + 1 < D.pat_lim.length ? D.pat_lim[i + 1] : Infinity, u = G.zu / f;
  if (!G.zt || u >= b) return [0, 0, 0, 0, 0, 0, 0, 0];
  let s = 1, mz = m;
  if (u > a && a === 0) { if (m < u) return [0, 0, 0, 0, 0, 0, 0, 0]; }   // primer tramo (desde 0): la media decide
  else if (u > a) { const al = m / (m - a); s = Math.pow(a / u, al); mz = u * al / (al - 1); }
  const irpfBase = irpfTramo(cc, mz, G.zrep), irpf = irpfBase + dIrpfTramo(cc, mz), baseZ = G.zd === 'exceso' ? f * mz - G.zu : f * mz;
  const z = Math.max(0, G.zt * baseZ - irpf - pagado / m * mz);
  return [s * z, z > 0 ? s : 0, s, s * f * mz, s * pagado / m * mz, s * (pagadoHoy || pagado) / m * mz, s * irpf, s * irpfBase];
}
function zucIrpfRatioIEF(u) {               // IRPF / patrimonio total observado en M714+IRPF IEF 2023 para >= u
  const z = D.ief.irpf_ip.zucman, ks = Object.keys(z).map(Number).sort((a, b) => a - b);
  if (z[String(u)] !== undefined) return z[String(u)];
  const lx = ks.map(Math.log), ly = ks.map(k => Math.log(z[String(k)]));
  return Math.exp(interp(lx, ly, Math.log(Math.max(u, ks[0]))));
}
// Fuente de microdatos (G.zf = 'micro', por defecto): el número de personas y el patrimonio total por encima del umbral
// salen de los microdatos de la AEAT de 2023 (D.zuc_micro: más de 10 y de 100 M€; 30 y 50 M€, con una cola de Pareto
// entre los dos puntos); lo que ya pagan de IP e ITSGF, de los mismos microdatos con la norma vigente, y en cada escenario
// cambia en la proporción que da el modelo agregado para el mismo grupo; el IRPF por persona, del modelo agregado. La
// tasa nacional se reparte entre comunidades según su patrimonio total por encima del umbral en el modelo agregado.
// Por debajo de 10 M€ no hay dato y se usa la estimación agregada.
function zucMicroPunto(u) {
  const [p1, p2] = D.zuc_micro.puntos;
  if (u < p1[0]) return null;
  if (u === p1[0]) return { n: p1[1], w: p1[2], t: p1[3] };
  if (u === p2[0]) return { n: p2[1], w: p2[2], t: p2[3] };
  const x = Math.log(u / p1[0]) / Math.log(p2[0] / p1[0]);     // interpolación en logaritmos (Pareto entre los dos puntos)
  const n = p1[1] * Math.pow(p2[1] / p1[1], x), k1 = p1[2] / p1[1] / p1[0], k2 = p2[2] / p2[1] / p2[0];
  return { n, w: n * u * k1 * Math.pow(k2 / k1, x), t: p1[3] * Math.pow(p2[3] / p1[3], x) };
}
let enMicro = false, cacheMicro = { k: null, v: null };
// Con un umbral por debajo de 10 M€, los de más de 10 M€ salen de los microdatos y los que quedan entre el umbral y
// 10 M€, del modelo agregado: la tasa es la agregada más la corrección de los de más de 10 M€ (v._.suma = true).
// Precios de mercado (G.zf = 'mercado'): solo desde 100 M€. Mismas personas y mismos impuestos pagados que en los
// microdatos, con el patrimonio valorado como en el Observatorio Fiscal de la UE (Parrinello, Varaschin y Zucman, 2025):
// el de los 27 milmillonarios de Forbes (185.700 M€) por 1,55, el multiplicador con que pasan a los de más de 100 M€.
function zucFuentePunto(u) {
  const P = zucMicroPunto(u);
  if (G.zf !== 'mercado' || !P || u !== D.zuc_micro.mercado.u) return P;
  const w = D.zuc_micro.mercado.w;
  return { n: P.n, w, t: P.t * P.w / w, mercado: true };
}
function zucMicro() {                       // {cc: [tasa M€, personas]} o null si no aplica
  if (G.zf === 'agregado' || !G.zt || enMicro) return null;
  const u0 = D.zuc_micro.puntos[0][0], bajo = G.zu < u0, uz = bajo ? u0 : G.zu;
  const P0 = zucMicroPunto(uz), P = zucFuentePunto(uz);
  const k = JSON.stringify([G, $('k-pts').value]); if (cacheMicro.k === k) return cacheMicro.v;
  const zu = G.zu; enMicro = true;
  const st = {}, agr = {}; let W = 0, Tip = 0, Tip0 = 0, N = 0, I = 0, Ibase = 0;
  try {
    if (bajo) G.zu = u0;
    for (const cc of D.ccaa) { const r = patrimonio(cc); st[cc] = r.st; agr[cc] = [r.z, r.nz]; W += r.st[1]; Tip += r.st[2]; Tip0 += r.st[3]; N += r.st[0]; I += r.st[4]; Ibase += r.st[5]; }
  } finally { enMicro = false; G.zu = zu; }
  const tip = P.t * (Tip0 > 0 ? Tip / Tip0 : 1);
  const usaIefIrpf = esIEF() && G.zrep === 'mid';
  const irpf = usaIefIrpf ? zucIrpfRatioIEF(uz) * P0.w * (Ibase > 0 ? I / Ibase : 1) : (N > 0 ? I / N * P.n : 0);
  const baseZ = G.zd === 'exceso' ? P.w - P.n * uz : P.w;
  const Z = Math.max(0, G.zt * baseZ - tip * P.w - irpf) / 1e6, v = {};
  for (const cc of D.ccaa) {
    const m = W > 0 ? [Z * st[cc][1] / W, Z > 0 ? P.n * st[cc][1] / W : 0] : [0, 0];
    v[cc] = bajo ? [m[0] - agr[cc][0], m[1] - agr[cc][1]] : m;
  }
  v._ = { n: P.n, w: P.w, tip, irpf: irpf / P.w, suma: bajo, u: uz, mercado: !!P.mercado, t0: P.t, ief: usaIefIrpf };
  cacheMicro = { k, v }; return v;
}
// Cambios del IRPF (capital y trabajo) que pagan los declarantes del Patrimonio. En modo IEF 2023 se pondera cada
// tramo de renta con la proporción empírica de declarantes M714 observada en el Panel de Hogares, reescalada a la base
// declarada por los contribuyentes del IP en cada comunidad (AEAT 2024). En modo Legacy se usa la aproximación por
// los N mayores contribuyentes de cada base.
let cacheDI = { k: null, v: {} };
let PTS_AHO = null, PTS_TRA = null;
let normIrpfIEF = null;
function ensurePtsRenta() {
  if (!PTS_AHO) { PTS_AHO = puntosRenta(D.aho); PTS_TRA = puntosRenta(D.tra); }
}
function parteM714IEF(matriz, u) {
  for (let i = 0; i < matriz.length; i++) if (u < matriz[i][1] || i === matriz.length - 1) return matriz[i][2];
  return matriz[matriz.length - 1][2];
}
function dIrpfIP(cc) {                      // € adicionales de IRPF del conjunto de declarantes del IP de la comunidad
  const k = JSON.stringify([G.dist, G.aho, G.tra, G.suelo, $('k-pts').value]);
  if (cacheDI.k !== k) cacheDI = { k, v: {} };
  if (cacheDI.v[cc] !== undefined) return cacheDI.v[cc];
  const pts = +$('k-pts').value / 100;
  if (esIEF()) {
    ensurePtsRenta();
    const ma = D.ief.qp.matriz.ahorro, mg = D.ief.qp.matriz.general;
    let baRaw = 0, bgRaw = 0;
    const pa = [], pg_ = [];
    for (const p of PTS_AHO) if (p[0] === cc) {
      const pm = parteM714IEF(ma, p[p.length - 2]);
      baRaw += p[1] * pm * p[2];
      pa.push([p, pm]);
    }
    for (const p of PTS_TRA) if (p[0] === cc) {
      const pm = parteM714IEF(mg, p[p.length - 2]);
      bgRaw += p[1] * pm * p[2];
      pg_.push([p, pm]);
    }
    const esc = baRaw + bgRaw > 0 && D.irpf_ip_bi ? Math.min(2.5, D.irpf_ip_bi[cc] * 1e6 / (baRaw + bgRaw)) : 0;
    let d = 0;
    for (const [p, pm] of pa) d += p[1] * Math.min(1, pm * esc) * (cuotaAh(G.aho, p[2]) - cuotaAh(VIGA, p[2]) + pts * p[2]);
    for (const [p, pm] of pg_) d += p[1] * Math.min(1, pm * esc) * (dTra(p[2], p[3]) + dSuelo(cc, p[2], p[3]));
    return (cacheDI.v[cc] = d);
  }
  const N = D.pat[cc].reduce((s, p) => s + p[0], 0);
  const top = (arr, f) => { let n = 0, d = 0, b = 0;
    for (const p of arr.slice().sort((x, y) => y[1] - x[1])) { const w = Math.min(p[0], N - n); if (w <= 0) break; n += w; d += w * f(p); b += w * p[1]; }
    return [d, b]; };
  const [da, ba] = D.aho ? top(D.aho[cc], ([, b]) => cuotaAh(G.aho, b) - cuotaAh(VIGA, b) + pts * b) : [0, 0];
  const [dg, bg] = D.tra ? top(D.tra[cc], ([, b, m]) => dTra(b, m) + dSuelo(cc, b, m)) : [0, 0];
  const esc = ba + bg > 0 && D.irpf_ip_bi ? Math.min(1, D.irpf_ip_bi[cc] * 1e6 / (ba + bg)) : 0;
  return (cacheDI.v[cc] = (da + dg) * esc);
}
const dIrpfTramo = (cc, m) => { const d = dIrpfIP(cc); return d ? d * irpfTramo(cc, m, G.zrep) / (D.irpf_ip[cc] * 1e6) : 0; };
function irpfFormaIEF(m) {                  // curva empírica IRPF medio(BI) de declarantes M714 (Panel IEF 2023)
  const tr = D.ief.irpf_ip.tramos, xs = tr.map(r => Math.log(r[0])), ys = tr.map(r => Math.log(r[1]));
  const lm = Math.log(Math.max(m, 1));
  if (lm <= xs[0]) return tr[0][1];
  if (lm >= xs[xs.length - 1]) {
    const n = xs.length, pend = Math.max(0, Math.min(0.85, (ys[n - 1] - ys[n - 3]) / (xs[n - 1] - xs[n - 3])));
    return Math.exp(ys[n - 1] + pend * (lm - xs[n - 1]));
  }
  return Math.exp(interp(xs, ys, lm));
}
function irpfTramo(cc, m, modo) {           // IRPF estimado de un declarante del IP con patrimonio sujeto m (€)
  const pts = D.pat[cc], I = D.irpf_ip[cc] * 1e6;
  if (esIEF() && modo === 'mid') {
    if (!normIrpfIEF) normIrpfIEF = Object.fromEntries(D.ccaa.map(c => [c, D.pat[c].reduce((s, p) => s + p[0] * irpfFormaIEF(p[1]), 0)]));
    return normIrpfIEF[cc] > 0 ? I * irpfFormaIEF(m) / normIrpfIEF[cc] : 0;
  }
  const prop = I * m / pts.reduce((s, p) => s + p[0] * p[1], 0), cap = I / pts.reduce((s, p) => s + p[0], 0);
  return modo === 'prop' ? prop : modo === 'cap' ? cap : (prop + cap) / 2;
}
const fracLim = (r, R, cota) => cota === 'inf' ? Math.min(r, R) : r * R / RV;
function patrimonio(cc, cota) {           // [comunidades, Estado] en M€. cota: undefined (central), 'inf' o 'sup'
  const R = rebajaMax();
  if (R > 0 && R !== RV && !cota) {         // límite intermedio: el central es el punto medio de las dos cotas
    const a = patrimonio(cc, 'inf'), b = patrimonio(cc, 'sup'), r = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    r.z = (a.z + b.z) / 2; r.nz = (a.nz + b.nz) / 2; r.st = a.st.map((v, k) => (v + b.st[k]) / 2);
    r.tr = a.tr.map((x, i) => x.map((v, k) => (v + b.tr[i][k]) / 2)); r.trnd = a.trnd.map((x, i) => x.map((v, k) => (v + b.trnd[i][k]) / 2)); return r;
  }
  let extra = 0;                            // rebaja por encima del 80 %: parte de la rebaja adicional posible que cabe
  if (R > RV && cota === 'inf') {
    let pot = 0;
    for (const [n, m, f, tlL, tlNL] of D.pat[cc]) pot += n * propia(cc, m, f, tlL, tlNL)[2] * f * (R - RV) / RV;
    extra = pot > 0 ? Math.min(1, D.exceso_libre[cc] * 1e6 / pot) : 0;
  }
  let dc = 0, de = 0, dz = 0, nz = 0; const st = [0, 0, 0, 0, 0, 0], tr = [];
  D.pat[cc].forEach(([n, m, f, tlL, tlNL], i) => {
    const fgv = Math.min(0.8, D.mu * f), g = tarifa(G.tabla, m), g0 = tarifa(VIG, m) * (1 - fgv), pr = propia(cc, m, f, tlL, tlNL);
    let c, gg;
    if (R === RV) { c = pr[cota === 'inf' ? 1 : 0]; gg = g * (1 - fgv); }
    else if (R === 0) { c = pr[2]; gg = g; }
    else if (R < RV) { c = pr[2] * (1 - fracLim(f, R, cota)); gg = g * (1 - fracLim(fgv, R, cota)); }
    else { c = pr[2] * (1 - f) - (cota === 'inf' ? extra * pr[2] * f * (R - RV) / RV : 0); gg = g * (1 - fgv); }
    const dI = R > 0 ? dIrpfTramo(cc, m) : 0;
    if (dI && pr[2] > 0 && c + gg > 0) {     // parte del tramo en el tope: la fracción reducida sobre la rebaja máxima
      const fa = Math.max(0, 1 - c / pr[2]), sTope = Math.min(1, fa / R);
      const red = dI > 0 ? Math.min(dI * sTope, Math.max(0, (R - fa) * pr[2])) : -Math.min(-dI * sTope, fa * pr[2]);
      const k = Math.max(0, 1 - red / (c + gg)); c *= k; gg *= k;
    }
    const hoy = pagos(cc, m, tlL, g0), nuevo = pg(cc, m, c, gg), z = zucTramo(cc, i, m, nuevo[0] + nuevo[1], hoy[0] + hoy[1]);
    dc += n * (nuevo[0] - hoy[0]); de += n * (nuevo[1] - hoy[1]); dz += n * z[0]; nz += n * z[1];
    for (let k = 0; k < 6; k++) st[k] += n * z[k + 2];
    tr[i] = [n, n * (nuevo[0] + nuevo[1] - hoy[0] - hoy[1]), n * z[0], n * m];   // quién paga: por tramo
  });
  // quien hoy no declara (IEF 2023 o Legacy EFF): no paga con la norma vigente; con una reforma que grave por debajo
  // del mínimo exento o del primer tramo estatal, paga sin límite conjunto activo
  const ndSrc = patND();
  const trnd = (ndSrc ? ndSrc[cc] : []).map(([n, m]) => {
    const c = propia(cc, m, 0, 0, 0)[2], gg = tarifa(G.tabla, m), nuevo = c + gg > 0 ? pg(cc, m, c, gg) : [0, 0];
    dc += n * nuevo[0]; de += n * nuevo[1];
    return [n, n * (nuevo[0] + nuevo[1]), 0, n * m];
  });
  const mi = zucMicro();
  if (mi) { dz = (mi._.suma ? dz : 0) + mi[cc][0] * 1e6; nz = (mi._.suma ? nz : 0) + mi[cc][1]; }
  const r = [dc / 1e6, (de + dz) / 1e6]; r.z = dz / 1e6; r.nz = nz; r.st = st; r.tr = tr; r.trnd = trnd;   // la tasa Zucman la cobra el Estado
  return r;
}
// Respuesta de los contribuyentes en el Patrimonio: factor sobre el efecto mecánico de una comunidad según su signo.
// Devuelve [central, el de menor respuesta, el de mayor respuesta]. Sin límite conjunto, la vía de elusión del
// límite desaparece: la compensación se reduce en D.resp.via_limite y el rango llega a la compensación completa.
function factoresResp(v) {
  if (!G.resp || Math.abs(v) < 1e-9) return [1, 1, 1];
  const r = v > 0 ? D.resp.subidas : D.resp.bajadas;
  const k = Math.max(0, 1 - rebajaMax() / RV);   // parte de la vía del límite que se cierra (1 = sin límite)
  if (k > 0) { const c = r.agregada * (1 - D.resp.via_limite * k); return [1 + c, 1 + c, 1 + r.agregada]; }
  return [1 + r.agregada, 1 + r.b_hi, 1 + r.b_lo];   // intervalo del 90 % por remuestreo de las reformas
}
// la tasa Zucman (p.z) queda fuera: no hay reformas observadas con que estimar su elusión, y se suma como efecto mecánico
const conResp = (p, i = 0) => { const z = p.z || 0, f = factoresResp(p[0] + p[1] - z)[i]; return [p[0] * f, (p[1] - z) * f + z]; };
function cuotaAh(tabla, b) {               // tabla: [[desde en €, tipo en %]]
  let q = 0;
  for (let i = 0; i < tabla.length; i++) {
    const d = tabla[i][0], h = i + 1 < tabla.length ? tabla[i + 1][0] : Infinity;
    if (b > d) q += (Math.min(b, h) - d) * tabla[i][1] / 100;
  }
  return q;
}
function ahorro(cc) {                      // rediseño de la escala del ahorro sobre la distribución calibrada
  if (!D.aho) return 0;
  let d = 0;
  for (const [w, b] of D.aho[cc]) d += w * (cuotaAh(G.aho, b) - cuotaAh(VIGA, b));
  return d / 1e6;
}
function proponerAh() {                    // umbrales fijos, tipos lineales entre el primero y el máximo
  const t0 = +$('a-ini').value, top = +$('a-top').value, k = +$('a-k').value;
  G.aho = Array.from({ length: k }, (_, i) => [UMB_A[i], Math.round((k === 1 ? top : t0 + (top - t0) * i / (k - 1)) * 100) / 100]);
}
function pintaTablaAh() {
  $('a-tabla').innerHTML = G.aho.map((r, i) => `<tr><td><input id="a-d${i}" inputmode="decimal" value="${miles(r[0])}" aria-label="Tramo ${i + 1}: desde"${i ? '' : ' disabled'}></td><td><input id="a-t${i}" inputmode="decimal" value="${dec(r[1], 2)}" aria-label="Tramo ${i + 1}: tipo"></td></tr>`).join('');
  G.aho.forEach((_, i) => ['d', 't'].forEach((c, j) => $(`a-${c}${i}`).addEventListener('change', e => {
    const v = parseFloat(e.target.value.replace(/\./g, '').replace(',', '.'));
    if (isFinite(v) && v >= 0 && (j || i)) G.aho[i][j] = v;
    G.aho.sort((a, b) => a[0] - b[0]); pintaTablaAh(); balance();
  })));
}
function sucesiones(cc) {
  const niv = $('s-niv').value / 100, inc = $('s-inc').value / 100; if (!niv) return 0;
  let d = 0;
  for (const [w, , bl, coef, vig, bld] of D.suc[cc]) {
    const b = G.sdef && bld !== undefined ? bld : bl;
    d += w * (Math.max(vig, tarifaISD(b, niv, inc) * coef) - vig);
  }
  return d / 1e6;
}
// IRPF capital: [comunidades, Estado]. Los puntos adicionales son un recargo estatal. La escala del ahorro la fija la ley
// estatal en dos mitades iguales (la autonómica se cede a la comunidad): un cambio de la escala total se reparte por mitad.
const capital = cc => { const a = ahorro(cc); return [a / 2, $('k-pts').value / 100 * D.irpf_ahorro[cc] + a / 2]; };
// cuota íntegra general estatal de una base con su mínimo personal: escala(base) − escala(mínimo)
const cuotaGen = (tabla, b, m) => cuotaAh(tabla, b) - cuotaAh(tabla, Math.min(m, b));
const dTra = (b, m) => cuotaGen(G.tra, b, m) - cuotaGen(VIGT, b, m);
// suelo autonómico: la cuota autonómica de cada contribuyente es al menos la de la escala de los controles
const dSuelo = (cc, b, m) => G.suelo ? Math.max(0, cuotaGen(G.tra, b, m) - cuotaGen(D.tra_aut[cc], b, m)) : 0;
function trabajo(cc) {                     // [comunidades, Estado] en M€
  if (!D.tra) return [0, 0];
  let de = 0, dc = 0;
  for (const [w, b, m] of D.tra[cc]) { de += w * dTra(b, m); dc += w * dSuelo(cc, b, m); }
  return [dc / 1e6, de / 1e6];
}
function proponerTra() {
  const t0 = +$('t-ini').value, top = +$('t-top').value, k = +$('t-k').value;
  G.tra = Array.from({ length: k }, (_, i) => [UMB_T[i], Math.round((k === 1 ? top : t0 + (top - t0) * i / (k - 1)) * 100) / 100]);
}
function pintaTablaTra() {
  $('t-tabla').innerHTML = G.tra.map((r, i) => `<tr><td><input id="t-d${i}" inputmode="decimal" value="${miles(r[0])}" aria-label="Tramo ${i + 1}: desde"${i ? '' : ' disabled'}></td><td><input id="t-t${i}" inputmode="decimal" value="${dec(r[1], 2)}" aria-label="Tramo ${i + 1}: tipo"></td></tr>`).join('');
  G.tra.forEach((_, i) => ['d', 't'].forEach((c, j) => $(`t-${c}${i}`).addEventListener('change', e => {
    const v = parseFloat(e.target.value.replace(/\./g, '').replace(',', '.'));
    if (isFinite(v) && v >= 0 && (j || i)) G.tra[i][j] = v;
    G.tra.sort((a, b) => a[0] - b[0]); pintaTablaTra(); balance();
  })));
}
function arquetipos(cc) {
  const pts = $('k-pts').value / 100;
  return D.arq_def.map((a, i) => {
    const [bi, irpf0, hoyC, hoyE, tlL, tlNL0, rAh] = D.arq[cc][i], W = a.patrimonio, g = tarifa(G.tabla, W), gen = a.general || 0;
    const mGen = Math.min(D.minimo, gen), mAh = D.minimo - mGen;     // el mínimo se aplica primero a la base general
    const tlNL = propia(cc, W, 0, tlNL0, tlNL0)[2];
    const irpf = irpf0 + pts * rAh + cuotaGen(G.aho, rAh, mAh) - cuotaGen(VIGA, rAh, mAh) + dTra(gen, mGen) + dSuelo(cc, gen, mGen);
    // el IRPF adicional agranda la reducción por límite de la cuota autonómica y de la estatal
    const Rm = rebajaMax();
    const redC = Math.min(Math.max(0, irpf + tlNL - D.limite.pct * bi), Rm * tlNL);
    const tl = tlNL - redC, gl = g - Math.min(Math.max(0, irpf + tl + g - D.limite.pct * bi), Rm * g);
    const p = pg(cc, W, tl, gl);
    let pat = p[0] + p[1];
    if (G.zt && W >= G.zu) pat += Math.max(0, G.zt * W - irpf - pat);    // tasa Zucman: exacta
    return { a, bi, rAh, gen, hoy: irpf0 + hoyC + hoyE, nuevo: irpf + pat };
  });
}
function balance() {
  ['p-min', 'p-top', 'p-k', 's-niv', 's-inc', 'k-pts'].forEach(id => {
    const v = +$(id).value, o = $(id + '-o');
    o.textContent = id === 'p-min' ? dec(v, 1) + ' M€' : id === 'p-k' ? v : id === 's-niv' ? (v ? v + ' % de la escala' : 'sin mínimo') :
      id === 's-inc' ? (v > 0 ? 'más carga arriba (+' + v + ' %)' : v < 0 ? 'más carga abajo (' + v + ' %)' : 'como la escala') : dec(v, id === 'k-pts' ? 2 : 1) + (id === 'k-pts' ? ' puntos' : ' %');
  });
  const Rm = rebajaMax(), pcR = Math.round(100 * Rm);
  $('p-rmax').disabled = G.lim === 'vig'; $('p-rmax').value = pcR;
  $('p-rmax-o').textContent = pcR + ' %' + (G.lim === 'vig' ? ' (vigente)' : Rm === 0 ? ': sin límite' : '');
  const T = G.zt, umb = miles(G.zu / 1e6) + ' M€';
  $('p-zt').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', +b.dataset.v === G.zt));
  $('p-zu').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', +b.dataset.v === G.zu));
  $('p-zf').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === G.zf));
  $('p-zd').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === G.zd));
  $('p-zt-opc').hidden = !T;                  // umbral, base y fuente: solo con tasa
  $('p-zt-n').textContent = !T ? 'Sin tasa. La propuesta de Zucman (2024) es un impuesto mínimo: quien tenga un patrimonio de ' + umb + ' o más y pague entre IRPF, Patrimonio y Grandes Fortunas menos de un porcentaje de su patrimonio abona la diferencia al Estado. A quien ya paga ese porcentaje o más, la tasa no le afecta.'
    : 'Quien tenga un patrimonio total, con los bienes exentos, de ' + umb + ' o más y pague entre IRPF, Patrimonio y Grandes Fortunas menos del ' + dec(100 * T, 0) + ' % de ' + (G.zd === 'exceso' ? 'la parte de su patrimonio que excede de ' + umb : 'todo su patrimonio') + ' abona la diferencia al Estado; a quien ya paga ese porcentaje o más, la tasa no le afecta. Exacta en los contribuyentes tipo; en la recaudación es una estimación, porque falta el IRPF de cada contribuyente, que solo está en los microdatos de la Agencia Tributaria.';
  $('p-rmax-n').textContent = G.lim === 'vig' ? 'Hoy la cuota de Patrimonio se rebaja hasta que, sumada a la del IRPF, no pase del 60 % de la base del IRPF, pero nunca más del 80 %. Pulsa «Eliminar» para quitar o cambiar el tope.'
    : Rm === 0 ? 'Sin límite: se paga la cuota entera. Mueve la barra para un límite parcial.' : 'Límite parcial: la rebaja no puede pasar del ' + pcR + ' % de la cuota. El 60 % de la base del IRPF no cambia.';
  ['a-ini', 'a-top', 't-top', 's-top'].forEach(id => $(id + '-o').textContent = dec(+$(id).value, 1) + ' %');
  ['t-ini', 's-ini'].forEach(id => $(id + '-o').textContent = dec(+$(id).value, 2) + ' %');
  ['a-k', 't-k', 's-k'].forEach(id => $(id + '-o').textContent = $(id).value);
  $('s-min-o').textContent = miles(G.smin) + ' €';
  pintaTablaIsd();
  const K = ['pat', 'suc', 'cap', 'tra'], hay = k => k !== 'tra' || !!D.tra;
  const nom = { pat: 'Patrimonio', suc: 'Sucesiones', cap: 'IRPF capital', tra: 'IRPF trabajo' };
  // por comunidad y por impuesto: [lo que ganan las comunidades, lo que gana el Estado]
  const filas = D.ccaa.map(cc => { const p = patrimonio(cc); return { cc, patMec: p, pat: conResp(p), patA: conResp(p, 1), patB: conResp(p, 2), suc: [sucesiones(cc), 0], cap: capital(cc), tra: trabajo(cc) }; });
  const tot = k => [0, 1].map(a => filas.reduce((s, r) => s + r[k][a], 0)), t = Object.fromEntries(K.map(k => [k, tot(k)]));
  const neto = k => t[k][0] + t[k][1], total = K.reduce((s, k) => s + neto(k), 0);
  K.forEach(k => $('g-r-' + k).textContent = hay(k) ? smeur(neto(k)) : 'sin datos');
  $('g-total').textContent = smeur(total);
  let nResp = '';
  if (G.resp) {
    const S = k => filas.reduce((s, r) => s + r[k][0] + r[k][1], 0), a = S('patA'), b = S('patB');
    nResp = Math.abs(S('patMec')) < 0.05 ? '' :
      'Patrimonio con elusión: ' + smeur(neto('pat')) + ' (entre ' + smeur(Math.min(a, b)) + ' y ' + smeur(Math.max(a, b)) +
      '), frente a ' + smeur(S('patMec')) + ' de efecto mecánico' + (T ? ' (la tasa Zucman se suma sin elusión)' : '') + (Rm < RV ? '. Al ' + (Rm === 0 ? 'suprimir el límite conjunto se cierra' : 'rebajar el tope del límite conjunto se cierra en parte') + ' la principal vía de elusión (el 92,6 % de su efecto, según Mas-Montserrat et al., 2025); el otro extremo del rango supone que la elusión se desplaza a otras vías.' : '. Compensación observada en el primer año de las reformas autonómicas.') + ' Sucesiones e IRPF siguen siendo mecánicos.';
  }
  $('u-tar-o').textContent = (G.au.tar > 0 ? '+' : G.au.tar < 0 ? '−' : '') + Math.abs(G.au.tar) + ' %';
  $('u-min-o').textContent = G.au.min ? (G.au.min > 0 ? '+' : '−') + miles(Math.abs(G.au.min) * 1000) + ' €' : 'sin cambio';
  // desglose: una fila por impuesto modificado, con su reparto entre comunidades y Estado
  const usados = K.filter(k => Math.abs(t[k][0]) >= 0.05 || Math.abs(t[k][1]) >= 0.05);
  let h = '';
  if (usados.length) {
    h = '<table class="desglose"><thead><tr><th>Impuesto</th><th>Comunidades</th><th>Estado</th><th>Total</th></tr></thead><tbody>' +
      usados.map(k => `<tr><td><i class="t-${k}"></i>${nom[k]}</td><td>${smeur(t[k][0])}</td><td>${smeur(t[k][1])}</td><td>${smeur(neto(k))}</td></tr>`).join('') + '</tbody>' +
      (usados.length > 1 ? `<tfoot><tr><td>Total</td><td>${smeur(usados.reduce((s, k) => s + t[k][0], 0))}</td><td>${smeur(usados.reduce((s, k) => s + t[k][1], 0))}</td><td>${smeur(total)}</td></tr></tfoot>` : '') + '</table>';
    if (G.lim === 'vig' && (G.au.tar || G.au.min || G.arm) && !G.resp) {
      const inf = D.ccaa.reduce((s, cc) => { const p = patrimonio(cc, 'inf'); return s + p[0] + p[1]; }, 0);
      if (Math.abs(inf - neto('pat')) > 0.05) h += `<p class="nota">Patrimonio: según cuánta subida absorba el límite conjunto, el efecto está entre ${smeur(Math.min(inf, neto('pat')))} y ${smeur(Math.max(inf, neto('pat')))}.</p>`;
    }
    if (usados.includes('cap') && ahorro('MAD') !== 0) h += '<p class="nota">IRPF capital: el cambio de la escala del ahorro se reparte por mitad entre el Estado y las comunidades, como sus dos mitades vigentes.</p>';
  }
  if (nResp) h += `<p class="nota">${nResp}</p>`;
  $('g-split').innerHTML = h;
  if (Rm !== RV && Rm > 0 && Math.abs(neto('pat')) >= 0.05) {
    const S = c => D.ccaa.reduce((s, cc) => { const p = patrimonio(cc, c); return s + p[0] + p[1]; }, 0), a = S('inf'), b = S('sup');
    $('g-split').innerHTML += `<p class="nota">Límite con una rebaja máxima del ${pcR} %: según cuántos contribuyentes de cada tramo estén en el tope, el efecto mecánico está entre ${smeur(Math.min(a, b))} y ${smeur(Math.max(a, b))}; se muestra el punto medio.</p>`;
  }
  if (T) {
    const zr = G.zrep, S = m => { G.zrep = m; const v = D.ccaa.reduce((s, cc) => s + patrimonio(cc).z, 0); G.zrep = zr; return v; };
    const z = S(zr), a = S('prop'), b = S('cap'), nz = D.ccaa.reduce((s, cc) => s + patrimonio(cc).nz, 0);
    const dentro = D.pat_lim.some((l, i) => G.zu > l && i + 1 < D.pat_lim.length && G.zu < D.pat_lim[i + 1]);
    const mi = zucMicro(), dis = G.zd === 'exceso' ? 'la parte del patrimonio que excede de ' + umb : 'todo el patrimonio';
    const ref = 'Otras estimaciones: con los microdatos, Alcázar, Cantó y García-Rodríguez (2026) obtienen 2.700 M€ con un 2 % de la parte que excede de 100 M€ sin descontar lo que ya se paga; el Observatorio Fiscal de la UE (Parrinello, Varaschin y Zucman, 2025), con listas de grandes fortunas a precios de mercado y un 0,2 % ya pagado supuesto, 5.200 M€ al 2 % y 9.300 M€ al 3 % de todo el patrimonio desde 100 M€.';
    let cuerpo;
    if (mi) {
      const fuente = mi._.mercado
        ? `Patrimonio a precios de mercado como en el Observatorio Fiscal de la UE: el de los 27 milmillonarios de Forbes (185.700 M€) por 1,55, unos ${miles(mi._.w / 1e9)} mil millones de euros, con las mismas ${miles(mi._.n)} personas e impuestos pagados que en los microdatos.`
        : `Patrimonio de los microdatos de la Agencia Tributaria de 2023 (Alcázar, Cantó y García-Rodríguez, 2026): unas ${miles(mi._.n)} personas con más de ${miles(mi._.u / 1e6)} M€, que suman ${miles(mi._.w / 1e9)} mil millones de euros, con los bienes exentos y a valores fiscales${mi._.u !== 1e7 && mi._.u !== 1e8 ? ' (umbral interpolado entre los de 10 y 100 M€ con una cola de Pareto)' : ''}${mi._.suma ? '; los microdatos publicados empiezan en 10 M€, y los que quedan entre ' + umb + ' y 10 M€ salen de la estadística agregada' : ''}.`;
      const irpfTxt = mi._.ief
        ? `y un ${dec(100 * mi._.irpf, 2)} % en IRPF (observado en el Panel de Hogares IEF–AEAT–INE de 2023)`
        : `y un ${dec(100 * mi._.irpf, 2)} % en IRPF (estimado: la Agencia Tributaria publica el IRPF de los declarantes del Patrimonio por comunidad, no por tramo)`;
      cuerpo = `${fuente}${G.zf === 'mercado' && !mi._.mercado ? ' El Observatorio solo da el umbral de 100 M€: con este umbral se usan los microdatos.' : ''} Ya pagan un ${dec(100 * mi._.tip, 2)} % de su patrimonio en Patrimonio y Grandes Fortunas (con la norma vigente, ${dec(100 * mi._.t0, 2)} %, de los microdatos; el cambio por escenario sale del modelo agregado) ${irpfTxt}. La tasa es el ${dec(100 * T, 0)} % de ${dis} menos lo que ya pagan, así que no se suma sin más a la supresión del límite conjunto: si se suprime, pagan más Patrimonio y la tasa baja.`;
    } else {
      const dentro = D.pat_lim.some((l, i) => G.zu > l && i + 1 < D.pat_lim.length && G.zu < D.pat_lim[i + 1]);
      cuerpo = `Estadística agregada (cota baja): distribución del Patrimonio por tramos de base, con los bienes exentos de cada tramo (Dirección General de Tributos, 2022, con el nivel de la Agencia Tributaria de 2024) concentrados en quienes tienen participaciones no cotizadas exentas, a valores fiscales${dentro ? '; dentro del tramo en que cae el umbral, una cola de Pareto' : ''}. Es una cota baja porque reparte los exentos por igual dentro de cada tramo: por encima de 100 M€ capta unas 330 personas, frente a 538 en los microdatos. El IRPF de cada tramo se estima ${esIEF() ? 'con el perfil empírico del Panel de Hogares IEF–AEAT–INE de 2023 ajustado al total publicado por comunidad' : 'repartiendo el total publicado por comunidad'} (${miles(D.ccaa.reduce((s, cc) => s + D.irpf_ip[cc], 0))} M€ en 2024). La tasa es el ${dec(100 * T, 0)} % de ${dis} menos lo que ya pagan.`;
    }
    const rangoIrpf = mi && mi._.ief ? ' (IRPF observado en microdatos IEF 2023)' : ` (entre ${smeur(Math.min(a, b))} y ${smeur(Math.max(a, b))} según cómo se reparta el IRPF)`;
    $('g-split').innerHTML += `<details class="nota plegada"><summary><b>Valor estimado.</b> Tasa Zucman del ${dec(100 * T, 0)} % de ${dis} desde ${umb}: ${smeur(z)} para el Estado${rangoIrpf}${mi ? '' : ', pagados por unos ' + miles(nz) + ' declarantes'}. Detalles</summary><p class="nota">${cuerpo} ${ref} Efecto mecánico: sin elusión ni cambios de residencia.</p></details>`;
  }
  const dIt = D.ccaa.reduce((s, cc) => s + dIrpfIP(cc), 0) / 1e6;
  if (Math.abs(dIt) >= 0.5) $('g-split').innerHTML += `<p class="nota">El IRPF y el Patrimonio no se suman sin más: de los cambios del IRPF, unos ${smeur(dIt)} los pagan los declarantes del Patrimonio (${esIEF() ? 'estimado con la proporción de declarantes M714 por tramo de renta del Panel IEF 2023, ajustada a la base de cada comunidad' : 'estimado: su base del IRPF se conoce por comunidad, no su reparto entre tramos'}). ${rebajaMax() > 0 ? 'Quien está en el tope del límite conjunto paga menos Patrimonio en la misma cuantía' : 'Sin límite conjunto, el Patrimonio no cambia'}${G.zt ? ', y la tasa Zucman descuenta ese IRPF' : ''}.</p>`;
  // Quien hoy no declara el Patrimonio no está en la estadística del impuesto: si la reforma grava por debajo del mínimo
  // exento vigente (palanca del mínimo o primer tramo del impuesto estatal), su parte se estima con el Panel IEF 2023 o Legacy EFF.
  const bajo = D.ccaa.filter(cc => Math.min(D.reg[cc].min + G.au.min * 1000, (G.arm || JSON.stringify(G.tabla) !== JSON.stringify(VIG)) ? G.tabla[0][0] * 1e6 : Infinity) < D.reg[cc].min - 1);
  const ndTot = filas.reduce((s, r) => s + (r.patMec.trnd || []).reduce((a, x) => a + x[1], 0), 0) / 1e6;
  if (bajo.length) {
    const ndTxt = esIEF()
      ? `se estima con el Panel de Hogares IEF–AEAT–INE de 2023 y su Módulo Inmobiliario por comunidad autónoma, aplicando la exención individual de la vivienda habitual hasta 300.000 €, excluyendo planes de pensiones y valorando los inmuebles con el multiplicador fiscal/catastral observado en cada comunidad (${dec(D.ief.nd.mult_rango[0], 2)}× a ${dec(D.ief.nd.mult_rango[1], 2)}×).`
      : `se estima con la Encuesta Financiera de las Familias de 2022 (Banco de España), con una base aproximada (sin la vivienda habitual hasta 300.000 €, los planes de pensiones ni el negocio propio) llevada a valor fiscal con un factor que reproduce los declarantes de 1 a 2 M€, y repartida entre comunidades como los declarantes de 0,7 a 1 M€. Es una aproximación: la encuesta no da la comunidad ni la base del impuesto.`;
    $('g-split').innerHTML += `<p class="nota aviso" id="g-nodecl"><b>Estimado.</b> La reforma grava patrimonios por debajo del mínimo exento vigente en ${bajo.length === D.ccaa.length ? 'todas las comunidades' : bajo.length + (bajo.length === 1 ? ' comunidad' : ' comunidades')}. Quien hoy no declara el Patrimonio no está en la estadística del impuesto: su parte (${smeur(ndTot)} sin elusión) ${ndTxt}</p>`;
  }
  const co = D.lim_cotas, soloLim = G.lim === 'sin' && G.rmax === 0 && !T && !G.arm && !G.au.tar && !G.au.min && !G.au.sinbon && JSON.stringify(G.tabla) === JSON.stringify(VIG);
  $('g-cotas').hidden = !soloLim;
  if (soloLim) $('g-cotas').textContent = 'Suprimir el límite conjunto con las normas vigentes aporta ' + miles(co.central) + ' M€ según el modelo. Con los datos declarados y el tope legal del 80 %, el efecto está entre ' + miles(co.inf) + ' y ' + miles(co.sup) + ' M€.';
  // mismo texto en los dos modos (solo cambia una palabra), para que la cifra no se mueva al cambiar de modo
  $('g-total-n').innerHTML = 'al año para el conjunto de las 15 comunidades y el Estado. Patrimonio (datos de 2024): ' + (G.resp ? 'con elusión' : 'efecto mecánico') + '. Sucesiones (2023) e IRPF (2024): efecto mecánico.' +
    (T ? ` <span class="chip">${esIEF() ? 'Estimación: valores fiscales de 2023 (IRPF IEF)' : 'Estimación: falta el IRPF por contribuyente'}</span>` : '');
  // barra del total y barras por comunidad, con signo
  const totP = K.map(k => ['t-' + k, neto(k)]), mT = modoSigno(totP.map(x => x[1]));
  $('g-apila').className = 'apila s ' + mT;
  $('g-apila').innerHTML = trazos(totP, recorrido(totP, mT), mT);
  $('g-ley').innerHTML = K.map(k => `<span><i class="t-${k}"></i>${nom[k]}: ${hay(k) ? smeur(neto(k)) : 'sin datos'}</span>`).join('');
  const partes = r => K.map(k => ['t-' + k, r[k][0] + r[k][1]]), suma = r => partes(r).reduce((s, x) => s + x[1], 0);
  filas.sort((a, b) => suma(b) - suma(a));
  const modo = modoSigno(filas.flatMap(r => partes(r).map(x => x[1])));
  const esc = Math.max(...filas.map(r => recorrido(partes(r), modo)), 1e-9);
  $('g-ccaa').innerHTML = filas.map(r => filaS(D.nombres[r.cc], partes(r), esc, modo, smeur(suma(r)))).join('');
  // quién paga, por grupos de riqueza
  $('g-qg').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === G.qg));
  const grupos = GRUPOS_Q[G.qg], q = quienPaga(filas, neto, grupos);
  const filasQ = grupos.map((g, i) => ({ nom: g[0], p: K.map(k => ['t-' + k, q[k][i]]) }));
  if (Math.abs(q.sinAsignar) >= EPS) filasQ.push({ nom: 'Sin asignar', p: [['t-suc', q.sinAsignar]] });
  const modoQ = modoSigno(filasQ.flatMap(r => r.p.map(x => x[1]))), escQ = Math.max(...filasQ.map(r => recorrido(r.p, modoQ)), 1e-9);
  $('g-qp').innerHTML = filasQ.map(r => filaS(r.nom, r.p, escQ, modoQ, smeur(r.p.reduce((s, x) => s + x[1], 0)))).join('');
  if (esIEF()) {
    const pG = D.ief.qp.partes.general, pA = D.ief.qp.partes.ahorro, sR = D.ief.suc_qp ? D.ief.suc_qp.resumen : null;
    const notaSuc = sR
      ? `<b>Sucesiones (Microdatos IEF 2023)</b>: matriz empírica construida sobre los ${miles(sR.pares)} pares reales causante–heredero (2019–2023) del Panel de Hogares IEF–AEAT–INE (correlación de rangos herencia–riqueza ${dec(sR.rho, 2)}; todas las celdas tienen al menos 50 observaciones muestrales): el 1 % más rico recibe el ${dec(100 * sR.partes['0.01'], 1)} % de la masa heredada y el 10 % más rico el ${dec(100 * sR.partes['0.1'], 1)} %, lo que asigna toda la recaudación entre los grupos de riqueza sin barra «Sin asignar» (los totales de recaudación siguen usando la plantilla validada de Cataluña de 2023).`
      : `<b>Sucesiones</b> (aproximación): cada heredero cuenta en el grupo al que llega solo con su herencia; con los datos públicos solo se conocen los umbrales de la cúspide (${dec(q.umbrales[0][1] / 1e6, 1)} M€ para el 0,01 % y ${dec(q.umbrales[1][1] / 1e6, 1)} M€ para el 0,1 %, en base imponible del Patrimonio), y el resto queda sin asignar.`;
    $('g-qp-n').innerHTML = `<summary>Cómo se reparte (Microdatos IEF 2023). ${G.qg === 'deciles' ? 'Decil 10: el 10 % más rico.' : ''} Patrimonio, Grandes Fortunas, IRPF y Sucesiones con datos del Panel de Hogares${sR ? ' (sin «Sin asignar»)' : ''}. Detalles</summary><p class="nota">Grupos de los ${miles(D.qp.adultos / 1e6)} millones de adultos de las 15 comunidades (INE, 1 de enero de 2025), por su puesto en la riqueza. <b>Patrimonio y Grandes Fortunas</b>: los ${miles(D.qp.n_ip)} declarantes, ordenados por su base imponible, ocupan los primeros puestos (menos de la mitad del 1 % más rico); quien no declara, si la reforma le alcanza, sale de su base aproximada por comunidad en el Panel de Hogares IEF–AEAT–INE de 2023 y su Módulo Inmobiliario. La tasa Zucman, con los microdatos, en proporción al patrimonio. <b>IRPF (Microdatos IEF 2023)</b>: matriz empírica no paramétrica construida directamente con la renta y la riqueza neta de las mismas personas en el Panel de Hogares IEF–AEAT–INE de 2023 (${dec(D.ief.adultos_ief / 1e6, 1)} millones de adultos en las 15 comunidades; todas las celdas cumplen el mínimo de 20 observaciones del protocolo del IEF). Sin cópula gaussiana: el 1 % más rico concentra el ${dec(100 * pG['0.01'], 1)} % de la base general y el ${dec(100 * pA['0.01'], 1)} % de la del ahorro; el 10 % más rico, el ${dec(100 * pG['0.1'], 1)} % y el ${dec(100 * pA['0.1'], 1)} %; y el 50 % más rico, el ${dec(100 * pG['0.5'], 1)} % y el ${dec(100 * pA['0.5'], 1)} %. Cambia arriba a «Legacy (EFF + cópula)» para comparar con la estimación anterior. ${notaSuc} ${G.resp ? 'Patrimonio, con elusión: la compensación se reparte en proporción.' : ''}</p>`;
  } else {
    $('g-qp-n').innerHTML = `<summary>Cómo se reparte (Legacy · EFF + cópula). ${G.qg === 'deciles' ? 'Decil 10: el 10 % más rico.' : ''} Patrimonio y Grandes Fortunas, por la distribución de los declarantes; IRPF y Sucesiones, aproximados. Detalles</summary><p class="nota">Grupos de los ${miles(D.qp.adultos / 1e6)} millones de adultos de las 15 comunidades (INE, 1 de enero de 2025), por su puesto en la riqueza. <b>Patrimonio y Grandes Fortunas</b>: los ${miles(D.qp.n_ip)} declarantes, ordenados por su base imponible, ocupan los primeros puestos (menos de la mitad del 1 % más rico); se supone que quien declara es más rico que quien no declara. Quien no declara, si la reforma le alcanza, por su base aproximada en la Encuesta Financiera de las Familias. La tasa Zucman, con los microdatos, en proporción al patrimonio. <b>IRPF</b> (aproximación): no se publica la renta y el patrimonio de cada persona a la vez. Una regla estadística (cópula gaussiana) asigna a cada nivel de renta una probabilidad de estar en cada grupo de riqueza, con una correlación entre los puestos en renta y en riqueza de ${dec(D.qp.rho_tra, 2)} en la base general y de ${dec(D.qp.rho_aho, 2)} en la del ahorro. La Encuesta Financiera de las Familias de 2022 (Banco de España) da la diferencia entre las dos: el 10 % más rico recibe el ${dec(100 * D.qp.eff.partes.general['0.1'], 0)} % de la renta que va a la base general y el ${dec(100 * D.qp.eff.partes.ahorro['0.1'], 0)} % de la que va a la del ahorro. El nivel lo fija la Agencia Tributaria: los declarantes del Patrimonio declaran la base del IRPF que se publica para ellos (${miles(D.qp.objetivo_meur)} M€ en 2024); con la encuesta sola tendrían ${miles(D.qp.eff.ip_meur)} M€, porque la encuesta recoge mal la cúspide. Es la parte más incierta: en una subida de 2 puntos del ahorro, el 1 % más rico pagaría el 44 % con esta regla y el 16 % con las correlaciones de la encuesta sola. <b>Sucesiones</b> (aproximación): cada heredero cuenta en el grupo al que llega solo con su herencia; con los datos públicos solo se conocen los umbrales de la cúspide (${dec(q.umbrales[0][1] / 1e6, 1)} M€ para el 0,01 % y ${dec(q.umbrales[1][1] / 1e6, 1)} M€ para el 0,1 %, en base imponible del Patrimonio), y el resto queda sin asignar. ${G.resp ? 'Patrimonio, con elusión: la compensación se reparte en proporción.' : ''}</p>`;
  }
  // contribuyentes tipo
  const arq = arquetipos($('g-res').value), pat = w => w >= 1e8 ? miles(w / 1e6) + ' M€' : dec(w / 1e6, 1) + ' M€';
  $('g-arq').innerHTML = arq.map(r => `<tr><td>${r.a.nombre}</td><td>${pat(r.a.patrimonio)}</td><td>${eur(r.gen)}<br>${eur(r.rAh)}</td><td>${eur(r.hoy)}</td><td>${eur(r.nuevo)}</td><td>${Math.abs(r.nuevo - r.hoy) < 1.5 ? '0 €' : sig(r.nuevo - r.hoy) + miles(Math.abs(r.nuevo - r.hoy)) + ' €'}</td><td>${pct(r.hoy / r.a.patrimonio)} → ${pct(r.nuevo / r.a.patrimonio)}</td></tr>`).join('');
  $('g-chip').innerHTML = '<span class="chip">supuestos ilustrativos</span>';
  $('g-nota').textContent = 'Nombre: tamaño del patrimonio · perfil de renta (renta normal: 3 % del patrimonio, y además 40.000 € de salario en el de patrimonio alto y 100.000 € en el gran patrimonio; directivo: 150.000 € de salario y 2 %; renta minimizada: 0,1 % a 0,3 %). Renta anual: la declarada en el IRPF, arriba la del trabajo (base general) y abajo la del capital (base del ahorro). Paga hoy y pagaría: IRPF (con la escala autonómica de la comunidad elegida), Patrimonio y Grandes Fortunas del año. Carga sobre el patrimonio: esa suma dividida por el patrimonio. El salario del trabajador de clase media es la base general media de los declarantes de 2024 (' + eur(D.salario_medio) + '). Las herencias no entran en los contribuyentes tipo. ' +
    (G.lim === 'vig' ? 'Con el límite conjunto, quien declara poca renta reduce su cuota de patrimonio hasta un 80 %.' : 'Sin límite conjunto, la cuota de patrimonio deja de depender de la renta declarada.') +
    (T ? ' Con la tasa Zucman, quien tiene ' + umb + ' o más y paga entre IRPF, Patrimonio y Grandes Fortunas menos del ' + dec(100 * T, 0) + ' % de su patrimonio abona la diferencia (cálculo exacto en los contribuyentes tipo).' : '');
}


/* ================= Quién paga: grupos de riqueza de los adultos ================= */
// Grupos por su puesto en la riqueza de los adultos de las 15 comunidades (D.qp.adultos, INE 1/1/2025). Cada grupo es
// un intervalo [t0, t1] de «fracción de adultos más ricos». Cómo se reparte cada impuesto:
//  - Patrimonio y Grandes Fortunas: los declarantes, ordenados por su base imponible (tramos de la distribución
//    nacional), ocupan los primeros puestos; dentro de un tramo, a partes iguales. Supuesto: quien declara es más rico
//    que quien no declara (217.000 declarantes, la mitad del 1 %). La tasa Zucman, con la cola de Pareto de los
//    microdatos (o por tramos, con la estadística agregada), en proporción al patrimonio.
//  - IRPF: no hay datos fiscales conjuntos de renta y riqueza. Regla aproximada: cópula gaussiana entre el puesto en
//    renta y el puesto en riqueza, con una correlación para la base general (D.qp.rho_tra) y otra para la del ahorro
//    (D.qp.rho_aho): la EFF 2022 da la diferencia entre ambas y la AEAT el nivel (la base del IRPF de los declarantes
//    del Patrimonio). Se aplica a cada punto de la distribución del ahorro y de la base general.
//  - Sucesiones: cada heredero, en el grupo al que llega su herencia por sí sola (su patrimonio es al menos ese). Solo
//    se conocen los umbrales de la cúspide (del 0,01 % y del 0,1 %, por la distribución del Patrimonio): el resto queda
//    «sin asignar».
const GRUPOS_Q = {
  cuspide: [['0,01 % más rico', 0, 1e-4], ['0,09 % siguiente', 1e-4, 1e-3], ['0,9 % siguiente', 1e-3, 1e-2], ['9 % siguiente', 0.01, 0.1], ['40 % siguiente', 0.1, 0.5], ['50 % más pobre', 0.5, 1]],
  piketty: [['1 % más rico', 0, 0.01], ['9 % siguiente', 0.01, 0.1], ['40 % siguiente', 0.1, 0.5], ['50 % más pobre', 0.5, 1]],
  deciles: Array.from({ length: 10 }, (_, k) => ['Decil ' + (10 - k), k / 10, (k + 1) / 10]),
};
const fiN = x => {                          // función de distribución normal (Abramowitz y Stegun 7.1.26)
  const t = 1 / (1 + 0.3275911 * Math.abs(x) / Math.SQRT2), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x / 2);
  return x >= 0 ? (1 + y) / 2 : (1 - y) / 2;
};
function fiInv(p) {                         // inversa de la normal (Acklam)
  if (p <= 0) return -Infinity; if (p >= 1) return Infinity;
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239],
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572],
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783],
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416], pl = 0.02425;
  if (p < pl) { const q = Math.sqrt(-2 * Math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  if (p > 1 - pl) { const q = Math.sqrt(-2 * Math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  const q = p - 0.5, r = q * q;
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}
// puntos del IRPF de todas las comunidades, con su cuantil entre declarantes (u) y su puesto normal entre adultos (z)
const puntosRenta = dist => {
  if (!dist) return [];
  const pts = D.ccaa.flatMap(cc => dist[cc].map(p => [cc, ...p])).sort((x, y) => x[2] - y[2]);
  const A = D.qp.adultos, tot = pts.reduce((s, p) => s + p[1], 0); let acc = Math.max(0, A - tot), accP = 0;
  return pts.map(p => {
    const v = (acc + p[1] / 2) / A, u = tot > 0 ? (accP + p[1] / 2) / tot : 0;
    acc += p[1]; accP += p[1];
    return [...p, u, fiInv(Math.min(1 - 1e-9, Math.max(1e-9, v)))];
  });
};
function repRenta(pts, f, grupos, rho) {    // modo Legacy: cópula gaussiana entre el puesto en renta y en riqueza
  const s = Math.sqrt(1 - rho * rho), r = grupos.map(() => 0);
  for (const p of pts) {
    const d = f(p); if (!d) continue;
    const z = p[p.length - 1];
    grupos.forEach(([, t0, t1], g) => { r[g] += d * (fiN((fiInv(1 - t0) - rho * z) / s) - fiN((fiInv(1 - t1) - rho * z) / s)); });
  }
  return r;
}
function repRentaIEF(pts, f, grupos, matriz) {   // modo IEF 2023: matriz empírica no paramétrica P(grupo_riqueza | tramo_renta)
  const proj = matriz.map(tr => grupos.map(([, t0, t1]) =>
    tr[3].reduce((s, [w0, w1, prob]) => {
      const o = Math.max(0, Math.min(w1, t1) - Math.max(w0, t0));
      return s + (o > 0 && w1 > w0 ? prob * o / (w1 - w0) : 0);
    }, 0)));
  const r = grupos.map(() => 0);
  for (const p of pts) {
    const d = f(p); if (!d) continue;
    const u = p[p.length - 2];
    let idx = matriz.length - 1;
    for (let i = 0; i < matriz.length; i++) if (u < matriz[i][1]) { idx = i; break; }
    const pr = proj[idx];
    for (let g = 0; g < grupos.length; g++) r[g] += d * pr[g];
  }
  return r;
}
function repSucIEF(niv, inc, grupos, cortes, matriz) {   // modo IEF 2023: matriz empírica P(grupo_riqueza | tramo_herencia)
  const proj = matriz.map(tr => {
    const v = grupos.map(([, t0, t1]) => tr[2].reduce((s, [w0, w1, prob]) => {
      const o = Math.max(0, Math.min(w1, t1) - Math.max(w0, t0));
      return s + (o > 0 && w1 > w0 ? prob * o / (w1 - w0) : 0);
    }, 0));
    const tot = v.reduce((a, b) => a + b, 0);
    return tot > 0 ? v.map(x => x / tot) : v;
  });
  const gTop = grupos.findIndex(([, t0, t1]) => 0.5e-4 >= t0 && 0.5e-4 < t1);
  const r = grupos.map(() => 0);
  for (const cc of D.ccaa) for (const [w, base, bl, coef, vig, bld] of D.suc[cc]) {
    const b = G.sdef && bld !== undefined ? bld : bl;
    const d = w * (Math.max(vig, tarifaISD(b, niv, inc) * coef) - vig) / 1e6; if (!d) continue;
    if (base >= cortes[0][1] && gTop >= 0) { r[gTop] += d; continue; }
    let idx = matriz.length - 1;
    for (let i = 0; i < matriz.length; i++) if (matriz[i][1] === null || base < matriz[i][1]) { idx = i; break; }
    const pr = proj[idx];
    for (let g = 0; g < grupos.length; g++) r[g] += d * pr[g];
  }
  return r;
}
function repTramos(tr, grupos) {             // tr[i] = [declarantes, € ]; los tramos altos ocupan los primeros puestos
  const A = D.qp.adultos, r = grupos.map(() => 0); let arriba = 0;
  for (let i = tr.length - 1; i >= 0; i--) {
    const [n, d] = tr[i]; if (n <= 0) continue;
    const a = arriba / A, b = (arriba + n) / A;
    grupos.forEach(([, t0, t1], g) => { const o = Math.max(0, Math.min(b, t1) - Math.max(a, t0)); r[g] += d * o / (b - a); });
    arriba += n;
  }
  return r;
}
function umbralTramos(tr, rango) {          // base imponible del IP del declarante en el puesto «rango» (Pareto en el tramo)
  let arriba = 0;
  for (let i = tr.length - 1; i >= 0; i--) {
    const n = tr[i][0]; if (n <= 0) continue;
    if (arriba + n >= rango) { const a = D.pat_lim[i], b = i + 1 < D.pat_lim.length ? D.pat_lim[i + 1] : Infinity, m = tr[i][2] / n;
      if (!isFinite(b)) { const al = m / (m - a); return a * Math.pow((arriba + n) / rango, 1 / al); }
      return b - (b - a) * (rango - arriba) / n; }
    arriba += n;
  }
  return 0;
}
function zucGrupos(grupos) {                // reparto de la tasa Zucman de la fuente de microdatos (o mercado)
  const A = D.qp.adultos, [p1, p2] = D.zuc_micro.puntos, u0 = Math.max(G.zu, p1[0]);
  const nDe = u => p1[1] * Math.pow(p2[1] / p1[1], Math.log(u / p1[0]) / Math.log(p2[0] / p1[0]));
  const uDe = n => p1[0] * Math.pow(p2[0] / p1[0], Math.log(n / p1[1]) / Math.log(p2[1] / p1[1]));
  const wDe = u => { const P = zucMicroPunto(Math.max(u, p1[0])) || { w: 0 }; return P.w; };
  const N = nDe(u0), W = wDe(u0);
  return grupos.map(([, t0, t1]) => { const r0 = Math.min(N, t0 * A), r1 = Math.min(N, t1 * A); if (r1 <= r0) return 0;
    const w0 = r0 > 0 ? wDe(uDe(r0)) : 0, w1 = wDe(uDe(r1)); return (w1 - w0) / W; });
}
function quienPaga(filas, neto, grupos) {    // {tax: [M€ por grupo]}, más la parte de Sucesiones sin asignar
  const nt = D.pat_lim.length, trIP = Array.from({ length: nt }, () => [0, 0, 0]), trZ = Array.from({ length: nt }, () => [0, 0]);
  for (const r of filas) r.patMec.tr.forEach((x, i) => { trIP[i][0] += x[0]; trIP[i][1] += x[1]; trIP[i][2] += x[3]; trZ[i][0] += x[0]; trZ[i][1] += x[2]; });
  const ndSrc = patND();
  const trND = (ndSrc ? ndSrc[D.ccaa[0]] : []).map(() => [0, 0]);   // quien no declara, por debajo de todos
  for (const r of filas) (r.patMec.trnd || []).forEach((x, i) => { trND[i][0] += x[0]; trND[i][1] += x[1]; });
  const comb = [...trND, ...trIP];
  const zt = filas.reduce((s, r) => s + r.patMec.z, 0), ipTot = comb.reduce((s, x) => s + x[1], 0) / 1e6;
  const shIP = repTramos(comb, grupos).map(v => ipTot ? v / 1e6 / ipTot : 0);
  const mi = zucMicro(), shZ = !zt ? grupos.map(() => 0) : mi && !mi._.suma ? zucGrupos(grupos)
    : (() => { const v = repTramos(trZ, grupos), s = v.reduce((a, b) => a + b, 0); return v.map(x => s ? x / s : 0); })();
  const pat = grupos.map((_, g) => (neto('pat') - zt) * shIP[g] + zt * shZ[g]);
  ensurePtsRenta();
  const pts = +$('k-pts').value / 100;
  const norm = (v, tot) => { const s = v.reduce((a, b) => a + b, 0); return v.map(x => Math.abs(s) > 1e-9 ? tot * x / s : 0); };
  const fCap = p => p[1] * (cuotaAh(G.aho, p[2]) - cuotaAh(VIGA, p[2]) + pts * p[2]);
  const fTra = p => p[1] * (dTra(p[2], p[3]) + dSuelo(p[0], p[2], p[3]));
  const cap = norm(esIEF() ? repRentaIEF(PTS_AHO, fCap, grupos, D.ief.qp.matriz.ahorro) : repRenta(PTS_AHO, fCap, grupos, D.qp.rho_aho), neto('cap'));
  const tra = D.tra ? norm(esIEF() ? repRentaIEF(PTS_TRA, fTra, grupos, D.ief.qp.matriz.general) : repRenta(PTS_TRA, fTra, grupos, D.qp.rho_tra), neto('tra')) : grupos.map(() => 0);
  // Sucesiones: en modo IEF 2023, matriz empírica Causante-Heredero (sin «Sin asignar»); en Legacy, solo cúspide (0,01 % y 0,1 %)
  const A = D.qp.adultos, cortes = [[1e-4, umbralTramos(trIP, 1e-4 * A)], [1e-3, umbralTramos(trIP, 1e-3 * A)]];
  const niv = $('s-niv').value / 100, inc = $('s-inc').value / 100;
  let suc = grupos.map(() => 0), sinAsignar = 0;
  if (niv) {
    if (esIEF() && D.ief.suc_qp) {
      suc = repSucIEF(niv, inc, grupos, cortes, D.ief.suc_qp.matriz);
    } else {
      for (const cc of D.ccaa) for (const [w, base, bl, coef, vig, bld] of D.suc[cc]) {
        const b = G.sdef && bld !== undefined ? bld : bl;
        const d = w * (Math.max(vig, tarifaISD(b, niv, inc) * coef) - vig) / 1e6; if (!d) continue;
        const t = base >= cortes[0][1] ? 0.5e-4 : base >= cortes[1][1] ? 0.5e-3 : null;      // centro del grupo de la cúspide
        const g = t === null ? -1 : grupos.findIndex(([, t0, t1]) => t >= t0 && t < t1);
        if (g < 0) sinAsignar += d; else suc[g] += d;
      }
    }
  }
  return { pat, suc, cap, tra, sinAsignar, umbrales: cortes };
}

/* ================= Histórico ================= */
// Tipo medio simulado (%) del mismo contribuyente con la norma de cada comunidad y año (D.hist_t, de motor.ip y motor.isd)
const H = { imp: 'IP', cc: null, b: { IP: '10000000', ISD: '1000000' }, ren: 'sin', gf: 0 };
const COL = { I: 'var(--izq)', D: 'var(--der)', O: 'var(--otr)' }, ETQ = { I: 'Izquierda', D: 'Derecha', O: 'Regionalista o coalición transversal' };
const millones = v => (v >= 1e6 ? dec(v / 1e6, 0) + ' M€' : miles(v / 1e3) + '.000 €');
function serieHist() {                     // {cc: {año: tipo %}}
  if (H.imp === 'ISD') return D.hist_t.ISD[H.b.ISD];
  const d = D.hist_t.IP[H.ren + '|' + H.b.IP];
  return Object.fromEntries(Object.entries(d).map(([cc, v]) => [cc, Object.fromEntries(Object.entries(v).map(([a, x]) => [a, x[H.gf]]))]));
}
function historico() {
  const bases = Object.keys(D.hist_t[H.imp]).map(k => k.split('|').pop()).filter((v, i, a) => a.indexOf(v) === i).sort((p, q) => p - q);
  $('h-base').innerHTML = bases.map(v => `<button type="button" data-v="${v}" aria-pressed="${v === H.b[H.imp]}">${millones(+v)}</button>`).join('');
  $('h-base').querySelectorAll('button').forEach(o => o.addEventListener('click', () => { H.b[H.imp] = o.dataset.v; historico(); }));
  $('h-ren').hidden = $('h-gf').hidden = H.imp !== 'IP';
  const d = serieHist(), an = [...new Set(D.ccaa.flatMap(cc => Object.keys(d[cc] || {}).map(Number)))].sort(), a0 = an[0], a1 = an[an.length - 1];
  const vals = D.ccaa.flatMap(cc => Object.values(d[cc] || {})), ymax = Math.max(0.1, ...vals) * 1.08, ymin = 0;
  const L = 46, R = 150, T = 12, B = 30, W = 1000 - L - R, Hh = 420 - T - B;
  // eje de calendario: el año a ocupa [a, a + 1); el tipo de cada año se dibuja como un escalón que empieza el 1 de enero
  // o, si la norma empezó a regir con el año ya comenzado, en esa fecha (D.hist_normas)
  const x = a => L + (a - a0) / (a1 + 1 - a0) * W, y = v => T + Hh - (v - ymin) / (ymax - ymin) * Hh;
  const NH = (D.hist_normas || {})[H.imp] || {}, inicio = (cc, a) => (NH[cc] && NH[cc][a]) ? NH[cc][a][0] : a;
  let s = '';
  if (H.cc) for (const [de, ha, tipo] of D.gob[H.cc]) { const xa = Math.max(L, x(de)), xb = Math.min(L + W, x(ha)); if (xb > xa) s += `<rect x="${xa}" y="${T}" width="${xb - xa}" height="${Hh}" fill="${COL[tipo]}" opacity=".16"/>`; }
  for (let a = a0; a <= a1 + 1; a++) s += `<line x1="${x(a)}" x2="${x(a)}" y1="${T + Hh}" y2="${T + Hh + 5}" stroke="var(--linea)" stroke-width="1"/>`;
  const paso = [0.1, 0.25, 0.5, 1, 2, 5, 10].find(p => ymax / p <= 7) || 10;
  for (let v = 0; v <= ymax + 1e-9; v += paso) s += `<line x1="${L}" x2="${L + W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--linea)" stroke-width="1"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${dec(v, paso < 1 ? (paso < 0.5 ? 2 : 1) : 0)} %</text>`;
  an.forEach(a => s += `<text x="${x(a + 0.5)}" y="${T + Hh + 18}" text-anchor="middle">${a}</text>`);
  // Impuesto de Grandes Fortunas (Ley 38/2022): en vigor desde el 29-12-2022, primer devengo el 31-12-2022
  const tg = D.hist_itsgf[0], conGF = H.imp === 'IP' && H.gf === 1, xg = x(tg);
  const soloIP = cc => D.hist_t.IP[H.ren + '|' + H.b.IP][cc][2022][0];      // en 2022, antes de la ley, solo el Patrimonio
  if (H.imp === 'IP') { s += `<line class="itsgf" x1="${xg}" x2="${xg}" y1="${T}" y2="${T + Hh}" stroke="var(--estado)" stroke-width="1.5" stroke-dasharray="5 4"/><text x="${xg - 5}" y="${T + 12}" text-anchor="end" style="fill:var(--estado)">Grandes Fortunas</text>`; }
  const orden = D.ccaa.slice().sort((p, q) => (d[q]?.[a1] ?? 0) - (d[p]?.[a1] ?? 0)), rot = H.cc ? [H.cc] : orden.slice(0, 5);
  for (const cc of D.ccaa.filter(c => c !== H.cc).concat(H.cc ? [H.cc] : [])) {
    const ys = an.filter(a => d[cc] && d[cc][a] !== undefined);
    const tramo = (de, ha, v) => `${x(de).toFixed(1)},${y(v).toFixed(1)} ${x(ha).toFixed(1)},${y(v).toFixed(1)}`;
    const pts = ys.map((a, i) => {
      const de = inicio(cc, a), ha = i + 1 < ys.length ? inicio(cc, ys[i + 1]) : a + 1;
      return conGF && a === 2022 ? tramo(de, tg, soloIP(cc)) + ' ' + tramo(tg, ha, d[cc][a]) : tramo(de, ha, d[cc][a]);
    }).join(' ');
    const sel = cc === H.cc;
    s += `<polyline points="${pts}" fill="none" stroke="${sel ? 'var(--tinta)' : 'var(--ccaa)'}" stroke-width="${sel ? 3 : 1.4}" opacity="${H.cc && !sel ? .25 : sel ? 1 : .75}" stroke-linejoin="miter"/>`;
  }
  let ult = -99;
  for (const cc of rot.slice().sort((p, q) => y(d[p][a1]) - y(d[q][a1]))) {
    const yy = Math.max(y(d[cc][a1]) + 4, ult + 13); ult = yy;
    s += `<text x="${L + W + 8}" y="${yy}" style="fill:var(--tinta);font-weight:${cc === H.cc ? 600 : 400}">${D.nombres[cc]} ${dec(d[cc][a1], 2)} %</text>`;
  }
  $('h-svg').innerHTML = s;
  const quien = H.imp === 'IP' ? `un patrimonio sujeto de ${millones(+H.b.IP)}${H.ren === 'sin' ? ' con renta alta' : ' con renta del 1 %'}` : `un hijo de 30 años que hereda ${millones(+H.b.ISD)}`;
  $('h-titulo').textContent = `${H.imp === 'IP' ? (H.gf ? 'Patrimonio y Grandes Fortunas' : 'Impuesto sobre el Patrimonio') : 'Impuesto sobre Sucesiones'}: tipo medio de ${quien}, ${a0}–${a1}`;
  $('h-ley').innerHTML = H.cc ? [...new Set(D.gob[H.cc].map(p => p[2]))].map(t => `<span><i style="background:${COL[t]};opacity:.5"></i>${ETQ[t]}: ${[...new Set(D.gob[H.cc].filter(p => p[2] === t).map(p => p[3]))].join(', ')}</span>`).join('') : '<span>Las cinco comunidades con el tipo más alto en el último año llevan etiqueta.</span>';
  const nIP = (H.ren === 'sin' ? 'Con renta alta el límite conjunto con el IRPF no actúa.' : 'Con una renta del 1 % del patrimonio actúa el límite conjunto con el IRPF.') +
    (H.gf ? ' Desde el ' + D.hist_itsgf[1] + ' incluye el Impuesto de Grandes Fortunas, que es estatal: lo que sube entonces en las comunidades que bonifican no es decisión suya.' : ' Solo la cuota autonómica: lo que decide la comunidad.');
  const valor = a => (conGF && +a === 2022 ? soloIP(H.cc) : d[H.cc][a]);     // lo que vale el escalón al empezar
  const fech = H.cc && NH[H.cc] ? Object.entries(NH[H.cc]).filter(([a]) => d[H.cc][a] !== undefined && d[H.cc][a - 1] !== undefined && Math.abs(valor(a) - d[H.cc][a - 1]) > 0.005) : [];
  $('h-nota').textContent = (H.imp === 'IP' ? nIP : 'Cuota a ingresar sobre la base imponible, con las reducciones y bonificaciones de la norma de cada año; sin reducciones por vivienda ni empresa familiar.') +
    ' Calculado con el motor de liquidación; 2025 y 2026, con las normas aprobadas hasta hoy. Cada año es un escalón: el tipo cambia el 1 de enero' + (H.imp === 'IP' ? ' (el Patrimonio se devenga el 31 de diciembre, y vale la norma vigente ese día)' : '') +
    ', salvo cuando la norma empezó a regir con el año ya comenzado: entonces el escalón está en esa fecha, o en la de publicación si se aplica a hechos anteriores' +
    (fech.length ? ' (' + fech.map(([, v]) => v[1] + ': ' + v[2] + (v[3] ? ', con efectos desde el ' + v[3] : '')).join('; ') + ')' : '') +
    '. Franjas de gobierno hasta 2025, pendientes de cotejar con fuente oficial; coincidir en el tiempo no prueba causa.';
  $('h-ccaa').innerHTML = `<button type="button" data-v="" aria-pressed="${!H.cc}">Todas</button>` + D.ccaa.map(cc => `<button type="button" data-v="${cc}" aria-pressed="${cc === H.cc}">${D.nombres[cc]}</button>`).join('');
  $('h-ccaa').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { H.cc = b.dataset.v || null; historico(); }));
}

/* ================= Arranque ================= */
$('c-anio').innerHTML = D.anios.slice().reverse().map(a => `<option>${a}</option>`).join('');
$('g-res').innerHTML = D.ccaa.map(cc => `<option value="${cc}"${cc === 'MAD' ? ' selected' : ''}>${D.nombres[cc]}</option>`).join('');
function ponImporte(v) { const [a, b] = limites(); $('c-rango').value = Math.round(1000 * Math.log(v / a) / Math.log(b / a)); }
ponImporte(5e6);
seg('c-imp', v => { C.imp = v; ponImporte(v === 'ip' ? 5e6 : 8e5); calc(); });
['c-rango', 'c-anio', 'c-rend', 'c-gr'].forEach(id => $(id).addEventListener('input', calc));
seg('g-pest', v => { G.pest = v; ['pat', 'suc', 'cap', 'tra'].forEach(k => $('g-' + k).hidden = k !== v); });
seg('p-lim', v => { G.lim = v; G.rmax = 0; balance(); });
seg('p-zt', v => { G.zt = +v; balance(); });
seg('p-zu', v => { G.zu = +v; balance(); });
seg('p-zf', v => { G.zf = v; balance(); });
seg('p-zd', v => { G.zd = v; balance(); });
seg('g-qg', v => { G.qg = v; balance(); });
$('p-rmax').addEventListener('input', e => { if (G.lim !== 'vig') { G.rmax = +e.target.value / 100; balance(); } });
seg('g-resp', v => { G.resp = v === 'resp'; balance(); });
if ($('g-dist')) seg('g-dist', v => { G.dist = v; balance(); });
['p-min', 'p-top'].forEach(id => $(id).addEventListener('input', () => { proponer(); pintaTabla(); balance(); }));
$('p-k').addEventListener('input', () => { tramosK(); pintaTabla(); balance(); });
['s-niv', 's-inc', 'k-pts', 'g-res'].forEach(id => $(id).addEventListener('input', balance));
$('p-arm').addEventListener('change', e => { G.arm = e.target.checked; balance(); });
$('t-suelo').addEventListener('change', e => { G.suelo = e.target.checked; balance(); });
['s-ini', 's-top', 's-k'].forEach(id => $(id).addEventListener('input', () => { proponerIsd(); activaIsd(); balance(); }));
$('s-min').addEventListener('input', e => { G.smin = +e.target.value * 1000; activaIsd(); balance(); });
$('s-def').addEventListener('change', e => { G.sdef = e.target.checked; activaIsd(); balance(); });
$('s-vig').addEventListener('click', () => { G.isd = VIGS.map(r => r.slice()); G.smin = 0; G.sdef = false; $('s-min').value = 0; $('s-def').checked = false; $('s-ini').value = 7.65; $('s-top').value = 34; $('s-k').value = 16; $('s-inc').value = 0; balance(); });
$('u-tar').addEventListener('input', e => { G.au.tar = +e.target.value; balance(); });
$('u-min').addEventListener('input', e => { G.au.min = +e.target.value; balance(); });
$('u-bon').addEventListener('change', e => { G.au.sinbon = e.target.checked; balance(); });
['a-ini', 'a-top', 'a-k'].forEach(id => $(id).addEventListener('input', () => { proponerAh(); pintaTablaAh(); balance(); }));
$('a-vig').addEventListener('click', () => { G.aho = VIGA.map(r => r.slice()); $('a-ini').value = 19; $('a-top').value = 28; $('a-k').value = 5; pintaTablaAh(); balance(); });
if (!D.aho) { $('a-bloque').hidden = true; $('a-gris').hidden = false; $('a-falta').textContent = 'Falta: ' + D.aho_falta; }
['t-ini', 't-top', 't-k'].forEach(id => $(id).addEventListener('input', () => { proponerTra(); pintaTablaTra(); balance(); }));
$('t-vig').addEventListener('click', () => { G.tra = VIGT.map(r => r.slice()); $('t-ini').value = 9.5; $('t-top').value = 24.5; $('t-k').value = 6; G.suelo = false; $('t-suelo').checked = false; pintaTablaTra(); balance(); });
if (!D.tra) { $('t-bloque').hidden = true; $('t-gris').hidden = false; $('t-falta').textContent = 'Falta: ' + D.tra_falta; }
else $('t-nota').textContent = 'Validación: el modelo, calibrado solo con la cuota estatal, predice la cuota autonómica de cada comunidad con un error del ' + dec(D.tra_err[0], 2) + ' % en mediana y del ' + dec(D.tra_err[1], 2) + ' % como máximo. Los cambios que solo afectan a rentas de más de 150.000 € dependen de un reparto dentro del tramo que no se puede contrastar. No incorpora comportamiento ni cambios en deducciones.';
$('p-vig').addEventListener('click', () => {
  G.tabla = VIG.map(r => r.slice()); G.nucleo = VIG.map(r => r.slice()); G.lim = 'vig'; G.zt = 0; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'; G.arm = false; $('p-arm').checked = false; G.au = { tar: 0, min: 0, sinbon: false }; $('u-tar').value = 0; $('u-min').value = 0; $('u-bon').checked = false; $('p-min').value = 3.7; $('p-top').value = 3.5; $('p-k').value = 3;
  $('p-lim').querySelectorAll('button').forEach(o => o.setAttribute('aria-pressed', o.dataset.v === 'vig')); pintaTabla(); balance();
});
seg('h-imp', v => { H.imp = v; historico(); });
seg('h-ren', v => { H.ren = v; historico(); });
seg('h-gf', v => { H.gf = +v; historico(); });
function ruta() {
  const h = ['calculadora', 'configurador', 'historico', 'metodo'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'calculadora';
  document.querySelectorAll('.vista').forEach(v => v.classList.toggle('activa', v.id === h));
  document.querySelectorAll('nav a').forEach(a => a.getAttribute('href') === '#' + h ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
}
// Textos de ayuda de las opciones: plegados tras un botón «i» que va en la etiqueta indicada por data-ancla
document.querySelectorAll('p.plegable').forEach((p, i) => {
  const a = document.querySelector(p.dataset.ancla); if (!a) return;
  p.id = p.id || 'ayuda-' + i; p.hidden = true;
  (a.closest('.cab') || a).insertAdjacentElement('afterend', p);   // justo debajo de la etiqueta del botón
  const b = document.createElement('button');
  Object.assign(b, { type: 'button', className: 'info', title: 'Más información', innerHTML: '<span aria-hidden="true">i</span>' });
  b.setAttribute('aria-label', 'Más información'); b.setAttribute('aria-expanded', 'false'); b.setAttribute('aria-controls', p.id);
  b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); p.hidden = !p.hidden; b.setAttribute('aria-expanded', String(!p.hidden)); });
  a.appendChild(b);
});
addEventListener('hashchange', ruta); ruta(); calc(); pintaTabla(); pintaTablaAh(); pintaTablaTra(); balance(); historico();
