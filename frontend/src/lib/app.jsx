import { createContext, Fragment, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { loadHk, startHk, stopHk } from './hk.js';

const Ctx = createContext(null);
/** Interface languages. 粵語 shows the Chinese text in Hong Kong Traditional characters (see hk.js). */
export const LANGS = [
  { id: 'en', label: 'English', html: 'en' },
  { id: 'yue', label: '粵語', html: 'zh-HK' },
  { id: 'zh', label: '简体中文', html: 'zh-CN' },
];
const ALIAS = { en: 'en', yue: 'yue', 'zh-hk': 'yue', 'zh-hant': 'yue', 'zh-tw': 'yue', hk: 'yue', zh: 'zh', 'zh-cn': 'zh', 'zh-hans': 'zh' };

/** The interface language: ?lang= in the address, then the last choice on this browser, then English. */
export function initialUi() {
  const asked = ALIAS[(new URLSearchParams(window.location.search).get('lang') || '').toLowerCase()];
  if (asked) return asked;
  return ALIAS[localStorage.getItem('berth.lang') || ''] || 'en';
}

function readHash() {
  const raw = window.location.hash.replace(/^#\/?/, '');
  const [path, query] = raw.split('?');
  return { route: path || 'overview', query: Object.fromEntries(new URLSearchParams(query || '')) };
}

export async function api(path, params = {}, options = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') qs.set(k, typeof v === 'object' ? JSON.stringify(v) : v);
  });
  // relative to the page, so the API is found under whatever path the site is served from
  const url = `${import.meta.env.BASE_URL}api/${path.replace(/^\//, '')}${qs.toString() ? `?${qs}` : ''}`;
  const res = await fetch(url, options);
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) {
    const detail = body && (Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join('; ') : body.detail);
    const err = new Error(detail || (body && body.error) || `HTTP ${res.status}`);
    err.status = res.status;
    err.kind = body && body.error;
    throw err;
  }
  return body;
}

export function AppProvider({ children }) {
  // ui is the interface language; lang is the language of the content, which 粵語 shares with 简体中文
  const [ui, setUi] = useState(initialUi);
  const lang = ui === 'en' ? 'en' : 'zh';
  const [loc, setLoc] = useState(readHash);
  useEffect(() => {
    const on = () => setLoc(readHash());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  useLayoutEffect(() => {
    document.documentElement.lang = (LANGS.find((l) => l.id === ui) || LANGS[0]).html;
    if (ui === 'yue') startHk(); else stopHk();
  }, [ui]);
  const setLang = useCallback(async (l) => {
    if (l === 'yue') await loadHk();
    localStorage.setItem('berth.lang', l);
    setUi(l);
  }, []);
  const go = useCallback((route, query) => {
    const qs = query ? `?${new URLSearchParams(query)}` : '';
    window.location.hash = `/${route}${qs}`;
    window.scrollTo({ top: 0 });
  }, []);
  const value = useMemo(() => ({ lang, ui, setLang, route: loc.route, query: loc.query, go }), [lang, ui, setLang, loc, go]);
  // a new interface language renders the pages afresh, so no converted text is left behind
  return <Ctx.Provider value={value}><Fragment key={ui}>{children}</Fragment></Ctx.Provider>;
}

export const useApp = () => useContext(Ctx);

/** Pick strings for the current language from { en: {...}, zh: {...} }; a yue entry, where there is one, wins for 粵語. */
export function useT(dict) {
  const { lang, ui } = useApp();
  return useCallback((key, vars) => {
    let s = (dict[ui] && dict[ui][key]) ?? (dict[lang] && dict[lang][key]) ?? (dict.en && dict.en[key]) ?? key;
    if (vars) Object.entries(vars).forEach(([k, v]) => { s = s.replaceAll(`{${k}}`, v); });
    return s;
  }, [dict, lang, ui]);
}

/**
 * Load an analysis endpoint. Adds lang automatically.
 *   const q = useApi('custody/summary', { date }, { auto: true });
 * q.data / q.meta are the envelope's parts; q.run(extraParams) triggers a manual run and marks q.replay
 * so the page can show the calculation steps before revealing results.
 */
export function useApi(path, params = {}, { auto = true, keep = true } = {}) {
  const { lang } = useApp();
  const [state, setState] = useState({ data: null, meta: null, loading: false, error: null, replay: 0 });
  const seq = useRef(0);
  const key = JSON.stringify(params);
  const load = useCallback(async (extra = {}, manual = false) => {
    const id = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null, data: keep ? s.data : null }));
    try {
      const body = await api(path, { ...params, ...extra, lang });
      if (id !== seq.current) return null;
      setState((s) => ({ data: body.data ?? body, meta: body.meta ?? null, loading: false, error: null, replay: manual ? s.replay + 1 : s.replay }));
      return body;
    } catch (e) {
      if (id !== seq.current) return null;
      setState((s) => ({ ...s, loading: false, error: e }));
      return null;
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, key, lang]);
  useEffect(() => { if (auto) load(); }, [auto, load]);
  return { ...state, run: (extra) => load(extra, true), reload: () => load() };
}
