import { useEffect, useMemo, useRef, useState } from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';
import { Check, Play, RotateCw } from 'lucide-react';
import { useApi, useApp, useT } from './app.jsx';
import { fmt, isNum } from './format.js';
import { ModelStrip } from './models.jsx';
import { ComparisonRows } from './outcome.jsx';

export { ModelStrip, ModelInventory, ModelTile, ModelDetail } from './models.jsx';

export { Chart, palette, tone, timeAxis, valueAxis, axisTooltip, lineSeries, barSeries, bandSeries, zeroLine, markX, diverging } from './chart.jsx';
export { useApp, useT, useApi, api } from './app.jsx';
export { fmt, isNum } from './format.js';
export { ComparisonRows, kindLabel, outcomeLabel, primaryComparison } from './outcome.jsx';

const UI = {
  en: {
    asOf: 'Data as of', entity: 'Entity', run: 'Run analysis', rerun: 'Run again', running: 'Running…', skip: 'Show results',
    journey: 'How this was calculated', journeyLive: 'Calculating', steps: 'steps', step: 'step', showSteps: 'show the steps', hideSteps: 'hide the steps',
    results: 'Results', models: 'Model comparison', methods: 'Methods and formulas', sources: 'Data sources',
    loading: 'Loading data…', error: 'This analysis could not be completed', retry: 'Try again',
    sourceUnavailable: 'A data provider did not respond. Previously retrieved data is used where it exists.',
    provider: 'Provider', dataset: 'Dataset', latest: 'Latest observation', retrieved: 'Retrieved', cadence: 'Cadence',
    baseline: 'Baseline', challenger: 'Challenger', result: 'Result', sample: 'Sample', metric: 'Metric',
    improved: 'Beats the baseline', inconclusive: 'Too close to call', not_improved: 'Does not beat the baseline', not_run: 'Not run yet', errorBadge: 'Failed',
    lower: 'lower is better', higher: 'higher is better', inputError: 'This input could not be used:', prevShown: 'The result below is still the one for the previous input.',
    b_model_based: 'Model-based comparison', b_measurement: 'Measurement', evidence: 'Evidence', ev_oos_panel: 'out-of-sample forecasts over many periods', ev_oos_event: 'historical episodes predicted from earlier data',
    ev_replication: 'rebuilding a published figure or coefficient', r_improved: 'Reproduced', r_not_improved: 'Not reproduced', r_inconclusive: 'Partly reproduced', ev_model_based: 'policies compared inside the simulation model', ev_measurement: 'a measurement, not a forecast test',
    improvement: 'change vs baseline', basedOn: 'Method from', where: 'where', stale: 'stale copy', symbol: 'Symbol',
    kind_data: 'Data', kind_clean: 'Preparation', kind_estimate: 'Estimation', kind_simulate: 'Simulation', kind_compute: 'Calculation', kind_validate: 'Validation', kind_rule: 'Rule',
    tier_baseline: 'Core method', tier_reference: 'Reference method', tier_enhanced: 'Extension',
    noData: 'No data for this selection', notes: 'Notes', alsoUsed: 'Stored history and documents this page uses', keptDays: '{n} days stored', docKind: 'Document',
    findings: 'Findings', findingsHint: 'Select a finding to see the calculation behind it.', details: 'Details', f_rule: 'Rule calculation',
    c19: 'C00019 is one CCASS participant account. It holds shares for custody, sub-custody, wealth and retail clients together, so its figures are not a custodian\'s custody book or its assets under custody.',
  },
  zh: {
    asOf: '数据截至', entity: '分析主体', run: '运行分析', rerun: '重新运行', running: '计算中…', skip: '直接看结果',
    journey: '计算过程', journeyLive: '正在计算', steps: '步', step: '步', showSteps: '展开各步骤', hideSteps: '收起',
    results: '结果', models: '模型比较', methods: '方法与公式', sources: '数据来源',
    loading: '正在读取数据…', error: '本次分析未能完成', retry: '重试',
    sourceUnavailable: '部分数据来源暂时没有响应；将继续使用已有的历史数据。',
    provider: '提供方', dataset: '数据集', latest: '最新观测', retrieved: '取得时间', cadence: '更新频率',
    baseline: '基准模型', challenger: '挑战模型', result: '结论', sample: '样本', metric: '指标',
    improved: '胜过基准', inconclusive: '难分高下', not_improved: '未胜过基准', not_run: '尚未运行', errorBadge: '运行失败',
    lower: '越低越好', higher: '越高越好', inputError: '这项输入无法使用：', prevShown: '下面仍是上一次输入的结果。',
    b_model_based: '模型内比较', b_measurement: '度量结果', evidence: '证据类型', ev_oos_panel: '多期样本外预测', ev_oos_event: '用事件之前的数据预测历史事件',
    ev_replication: '复算已公布的数字或系数', r_improved: '已复现', r_not_improved: '未复现', r_inconclusive: '部分复现', ev_model_based: '模拟模型内部的策略比较', ev_measurement: '度量，不是预测检验',
    improvement: '相对基准', basedOn: '方法出处', where: '其中', stale: '旧数据', symbol: '符号',
    kind_data: '读取数据', kind_clean: '数据整理', kind_estimate: '模型估计', kind_simulate: '情景模拟', kind_compute: '计算', kind_validate: '检验', kind_rule: '规则',
    tier_baseline: '基础方法', tier_reference: '参照方法', tier_enhanced: '扩展方法', notes: '说明', alsoUsed: '本页用到的存档数据和文件', keptDays: '已存 {n} 天', docKind: '文件',
    findings: '研究结果', findingsHint: '点击任一条结论，查看背后的计算。', details: '详情', f_rule: '规则计算',
    c19: 'C00019 是 CCASS 的一个参与者账户，其中包括托管、次托管、财富管理和零售客户的持股，因此其数字并不等于任何一家托管行的托管账簿或托管资产规模。',
    noData: '当前选择没有数据',
  },
};
export const useUI = () => useT(UI);

// ---------- page frame ----------
const MODEL_PAGES = ['funds', 'trustee', 'custody', 'connect', 'cash', 'settlement'];
export function Page({ crumb, title, lede, meta, children, asOf, models, notes = true }) {
  const { lang, route } = useApp();
  const module = route.split('/')[0];
  const t = useUI();
  const date = asOf || (meta && meta.as_of);
  return (
    <>
      <header className="page-head">
        <div className="wrap">
          <div>
            {crumb && <div className="crumb">{crumb}</div>}
            <h1>{title}</h1>
            {lede && <p className="lede">{lede}</p>}
          </div>
          <div className="asof">
            {date && <div>{t('asOf')} <b className="num">{fmt.date(date, lang)}</b></div>}
          </div>
        </div>
      </header>
      <div className="page-body"><div className="wrap">{MODEL_PAGES.includes(module) && <Findings module={module} />}{models !== false && MODEL_PAGES.includes(module) && <ModelStrip module={module} />}{children}
        {notes && meta && (meta.notes || []).length > 0 && (
          <section className="section page-notes"><div className="section-head"><h2>{t('notes')}</h2></div>
            {meta.notes.map((n, i) => <p key={i} className="muted" style={{ fontSize: 13.5, maxWidth: 860 }}>{n}</p>)}</section>)}
      </div></div>
    </>
  );
}

/** Switch the page's tab if needed, then scroll to the element with this id and mark it briefly. */
export function goTo(go) {
  if (!go || !go.id) return;
  window.dispatchEvent(new CustomEvent('berth:tab', { detail: go.tab || 'results' }));
  let n = 0;
  const attempt = () => {
    const el = document.getElementById(go.id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
      setTimeout(() => el.classList.remove('flash'), 1800);
      return;
    }
    if (++n < 60) setTimeout(attempt, 100);   // the section may still be loading
  };
  setTimeout(attempt, 40);
}

/** What the page found: a few lines with their verdicts, each linked to the calculation below. */
export function Findings({ module }) {
  const t = useUI();
  const q = useApi('findings', { page: module });
  const tag = (g) => {
    if (g.kind === 'test') return [g.outcome, t(g.outcome)];
    if (g.kind === 'replication') return [g.outcome, t(`r_${g.outcome}`)];
    if (g.kind === 'rule') return ['neutral', t('f_rule')];
    return ['neutral', t('b_measurement')];
  };
  if (q.error || (q.data && !(q.data.items || []).length)) return null;
  return (
    <section className="fd" aria-labelledby="fd-title" aria-busy={!q.data}>
      <div className="fd-head"><h2 id="fd-title">{t('findings')}</h2>{q.data && <span>{t('findingsHint')}</span>}</div>
      {!q.data ? (
        <div className="fd-list">{[0, 1].map((i) => <div key={i} className="fd-skel"><div className="skeleton" style={{ width: '80%' }} /><div className="skeleton" style={{ width: '95%' }} /></div>)}</div>
      ) : (
        <>
          <ol className="fd-list">
            {q.data.items.map((f, i) => {
              const [cls, label] = tag(f.tag || {});
              return (
                <li key={i}>
                  <button type="button" className="fd-item" onClick={() => goTo(f.go)} disabled={!f.go}>
                    <span className="fd-top"><span className={`badge ${cls}`}>{label}</span>{f.go && <span className="fd-go" aria-hidden="true">{t('details')} →</span>}</span>
                    <span className="fd-t">{f.title}</span>
                    {f.text && <span className="fd-x">{f.text}</span>}
                  </button>
                </li>
              );
            })}
          </ol>
          {q.data.note && <p className="fd-note">{q.data.note}</p>}
        </>
      )}
    </section>
  );
}

export function Section({ title, aside, intro, children, id }) {
  return (
    <section className="section" id={id}>
      {title && <div className="section-head"><h2>{title}</h2>{aside && <span className="aside">{aside}</span>}</div>}
      {intro && <p className="section-intro">{intro}</p>}
      {children}
    </section>
  );
}

export const Grid = ({ cols = 'c2', children, style }) => <div className={`grid ${cols}`} style={style}>{children}</div>;
const ABBREV = /(?:\b(?:Co|Inc|Corp|Ltd|vs|No|approx|U\.S|N\.A|S\.A)|\b[A-Z])$/;
/** Split a headline into sentences without breaking on decimals or company abbreviations. */
function sentences(text) {
  const out = []; let start = 0;
  const re = /[。！？]|[.!?](?=\s+["“(¿¡]?[A-Z0-9ÁÉÍÓÚÑ$+−-])/g;
  let m;
  while ((m = re.exec(text)) !== null) {
    const end = m.index + 1;
    if (m[0] === '.' && ABBREV.test(text.slice(start, m.index))) continue;
    out.push(text.slice(start, end).trim()); start = end;
  }
  const rest = text.slice(start).trim();
  if (rest) out.push(rest);
  return out;
}
/** Headline: the first two sentences are set large; anything further follows as body text. */
export function Statement({ children }) {
  if (typeof children !== 'string') return <p className="statement">{children}</p>;
  const s = sentences(children);
  if (s.length <= 2) return <p className="statement">{children}</p>;
  const zh = /[。]/.test(children);
  return (<><p className="statement">{s.slice(0, 2).join(zh ? '' : ' ')}</p><p className="statement-more">{s.slice(2).join(zh ? '' : ' ')}</p></>);
}

export function KPIs({ items }) {
  const list = items.filter(Boolean);
  // more than six figures are laid out in two even rows instead of leaving one orphan
  const cols = list.length > 6 ? Math.ceil(list.length / 2) : list.length;
  return (
    <div className="kpis" style={{ '--kpi-cols': cols }}>
      {list.map((k, i) => {
        // "4.09 万亿美元" or "3,4 mm USD": set the unit smaller than the figure
        const m = typeof k.value === 'string' ? k.value.match(/^([+−-]?[\d.,]+)\s+(\D.*)$/) : null;
        return (
        <div className="kpi" key={k.key || i}>
          <div className="label">{k.label}</div>
          <div className="value">{m ? m[1] : k.value}{(m || k.unit) && <small>{m ? m[2] : k.unit}</small>}</div>
          {k.sub && <div className={`sub ${k.tone || ''}`}>{k.sub}</div>}
        </div>
        );
      })}
    </div>
  );
}

export function Panel({ title, unit, note, children, variant = '', actions }) {
  return (
    <div className={`panel ${variant}`}>
      {(title || unit || actions) && <header><h3>{title}</h3><span className="unit">{actions || unit}</span></header>}
      <div className="body">{children}</div>
      {note && <div className="note">{note}</div>}
    </div>
  );
}

export const Callout = ({ kind = '', children }) => <div className={`callout ${kind}`}>{children}</div>;
/** The one-line definition of account C00019, shown wherever its figures appear. */
export function C19Note({ style }) {
  const t = useUI();
  return <div style={style}><Callout kind="note">{t('c19')}</Callout></div>;
}

// ---------- controls ----------
export function Controls({ children }) { return <div className="controls">{children}</div>; }
export function Field({ label, hint, children, width }) {
  return <div className="field" style={width ? { minWidth: width, flex: `0 1 ${width}px` } : undefined}><span className="flabel">{label}</span>{children}{hint && <span className="hint">{hint}</span>}</div>;
}
export function SelectField({ label, value, onChange, options, hint, width }) {
  return (
    <Field label={label} hint={hint} width={width}>
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </Field>
  );
}
export function SliderField({ label, value, onChange, min, max, step = 1, format = (v) => v, hint, width = 200 }) {
  return (
    <Field label={label} hint={hint} width={width}>
      <div className="range-row">
        <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} aria-label={label} />
        <output>{format(value)}</output>
      </div>
    </Field>
  );
}
export function NumberField({ label, value, onChange, min, max, step = 1, hint, width = 130, suffix }) {
  return (
    <Field label={label + (suffix ? ` (${suffix})` : '')} hint={hint} width={width}>
      <input type="number" value={value} min={min} max={max} step={step} onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))} aria-label={label} />
    </Field>
  );
}
export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => <button type="button" key={o.value} aria-pressed={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>)}
    </div>
  );
}
export function Chips({ value, onChange, options, multi = false }) {
  const on = (v) => (multi ? value.includes(v) : value === v);
  const click = (v) => { if (!multi) return onChange(v); onChange(on(v) ? value.filter((x) => x !== v) : [...value, v]); };
  return <div className="chips">{options.map((o) => <button type="button" className="chip" key={o.value} aria-pressed={on(o.value)} onClick={() => click(o.value)} title={o.title}>{o.label}</button>)}</div>;
}
export function RunButton({ onClick, loading, ran, label }) {
  const t = useUI();
  return (
    <button type="button" className="btn" onClick={onClick} disabled={loading}>
      {loading ? <span className="spinner" /> : ran ? <RotateCw size={16} /> : <Play size={16} />}
      {loading ? t('running') : label || (ran ? t('rerun') : t('run'))}
    </button>
  );
}
export function Tabs({ value, onChange, tabs }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((tb) => <button type="button" role="tab" key={tb.id} aria-selected={value === tb.id} onClick={() => onChange(tb.id)}>{tb.label}</button>)}
    </div>
  );
}
/** Standard four tabs for a module page. Pass render functions keyed by tab id. */
export function ModuleTabs({ render, extra = [], initial = 'results' }) {
  const t = useUI();
  const [tab, setTab] = useState(initial);
  const has = useRef(render);
  has.current = render;
  useEffect(() => {
    const on = (e) => { if (e.detail && has.current[e.detail]) setTab(e.detail); };
    window.addEventListener('berth:tab', on);
    return () => window.removeEventListener('berth:tab', on);
  }, []);
  const tabs = [{ id: 'results', label: t('results') }, ...extra, { id: 'models', label: t('models') }, { id: 'methods', label: t('methods') }, { id: 'sources', label: t('sources') }]
    .filter((x) => render[x.id]);
  const cur = render[tab] ? tab : tabs[0].id;
  return (<><Tabs value={cur} onChange={setTab} tabs={tabs} /><div role="tabpanel">{render[cur]()}</div></>);
}

// ---------- calculation journey ----------
/** Replays the backend trace step by step. `replayKey` changes -> replay; otherwise shows all steps as done. */
export function Journey({ trace = [], elapsedMs, replayKey = 0, live = false, onDone, compact = false }) {
  const t = useUI();
  const [pos, setPos] = useState(trace.length);
  useEffect(() => {
    if (!replayKey || !trace.length) { setPos(trace.length); return undefined; }
    setPos(0);
    const per = Math.min(900, Math.max(380, 4200 / trace.length));
    let i = 0;
    const id = setInterval(() => { i += 1; setPos(i); if (i >= trace.length) { clearInterval(id); onDone && onDone(); } }, per);
    return () => clearInterval(id);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [replayKey, trace.length]);
  const [open, setOpen] = useState(!compact);
  useEffect(() => { if (replayKey) setOpen(true); }, [replayKey]);
  if (!trace.length && !live) return null;
  const playing = pos < trace.length;
  const showList = open || playing;
  return (
    <div className="journey">
      <div className="journey-head" role="button" tabIndex={0} aria-expanded={showList} style={{ cursor: 'pointer' }}
        onClick={(e) => { if (!e.target.closest('button')) setOpen((v) => !v); }} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen((v) => !v); } }}>
        <h3>{live || playing ? t('journeyLive') : t('journey')} <span className="journey-toggle">{showList ? t('hideSteps') : t('showSteps')}</span></h3>
        <span className="muted num" style={{ fontSize: 13 }}>
          {playing ? <button type="button" className="btn ghost small" onClick={() => { setPos(trace.length); onDone && onDone(); }}>{t('skip')}</button>
            : <>{trace.length} {trace.length === 1 ? t('step') : t('steps')}</>}
        </span>
      </div>
      <div className="journey-bar"><i style={{ width: `${trace.length ? (pos / trace.length) * 100 : live ? 30 : 0}%` }} /></div>
      {!showList && trace.length > 0 && (
        <p className="journey-line">{trace.map((s, i) => <span key={i}>{s.title}</span>)}</p>
      )}
      {showList && (
        <ol>
          {trace.map((s, i) => (
            <li key={i} className={i < pos ? 'done' : i === pos ? 'on' : ''}>
              <span className="dot">{i < pos ? <Check size={13} /> : i + 1}</span>
              <div>
                <div className="jt">{s.title} <span className="kind">· {t(`kind_${s.kind}`)}</span></div>
                {s.detail && <div className="jd">{s.detail}</div>}
                {i < pos && s.facts && Object.keys(s.facts).length > 0 && (
                  <div className="facts">{Object.entries(s.facts).map(([k, v]) => <span key={k}>{k} <b>{String(v)}</b></span>)}</div>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

// ---------- formulas and methods ----------
export function Formula({ tex, block = true }) {
  const html = useMemo(() => {
    try { return katex.renderToString(tex, { displayMode: block, throwOnError: false, strict: 'ignore' }); } catch { return tex; }
  }, [tex, block]);
  if (!block) return <span dangerouslySetInnerHTML={{ __html: html }} />;
  return <div className="formula" dangerouslySetInnerHTML={{ __html: html }} />;
}
/**
 * One method entry. tier: 'baseline' | 'reference' | 'enhanced'.
 * formulas: [tex], symbols: [[tex, description]], reference: string or {text, url}.
 */
export function Method({ title, tier, children, formulas = [], symbols = [], reference }) {
  const t = useUI();
  return (
    <div className="method">
      <div>
        {tier && <span className="tier">{t(`tier_${tier}`)}</span>}
        <h4>{title}</h4>
        {children}
        {reference && <p className="ref">{t('basedOn')}: {reference.url ? <a href={reference.url} target="_blank" rel="noreferrer">{reference.text}</a> : (reference.text || reference)}</p>}
      </div>
      <div>
        {formulas.map((f, i) => <Formula key={i} tex={f} />)}
        {symbols.length > 0 && (
          <dl className="symbols">
            {symbols.map(([s, d], i) => [<dt key={`s${i}`}><Formula tex={s} block={false} /></dt>, <dd key={`d${i}`}>{d}</dd>])}
          </dl>
        )}
      </div>
    </div>
  );
}

// ---------- sources ----------
/** Chinese labels for source metadata, which the service records in English. */
const SRC_ZH = {
  'Federal Reserve Bank of New York': '纽约联储', HKEX: '港交所', 'HKEX (HKEXnews)': '港交所（披露易）', 'HKEX; CLS Group': '港交所；CLS',
  "HKEXnews (daily announcements by the fund's manager)": '披露易（基金经理每日公告）',
  'HKEXnews (monthly returns, Product Key Facts Statements); HKEX daily quotations': '披露易（月报表、产品资料概要）；港交所每日报价',
  HKMA: '金管局', 'Hong Kong Monetary Authority': '金管局', 'Securities and Futures Commission': '证监会',
  'HSBC Asset Management (Hong Kong), fund documents API': '基金经理的基金文件接口',
  'HKEX daily quotations; Yahoo Finance before they were collected': '港交所每日报价；开始保存之前采用 Yahoo Finance', 'Model lab': '模型实验室', Models: '模型',
  daily: '每日', 'archive (used before April 2018)': '存档（2018 年 4 月前使用）', weekly: '每周', monthly: '每月', quarterly: '每季', 'one-off': '一次性', 'weekly and month end (tracked stocks); on request': '每周和月末（跟踪股票）；其他按需',
  '% p.a.': '年利率 %', '% p.a.; HK$ million': '年利率 %；百万港元', 'HK$ million': '百万港元', 'HK$; units': '港元；单位', HKT: '香港时间',
  'count; US$ million; HK$ million; RMB million': '数量；百万美元；百万港元；百万人民币', 'shares; % of issued': '股数；占已发行股份 %', 'shares; HK$': '股数；港元', various: '多种',
  '30 largest Hong Kong-domiciled ETFs: units in issue, closing price, trustee': '30 只最大的香港注册 ETF：已发行单位、收盘价、受托人',
  'ABF Hong Kong Bond Index Fund (2819): full holdings': 'ABF 香港创富债券指数基金（2819）：全部持仓',
  'Aggregated reportable short positions of specified shares (weekly)': '指明股份淡仓申报汇总（每周）',
  'CCASS participant shareholding': 'CCASS 参与者持股', 'CCASS statistics (monthly)': 'CCASS 统计（月度）',
  'Composite interest rate (Monthly Statistical Bulletin table 6.5)': '综合利率（《金融数据月报》表 6.5）',
  'Customer deposits by currency (all authorized institutions)': '按币种划分的客户存款（全部认可机构）',
  'Daily figures of interbank liquidity (HIBOR, aggregate balance, base rate)': '每日银行同业流动资金（HIBOR、总结余、基本利率）',
  'Effective federal funds rate (EFFR), 2014-2018': '联邦基金有效利率（EFFR），2014–2018',
  'Fund statistics, Tables D1-D7 (authorised funds, NAV, flows, ETFs, MRF, ETF Connect)': '基金统计表 D1–D7（认可基金、资产净值、资金流向、ETF、基金互认、ETF 通）',
  'HIBOR fixings, monthly averages (Monthly Statistical Bulletin table 6.3.2)': 'HIBOR 定盘月均（《金融数据月报》表 6.3.2）',
  'Secured Overnight Financing Rate (SOFR)': '有担保隔夜融资利率（SOFR）',
  'Stock Connect Southbound shareholding (all eligible securities)': '港股通南向持股（全部合资格证券）',
  'T+1 Information Paper, Appendices E and F; CLS settlement timeline': 'T+1 资料文件附录 E、F；CLS 交收时间表',
  'Tracker Fund of Hong Kong: NAV per unit, units outstanding, fund size': '盈富基金：每单位资产净值、流通单位、基金规模',
};
export const srcLabel = (s, lang) => (lang === 'zh' && s && SRC_ZH[s]) || s;

export function Sources({ sources = [] }) {
  const t = useUI();
  const { lang, route } = useApp();
  const module = route.split('/')[0];
  const extra = useApi('sources', { module });
  const seen = new Set(sources.map((s) => s.dataset));
  const more = extra.data ? [
    ...(extra.data.kept || []).map((k) => ({ ...k, as_of: k.last, kind: t('keptDays', { n: fmt.int(k.days, lang) }) })),
    ...(extra.data.documents || []).map((d) => ({ ...d, kind: t('docKind') })),
  ].filter((x) => !seen.has(x.dataset)) : [];
  if (!sources.length && !more.length) return <div className="state">{t('noData')}</div>;
  return (
    <>
    <div className="sources">
      <div className="source-row muted" style={{ fontSize: 13 }}><span>{t('dataset')}</span><span>{t('latest')}</span><span>{t('retrieved')}</span><span>{t('cadence')}</span></div>
      {sources.map((s, i) => (
        <div className="source-row" key={i}>
          <span><div>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{srcLabel(s.dataset, lang)}</a> : srcLabel(s.dataset, lang)}</div><div className="prov">{srcLabel(s.provider, lang)}{s.unit ? ` · ${srcLabel(s.unit, lang)}` : ''}</div></span>
          <span className="when num"><b>{s.as_of ? (String(s.as_of).length > 10 ? s.as_of : fmt.date(s.as_of, lang)) : '—'}</b></span>
          <span className="num">{fmt.time(s.retrieved_at, lang)}{s.status === 'stale' && <span className="badge inconclusive" style={{ marginLeft: 8 }}>{t('stale')}</span>}</span>
          <span className="muted">{srcLabel(s.cadence, lang) || '—'}</span>
        </div>
      ))}
    </div>
    {more.length > 0 && (
      <div className="sources" style={{ marginTop: 22 }}>
        <div className="source-row muted" style={{ fontSize: 13 }}><span>{t('alsoUsed')}</span><span>{t('latest')}</span><span /><span /></div>
        {more.map((s, i) => (
          <div className="source-row" key={`m${i}`}>
            <span><div>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.dataset}</a> : s.dataset}</div><div className="prov">{s.provider}</div></span>
            <span className="when num"><b>{s.as_of ? (String(s.as_of).length > 10 ? s.as_of : fmt.date(s.as_of, lang)) : '—'}</b></span>
            <span />
            <span className="muted">{s.kind}</span>
          </div>
        ))}
      </div>
    )}
    </>
  );
}

// ---------- model comparison ----------
/** Renders one experiment record from the model lab (see backend/core/experiments.py). */
export function Experiment({ exp, children }) {
  const t = useUI();
  const { lang } = useApp();
  if (!exp) return null;
  const rows = exp.status === 'ok' && exp.comparisons && exp.comparisons.length ? exp.comparisons : null;
  const status = exp.status === 'ok' ? exp.verdict : exp.status === 'not_run' ? 'not_run' : 'error';
  const badge = status === 'error' ? ['not_improved', t('errorBadge')] : status === 'not_run' ? ['neutral', t('not_run')] : status === 'not_a_test' ? ['neutral', t(`b_${exp.evidence}`)] : exp.evidence === 'replication' ? [status, t(`r_${status}`)] : [status, t(status)];
  const val = (side) => (side && isNum(side.value) ? `${fmt.num(side.value, side.digits ?? 3)}${exp.metric && exp.metric.unit ? ` ${exp.metric.unit}` : ''}` : '—');
  return (
    <div className="exp" id={exp.id ? `exp-${String(exp.id).replace(/\./g, '-')}` : undefined}>
      <div className="exp-top">
        <div><h4>{exp.title}</h4>{exp.question && <p className="q">{exp.question}</p>}</div>
        <span className={`badge ${badge[0]}`}>{badge[1]}</span>
      </div>
      {exp.status === 'ok' && (
        <>
          {rows ? (
            <>
              {exp.metric && exp.metric.name && <p className="cmp-metric">{t('metric')}{lang === 'zh' ? '：' : ': '}{exp.metric.name}{rows[0] && typeof rows[0].lower_is_better === 'boolean' ? ` (${rows[0].lower_is_better ? t('lower') : t('higher')})` : ''}</p>}
              <ComparisonRows comparisons={rows} lang={lang} />
            </>
          ) : status === 'not_a_test' ? (
            <div className="exp-grid">
              {[exp.baseline, exp.challenger].filter(Boolean).map((side, i) => (
                <div className="exp-cell" key={i}><div className="nm">{side.name}</div><div className="val">{val(side)}</div></div>
              ))}
              {exp.metric && exp.metric.name && <div className="exp-cell"><div className="lab">{t('metric')}</div><div className="nm">{exp.metric.name}</div></div>}
            </div>
          ) : (
            <div className="exp-grid">
              <div className="exp-cell"><div className="lab">{t('baseline')}</div><div className="nm">{exp.baseline && exp.baseline.name}</div><div className="val">{val(exp.baseline)}</div></div>
              <div className="exp-cell"><div className="lab">{t('challenger')}</div><div className="nm">{exp.challenger && exp.challenger.name}</div><div className="val">{val(exp.challenger)}</div></div>
              <div className="exp-cell"><div className="lab">{t('metric')}</div><div className="nm">{exp.metric && exp.metric.name}</div>
                <div className="val">{isNum(exp.improvement_pct) ? `${fmt.signed(exp.improvement_pct, 1)}%` : '—'}</div><div className="lab">{t('improvement')}</div></div>
            </div>
          )}
          {children}
          {exp.finding && <p className="finding">{exp.finding}</p>}
          <p className="paper">{t('sample')}{lang === 'zh' ? '：' : ': '}{exp.sample}{exp.test && exp.test.text ? ` · ${exp.test.text}` : ''}</p>
          {exp.evidence && <p className="paper">{t('evidence')}{lang === 'zh' ? '：' : ': '}{t(`ev_${exp.evidence}`)}</p>}
        </>
      )}
      {exp.status === 'error' && <p className="finding muted">{exp.error}</p>}
      {exp.paper && <p className="paper">{t('basedOn')}{lang === 'zh' ? '：' : ': '}{exp.paper.url ? <a href={exp.paper.url} target="_blank" rel="noreferrer">{exp.paper.authors} ({exp.paper.year}), {exp.paper.title}, {exp.paper.venue}</a> : `${exp.paper.authors} (${exp.paper.year}), ${exp.paper.title}, ${exp.paper.venue}`}</p>}
    </div>
  );
}

// ---------- tables ----------
/** columns: [{key, label, num, render(row), width}] ; rowClass(row) optional. */
export function DataTable({ columns, rows, rowClass, maxHeight }) {
  const t = useUI();
  if (!rows || !rows.length) return <div className="state">{t('noData')}</div>;
  return (
    <div className="table-wrap" style={maxHeight ? { maxHeight, overflowY: 'auto' } : undefined}>
      <table className="data">
        <thead><tr>{columns.map((c) => <th key={c.key} className={c.num ? 'num' : ''} style={c.width ? { width: c.width } : undefined}>{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.key ?? i} className={rowClass ? rowClass(r) : ''}>
              {columns.map((c) => <td key={c.key} className={c.num ? 'num' : ''}>{c.render ? c.render(r) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------- states ----------
export function Loading({ lines = 4, label }) {
  const t = useUI();
  return (
    <div className="state" aria-busy="true">
      <p style={{ marginBottom: 16 }}>{label || t('loading')}</p>
      <div style={{ display: 'grid', gap: 10, maxWidth: 520, margin: '0 auto' }}>
        {Array.from({ length: lines }).map((_, i) => <div key={i} className="skeleton" style={{ width: `${100 - i * 14}%` }} />)}
      </div>
    </div>
  );
}
export function ErrorState({ error, onRetry }) {
  const t = useUI();
  return (
    <div className="state error" role="alert">
      <h3>{t('error')}</h3>
      <p>{error && error.kind === 'source_unavailable' ? t('sourceUnavailable') : ''}</p>
      <p className="muted" style={{ fontSize: 13, marginTop: 6 }}>{error && error.message}</p>
      {onRetry && <p style={{ marginTop: 14 }}><button type="button" className="btn ghost small" onClick={onRetry}>{t('retry')}</button></p>}
    </div>
  );
}
/** Wraps a query: shows loading / error states, otherwise renders children(data, meta). */
export function Query({ q, children, lines }) {
  const t = useUI();
  if (q.error && !q.data) return <ErrorState error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading lines={lines} />;
  // a rejected input or a run in progress leaves the previous result on screen, dimmed, with the reason above it
  return (
    <>
      {q.error && <div className="callout warn" role="alert" style={{ marginTop: 12 }}><b>{t('inputError')}</b> {q.error.message} {t('prevShown')}</div>}
      <div className={q.error || q.loading ? 'result-stale' : undefined}>{children(q.data, q.meta)}</div>
    </>
  );
}
