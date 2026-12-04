/**
 * 粵語 interface: Traditional Chinese as written in Hong Kong.
 *
 * The Chinese text of the site, in the pages and in the API, is written once in Simplified characters. For the 粵語
 * interface it is converted to Traditional characters with Hong Kong forms and phrases (OpenCC, cn → hkp), and then
 * to the terms Hong Kong's markets use (TERMS). Text in the page is converted as it is rendered; chart text, which
 * ECharts draws on a canvas, is converted in the chart option (hkOption). The converter is loaded only when the
 * 粵語 interface is chosen.
 */

// Applied after OpenCC, longest match first. Entries that map a term to itself stop a shorter entry from matching
// inside it, so converting text twice gives the same result.
const TERMS = [
  // settlement is 交收 in Hong Kong; 結算 is clearing, as in 中央結算系統
  ['結算與借券', '交收與證券借貸'], ['結算與證券借貸', '交收與證券借貸'], ['結算、T+1 與證券借貸', '交收、T+1 與證券借貸'],
  ['託管與結算', '託管與交收'], ['託管和結算', '託管和交收'], ['結算日', '交收日'], ['結算截止', '交收截止'],
  ['外匯結算', '外匯交收'], ['借券', '證券借貸'],
  // ETF creations and redemptions; 份額 in the Chinese text is always units of a fund (a stock's are 股份)
  ['申購和贖回', '增設及贖回'], ['申購與贖回', '增設及贖回'], ['申購單位', '增設單位'], ['申購籃子', '增設籃子'],
  ['申贖', '增設及贖回'], ['申購', '增設'], ['流通份額', '流通單位'], ['份額不變', '基金單位數目不變'], ['股份額', '股份額'], ['份額', '單位'],
  ['百萬份', '百萬單位'],
  // market and accounting usage
  ['收盤', '收市'], ['漲跌', '升跌'], ['累計計提', '累計'], ['計提', '累計'], ['券商', '經紀'], ['公布', '公佈'], ['發布', '發佈'],
  ['標準誤差', '標準誤差'], ['標準誤', '標準誤差'], ['軋差前', '淨額計算前'], ['軋差後', '淨額計算後'], ['軋差', '淨額計算'],
  // a CCASS participant account is a 戶口; OpenCC writes 賬戶 with the HK variant 户
  ['賬戶', '戶口'], ['賬户', '戶口'], ['賬', '帳'], ['幣種結構', '貨幣分佈'], ['幣種', '貨幣'], ['同比例', '同比例'], ['同比', '按年'], ['環比', '按季'],
  ['當日價格口徑', '按當日價格計算'], ['不變價格口徑', '按不變價格計算'], ['統計口徑變更', '統計基礎改變'],
  ['口徑變更', '統計基礎改變'], ['季末口徑', '季末基礎'], ['計費口徑', '計費基礎'], ['公共證券口徑', '公共證券的界定'],
  ['狹義口徑', '狹義界定'],
  // statistics
  ['樸素基準', '簡單基準'], ['變量', '變數'], ['度量', '量度'], ['復算', '重新計算'], ['復現', '重現'], ['跟蹤', '追蹤'],
  ['窗口', '時段'], ['月度', '每月'], ['日度', '每日'], ['周度', '每週'], ['週度', '每週'], ['周數', '週數'],
  // general usage
  ['運行', '執行'], ['默認', '預設'], ['信息', '資訊'], ['情景', '情境'], ['質量', '質素'], ['鏈接', '連結'], ['響應', '回應'], ['點擊', '按'],
  ['實時', '即時'], ['視頻', '影片'], ['打開', '開啓'], ['演示', '示範'], ['數據源', '數據來源'], ['數據來源', '數據來源'],
  // the classifier in a label shown under its number, where the regex step below cannot see the number
  ['只等規模', '隻等規模'],
  // Hong Kong forms that OpenCC's HK variants turn into the code points of Simplified characters
  ['户', '戶'], ['説', '說'], ['删', '刪'], ['兑', '兌'], ['税', '稅'], ['閲', '閱'], ['脱', '脫'], ['悦', '悅'], ['鋭', '銳'],
  ['温', '溫'], ['占', '佔'], ['“', '「'], ['”', '」'],
];

// OpenCC leaves 只 and 周 as they are. After a number or a demonstrative, 只 is the classifier 隻 (30 隻 ETF, 每隻基金),
// unless it starts 只有, 只是 and the like ("only"); after a number or 每/上/本/下, 周 is a week (13 週). Both
// replacements produce characters the patterns do not match, so converting twice gives the same result.
const ZHI = /([0-9０-９一二三四五六七八九十百千萬億兩幾多每單這那各])(\s*)只(?!有|是|用|按|計|能|會|要|需|在|看|取|佔|算|限|差|剩|對|把|將|做|為|從|以|包|列|含|反映|覆蓋|比|得|可|適)/g;
const ZHOU = /([0-9０-９一二三四五六七八九十兩幾每上本下])(\s*)周(?![邊圍全到密旋折轉知])/g;
const fixWords = (s) => s.replace(ZHI, '$1$2隻').replace(ZHOU, '$1$2週');

const CJK = /[㐀-鿿豈-﫿“”]/;
let conv = null;
const memo = new Map();

export async function loadHk() {
  if (conv) return;
  const [{ ConverterFactory }, fromCn, toHk] = await Promise.all([
    import('opencc-js/core'), import('opencc-js/from/cn'), import('opencc-js/to/hkp'),
  ]);
  conv = ConverterFactory(fromCn.default, toHk.default, [TERMS]);
}

/** Hong Kong Traditional for a string; anything without Chinese characters comes back unchanged. */
export function hk(s) {
  if (!conv || typeof s !== 'string' || !CJK.test(s)) return s;
  let out = memo.get(s);
  if (out === undefined) {
    out = fixWords(conv(s));
    if (memo.size > 20000) memo.clear();
    memo.set(s, out);
  }
  return out;
}

/** The same chart option with every string, and every string a formatter returns, in Hong Kong Traditional. */
export function hkOption(x, depth = 0) {
  if (typeof x === 'string') return hk(x);
  if (typeof x === 'function') return (...a) => { const r = x(...a); return typeof r === 'string' ? hk(r) : r; };
  if (!x || typeof x !== 'object' || depth > 12) return x;
  if (Array.isArray(x)) return x.length && typeof x[0] === 'number' ? x : x.map((v) => hkOption(v, depth + 1));
  if (Object.getPrototypeOf(x) !== Object.prototype) return x; // dates, typed arrays, ECharts objects
  const out = {};
  Object.keys(x).forEach((k) => { out[k] = hkOption(x[k], depth + 1); });
  return out;
}

// ---- page text
const ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
let observer = null;

// Elements marked data-nohk keep their text as written (the language names in the switcher).
const kept = (node) => { const el = node.nodeType === Node.TEXT_NODE ? node.parentElement : node; return !!(el && el.closest('[data-nohk]')); };

function fixText(node) {
  if (kept(node)) return;
  const v = node.nodeValue;
  if (v && CJK.test(v)) {
    const c = hk(v);
    if (c !== v) node.nodeValue = c;
  }
}

function fixAttrs(el) {
  if (!el.getAttribute || kept(el)) return;
  ATTRS.forEach((a) => {
    const v = el.getAttribute && el.getAttribute(a);
    if (v && CJK.test(v)) {
      const c = hk(v);
      if (c !== v) el.setAttribute(a, c);
    }
  });
}

function fixTree(root) {
  if (root.nodeType === Node.TEXT_NODE) { fixText(root); return; }
  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_NODE) return;
  if (root.nodeType === Node.ELEMENT_NODE) fixAttrs(root);
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) fixText(n); else fixAttrs(n);
  }
}

/** Convert the page now and every change after it, until stopHk(). */
export function startHk() {
  if (!conv || observer) return;
  fixTree(document);
  observer = new MutationObserver((muts) => {
    muts.forEach((m) => {
      if (m.type === 'characterData') fixText(m.target);
      else if (m.type === 'attributes') fixAttrs(m.target);
      else m.addedNodes.forEach(fixTree);
    });
  });
  observer.observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
}

export function stopHk() {
  if (observer) { observer.disconnect(); observer = null; }
}
