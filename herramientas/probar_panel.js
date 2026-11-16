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
const pat = () => run('D.ccaa.map(cc => patrimonio(cc)).reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0])');
const porCcaa = f => run(`Object.fromEntries(D.ccaa.map(cc => [cc, ${f}(cc)]))`);
const out = {};
out.defecto = { pat: pat(), ahorro: run('D.ccaa.reduce((s, cc) => s + capital(cc), 0)'), total: el('g-total').textContent };
run("G.lim = 'sin'"); out.sin_limite = { pat: pat(), por_ccaa: porCcaa('patrimonio') };
run('balance()'); out.sin_limite.cotas = el('g-cotas').textContent; out.sin_limite.cotas_oculto = el('g-cotas').hidden;
run("G.lim = 'vig'; G.arm = true"); out.arm_con_limite = { pat: pat() };
run("G.lim = 'sin'"); out.arm_sin_limite = { pat: pat() };
run("G.lim = 'vig'; G.arm = false");
const banda = () => [pat(), run('D.ccaa.map(cc => patrimonio(cc, true)).reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0])')];
run('G.au = { tar: 10, min: 0, sinbon: false }'); out.tarifas_mas10 = banda(); out.tarifas_mas10_mad = run("patrimonio('MAD')");
run('balance()'); out.tarifas_mas10_texto = el('g-split').textContent;
run('G.au = { tar: 0, min: -100, sinbon: false }'); out.minimo_menos100 = banda();
run('G.au = { tar: 0, min: 0, sinbon: true }'); out.sin_bonificaciones = pat();
run('G.au = { tar: 0, min: 0, sinbon: false }');
if (run('!!D.aho')) {
  run('G.aho = VIGA.map(r => [r[0], r[1] + 1])'); out.ahorro_mas1 = { total: run('D.ccaa.reduce((s, cc) => s + ahorro(cc), 0)'), por_ccaa: porCcaa('ahorro') };
  run('G.aho = [[0, 19], [6000, 21], [50000, 23], [200000, 27], [300000, 30]]'); out.ahorro_top30 = run('D.ccaa.reduce((s, cc) => s + ahorro(cc), 0)');
  run('G.aho = VIGA.map(r => r.slice())');
}
if (run('!!D.tra')) {
  run('G.tra = VIGT.map(r => [r[0], r[1] + 1])'); out.trabajo_mas1 = { total: run('D.ccaa.reduce((s, cc) => s + trabajo(cc), 0)'), por_ccaa: porCcaa('trabajo') };
  run('G.tra = VIGT.map((r, i) => [r[0], r[1] + (i === VIGT.length - 1 ? 1 : 0)])'); out.trabajo_top = run('D.ccaa.reduce((s, cc) => s + trabajo(cc), 0)');
  run('balance()'); out.trabajo_arq = run("arquetipos('MAD').map(r => Math.round(r.nuevo - r.hoy))");
  run('G.tra = VIGT.map(r => r.slice())'); out.trabajo_vig = run('D.ccaa.reduce((s, cc) => s + trabajo(cc), 0)');
}
el('s-niv').value = 100; out.sucesiones_100 = run('D.ccaa.reduce((s, cc) => s + sucesiones(cc), 0)'); el('s-niv').value = 0;
run('balance()'); out.arquetipos = run("arquetipos('MAD').map(r => [r.a.nombre, Math.round(r.bi), Math.round(r.hoy), Math.round(r.nuevo)])");
out.vuelta = { pat: pat(), total: el('g-total').textContent, split: el('g-split').textContent };
console.log(JSON.stringify(out));
