import { useEffect, useMemo, useState } from 'react';
import katex from 'katex';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { api, useApp, useT } from './app.jsx';
import { Chart, tone } from './chart.jsx';
import { fmt, isNum } from './format.js';
import { kindLabel, outcomeLabel, primaryComparison } from './outcome.jsx';

const T = {
  en: {
    strip: 'Models behind this page', all: 'All models', open: 'How the model works', close: 'Close',
    kind_estimation: 'Estimated model', kind_valuation: 'Valuation model', kind_simulation: 'Simulation', kind_optimisation: 'Optimisation',
    kind_forecast: 'Forecast model', kind_measurement: 'Measurement', kind_rule: 'Rule calculation', kind_what_if: 'Scenario model',
    tier_baseline: 'Core', tier_reference: 'Reference', tier_enhanced: 'Extension',
    spec: 'Specification', est: 'Estimation', coef: 'Estimates', fit: 'Fit and validation', diag: 'Diagnostics', source: 'Source', limits: 'What it does not capture',
    name: 'Parameter', value: 'Estimate', se: 'Std. error', t: 't', p: 'p-value', sample: 'Sample', method: 'Method', n: 'Observations',
    baseline: 'baseline', improved: 'Beats the baseline', inconclusive: 'Too close to call', not_improved: 'Does not beat the baseline', not_run: 'Not yet scored', b_model_based: 'Model-based comparison', b_measurement: 'Measurement', r_improved: 'Reproduced', r_not_improved: 'Not reproduced', r_inconclusive: 'Partly reproduced',
    scored: 'Scored out of sample', vs: 'against', where: 'where', failed: 'This model card could not be computed.', none: 'No model cards for this selection.',
  },
  zh: {
    strip: '本页背后的模型', all: '全部模型', open: '模型说明', close: '收起',
    kind_estimation: '估计模型', kind_valuation: '估值模型', kind_simulation: '模拟', kind_optimisation: '优化',
    kind_forecast: '预测模型', kind_measurement: '度量', kind_rule: '规则计算', kind_what_if: '情景模型',
    tier_baseline: '基础', tier_reference: '参照', tier_enhanced: '扩展',
    spec: '模型设定', est: '估计', coef: '估计结果', fit: '拟合与检验', diag: '诊断', source: '出处', limits: '模型未涵盖的部分',
    name: '参数', value: '估计值', se: '标准误', t: 't 值', p: 'p 值', sample: '样本', method: '方法', n: '观测数',
    baseline: '基准', improved: '胜过基准', inconclusive: '难分高下', not_improved: '未胜过基准', not_run: '尚未打分', b_model_based: '模型内比较', b_measurement: '度量', r_improved: '已复现', r_not_improved: '未复现', r_inconclusive: '部分复现',
    scored: '样本外检验', vs: '对比', where: '其中', failed: '所选主体下该模型卡片未能计算。', none: '当前选择下没有模型卡片。',
  },
};

function Tex({ tex, block }) {
  const html = useMemo(() => { try { return katex.renderToString(tex, { displayMode: !!block, throwOnError: false, strict: 'ignore' }); } catch { return tex; } }, [tex, block]);
  return block ? <div className="formula" dangerouslySetInnerHTML={{ __html: html }} /> : <span dangerouslySetInnerHTML={{ __html: html }} />;
}

const statText = (s, lang) => (isNum(s.value) ? `${fmt.num(s.value, s.digits ?? 2, lang)}${s.unit ? ` ${s.unit}` : ''}` : (s.value ?? '—'));

function verdictBadge(card, t, lang) {
  const v = card.validation;
  if (!v) return null;
  const key = v.status === 'ok' ? v.verdict : 'not_run';
  const cls = key === 'not_run' || key === 'not_a_test' ? 'neutral' : key;
  if (v.status === 'ok' && v.evidence === 'replication' && key !== 'not_a_test') return <span className={`badge ${cls}`}>{t(`r_${key}`)}</span>;
  const p = v.status === 'ok' && key !== 'not_a_test' ? primaryComparison(v.comparisons) : null;
  if (p) return <span className={`badge ${p.outcome}`} title={`${kindLabel(p.kind, lang)}: ${p.label}`}>{outcomeLabel(p.kind, p.outcome, lang)}</span>;
  return <span className={`badge ${cls}`}>{key === 'not_a_test' ? t(`b_${v.evidence || 'model_based'}`) : t(key)}</span>;
}

function fitChart(c, lang) {
  const ch = c.chart;
  if (!ch || !ch.series || !ch.series.length) return null;
  const colors = [tone.blue, tone.bronze, tone.teal, tone.navy];
  const all = ch.series.flatMap((s) => s.data || []);
  const series = ch.series.map((s, i) => ({
    name: s.name, type: ch.type === 'bar' ? 'bar' : ch.type === 'scatter' ? 'scatter' : 'line', data: s.data, showSymbol: false,
    symbolSize: ch.type === 'scatter' ? 5 : 4, itemStyle: { color: colors[i % colors.length], opacity: ch.type === 'scatter' ? 0.6 : 1 }, lineStyle: { width: 2, type: s.dashed ? 'dashed' : 'solid' },
  }));
  if (ch.identity && all.length) {
    const lo = Math.min(...all.map((p) => Math.min(p[0], p[1]))); const hi = Math.max(...all.map((p) => Math.max(p[0], p[1])));
    series.push({ type: 'line', data: [[lo, lo], [hi, hi]], showSymbol: false, lineStyle: { color: tone.lineStrong, type: 'dashed', width: 1 }, silent: true, tooltip: { show: false } });
  }
  const time = all.length && typeof all[0][0] === 'string';
  return (
    <figure style={{ margin: 0 }}>
      <figcaption className="mc-cap">{ch.title}</figcaption>
      <Chart height={230} option={{
        grid: { top: ch.series.length > 1 ? 34 : 14, bottom: ch.x_label ? 28 : 6, left: 6, right: 14, containLabel: true },
        legend: ch.series.length > 1 ? {} : { show: false },
        tooltip: { trigger: ch.type === 'scatter' ? 'item' : 'axis', valueFormatter: (v) => fmt.num(v, 2, lang) },
        xAxis: { type: time ? 'time' : 'value', scale: true, name: ch.x_label, nameLocation: 'middle', nameGap: 26 },
        yAxis: { type: 'value', scale: true, name: ch.y_label, nameLocation: 'middle', nameGap: 40 },
        series,
      }} />
    </figure>
  );
}

/** Full model card: specification, estimates, fit statistics, figure, source. */
export function ModelDetail({ card: c }) {
  const t = useT(T); const { lang } = useApp();
  if (c.status !== 'ok') return <div className="mc-detail"><p className="muted">{t('failed')}</p></div>;
  const v = c.validation;
  return (
    <div className="mc-detail">
      <div className="mc-cols">
        <div>
          <p className="mc-purpose">{c.purpose}</p>
          {c.spec && c.spec.length > 0 && (<><h5>{t('spec')}</h5>{c.spec.map((s, i) => <Tex key={i} tex={s} block />)}</>)}
          {c.symbols && c.symbols.length > 0 && (
            <dl className="symbols">{c.symbols.map(([s, d], i) => [<dt key={`s${i}`}><Tex tex={s} /></dt>, <dd key={`d${i}`}>{d}</dd>])}</dl>
          )}
          {c.estimation && (
            <><h5>{t('est')}</h5>
              <p className="mc-est">{c.estimation.method}{c.estimation.sample ? ` · ${t('sample')}: ${c.estimation.sample}` : ''}{isNum(c.estimation.n) ? ` · ${t('n')}: ${fmt.int(c.estimation.n, lang)}` : ''}</p></>
          )}
          {c.limits && (<><h5>{t('limits')}</h5><p className="mc-est">{c.limits}</p></>)}
          {c.source && (<><h5>{t('source')}</h5><p className="mc-est">{c.source.url ? <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.authors} ({c.source.year}), {c.source.title}</a> : `${c.source.authors} (${c.source.year}), ${c.source.title}`}{c.source.venue ? `, ${c.source.venue}` : ''}</p></>)}
        </div>
        <div>
          {c.coefficients && c.coefficients.length > 0 && (
            <><h5>{t('coef')}</h5>
              <div className="table-wrap"><table className="data mc-table">
                <thead><tr><th>{t('name')}</th><th className="num">{t('value')}</th><th className="num">{t('se')}</th><th className="num">{t('t')}</th><th className="num">{t('p')}</th></tr></thead>
                <tbody>{c.coefficients.map((k, i) => (
                  <tr key={i}><td>{k.tex ? <><Tex tex={k.tex} /> </> : null}{k.name}</td>
                    <td className="num">{isNum(k.value) ? `${fmt.num(k.value, k.digits ?? 3, lang)}${k.unit ? ` ${k.unit}` : ''}` : '—'}</td>
                    <td className="num">{isNum(k.se) ? fmt.num(k.se, k.digits ?? 3, lang) : '—'}</td>
                    <td className="num">{isNum(k.t) ? fmt.num(k.t, 2, lang) : isNum(k.se) && k.se > 0 && isNum(k.value) ? fmt.num(k.value / k.se, 2, lang) : '—'}</td>
                    <td className="num">{isNum(k.p) ? (k.p < 0.001 ? '<0.001' : fmt.num(k.p, 3, lang)) : '—'}</td></tr>
                ))}</tbody>
              </table></div></>
          )}
          <h5>{t('fit')}</h5>
          <ul className="mc-stats">
            {(c.fit || []).map((s, i) => (
              <li key={i}><span>{s.label}</span><b className="num">{statText(s, lang)}</b>
                {isNum(s.baseline) && <em className="num">{t('vs')} {fmt.num(s.baseline, s.digits ?? 2, lang)}{s.unit ? ` ${s.unit}` : ''} {s.baseline_label || t('baseline')}</em>}
                {s.note && <small>{s.note}</small>}</li>
            ))}
            {v && v.status === 'ok' && (
              <li><span>{t('scored')}</span><b>{verdictBadge(c, t, lang)}</b><small>{v.title}{v.sample ? ` · ${v.sample}` : ''}</small></li>
            )}
          </ul>
          {c.diagnostics && c.diagnostics.length > 0 && (
            <><h5>{t('diag')}</h5><ul className="mc-stats">{c.diagnostics.map((s, i) => <li key={i}><span>{s.label}</span><b className="num">{statText(s, lang)}</b>{s.note && <small>{s.note}</small>}</li>)}</ul></>
          )}
          {fitChart(c, lang)}
        </div>
      </div>
    </div>
  );
}

/** Compact tile: what the model is, its two headline statistics and how it scored. */
export function ModelTile({ card: c, open, onToggle }) {
  const t = useT(T); const { lang } = useApp();
  const stats = c.status === 'ok' ? (c.fit || []).slice(0, 2) : [];
  return (
    <button type="button" className={`mc-tile ${open ? 'on' : ''}`} onClick={onToggle} aria-expanded={open}>
      <span className="mc-kind">{c.kind ? t(`kind_${c.kind}`) : ''}{c.tier ? ` · ${t(`tier_${c.tier}`)}` : ''}</span>
      <span className="mc-name">{c.name || c.id}</span>
      <span className="mc-figs">
        {stats.map((s, i) => (
          <span key={i}>
            <b className="num">{isNum(s.value) ? fmt.num(s.value, s.digits ?? 2, lang) : (s.value ?? '—')}{isNum(s.value) && s.unit ? <small>{s.unit}</small> : null}</b>
            <i>{s.label}</i>
          </span>
        ))}
      </span>
      <span className="mc-foot">{verdictBadge(c, t, lang)}<span className="mc-more">{open ? <ChevronUp size={15} /> : <ChevronDown size={15} />}{open ? t('close') : t('open')}</span></span>
    </button>
  );
}

/** Row of model tiles for one module; the selected tile expands below the row. */
export function ModelStrip({ module, title = true, link = true }) {
  const t = useT(T); const { lang } = useApp();
  const [cards, setCards] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => {
    let alive = true; setOpen(null);
    api('models/cards', { module, lang }).then((d) => alive && setCards(d.cards || [])).catch(() => alive && setCards([]));
    return () => { alive = false; };
  }, [module, lang]);
  if (!cards || !cards.length) return null;
  const cur = cards.find((c) => c.id === open);
  return (
    <section className="mc-strip" aria-label={t('strip')}>
      {title && <div className="mc-head"><h2>{t('strip')}</h2>{link && <a href="#/research?tab=models">{t('all')}</a>}</div>}
      <div className="mc-row">{cards.map((c) => <ModelTile key={c.id} card={c} open={open === c.id} onToggle={() => setOpen(open === c.id ? null : c.id)} />)}</div>
      {cur && <ModelDetail card={cur} />}
    </section>
  );
}

/** All model cards grouped by module (used by the model lab). */
export function ModelInventory({ labels = {} }) {
  const t = useT(T); const { lang } = useApp();
  const [cards, setCards] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => {
    let alive = true;
    api('models/cards', { lang }).then((d) => alive && setCards(d.cards || [])).catch(() => alive && setCards([]));
    return () => { alive = false; };
  }, [lang]);
  if (!cards) return <div className="state" aria-busy="true"><div className="skeleton" style={{ width: '60%', margin: '0 auto' }} /></div>;
  if (!cards.length) return <div className="state">{t('none')}</div>;
  const groups = {};
  cards.forEach((c) => { (groups[c.module] = groups[c.module] || []).push(c); });
  return Object.entries(groups).map(([mod, list]) => {
    const cur = list.find((c) => c.id === open);
    return (
      <section className="section" key={mod}>
        <div className="section-head"><h2>{labels[mod] || mod}</h2><a className="aside" href={`#/${mod}`}>{labels.open || ''}</a></div>
        <div className="mc-row wrap">{list.map((c) => <ModelTile key={c.id} card={c} open={open === c.id} onToggle={() => setOpen(open === c.id ? null : c.id)} />)}</div>
        {cur && <ModelDetail card={cur} />}
      </section>
    );
  });
}
