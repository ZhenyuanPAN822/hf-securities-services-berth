import { useState } from 'react';
import { Callout, Chart, Controls, DataTable, Experiment, Field, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query,
  Section, Segmented, Sources, Statement, axisTooltip, fmt, isNum, lineSeries, timeAxis, tone, useApi, useApp, useT, valueAxis } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Markets', title: 'Stock Connect Southbound',
    lede: 'How much of the Hong Kong market mainland investors hold through Stock Connect, whether that is prices or shares changing hands, and where they are buying. The holdings are held in CSDC\'s two CCASS accounts, so every share they gain is a share another participant no longer holds.',
    cWindow: 'Buying window', d: 'days',
    kVal: 'Held through Southbound', kValSub: '{d}', kShare: 'Share of eligible market value', kShareSub: '{x} pp since {d} at actual prices',
    kConst: 'Change at constant prices', kConstSub: 'since {d}: shares changing hands', kBuy: 'Net buying, last {n} days', kBuySub: '{b} of {n} stocks net bought',
    kAll: 'Net buying since {d}', kAllSub: 'valued at the latest close',
    secShare: 'Share of the market: prices or shares?', secShareIntro: 'At actual prices the share moves when the stocks Southbound holds rise or fall more than the rest. At constant prices every day is valued at the latest close, so the line moves only when shares change hands.',
    pShare: 'Southbound share of eligible market value', actual: 'Actual prices', constant: 'Constant prices',
    secRep: 'The published total, rebuilt', secRepIntro: 'HKEX publishes the value of Southbound holdings in its quarterly results. Adding up the daily HKEXnews holdings at closing prices gives the same figure.',
    pVal: 'Value of Southbound holdings', rebuilt: 'Rebuilt from daily holdings', published: 'Published by HKEX', tn: 'HK$tn',
    colDate: 'Date', colPub: 'Published', colReb: 'Rebuilt', colErr: 'Difference', colSrc: 'Source',
    secBuy: 'Where Southbound is buying', secBuyIntro: 'Change in shares held, valued at the latest close so that price moves do not count as buying.',
    pBuy: 'Largest net buying, last {n} days', pSell: 'Largest net selling, last {n} days', etfNote: 'Includes ETFs, which Southbound investors trade through ETF Connect.', pSince: 'Largest net buying since {d}',
    colStock: 'Stock', colNet: 'Net buying', colPct: 'Southbound share', colChg: 'Change, pp', colHeld: 'Value held',
    modelsIntro: 'Each comparison names its baseline, error measure and test. Results are shown whichever way they went.', expLoading: 'Running the comparisons',
  },
  zh: {
    crumb: '市场', title: '港股通南向',
    lede: '内地投资者经港股通持有多少港股，持股市值的变化来自股价还是股份易手，以及他们在买入哪些股票。这些持股登记在中国结算的两个 CCASS 账户中，因此南向每多持一股，其他参与者就少持一股。',
    cWindow: '买入窗口', d: '天',
    kVal: '南向持有市值', kValSub: '{d}', kShare: '占可买股票市值', kShareSub: '按当日价格，自 {d} 变化 {x} 个百分点',
    kConst: '按不变价格计算的变化', kConstSub: '自 {d}：股份易手', kBuy: '最近 {n} 天净买入', kBuySub: '{n} 只股票中 {b} 只净买入',
    kAll: '自 {d} 净买入', kAllSub: '按最新收盘价估值',
    secShare: '市场占比：来自股价还是股份？', secShareIntro: '按当日价格计算时，南向所持股票的涨跌幅大于其他股票时，占比就会变化。按不变价格计算时，每天都按最新收盘价估值，只有股份易手时曲线才会变动。',
    pShare: '南向占可买股票市值的比例', actual: '当日价格', constant: '不变价格',
    secRep: '复算港交所公布的总数', secRepIntro: '港交所在季度业绩中公布南向持股市值。将披露易的每日持股按收盘价计值后加总，得到的是同一数字。',
    pVal: '南向持股市值', rebuilt: '由每日持股复算', published: '港交所公布', tn: '万亿港元',
    colDate: '日期', colPub: '公布', colReb: '复算', colErr: '差异', colSrc: '出处',
    secBuy: '南向资金买入哪些股票', secBuyIntro: '持股变化按最新收盘价估值，股价涨跌不算作买入。',
    pBuy: '最近 {n} 天净买入最多', pSell: '最近 {n} 天净卖出最多', etfNote: '包括南向投资者通过 ETF 通买卖的 ETF。', pSince: '自 {d} 净买入最多',
    colStock: '股票', colNet: '净买入', colPct: '南向占比', colChg: '变化（百分点）', colHeld: '持有市值',
    modelsIntro: '每项比较都写明基准、误差度量和检验，结果无论好坏都照实列出。', expLoading: '正在运行比较',
  },
};

function ModelsTab({ t }) {
  const q = useApi('lab/scorecard', { module: 'connect' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return <Section intro={t('modelsIntro')}>{(q.data.experiments || []).map((e) => <Experiment key={e.id} exp={e} />)}</Section>;
}

const MT = {
  en: {
    share: { t: 'Share of market value', b: 'Holding values use each day\'s close. Issued shares come from the CCASS summary for the 150 largest eligible stocks and are otherwise implied by the Southbound holding divided by its published percentage, taken on the day that percentage was largest; stocks never above 0.5% are left out of the share but not out of the value.',
      s: ['shares held through Southbound', 'issued shares', 'close on day t; T is the latest day'] },
    buy: { t: 'Net buying at constant prices', b: 'The change in shares held between two dates times the latest close. A stock whose price fell while Southbound held it does not show as selling.', s: ['shares held', 'latest close'] },
    e3: { t: 'Persistence of Southbound share changes', b: 'Over non-overlapping 20-trading-day periods, the next change in each stock\'s Southbound percentage is forecast as β times its last change, with β estimated from earlier periods only. Scored against no change and against the market\'s value-weighted average change, weighted by market value.', s: ['Southbound % of issued shares', 'slope from earlier periods'] },
    e5: { t: 'Rebuilding the published total', b: 'Sum of holding × close for every security in the HKEXnews Southbound list on the quarter-end date, against the figure in HKEX\'s results announcement. Tolerance ±1%.', s: ['shares held through Southbound', 'close'] },
  },
  zh: {
    share: { t: '占市值比例', b: '持有市值按当天收盘价计算。市值最大的 150 只合资格股票的已发行股份取自 CCASS 汇总，其余由南向持股除以其公布的百分比推出，取百分比最大的那一天；从未超过 0.5% 的股票不计入占比，但计入市值。',
      s: ['南向持股', '已发行股份', '第 t 天收盘价；T 为最新一天'] },
    buy: { t: '按不变价格计算的净买入', b: '两个日期之间的持股变化乘以最新收盘价。南向持有期间股价下跌的股票不会显示为卖出。', s: ['持股', '最新收盘价'] },
    e3: { t: '南向持股变化的持续性', b: '按互不重叠的 20 个交易日期间，用 β 乘以每只股票上一期的南向占比变化预测下一期变化，β 只用此前各期估计。对照“不变”和全市场按市值加权的平均变化，按市值加权评分。', s: ['南向占已发行股份 %', '此前各期估计的斜率'] },
    e5: { t: '复算港交所公布的总数', b: '季末当天披露易南向名单中每只证券的持股 × 收盘价之和，对照港交所业绩公告中的数字。容忍度 ±1%。', s: ['南向持股', '收盘价'] },
  },
};
const METHODS = [
  ['share', 'baseline', ['s_t=\\dfrac{\\sum_i H_{i,t}\\,p_{i,t}}{\\sum_i N_i\\,p_{i,t}},\\qquad s^{c}_t=\\dfrac{\\sum_i H_{i,t}\\,p_{i,T}}{\\sum_i N_i\\,p_{i,T}}'], ['H_{i,t}', 'N_i', 'p_{i,t}']],
  ['buy', 'baseline', ['B_i=(H_{i,t_1}-H_{i,t_0})\\,p_{i,T}'], ['H_{i,t}', 'p_{i,T}']],
  ['e3', 'enhanced', ['\\widehat{s}_{i,t+h}-s_{i,t}=\\beta\\,(s_{i,t}-s_{i,t-h}),\\quad h=20'], ['s_{i,t}', '\\beta']],
  ['e5', 'reference', ['V_t=\\sum_i H_{i,t}\\,p_{i,t}'], ['H_{i,t}', 'p_{i,t}']],
];

export default function Connect() {
  const t = useT(T);
  const { lang } = useApp();
  const [win, setWin] = useState(20);
  const q = useApi('connect/summary', { window: win });
  const mt = MT[lang] || MT.en;
  // published and rebuilt totals differ in the third or fourth digit, so they are shown in whole billions
  const bnText = (x) => (!isNum(x) ? '—' : lang === 'zh' ? `${fmt.int(x * 10, lang)} 亿港元` : `HK$${fmt.int(x, lang)}bn`);
  const stockCols = (extra = []) => [
    { key: 'name', label: t('colStock'), render: (r) => <>{`${r.code} ${r.name}`}{r.etf && <span className="badge neutral" style={{ marginLeft: 6, fontSize: 11 }}>ETF</span>}</> },
    { key: 'net_buy', label: t('colNet'), num: true, render: (r) => fmt.hkd(r.net_buy, lang, 1, true) },
    { key: 'pct1', label: t('colPct'), num: true, render: (r) => (isNum(r.pct1) ? fmt.pct(r.pct1, 2, lang) : '—') },
    { key: 'pct_chg', label: t('colChg'), num: true, render: (r) => (isNum(r.pct_chg) ? fmt.signed(r.pct_chg, 2, lang) : '—') },
    ...extra,
  ];
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')} meta={q.meta}>
      <Controls>
        <Field label={t('cWindow')}>
          <Segmented label={t('cWindow')} value={win} onChange={setWin} options={[5, 20, 60].map((n) => ({ value: n, label: `${n} ${t('d')}` }))} />
        </Field>
      </Controls>
      <Query q={q}>{(d, meta) => {
        const k = d.kpis;
        const ds = d.dates;
        return (
          <>
            <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact={!q.replay} />
            <Section>
              <Statement>{d.statement}</Statement>
              <KPIs items={[
                { label: t('kVal'), value: fmt.hkd(k.value, lang, 2), sub: t('kValSub', { d: fmt.date(ds.end, lang) }) },
                { label: t('kShare'), value: fmt.pct(k.share, 2, lang), sub: t('kShareSub', { x: fmt.signed(k.share_chg, 2, lang), d: fmt.date(ds.start, lang) }) },
                { label: t('kConst'), value: `${fmt.signed(k.share_const_chg, 2, lang)} pp`, sub: t('kConstSub', { d: fmt.date(ds.start, lang) }), tone: fmt.sign(k.share_const_chg) },
                { label: t('kBuy', { n: k.window }), value: fmt.hkd(k.buy_window, lang, 1, true), sub: t('kBuySub', { b: k.breadth, n: k.n }), tone: fmt.sign(k.buy_window) },
                { label: t('kAll', { d: fmt.date(ds.start, lang) }), value: fmt.hkd(k.buy_all, lang, 0, true), sub: t('kAllSub'), tone: fmt.sign(k.buy_all) },
              ]} />
            </Section>
            <ModuleTabs render={{
              results: () => (
                <>
                  <Section id="share" title={t('secShare')} intro={t('secShareIntro')}>
                    <Panel title={t('pShare')} unit="%">
                      <Chart height={320} ariaLabel={t('pShare')} option={{
                        legend: { top: 0 }, grid: { top: 40, left: 48, right: 16, bottom: 28 }, tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: true }),
                        series: [
                          lineSeries(t('actual'), d.series.share, { color: tone.lineStrong, lineStyle: { width: 1.6, color: tone.muted }, showSymbol: false }),
                          lineSeries(t('constant'), d.series.share_const, { color: tone.blue, lineStyle: { width: 2.4, color: tone.blue }, showSymbol: false }),
                        ],
                      }} />
                    </Panel>
                  </Section>
                  <Section id="replication" title={t('secRep')} intro={t('secRepIntro')}>
                    <Grid cols="c2">
                      <Panel title={t('pVal')} unit={t('tn')}>
                        <Chart height={280} ariaLabel={t('pVal')} option={{
                          legend: { top: 0 }, grid: { top: 40, left: 48, right: 16, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 3, lang)), xAxis: timeAxis(), yAxis: valueAxis('', { scale: true }),
                          series: [
                            lineSeries(t('rebuilt'), d.series.value.map(([x, v]) => [x, v / 1e12]), { color: tone.navy, lineStyle: { width: 1.8, color: tone.navy }, showSymbol: false }),
                            { type: 'scatter', name: t('published'), symbolSize: 12, itemStyle: { color: tone.wine }, data: d.published.map((p) => [p.date, p.value_bn / 1e3]) },
                          ],
                        }} />
                      </Panel>
                      <Panel title={t('secRep')}>
                        <DataTable columns={[
                          { key: 'date', label: t('colDate'), render: (r) => fmt.date(r.date, lang) },
                          { key: 'value_bn', label: t('colPub'), num: true, render: (r) => bnText(r.value_bn) },
                          { key: 'rebuilt_bn', label: t('colReb'), num: true, render: (r) => bnText(r.rebuilt_bn) },
                          { key: 'err', label: t('colErr'), num: true, render: (r) => (isNum(r.rebuilt_bn) ? `${fmt.signed(100 * (r.rebuilt_bn / r.value_bn - 1), 2, lang)}%` : '—') },
                          { key: 'source', label: t('colSrc'), render: (r) => <a href={r.url} target="_blank" rel="noreferrer">{r.source}</a> },
                        ]} rows={d.published} />
                      </Panel>
                    </Grid>
                  </Section>
                  <Section title={t('secBuy')} intro={t('secBuyIntro')}>
                    <Grid cols="c2">
                      <Panel title={t('pBuy', { n: k.window })}><DataTable columns={stockCols()} rows={d.top_buy} /></Panel>
                      <Panel title={t('pSell', { n: k.window })}><DataTable columns={stockCols()} rows={d.top_sell} />
                        {d.top_sell.some((r) => r.etf) && <p className="muted" style={{ fontSize: 13, marginTop: 8 }}>{t('etfNote')}</p>}</Panel>
                    </Grid>
                    <Panel title={t('pSince', { d: fmt.date(ds.start, lang) })}>
                      <DataTable columns={stockCols([{ key: 'value', label: t('colHeld'), num: true, render: (r) => fmt.hkd(r.value, lang, 1) }])} rows={d.since} />
                    </Panel>
                  </Section>
                </>
              ),
              models: () => <ModelsTab t={t} />,
              methods: () => (
                <Section>
                  {METHODS.map(([id, tier, formulas, syms]) => (
                    <Method key={id} title={mt[id].t} tier={tier} formulas={formulas} symbols={syms.map((s, i) => [s, mt[id].s[i]])}><p>{mt[id].b}</p></Method>
                  ))}
                </Section>
              ),
              sources: () => <Sources sources={meta.sources} />,
            }} />
          </>
        );
      }}</Query>
    </Page>
  );
}
