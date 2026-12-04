import { Callout, Loading, Page, Query, Section, Statement, fmt, isNum, useApi, useApp, useT } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Overview', title: 'Hong Kong funds, custody and settlement in public data',
    lede: 'Every figure is computed from public filings. Each card opens the page with the calculation, the method and the sources.',
    pages: { funds: 'Funds and ETFs', trustee: 'Trustee oversight', custody: 'Custody', connect: 'Stock Connect', cash: 'Client cash and rates', settlement: 'Settlement and lending' },
    secTests: 'What the models showed', secTestsIntro: 'Each comparison names its baseline, error measure and test. Wins, ties and results that do not beat the baseline are all listed.',
    cTest: 'Comparison', cPage: 'Page', cResult: 'Result', loading: 'Running the comparisons', more: 'Details', against: 'against', better: 'better', worse: 'worse',
    v: { improved: 'Beats the baseline', not_improved: 'Does not beat the baseline', inconclusive: 'Too close to call', not_a_test: 'Measurement', r_improved: 'Reproduced', r_not_improved: 'Not reproduced', r_inconclusive: 'Partly reproduced', error: 'Failed' },
    score: ({ n, win, wins, tie, lose, r, rOk, rPart, rNo, m }) => [
      `${n} forecast tests, read at the 10% level: `,
      <b key="w">{win} beat the baseline</b>, wins.length ? ` (by ${wins.join(' and ')})` : '', `, ${tie} ${tie === 1 ? 'is' : 'are'} too close to call and ${lose} ${lose === 1 ? 'does' : 'do'} not beat it. `,
      `${r} rebuilds of published figures: ${rOk} reproduced${rPart ? `, ${rPart} partly` : ''}${rNo ? `, ${rNo} not` : ''}. `,
      m ? `${m} measurements, which are not tests.` : '',
    ],
  },
  zh: {
    crumb: '总览', title: '公开数据中的香港基金、托管与结算',
    lede: '每个数字都由公开披露数据算出；点开卡片可以看到计算过程、方法和来源。',
    pages: { funds: '基金与 ETF', trustee: '受托监督', custody: '托管市场', connect: '港股通', cash: '客户现金与利率', settlement: '结算与证券借贷' },
    secTests: '模型比较的结果', secTestsIntro: '每项比较都写明基准、误差度量和检验。胜过基准、难分高下和未胜过基准的结果都一并列出。',
    cTest: '比较', cPage: '页面', cResult: '结论', loading: '正在运行比较', more: '详细数字', against: '对', better: '更好', worse: '更差',
    v: { improved: '胜过基准', not_improved: '未胜过基准', inconclusive: '难分高下', not_a_test: '度量', r_improved: '已复现', r_not_improved: '未复现', r_inconclusive: '部分复现', error: '运行失败' },
    score: ({ n, win, wins, tie, lose, r, rOk, rPart, rNo, m }) => [
      `${n} 项预测检验（10% 水平）：`, <b key="w">{win} 项胜过基准</b>, wins.length ? `（分别好 ${wins.join('、')}）` : '', `，${tie} 项难分高下，${lose} 项未胜过基准。`,
      `复算公布数字 ${r} 项：${rOk} 项复现${rPart ? `，${rPart} 项部分复现` : ''}${rNo ? `，${rNo} 项未复现` : ''}。`,
      m ? `另有 ${m} 项度量，不算检验。` : '',
    ],
  },
};

// order of the groups in the table: tests first, then rebuilds of published figures, then measurements
const RANK = { improved: 0, inconclusive: 1, not_improved: 2, r_improved: 3, r_inconclusive: 4, r_not_improved: 5, not_a_test: 6, error: 7 };
const keyOf = (e) => (e.status !== 'ok' ? 'error' : e.verdict === 'not_a_test' ? 'not_a_test' : e.evidence === 'replication' ? `r_${e.verdict}` : e.verdict);

function plain(e, L, lang) {
  const b = e.baseline; const c = e.challenger;
  if (e.verdict === 'not_a_test' || !b || !c || !isNum(b.value) || !isNum(c.value)) {
    const f = e.finding || '';
    const end = lang === 'zh' ? f.indexOf('。') : f.search(/\.\s/);
    return end > 0 ? f.slice(0, end + 1) : f;
  }
  const unit = e.metric && e.metric.unit ? ` ${e.metric.unit}` : '';
  const v = (x) => `${fmt.num(x.value, x.digits ?? 2, lang)}${unit}`;
  const imp = isNum(e.improvement_pct) && e.evidence !== 'replication'
    ? (lang === 'zh' ? `（${e.improvement_pct >= 0 ? L.better : L.worse} ${fmt.num(Math.abs(e.improvement_pct), 1, lang)}%）` : ` (${fmt.num(Math.abs(e.improvement_pct), 1, lang)}% ${e.improvement_pct >= 0 ? L.better : L.worse})`) : '';
  const metric = e.metric && e.metric.name ? (lang === 'zh' ? `；${e.metric.name}` : `; ${e.metric.name}`) : '';
  return `${c.name} ${v(c)} ${L.against} ${b.name} ${v(b)}${imp}${metric}`;
}

/** One line: how many forecast tests beat their baseline, how many rebuilds reproduce, how many are measurements. */
export function Scoreboard({ experiments, lang }) {
  const L = T[lang] || T.en;
  const rows = (experiments || []).filter((e) => e.status === 'ok').map((e) => ({ e, k: keyOf(e) }));
  const tests = rows.filter((r) => ['improved', 'inconclusive', 'not_improved'].includes(r.k));
  const count = (k) => rows.filter((r) => r.k === k).length;
  const wins = tests.filter((r) => r.k === 'improved').map((r) => r.e.improvement_pct).filter(isNum).sort((a, b) => b - a).map((x) => `${fmt.num(x, 1, lang)}%`);
  return (
    <p className="ov-score">{L.score({ n: tests.length, win: count('improved'), wins, tie: count('inconclusive'), lose: count('not_improved'),
      r: rows.filter((r) => r.k.startsWith('r_')).length, rOk: count('r_improved'), rPart: count('r_inconclusive'), rNo: count('r_not_improved'), m: count('not_a_test') })}</p>
  );
}

function Tests({ t, lang }) {
  const q = useApi('lab/scorecard', {});
  const L = T[lang] || T.en;
  if (!q.data) return q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('loading')} />;
  const rows = (q.data.experiments || []).filter((e) => e.status === 'ok' || e.status === 'error')
    .map((e, i) => ({ e, k: keyOf(e), i })).sort((a, b) => (RANK[a.k] - RANK[b.k]) || (a.i - b.i));
  const cls = (k) => (k === 'not_a_test' ? 'neutral' : k === 'error' ? 'not_improved' : k.replace(/^r_/, ''));
  return (
    <>
      <Scoreboard experiments={q.data.experiments} lang={lang} />
      <div className="table-wrap">
        <table className="data ov-tests">
          <thead><tr><th>{t('cTest')}</th><th>{t('cPage')}</th><th>{t('cResult')}</th></tr></thead>
          <tbody>
            {rows.map(({ e, k }) => (
              <tr key={e.id}>
                <td>
                  <a href={`#/${e.module}`}>{e.title}</a>
                  <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>{plain(e, L, lang)}</div>
                  {e.finding && <details style={{ fontSize: 13, marginTop: 4 }}><summary className="link" style={{ cursor: 'pointer' }}>{t('more')}</summary><p className="muted" style={{ margin: '4px 0 0' }}>{e.finding}</p></details>}
                </td>
                <td>{L.pages[e.module] || e.module}</td>
                <td><span className={`badge ${cls(k)}`}>{e.status !== 'ok' ? L.v.error : L.v[k] || e.verdict}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function Overview() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('overview/summary', {});
  const L = T[lang] || T.en;
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')} meta={q.meta}>
      <Query q={q}>{(d) => (
        <div className="ov-stack">
          <div className="ov-statement"><Section><Statement>{d.statement}</Statement></Section></div>
          <div className="ov-cardsec"><Section>
            <div className="ov-cards" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(290px, 1fr))', gap: 16 }}>
              {d.cards.map((c, i) => (
                <a key={i} href={`#/${c.page}`} className="panel ov-card" style={{ display: 'block', textDecoration: 'none', color: 'inherit', padding: '16px 18px' }}>
                  <div className="muted" style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.04em' }}>{L.pages[c.page]} →</div>
                  <div className="num" style={{ fontSize: 30, fontWeight: 600, margin: '6px 0 2px' }}>{c.value}</div>
                  <div style={{ fontSize: 14, fontWeight: 500, marginBottom: 8 }}>{c.label}</div>
                  <p style={{ fontSize: 14, lineHeight: 1.5, margin: 0 }}>{c.text}</p>
                </a>
              ))}
            </div>
            {d.note && <div style={{ marginTop: 14 }}><Callout kind="note">{d.note}</Callout></div>}
          </Section></div>
          <div className="ov-testsec"><Section title={t('secTests')} intro={t('secTestsIntro')}><Tests t={t} lang={lang} /></Section></div>
        </div>
      )}</Query>
    </Page>
  );
}
