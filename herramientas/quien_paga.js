// Quién paga cada medida del Patrimonio, por grupos de riqueza de los adultos (artículo, apartado 5.3 y figura).
//   node herramientas/quien_paga.js                   -> datos/quien_paga.csv      (modelo legacy, por defecto)
//   node herramientas/quien_paga.js --modelo ief      -> datos/quien_paga_ief.csv  (microdatos IEF 2023)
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
run(`G.resp = false; G.qg = 'cuspide'; G.dist = '${MODELO}'`);
const filas = [['medida', 'grupo', 't0', 't1', 'meur']];
const casos = [
  ['tarifas_10', "G.au = { tar: 10, min: 0, sinbon: false }"],
  ['sin_bonificaciones', "G.au = { tar: 0, min: 0, sinbon: true }"],
  ['armonizacion', "G.arm = true"],
  ['sin_limite', "G.lim = 'sin'; G.rmax = 0"],
  ['zucman_2', "G.zt = 0.02; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'"],
  ['sin_limite_y_zucman_2', "G.lim = 'sin'; G.rmax = 0; G.zt = 0.02; G.zu = 1e8; G.zf = 'micro'; G.zd = 'todo'"],
];
const base = "G.au = { tar: 0, min: 0, sinbon: false }; G.arm = false; G.lim = 'vig'; G.zt = 0";
for (const [m, cfg] of casos) {
  run(base); run(cfg);
  const r = run(`(() => { const filas = D.ccaa.map(cc => { const p = patrimonio(cc); return { cc, patMec: p }; });
    const tot = filas.reduce((s, x) => s + x.patMec[0] + x.patMec[1], 0);
    return quienPaga(filas, k => k === 'pat' ? tot : 0, GRUPOS_Q.cuspide).pat; })()`);
  run('GRUPOS_Q.cuspide').forEach(([g, t0, t1], i) => filas.push([m, `"${g}"`, t0, t1, r[i].toFixed(2)]));
}
run(base);
const outName = MODELO === 'ief' ? 'quien_paga_ief.csv' : 'quien_paga.csv';
fs.writeFileSync(path.join(__dirname, '..', 'datos', outName), filas.map(f => f.join(',')).join('\n') + '\n');
console.log(filas.map(f => f.join(',')).join('\n'));
