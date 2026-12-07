// test_render.js — 無瀏覽器 regression test
// 用最小 DOM stub 執行 index.html 的 inline JS，驗證 renderTable / 千分位 / 欄位篩選 /
// 白話解釋渲染唔會拋錯。改完 index.html 記得跑一次：node test_render.js
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync('index.html', 'utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];

const mkEl = (name) => ({
  _name: name, innerHTML: '', textContent: '', value: '', title: '', disabled: false,
  style: {}, dataset: {}, className: '',
  classList: { _s: new Set(), add(c){this._s.add(c);}, remove(c){this._s.delete(c);},
               toggle(c,v){ v ? this._s.add(c) : this._s.delete(c); }, contains(c){return this._s.has(c);} },
  onclick: null, onchange: null, addEventListener(){},
  appendChild(){}, querySelectorAll(){ return []; }, contains(){ return false; },
  focus(){}, select(){}, remove(){}, firstElementChild: null, offsetWidth: 1,
});
const els = new Map();
const getEl = (sel) => { if(!els.has(sel)) els.set(sel, mkEl(sel)); return els.get(sel); };

const ctx = {
  console,
  document: {
    querySelector: getEl,
    querySelectorAll: () => [],
    addEventListener() {},
    createElement: () => mkEl('new'),
    body: { appendChild(){}, removeChild(){} },
  },
  window: {},
  location: { search: '' },
  sessionStorage: { getItem: () => null, setItem(){}, removeItem(){} },
  localStorage: { _d: {}, getItem(k){return this._d[k] ?? null;}, setItem(k,v){this._d[k]=v;} },
  Chart: function(){ return { destroy(){} }; },
  fetch: () => Promise.reject(new Error('no network')),
  crypto: { subtle: { digest: async () => new ArrayBuffer(32) } },
  navigator: {},
  TextEncoder, URLSearchParams, setTimeout, clearTimeout,
};
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(js, ctx);

// ---- 注入真實資料後 render
const st = JSON.parse(fs.readFileSync('data/strategies.json', 'utf8'));
const eq = JSON.parse(fs.readFileSync('data/equity.json', 'utf8'));
const ex = JSON.parse(fs.readFileSync('data/explain.json', 'utf8'));

ctx.__st = st; ctx.__eq = eq; ctx.__ex = ex;
vm.runInContext(`
  S = __st.strategies; META = __st.meta; EQ = __eq.equity; EXPLAIN = __ex;
  selected = new Set(S.filter(s=>s.status==='ok').slice(0,5).map(s=>s.id));
  focusId = [...selected][0];
  loadCols(); renderColPanel(); renderTimingHow();
  renderTable();
`, ctx);

const tbl = getEl('#tbl tbody').innerHTML;
const thead = getEl('#tbl thead').innerHTML;
console.log('✓ renderTable 冇拋錯');
console.log('  thead 欄數:', (thead.match(/<th/g) || []).length);
console.log('  tbody 行數:', (tbl.match(/<tr /g) || []).length);
console.log('  highlight 例子（首 60 字）:', getEl('#tblHint').innerHTML.slice(0, 60).replace(/\n/g, ' '));

// ---- 千分位測試
vm.runInContext(`
  __out = [
    num(1000, 0), num(999, 0), num(25354887, 0), num(-1234.567, 1),
    pct(10.954, 1), num(1.2345, 4), pct(-0.675, 2)
  ].join(' | ');
`, ctx);
console.log('✓ 千分位:', ctx.__out);

// ---- 隱藏欄位後重繪
vm.runInContext(`
  visibleCols = new Set(['label','timing','bt_nav','nav']);
  renderTable();
`, ctx);
const thead2 = getEl('#tbl thead').innerHTML;
console.log('✓ 欄位篩選後 thead 欄數:', (thead2.match(/<th/g) || []).length);
console.log('  colCount:', getEl('#colCount').textContent);

// ---- 白話解釋渲染（richText 要保留 <b>/<br>）
vm.runInContext(`
  focusId = S.find(s=>s.id==='0m_cl1_26v6').id;
  renderExplain();
`, ctx);
const ex0 = getEl('#explainBody').innerHTML;
console.log('✓ renderExplain 冇拋錯；內含 <br>:', ex0.includes('<br>'),
            '／內含 phead:', ex0.includes('phead'), '／長度:', ex0.length);
