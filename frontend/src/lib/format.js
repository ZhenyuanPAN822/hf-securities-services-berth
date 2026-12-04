// Number and date formatting shared by every page. All functions return '—' for missing values.
const LOCALE = { zh: 'zh-CN', en: 'en-US', es: 'es-ES' };
const nf = (lang, opts) => new Intl.NumberFormat(LOCALE[lang] || 'en-US', opts);
const ok = (x) => x !== null && x !== undefined && Number.isFinite(Number(x));

export const fmt = {
  num: (x, d = 1, lang = 'en') => (ok(x) ? nf(lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(x) : '—'),
  int: (x, lang = 'en') => (ok(x) ? nf(lang, { maximumFractionDigits: 0 }).format(x) : '—'),
  pct: (x, d = 1, lang = 'en') => (ok(x) ? `${nf(lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(x)}%` : '—'),
  /** value already in percentage points, shown with explicit sign */
  ppt: (x, d = 2, lang = 'en') => (ok(x) ? `${x > 0 ? '+' : ''}${nf(lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(x)} pp` : '—'),
  bp: (x, d = 0, lang = 'en') => (ok(x) ? `${x > 0 ? '+' : ''}${nf(lang, { maximumFractionDigits: d }).format(x)} bp` : '—'),
  /** USD billions with adaptive unit: 1,234.5 -> $1.23tn ; 12.3 -> $12.3bn ; 0.42 -> $420mn */
  usd: (bn, lang = 'en', signed = false) => {
    if (!ok(bn)) return '—';
    const a = Math.abs(bn);
    const sign = bn < 0 ? '−' : signed && bn > 0 ? '+' : '';
    const f = (v, d) => nf(lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
    if (lang === 'zh') { // 1 bn = 10 亿; 1,000 bn = 1 万亿
      if (a >= 1000) return `${sign}${f(a / 1000, 2)} 万亿美元`;
      if (a >= 1) return `${sign}${f(a * 10, 0)} 亿美元`;
      if (a >= 0.1) return `${sign}${f(a * 10, 1)} 亿美元`;
      return `${sign}${f(a * 1e5, 0)} 万美元`;
    }
    if (lang === 'es') { // mm = miles de millones; bn = billones (10^12)
      if (a >= 1000) return `${sign}${f(a / 1000, 2)} billones USD`;
      if (a >= 1) return `${sign}${f(a, 1)} mm USD`;
      return `${sign}${f(a * 1000, 0)} M USD`;
    }
    if (a >= 1000) return `${sign}$${f(a / 1000, 2)}tn`;
    if (a >= 1) return `${sign}$${f(a, 1)}bn`;
    return `${sign}$${f(a * 1000, 0)}mn`;
  },
  signed: (x, d = 1, lang = 'en') => (ok(x) ? `${x > 0 ? '+' : x < 0 ? '−' : ''}${nf(lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(Math.abs(x))}` : '—'),
  /** 4 Dec 2026 ; zh: 2026 年 12 月 4 日 (the form the page text uses) */
  date: (iso, lang = 'en') => {
    if (!iso) return '—';
    const d = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
    if (Number.isNaN(d.getTime())) return String(iso);
    if (lang === 'zh') return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`;
    return new Intl.DateTimeFormat('en-GB', { year: 'numeric', month: 'short', day: 'numeric' }).format(d).replace('Sept', 'Sep');
  },
  quarter: (iso) => {
    if (!iso) return '—';
    const d = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
    return `${d.getFullYear()} Q${Math.floor(d.getMonth() / 3) + 1}`;
  },
  time: (iso, lang = 'en') => {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    if (lang === 'zh') return `${d.getMonth() + 1} 月 ${d.getDate()} 日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
    return `${new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' }).format(d).replace('Sept', 'Sep')}, ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  },
  sign: (x) => (ok(x) ? (x > 0 ? 'pos' : x < 0 ? 'neg' : '') : ''),
  /** Hong Kong dollars given in HK$ (not millions): 6.17e12 -> HK$6.17tn ; zh: 6.17 万亿港元 */
  hkd: (x, lang = 'en', d = null, signed = false) => {
    if (!ok(x)) return '—';
    const a = Math.abs(x);
    const sign = x < 0 ? '−' : signed && x > 0 ? '+' : '';
    const f = (v, dd) => nf(lang, { minimumFractionDigits: dd, maximumFractionDigits: dd }).format(v);
    if (lang === 'zh') {
      if (a >= 1e12) return `${sign}${f(a / 1e12, d ?? 2)} 万亿港元`;
      if (a >= 1e8) return `${sign}${f(a / 1e8, d ?? (a >= 1e10 ? 0 : 1))} 亿港元`;
      if (a >= 1e4) return `${sign}${f(a / 1e4, d ?? 0)} 万港元`;
      return `${sign}${f(a, 0)} 港元`;
    }
    if (a >= 1e12) return `${sign}HK$${f(a / 1e12, d ?? 2)}tn`;
    if (a >= 1e9) return `${sign}HK$${f(a / 1e9, d ?? (a >= 1e11 ? 0 : 1))}bn`;
    if (a >= 1e5) return `${sign}HK$${f(a / 1e6, d ?? 1)}m`;  // HK$0.7m, not HK$703,262.0
    return `${sign}HK$${f(a, 0)}`;
  },
};
export const isNum = ok;
