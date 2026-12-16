// Ejecuta laboratorio/app.js sin navegador (Node, con un DOM mínimo) y devuelve en JSON las cifras que el panel
// calcula en varios escenarios. Lo usa tests/test_panel.py para comprobar que el panel reproduce el motor.
//   node herramientas/probar_panel.js
const fs = require('fs'), path = require('path'), vm = require('vm');
const L = path.join(__dirname, '..', 'laboratorio');
const cuerpo = fs.readFileSync(path.join(L, 'cuerpo.html'), 'utf8');
const els = {};
function el(id) {
  if (!els[id]) els[id] = { id, value: '', textContent: '', innerHTML: '', hidden: false, checked: false, dataset: {},
    addEventListener() {}, setAttribute() {}, removeAttribute() {}, getAttribute() { return null; },
    querySelectorAll() { return []; }, classList: { toggle() {} } };
  return els[id];
}
for (const m of cuerpo.matchAll(/<input[^>]*id="([^"]+)"[^>]*>/g)) {      // valores iniciales de los controles
  const v = m[0].match(/value="([^"]*)"/);
  el(m[1]).value = v ? v[1] : '';
}
Object.assign(el('c-anio'), { value: '2024' }); Object.assign(el('c-rend'), { value: 0 }); Object.assign(el('c-gr'), { value: 0 });
Object.assign(el('c-rango'), { value: 500 }); Object.assign(el('g-res'), { value: 'MAD' });
global.document = { getElementById: el, querySelectorAll: () => [] };
global.location = { hash: '' };
global.addEventListener = () => {};
vm.runInThisContext('const D = ' + fs.readFileSync(path.join(L, 'datos.json'), 'utf8') + ';');
vm.runInThisContext(fs.readFileSync(path.join(L, 'app.js'), 'utf8'));
const run = c => vm.runInThisContext(c);
const suma2 = f => `D.ccaa.reduce((s, cc) => { const v = ${f}(cc); return s + v[0] + v[1]; }, 0)`;
const distInicial = run('G.dist');
run("G.dist = 'legacy'; G.resp = false; G.zt = 0");   // el bloque clásico valida paridad exacta con motor + Legacy (EFF + cópula); el bloque out.ief valida el modo IEF 2023 por defecto
const pat = () => run('D.ccaa.map(cc => patrimonio(cc)).reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0])');
const porCcaa = f => run(`Object.fromEntries(D.ccaa.map(cc => [cc, ${f}(cc)]))`);
const out = {};
out.defecto = { pat: pat(), ahorro: run(suma2('capital')), total: el('g-total').textContent };
run("G.lim = 'sin'"); out.sin_limite = { pat: pat(), por_ccaa: porCcaa('patrimonio') };
run('balance()'); out.sin_limite.cotas = el('g-cotas').textContent; out.sin_limite.cotas_oculto = el('g-cotas').hidden;
run("G.lim = 'vig'; G.arm = true"); out.arm_con_limite = { pat: pat() };
run("G.lim = 'sin'"); out.arm_sin_limite = { pat: pat() };
run("G.lim = 'vig'; G.arm = false");
const banda = () => [pat(), run("D.ccaa.map(cc => patrimonio(cc, 'inf')).reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0])")];
run('G.au = { tar: 10, min: 0, sinbon: false }'); out.tarifas_mas10 = banda(); out.tarifas_mas10_mad = run("patrimonio('MAD')");
run('balance()'); out.tarifas_mas10_texto = el('g-split').innerHTML;
run('G.au = { tar: 0, min: -100, sinbon: false }'); out.minimo_menos100 = banda();
run('globalThis._nd = D.pat_nd; D.pat_nd = null'); out.minimo_menos100_declarantes = banda(); run('D.pat_nd = globalThis._nd');   // el motor solo ve a los declarantes
run('G.au = { tar: 0, min: 0, sinbon: true }'); out.sin_bonificaciones = pat();
run('G.au = { tar: 0, min: 0, sinbon: false }');
if (run('!!D.aho')) {
  run('G.aho = VIGA.map(r => [r[0], r[1] + 1])'); out.ahorro_mas1 = { total: run('D.ccaa.reduce((s, cc) => s + ahorro(cc), 0)'), por_ccaa: porCcaa('ahorro') };
  run('G.aho = [[0, 19], [6000, 21], [50000, 23], [200000, 27], [300000, 30]]'); out.ahorro_top30 = run('D.ccaa.reduce((s, cc) => s + ahorro(cc), 0)');
  run('G.aho = VIGA.map(r => r.slice())');
}
if (run('!!D.tra')) {
  run('G.tra = VIGT.map(r => [r[0], r[1] + 1])'); out.trabajo_mas1 = { total: run(suma2('trabajo')), por_ccaa: run('Object.fromEntries(D.ccaa.map(cc => [cc, trabajo(cc)[1]]))') };
  run('G.tra = VIGT.map((r, i) => [r[0], r[1] + (i === VIGT.length - 1 ? 1 : 0)])'); out.trabajo_top = run(suma2('trabajo'));
  run('balance()'); out.trabajo_arq = run("arquetipos('MAD').map(r => Math.round(r.nuevo - r.hoy))");
  run('G.tra = VIGT.map(r => r.slice())'); out.trabajo_vig = run(suma2('trabajo'));
  run('G.suelo = true'); out.suelo_vigente = { ccaa: run('Object.fromEntries(D.ccaa.map(cc => [cc, trabajo(cc)]))') };
  run('balance()'); out.suelo_vigente.desglose = el('g-split').innerHTML; out.suelo_vigente.arq = run("arquetipos('MAD').map(r => Math.round(r.nuevo - r.hoy))");
  run('G.suelo = false');
}
// rebaja máxima del límite conjunto
const cota = c => run(`D.ccaa.reduce((s, cc) => { const p = patrimonio(cc, ${c}); return s + p[0] + p[1]; }, 0)`);
run("G.lim = 'sin'; G.rmax = 0.4"); run('balance()');
out.rmax40 = { central: cota('undefined'), inf: cota("'inf'"), sup: cota("'sup'"), nota: el('g-split').innerHTML, salida: el('p-rmax-o').textContent, desactivado: el('p-rmax').disabled };
run("G.rmax = 0.8"); out.rmax80 = cota('undefined');
run("G.rmax = 0.9"); out.rmax90 = { inf: cota("'inf'"), sup: cota("'sup'") };
run("G.rmax = 0"); out.rmax0 = cota('undefined');
run("G.lim = 'vig'; G.rmax = 0"); run('balance()'); out.rmax_vig = { salida: el('p-rmax-o').textContent, desactivado: el('p-rmax').disabled };
// respuesta de los contribuyentes en el Patrimonio
const patR = i => run(`D.ccaa.reduce((s, cc) => { const p = conResp(patrimonio(cc), ${i}); return s + p[0] + p[1]; }, 0)`);
run("G.resp = true; G.au = { tar: 10, min: 0, sinbon: false }"); run('balance()');
out.resp_tarifas = { mec: run(suma2('patrimonio')), central: patR(0), a: patR(1), b: patR(2), nota: el('g-split').innerHTML, total: el('g-total').textContent };
run("G.au = { tar: 0, min: 0, sinbon: false }; G.lim = 'sin'"); run('balance()');
out.resp_sinlim = { mec: run(suma2('patrimonio')), central: patR(0), a: patR(1), b: patR(2), nota: el('g-split').innerHTML };
run("G.lim = 'sin'; G.rmax = 0.4"); out.resp_rmax40 = { mec: run(suma2('patrimonio')), central: patR(0), b: patR(2) };
run("G.resp = false; G.lim = 'vig'; G.rmax = 0"); run('balance()');
el('s-niv').value = 100; out.sucesiones_100 = run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)');
el('s-inc').value = 30; run('balance()'); out.isd_tabla_reparto = el('s-tabla').innerHTML; el('s-inc').value = 0;
el('s-ini').value = 10; el('s-top').value = 30; el('s-k').value = 4; run('proponerIsd()'); out.isd_4tramos = { tabla: run('G.isd'), total: run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)') };
run('G.isd = VIGS.map(r => r.slice())'); el('s-niv').value = 0;
// armonización combinada con las palancas, y barras con signo
run("G.arm = true; G.au = { tar: -20, min: 0, sinbon: false }"); out.arm_palancas = { pat: pat(), inf: run("D.ccaa.map(cc => patrimonio(cc, 'inf')).reduce((s, p) => s + p[0] + p[1], 0)") };
run("G.arm = false"); out.tarifas_menos20 = pat(); run('balance()'); out.barras_neg = { apila: el('g-apila').className, ccaa: el('g-ccaa').innerHTML.slice(0, 400) };
run("G.au = { tar: 0, min: 0, sinbon: false }; G.tra = VIGT.map(r => [r[0], r[1] - 1])"); el('k-pts').value = 1; run('balance()');
out.barras_mix = { apila: el('g-apila').className, ccaa: el('g-ccaa').innerHTML.slice(0, 600), desglose: el('g-split').innerHTML };
run('G.tra = VIGT.map(r => r.slice())'); el('k-pts').value = 0;
run('balance()'); out.arquetipos = run("arquetipos('MAD').map(r => [r.a.nombre, Math.round(r.bi), Math.round(r.hoy), Math.round(r.nuevo), Math.round(r.gen), Math.round(r.rAh)])");
out.arq_tabla = el('g-arq').innerHTML.slice(0, 700);
out.vuelta = { pat: pat(), total: el('g-total').textContent, split: el('g-split').innerHTML };
// tasa Zucman (impuesto mínimo), con el límite vigente y sin él
const zucT = () => run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).z, 0)');
const arqM = () => run("arquetipos('MAD').map(r => Math.round(r.nuevo))");
run("G.zf = 'agregado'"); out.zuc = { arq0: arqM() };
for (const lim of ['vig', 'sin']) {
  run(`G.lim = '${lim}'; G.rmax = 0; G.zt = 0; G.zu = 1e8`); const base = run(suma2('patrimonio')), a0 = arqM();
  const o = out.zuc[lim] = { base, arq0: a0, z: {}, u: {}, rep: {}, arq: {} };
  for (const z of [0.01, 0.02, 0.03, 0.04]) { run(`G.zt = ${z}`); o.z[z] = { tot: run(suma2('patrimonio')), zuc: zucT(), por_ccaa: porCcaa('patrimonio') }; o.arq[z] = arqM(); }
  run('G.zt = 0.02');
  for (const u of [1e6, 5e6, 1e7, 3e7, 5e7, 1e8]) { run(`G.zu = ${u}`); o.u[u] = { zuc: zucT(), nz: run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).nz, 0)'), arq: arqM() };
    o.rep[u] = ['prop', 'mid', 'cap'].map(m => { run(`G.zrep = '${m}'`); const v = zucT(); run("G.zrep = 'mid'"); return v; }); }
  run('G.zu = 1e8');
}
run("G.lim = 'sin'; G.zt = 0.02; G.zu = 1e8; G.resp = true"); run('balance()');
out.zuc.resp = { central: patR(0), a: patR(1), b: patR(2), zuc: zucT(), mec: run(suma2('patrimonio')), nota: el('g-split').innerHTML, cotas_oculto: el('g-cotas').hidden, ayuda: el('p-zt-n').textContent, total_n: el('g-total-n').innerHTML, arq_nota: el('g-nota').textContent };
run("G.resp = false"); run('balance()'); out.zuc.total_n_mec = el('g-total-n').innerHTML;
run("G.zu = 3e7"); run('balance()'); out.zuc.nota30 = el('g-split').innerHTML;
run("G.lim = 'vig'; G.zt = 0.02; G.zu = 1e6; G.resp = true"); out.zuc.resp_vig = { central: patR(0), a: patR(1), b: patR(2), zuc: zucT() };
run("G.resp = false; G.lim = 'vig'; G.zt = 0; G.zu = 1e8"); run('balance()');
// base total (con los bienes exentos), la de la propuesta de Zucman
run("G.zf = 'micro'"); out.zuc_total = {};
for (const lim of ['vig', 'sin']) for (const z of [0.02, 0.03]) for (const u of [1e8, 5e7, 3e7]) {
  run(`G.lim = '${lim}'; G.rmax = 0; G.zt = ${z}; G.zu = ${u}`);
  out.zuc_total[`${lim}|${z}|${u}`] = { zuc: zucT(), nz: run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).nz, 0)'),
    rep: ['prop', 'cap'].map(m => { run(`G.zrep = '${m}'`); const v = zucT(); run("G.zrep = 'mid'"); return v; }) };
}
run("G.lim = 'vig'; G.zt = 0.02; G.zu = 1e8"); run('balance()'); out.zuc_total.nota = el('g-split').innerHTML; out.zuc_total.ayuda = el('p-zt-n').textContent;
for (const u of [1e6, 5e6, 1e7, 3e7, 5e7, 1e8]) { run(`G.zu = ${u}`); out.zuc_total['u|' + u] = zucT(); }
run("G.zu = 5e6"); run('balance()'); out.zuc_total.nota5 = el('g-split').innerHTML;
out.zuc_dis = {};
for (const zd of ['todo', 'exceso']) for (const zf of ['micro', 'agregado', 'mercado']) for (const lim of ['vig', 'sin']) {
  run(`G.zd = '${zd}'; G.zf = '${zf}'; G.lim = '${lim}'; G.zu = 1e8`); out.zuc_dis[`${zd}|${zf}|${lim}`] = zucT(); }
run("G.zd = 'todo'; G.zf = 'mercado'; G.lim = 'vig'; G.zu = 5e7"); out.zuc_dis.mercado50 = zucT(); out.zuc_dis.micro50 = (run("G.zf = 'micro'"), zucT());
run("G.zd = 'todo'; G.lim = 'vig'; G.zu = 1e8");
run("G.zf = 'agregado'; G.zu = 1e8"); out.zuc_total.agregado = zucT(); run('balance()'); out.zuc_total.nota_agr = el('g-split').innerHTML; run("G.zf = 'micro'");
run("G.lim = 'vig'; G.zt = 0; G.zu = 1e8"); run('balance()');
// IRPF y Patrimonio: los cambios del IRPF de los declarantes del IP entran en el límite conjunto y en la tasa Zucman
{ const pat2 = () => run('D.ccaa.reduce((s, cc) => { const p = patrimonio(cc); return s + p[0] + p[1]; }, 0)');
  const zt = () => run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).z, 0)'), di = () => run('D.ccaa.reduce((s, cc) => s + dIrpfIP(cc), 0)') / 1e6;
  run("G.resp = false; G.lim = 'vig'; G.zt = 0; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'"); out.irpf_ip = {};
  el('k-pts').value = 2; out.irpf_ip.vig = { pat: pat2(), di: di() }; run('balance()'); out.irpf_ip.nota = el('g-split').innerHTML;
  run("G.lim = 'sin'"); out.irpf_ip.sin = { pat: pat2(), di: di() }; run("G.lim = 'vig'; G.zt = 0.02");
  out.irpf_ip.zuc = zt(); el('k-pts').value = 0; out.irpf_ip.zuc0 = zt(); run("G.zt = 0"); run('balance()'); }
// quién paga por grupos de riqueza: cada impuesto se reparte entero entre los grupos (más Sucesiones sin asignar)
{ const qp = (grupos) => run(`(() => { const filas = D.ccaa.map(cc => ({ cc, patMec: patrimonio(cc) }));
      const tot = { pat: filas.reduce((s, x) => s + x.patMec[0] + x.patMec[1], 0), cap: D.ccaa.reduce((s, cc) => { const v = capital(cc); return s + v[0] + v[1]; }, 0),
        tra: D.ccaa.reduce((s, cc) => { const v = trabajo(cc); return s + v[0] + v[1]; }, 0), suc: D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0) };
      const q = quienPaga(filas, k => tot[k], GRUPOS_Q['${grupos}']);
      return { tot, pat: q.pat, cap: q.cap, tra: q.tra, suc: q.suc, sinAsignar: q.sinAsignar, umbrales: q.umbrales }; })()`);
  run("G.resp = false; G.lim = 'sin'; G.rmax = 0; G.zt = 0"); out.qp = { sin_limite: qp('cuspide'), deciles: qp('deciles') };
  run("G.lim = 'vig'; G.zt = 0.02; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'"); out.qp.zucman = qp('cuspide'); run("G.zt = 0");
  el('k-pts').value = 2; el('s-niv').value = 100; out.qp.irpf_isd = qp('piketty'); el('k-pts').value = 0; el('s-niv').value = 0;
  run('balance()'); out.qp.html = el('g-qp').innerHTML.slice(0, 400); out.qp.nota = el('g-qp-n').innerHTML; }
// quien no declara: aviso si la reforma grava por debajo del mínimo exento vigente
run("G.resp = false; G.lim = 'vig'; G.zt = 0"); run('balance()'); out.nodecl = { defecto: el('g-split').innerHTML.includes('Infravalorado') };
run('G.au.min = -300'); run('balance()'); out.nodecl.minimo = el('g-split').innerHTML;
out.nodecl.nd = run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).trnd.reduce((a, x) => a + x[1], 0), 0)') / 1e6;
out.nodecl.pat = run('D.ccaa.reduce((s, cc) => { const p = patrimonio(cc); return s + p[0] + p[1]; }, 0)');
out.nodecl.qp = run(`(() => { const filas = D.ccaa.map(cc => ({ cc, patMec: patrimonio(cc) })); const t = filas.reduce((s, x) => s + x.patMec[0] + x.patMec[1], 0); return quienPaga(filas, k => k === 'pat' ? t : 0, GRUPOS_Q.piketty).pat; })()`);
run('G.au.min = 0'); out.nodecl.nd0 = run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).trnd.reduce((a, x) => a + x[1], 0), 0)');
run('G.tabla = [[0.1, 0.5], [3.7, 1.7], [6.04799803, 2.1], [11.39599606, 3.5]]'); run('balance()'); out.nodecl.tabla = el('g-split').innerHTML.includes('todas las comunidades');
run('G.tabla = VIG.map(r => r.slice())'); run('balance()');
// número de tramos del impuesto estatal: los tres vigentes no se tocan; los nuevos van por debajo
out.tramos = {};
for (const k of [5, 2, 3, 8]) { el('p-k').value = k; run('tramosK()'); out.tramos[k] = run('G.tabla.map(r => r.slice())'); }
el('p-k').value = 3; run('tramosK()');
// histórico con tipos simulados
run('historico()'); out.hist = { titulo: el('h-titulo').textContent, nota: el('h-nota').textContent };
run("H.imp = 'ISD'; historico()"); out.hist.titulo_isd = el('h-titulo').textContent; run("H.imp = 'IP'");
// Fase 1.3: modo Microdatos IEF (2023) por defecto (matriz empírica renta x riqueza, no declarantes por CCAA e IRPF M714)
{
  run("G.dist = 'ief'; G.resp = false; G.lim = 'vig'; G.rmax = 0; G.zt = 0; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'; G.au = { tar: 0, min: 0, sinbon: false }; G.arm = false; G.tra = VIGT.map(r => r.slice()); G.aho = VIGA.map(r => r.slice());");
  el('k-pts').value = 0; el('s-niv').value = 0;
  const qpIef = (grupos) => run(`(() => { const filas = D.ccaa.map(cc => ({ cc, patMec: patrimonio(cc) }));
    const tot = { pat: filas.reduce((s, x) => s + x.patMec[0] + x.patMec[1], 0), cap: D.ccaa.reduce((s, cc) => { const v = capital(cc); return s + v[0] + v[1]; }, 0),
      tra: D.ccaa.reduce((s, cc) => { const v = trabajo(cc); return s + v[0] + v[1]; }, 0), suc: D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0) };
    const q = quienPaga(filas, k => tot[k], GRUPOS_Q['${grupos}']);
    return { tot, pat: q.pat, cap: q.cap, tra: q.tra, suc: q.suc, sinAsignar: q.sinAsignar }; })()`);
  const zucT2 = () => run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).z, 0)');
  const patT2 = () => run('D.ccaa.reduce((s, cc) => { const p = patrimonio(cc); return s + p[0] + p[1]; }, 0)');
  const di2 = () => run('D.ccaa.reduce((s, cc) => s + dIrpfIP(cc), 0)') / 1e6;
  out.ief = { defecto_dist: distInicial };
  // Quién lo paga: +2 pt ahorro y +1 pt trabajo en piketty, cuspide y deciles
  el('k-pts').value = 2;
  out.ief.aho_piketty = qpIef('piketty');
  out.ief.aho_cuspide = qpIef('cuspide');
  out.ief.aho_deciles = qpIef('deciles');
  out.ief.irpf_ip = { di: di2(), pat: patT2() };
  run("G.zt = 0.02"); out.ief.irpf_ip.zuc = zucT2();
  el('k-pts').value = 0; out.ief.irpf_ip.zuc0 = zucT2(); run("G.zt = 0");
  run('G.tra = VIGT.map(r => [r[0], r[1] + 1])');
  out.ief.tra_piketty = qpIef('piketty');
  out.ief.tra_deciles = qpIef('deciles');
  run('G.tra = VIGT.map(r => r.slice())');
  run('balance()'); out.ief.qp_nota = el('g-qp-n').innerHTML;
  // No declarantes IEF 2023 por CCAA + Módulo Inmobiliario
  out.ief.nd0 = run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).trnd.reduce((a, x) => a + x[1], 0), 0)');
  run('G.au.min = -300'); run('balance()');
  out.ief.min300 = {
    nd: run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).trnd.reduce((a, x) => a + x[1], 0), 0)') / 1e6,
    pat: patT2(),
    qp: qpIef('piketty').pat,
    nota: el('g-split').innerHTML,
  };
  run('G.au.min = 0');
  // Tasa Zucman 2 % desde 100 M€ con IRPF observado IEF 2023
  run("G.zt = 0.02; G.zu = 1e8; G.zf = 'micro'; G.lim = 'vig'"); run('balance()');
  out.ief.zuc = {
    micro_vig: zucT2(),
    irpf_pct: run('100 * zucMicro()._.irpf'),
    nota: el('g-split').innerHTML,
    total_n: el('g-total-n').innerHTML,
  };
  run("G.lim = 'sin'"); out.ief.zuc.micro_sin = zucT2();
  run("G.zf = 'agregado'; G.lim = 'vig'"); out.ief.zuc.agr_vig = zucT2();
  run("G.zf = 'mercado'; G.lim = 'vig'"); out.ief.zuc.mkt_vig = zucT2();
  run("G.zt = 0; G.zf = 'micro'; G.lim = 'vig'");
  // Fase 1.2: Sucesiones «Quién lo paga» sin «Sin asignar» en modo IEF 2023 (frente a Legacy con «Sin asignar»)
  el('s-niv').value = 100; el('s-inc').value = 0;
  out.ief.suc_piketty = qpIef('piketty');
  out.ief.suc_cuspide = qpIef('cuspide');
  out.ief.suc_deciles = qpIef('deciles');
  run('balance()'); out.ief.suc_html = el('g-qp').innerHTML;
  run("G.dist = 'legacy'");
  out.ief.suc_legacy_piketty = qpIef('piketty');
  // Nuevas palancas ISD: deflactación IPC 2000-2023 (tramos + parentesco) y mínimo exento estatal adicional
  run("G.dist = 'ief'; G.sdef = false; G.smin = 0"); run('balance()');
  out.ief.suc_red_nom = el('s-red-n').textContent;
  run("G.sdef = true; G.smin = 0"); run('balance()');
  out.ief.suc_deflactado = { tot: run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)'), tabla: el('s-tabla').innerHTML, nota_red: el('s-red-n').textContent, qp: qpIef('piketty') };
  run("G.sdef = false; G.smin = 200000"); run('balance()');
  out.ief.suc_min200 = { tot: run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)'), salida: el('s-min-o').textContent, qp: qpIef('piketty') };
  run("G.smin = 1000000"); run('balance()');
  out.ief.suc_min1000 = { tot: run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)'), qp: qpIef('piketty') };
  run("G.sdef = true; G.smin = 200000");
  out.ief.suc_ambos = run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)');
  run("G.sdef = false; G.smin = 0"); el('s-niv').value = 0;
}
console.log(JSON.stringify(out));
