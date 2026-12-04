import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { api, LANGS, useApp, useT } from './lib/app.jsx';
import { fmt } from './lib/format.js';
import { Loading, Page } from './lib/kit.jsx';

// Pages are discovered from ./pages/<Route>.jsx so a module can be added without touching the shell.
const files = import.meta.glob('./pages/*.jsx');
// After a redeploy an open tab may ask for a page chunk that no longer exists: reload once to pick up the new build.
const load = (loader) => () => loader().catch((err) => {
  if (!sessionStorage.getItem('berth-reloaded')) { sessionStorage.setItem('berth-reloaded', '1'); window.location.reload(); return new Promise(() => {}); }
  throw err;
});
const pages = Object.fromEntries(Object.entries(files).map(([path, loader]) => [path.match(/\/([A-Za-z]+)\.jsx$/)[1].toLowerCase(), lazy(load(loader))]));
if (typeof window !== 'undefined') window.addEventListener('load', () => setTimeout(() => sessionStorage.removeItem('berth-reloaded'), 5000));

const NAV = ['overview', 'funds', 'trustee', 'custody', 'connect', 'cash', 'settlement', 'research'];
const UTIL = ['data'];

const S = {
  en: {
    tag: 'Hong Kong funds, custody and settlement, from public data', overview: 'Overview', custody: 'Custody', connect: 'Stock Connect',
    funds: 'Funds and ETFs', trustee: 'Trustee oversight', cash: 'Client cash and rates', settlement: 'Settlement and lending', research: 'Model lab', data: 'Data sources',
    n_cash: 'Client cash', n_settlement: 'Settlement', n_trustee: 'Trustee', language: 'Language', close: 'Latest',
    on: 'HIBOR O/N', m1: 'HIBOR 1M', ab: 'Aggregate balance', sb: 'Southbound share',
    missingTitle: 'This page is not available', missingBody: 'Choose a section from the navigation above.',
    foot1: 'Built on public data from HKEX, the HKMA, the SFC, the Federal Reserve Bank of New York and fund managers\' filings, with early closing prices from Yahoo Finance.',
    foot2: 'Each page names its sources and dates; the Data page lists every dataset.',
  },
  zh: {
    tag: '香港基金、托管与结算公开数据分析', overview: '总览', custody: '托管市场', connect: '港股通', funds: '基金与 ETF', trustee: '受托监督', cash: '客户现金与利率',
    settlement: '结算与借券', research: '模型实验室', data: '数据源', language: '语言', close: '最新',
    on: '隔夜 HIBOR', m1: '1 个月 HIBOR', ab: '总结余', sb: '南向持股占比',
    missingTitle: '页面不存在', missingBody: '请从上方导航选择一个板块。',
    foot1: '基于港交所、金管局、证监会、纽约联储的公开数据和基金经理发布的文件；较早的收盘价来自 Yahoo Finance。',
    foot2: '每页注明数据来源和日期；数据源页列出全部数据集。',
  },
};

function MarketStrip() {
  const { lang } = useApp();
  const t = useT(S);
  const [m, setM] = useState(null);
  useEffect(() => {
    let alive = true;
    api('overview/strip', { lang }).then((d) => alive && setM(d)).catch(() => {});
    return () => { alive = false; };
  }, [lang]);
  if (!m) return <div className="strip" />;
  return (
    <div className="strip" aria-label="Market">
      <span className="q">{t('close')} <b className="num">{fmt.date(m.as_of, lang)}</b></span>
      <span className="q num">{t('on')} <b>{fmt.num(m.hibor_on, 2)}%</b></span>
      <span className="q num">{t('m1')} <b>{fmt.num(m.hibor_1m, 2)}%</b></span>
      <span className="q num">{t('ab')} <b>{fmt.hkd(m.aggregate_balance, lang, 1)}</b></span>
      {m.southbound_share != null && <span className="q num">{t('sb')} <b>{fmt.num(m.southbound_share, 2)}%</b></span>}
    </div>
  );
}

export default function App() {
  const { route, lang, ui, setLang } = useApp();
  const t = useT(S);
  const base = route.split('/')[0];
  const Current = pages[base];
  useEffect(() => {
    document.title = `Berth · ${t(NAV.concat(UTIL).includes(base) ? base : 'overview')}`;
  }, [base, t]);
  // On narrow screens the nav scrolls sideways: keep the current page in view and fade the edge that has more links.
  const navRef = useRef(null);
  const [edge, setEdge] = useState('');
  useEffect(() => {
    const el = navRef.current;
    if (!el) return undefined;
    const mark = () => {
      const more = el.scrollWidth - el.clientWidth;
      setEdge(more <= 2 ? '' : el.scrollLeft < 4 ? 'end' : el.scrollLeft >= more - 4 ? 'start' : 'both');
    };
    const cur = el.querySelector('[aria-current="page"]');
    if (cur && el.scrollWidth > el.clientWidth) el.scrollLeft = Math.max(0, cur.offsetLeft - el.clientWidth / 2 + cur.offsetWidth / 2);
    mark();
    el.addEventListener('scroll', mark, { passive: true });
    window.addEventListener('resize', mark);
    return () => { el.removeEventListener('scroll', mark); window.removeEventListener('resize', mark); };
  }, [base, lang]);

  return (
    <div className="shell">
      <div className="util">
        <div className="wrap">
          <MarketStrip />
          <div className="tools">
            <a href="#/data">{t('data')}</a>
            <div className="langs" role="group" aria-label={t('language')} data-nohk>
              {LANGS.map((l) => (
                <button key={l.id} type="button" lang={l.html} aria-pressed={ui === l.id} onClick={() => ui !== l.id && setLang(l.id)}>{l.label}</button>
              ))}
            </div>
          </div>
        </div>
      </div>
      <div className="masthead">
        <div className="wrap">
          <a className="brand" href="#/overview"><span className="mark">Berth</span><span className="by" lang="en">Zhenyuan Pan for Securities Services</span><span className="tag">{t('tag')}</span></a>
          <nav className="nav" aria-label="Primary" ref={navRef} data-fade={edge || undefined}>
            {NAV.map((id) => {
              const short = S[lang] && S[lang][`n_${id}`];
              return <a key={id} href={`#/${id}`} aria-current={base === id ? 'page' : undefined} title={t(id)}>{short || t(id)}</a>;
            })}
          </nav>
        </div>
      </div>
      <main>
        <Suspense fallback={<div className="wrap" style={{ padding: '48px var(--gutter)' }}><Loading /></div>}>
          {Current ? <Current /> : <Page title={t('missingTitle')} lede={t('missingBody')} />}
        </Suspense>
      </main>
      <footer className="foot"><div className="wrap"><span>{t('foot1')}</span><span>{t('foot2')}</span></div></footer>
    </div>
  );
}
