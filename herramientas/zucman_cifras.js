// Cifras de la tasa Zucman para el artículo y el laboratorio (cuadro 2, figura 3 y apartado 5.3).
//   node herramientas/zucman_cifras.js                   -> datos/zucman_escenarios.csv      (modelo legacy, por defecto)
//   node herramientas/zucman_cifras.js --modelo ief      -> datos/zucman_escenarios_ief.csv  (microdatos IEF 2023)
const fs = require('fs'), path = require('path'), vm = require('vm');
const _i = process.argv.indexOf('--modelo');
const MODELO = _i >= 0 ? process.argv[_i + 1] : 'legacy';
if (!['legacy', 'ief'].includes(MODELO)) throw new Error(`--modelo debe ser legacy o ief (recibido: ${MODELO})`);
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
run(`G.resp = false; G.zrep = "mid"; G.dist = "${MODELO}"`);
const tot = () => run('D.ccaa.reduce((s, cc) => { const p = patrimonio(cc); return s + p[0] + p[1]; }, 0)');
const zuc = () => run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).z, 0)');
const rep = () => ['prop', 'cap'].map(m => { run(`G.zrep = '${m}'`); const v = zuc(); run("G.zrep = 'mid'"); return v; });
const filas = [['escenario', 'fuente', 'tipo', 'umbral', 'limite', 'total_meur', 'zucman_meur', 'zucman_min', 'zucman_max', 'personas']];
for (const zf of ['micro', 'agregado']) for (const zt of [0.02, 0.03]) for (const lim of ['vig', 'sin']) {
  run(`G.zf = '${zf}'; G.zt = ${zt}; G.zu = 1e8; G.lim = '${lim}'; G.rmax = 0`);
  const r = rep(), n = run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).nz, 0)');
  filas.push([`minimo_${100 * zt}pc_100M`, zf, zt, 1e8, lim, tot().toFixed(1), zuc().toFixed(1), Math.min(...r).toFixed(1), Math.max(...r).toFixed(1), n.toFixed(0)]);
}
run("G.zt = 0; G.lim = 'sin'"); filas.push(['sin_limite', '-', 0, 0, 'sin', tot().toFixed(1), 0, 0, 0, 0]);
// armonización completa (con el límite conjunto vigente), sola y con el mínimo del 2 % desde 100 M€ (figura 4)
run("G.lim = 'vig'; G.zt = 0; G.arm = true"); filas.push(['armonizacion', '-', 0, 0, 'vig', tot().toFixed(1), 0, 0, 0, 0]);
run("G.zf = 'micro'; G.zt = 0.02; G.zu = 1e8"); { const r = rep(), n = run('D.ccaa.reduce((s, cc) => s + patrimonio(cc).nz, 0)');
  filas.push(['armonizacion_minimo_2pc_100M', 'micro', 0.02, 1e8, 'vig', tot().toFixed(1), zuc().toFixed(1), Math.min(...r).toFixed(1), Math.max(...r).toFixed(1), n.toFixed(0)]); }
run('G.zt = 0; G.arm = false');
run("G.lim = 'vig'; G.zf = 'micro'");
const outName = MODELO === 'ief' ? 'zucman_escenarios_ief.csv' : 'zucman_escenarios.csv';
fs.writeFileSync(path.join(__dirname, '..', 'datos', outName), filas.map(f => f.join(',')).join('\n') + '\n');
console.log(filas.map(f => f.join(',')).join('\n'));
