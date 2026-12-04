import { useMemo, useState } from 'react';
import { Callout, Chart, Controls, DataTable, Experiment, Field, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query,
  RunButton, Section, Segmented, SelectField, Sources, Statement, axisTooltip, barSeries, fmt, isNum, lineSeries, timeAxis, tone, useApi,
  useApp, useT, valueAxis, zeroLine } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Markets', title: 'Custody footprint in Hong Kong equities',
    lede: 'Who holds the largest Hong Kong stocks through CCASS, how the shares are moving between participant types, and how much of a change in held value comes from prices and how much from shares moving in or out.',
    cBase: 'From', cDate: 'To',
    kValue: 'Held in the C00019 account', kValueSub: '{x} of tracked market value',
    kChg: 'Change in held value', kChgSub: 'same stocks as a whole {x}',
    kMix: 'Gap from the stock mix', kMixSub: 'price return on starting holdings {a} vs market {b}',
    kFlow: 'Gap from shares moving', kFlowSub: 'holdings effect {x} of start value',
    kSb: 'Southbound share of the 150 tracked stocks', kSbSub: '{x} pp at constant prices',
    kConst: 'C00019 share at constant prices', kConstSub: 'change since the start date',
    secShare: 'Who holds the tracked stocks', secShareIntro: 'Share of the tracked stocks\' market value held through each participant type. At constant prices every date is valued at the latest closing prices, so the line moves only when shares change hands; at actual prices it also moves when the stocks held rise or fall more than the rest.',
    actual: 'Actual prices', constant: 'Constant prices', pShare: 'Share of tracked market value', pct: '%',
    secDec: 'Why the held value changed', secDecIntro: 'The change in value splits exactly into a price effect (shares held at the start × price change), a holdings effect (start price × change in shares) and their product. The same split for all tracked shares gives the benchmark.',
    pDec: 'Change in held value, % of start value', price: 'Price effect', holdings: 'Holdings effect', interaction: 'Both together', total: 'Total change',
    focus: 'C00019 account', market: 'All tracked shares',
    secDrag: 'Which stocks drove the gap', secDragIntro: 'For each stock: (weight in the account − weight in the market) × price return over the period. Negative bars are stocks the account held more of than the market while they fell, or held less of while they rose.',
    pDrag: 'Contribution to the return gap', ppUnit: 'percentage points', colStock: 'Stock', colWb: 'Weight in account', colWm: 'Weight in market', colRet: 'Price return', colCon: 'Contribution',
    secLeague: 'Largest CCASS participants', secLeagueIntro: 'Value held across the tracked stocks on the end date, at closing prices.',
    colPart: 'Participant', colId: 'ID', colType: 'Type', colVal: 'Value held', colShare: 'Share', colPrev: 'Change in share, pp', colN: 'Stocks',
    secStock: 'One stock, participant by participant', secStockIntro: 'Any HKEX stock code, on any stored snapshot date. A stock outside the tracked list is fetched from HKEXnews the first time it is asked for, and then kept.',
    cCode: 'Stock code', cSnap: 'Snapshot date', look: 'Look up', pGroups: 'Holders by participant type', pHist: 'Share of issued shares over time', pParts: 'Twenty largest participants',
    colShares: 'Shares', colPct: '% of issued', issued: 'issued shares', px: 'closing price',
    secDisp: 'When Southbound buys, whose shares does it take?', secDispIntro: 'Panel regression across stocks and periods of the change in each participant type\'s share of issued shares on the change in the Southbound share, with stock and period effects. The slopes describe where the shares came from; they are not causal estimates.',
    pDisp: 'Change per 1 pp rise in the Southbound share', colBeta: 'Slope', colCi: '95% interval', colR2: 'Share of variation explained (within stocks)', colObs: 'Observations',
    modelsIntro: 'Each comparison names its baseline, error measure and test. Results are shown whichever way they went.',
    expLoading: 'Running the comparisons',
    refs: 'References',
  },
  zh: {
    crumb: '市场', title: '港股托管格局',
    lede: '大市值港股经 CCASS 由谁持有，股份如何在各类参与者之间转移；一个账户的持股市值变化中，有多少来自股价，有多少来自股份转入转出。',
    cBase: '起始日', cDate: '截止日',
    kValue: 'C00019 账户持有市值', kValueSub: '占跟踪股票市值 {x}',
    kChg: '持有市值变化', kChgSub: '同一批股票整体 {x}',
    kMix: '差距中来自持仓结构', kMixSub: '起始持仓的价格回报 {a}，市场 {b}',
    kFlow: '差距中来自股份转移', kFlowSub: '持股效应占起始市值 {x}',
    kSb: '南向持有占 150 只跟踪股票的比例', kSbSub: '按不变价格计 {x} 个百分点',
    kConst: 'C00019 占比（不变价格）', kConstSub: '相对起始日的变化',
    secShare: '跟踪股票由谁持有', secShareIntro: '各类参与者持有市值占跟踪股票总市值的比例。按不变价格计算时，每个日期都按最新收盘价估值，因此只有股份易手时曲线才会变动；按当日价格计算时，所持股票的涨跌幅大于其他股票也会使曲线变动。',
    actual: '当日价格', constant: '不变价格', pShare: '占跟踪股票市值', pct: '%',
    secDec: '持有市值为什么变化', secDecIntro: '市值变化可以精确拆成三部分：价格效应（起始持股 × 价格变化）、持股效应（起始价格 × 持股变化）和两者的乘积项。对全部跟踪股份做同样的拆分作为对照。',
    pDec: '持有市值变化，占起始市值 %', price: '价格效应', holdings: '持股效应', interaction: '交叉项', total: '合计',
    focus: 'C00019 账户', market: '全部跟踪股份',
    secDrag: '差距来自哪些股票', secDragIntro: '每只股票：（在账户中的权重 − 在市场中的权重）× 期间价格回报。负值表示账户超配而股价下跌，或低配而股价上涨。',
    pDrag: '对回报差距的贡献', ppUnit: '百分点', colStock: '股票', colWb: '账户权重', colWm: '市场权重', colRet: '价格回报', colCon: '贡献',
    secLeague: '最大的 CCASS 参与者', secLeagueIntro: '截止日按收盘价计算的跟踪股票持有市值。',
    colPart: '参与者', colId: '编号', colType: '类型', colVal: '持有市值', colShare: '占比', colPrev: '占比变化（百分点）', colN: '股票数',
    secStock: '单只股票的参与者明细', secStockIntro: '输入任意港股代码，可选任一已保存的快照日期。不在跟踪名单里的股票，第一次查询时从披露易读取，之后保存下来。',
    cCode: '股票代码', cSnap: '快照日期', look: '查询', pGroups: '按参与者类型划分的持有结构', pHist: '占已发行股份比例的变化', pParts: '持股最多的二十个参与者',
    colShares: '股数', colPct: '占已发行 %', issued: '已发行股份', px: '收盘价',
    secDisp: '南向买入时，股份来自哪些参与者？', secDispIntro: '跨股票和期间的面板回归：各类参与者占已发行股份比例的变化，对南向占比的变化回归，控制股票和期间固定效应。斜率描述股份的来源，并非因果估计。',
    pDisp: '南向占比每上升 1 个百分点，各类参与者占比的变化', colBeta: '斜率', colCi: '95% 区间', colR2: '可解释的股票内变动比例', colObs: '观测数',
    modelsIntro: '每项比较都写明基准、误差度量和检验，结果无论好坏都照实列出。',
    expLoading: '正在运行比较',
    refs: '参考文献',
  },
};

const GROUP_COLOR = { C00019: tone.wine, CSDC: tone.blue, CUST: tone.teal, BROKER: tone.bronze, INVESTOR: tone.amber, OTHER_A: tone.muted, OUTSIDE: tone.lineStrong };
const HIDDEN_BY_DEFAULT = ['OUTSIDE', 'INVESTOR', 'OTHER_A'];

function shareOption(d, mode, lang) {
  const lab = Object.fromEntries(d.groups.map((g) => [g.id, g.label]));
  const series = d.groups.map((g) => lineSeries(g.label, d.series[mode][g.id] || [], {
    color: GROUP_COLOR[g.id], lineStyle: { width: g.id === 'C00019' ? 2.6 : 1.6, color: GROUP_COLOR[g.id] }, symbol: 'circle', symbolSize: 5, showSymbol: true,
  }));
  return {
    legend: { top: 0, selected: Object.fromEntries(HIDDEN_BY_DEFAULT.filter((g) => lab[g]).map((g) => [lab[g], false])) },
    grid: { top: 44, left: 48, right: 16, bottom: 28 },
    tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)),
    xAxis: timeAxis(),
    yAxis: valueAxis('%', { scale: true }),
    series,
  };
}

function decOption(dec, t, lang) {
  const cats = [t('price'), t('holdings'), t('interaction'), t('total')];
  const pct = (x) => {
    const b = x.v0;
    return [x.price, x.holdings, x.interaction, x.v1 - x.v0].map((v) => (b ? (100 * v) / b : null));
  };
  return {
    legend: { top: 0 },
    grid: { top: 40, left: 48, right: 16, bottom: 28 },
    tooltip: axisTooltip((v) => `${fmt.signed(v, 2, lang)}%`),
    xAxis: { type: 'category', data: cats, axisLabel: { interval: 0, fontSize: 11, width: 84, overflow: 'break' } },
    yAxis: valueAxis('%', { scale: false }),
    series: [
      barSeries(t('focus'), pct(dec.focus), { itemStyle: { color: tone.wine, borderRadius: 0 }, barGap: '10%', barCategoryGap: '36%', markLine: zeroLine() }),
      barSeries(t('market'), pct(dec.market), { itemStyle: { color: tone.lineStrong, borderRadius: 0 } }),
    ],
  };
}

function dragOption(rows, lang) {
  const r = [...rows].sort((a, b) => a.contrib - b.contrib);
  return {
    grid: { top: 8, left: 140, right: 40, bottom: 28 },
    tooltip: axisTooltip((v) => `${fmt.signed(v, 2, lang)} pp`),
    xAxis: valueAxis('pp', { scale: false }),
    yAxis: { type: 'category', data: r.map((x) => x.name), axisLabel: { width: 130, overflow: 'truncate' } },
    series: [barSeries('', r.map((x) => ({ value: x.contrib, itemStyle: { color: x.contrib < 0 ? tone.red : tone.green } })), { barCategoryGap: '30%' })],
  };
}

function dispOption(rows, lang) {
  const r = [...rows].reverse();
  const cats = r.map((x) => x.label);
  return {
    grid: { top: 8, left: 170, right: 24, bottom: 28 },
    tooltip: {
      trigger: 'item',
      formatter: (p) => {
        const x = r[p.dataIndex];
        return x ? `${x.label}<br/>${fmt.signed(x.beta, 2, lang)} (${fmt.signed(x.lo, 2, lang)} … ${fmt.signed(x.hi, 2, lang)})` : '';
      },
    },
    xAxis: valueAxis('', { scale: false }),
    yAxis: { type: 'category', data: cats, axisLabel: { width: 160, overflow: 'truncate' } },
    series: [
      {
        type: 'custom', name: '95%',
        renderItem: (params, api) => {
          const y = api.coord([0, api.value(0)])[1];
          const lo = api.coord([api.value(1), api.value(0)])[0];
          const hi = api.coord([api.value(2), api.value(0)])[0];
          const st = { stroke: tone.soft, lineWidth: 1.5 };
          return { type: 'group', children: [
            { type: 'line', shape: { x1: lo, y1: y, x2: hi, y2: y }, style: st },
            { type: 'line', shape: { x1: lo, y1: y - 5, x2: lo, y2: y + 5 }, style: st },
            { type: 'line', shape: { x1: hi, y1: y - 5, x2: hi, y2: y + 5 }, style: st },
          ] };
        },
        encode: { x: [1, 2], y: 0 },
        data: r.map((x, i) => [i, x.lo, x.hi]),
        z: 2,
      },
      {
        type: 'scatter', symbolSize: 11, z: 3,
        data: r.map((x, i) => ({ value: [x.beta, i], itemStyle: { color: GROUP_COLOR[x.group] || tone.ink } })),
        markLine: zeroLine(),
      },
    ],
  };
}

function StockLookup({ dates, t, lang }) {
  const [code, setCode] = useState('00700');
  const [input, setInput] = useState('00700');
  const [day, setDay] = useState(dates[dates.length - 1]);
  const params = useMemo(() => ({ code, date: day }), [code, day]);
  const q = useApi('custody/stock', params);
  const submit = () => { const c = input.replace(/\D/g, '').padStart(5, '0'); if (c !== '00000') { if (c === code) q.run(); else setCode(c); } };
  return (
    <Section title={t('secStock')} intro={t('secStockIntro')}>
      <Controls>
        <Field label={t('cCode')} width={140}>
          <input value={input} inputMode="numeric" maxLength={5} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && submit()} aria-label={t('cCode')} />
        </Field>
        <SelectField label={t('cSnap')} value={day} onChange={setDay} width={170} options={[...dates].reverse().map((x) => ({ value: x, label: fmt.date(x, lang) }))} />
        <RunButton onClick={submit} loading={q.loading} ran={!!q.data} label={t('look')} />
      </Controls>
      <Query q={q}>{(s, meta) => (
        <>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact={!q.replay} />
          <p className="muted" style={{ margin: '4px 0 14px' }}>
            <b style={{ color: 'var(--ink)' }}>{s.code} · {s.name}</b> · {fmt.date(s.date, lang)} · {t('issued')} {fmt.int(s.issued, lang)}{isNum(s.price) && <> · {t('px')} HK${fmt.num(s.price, 2, lang)}</>}
          </p>
          <Grid cols="c2">
            <Panel title={t('pGroups')} unit="%">
              <Chart height={260} ariaLabel={t('pGroups')} option={{
                grid: { top: 8, left: 150, right: 40, bottom: 24 },
                tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)),
                xAxis: valueAxis('%', { scale: false }),
                yAxis: { type: 'category', data: [...s.groups].sort((a, b) => a.pct - b.pct).map((g) => g.label), axisLabel: { width: 120, overflow: 'break', fontSize: 11 } },
                series: [barSeries('', [...s.groups].sort((a, b) => a.pct - b.pct).map((g) => ({ value: g.pct, itemStyle: { color: GROUP_COLOR[g.id] || tone.ink } })), {
                  label: { show: true, position: 'right', formatter: (p) => fmt.pct(p.value, 1, lang), color: tone.soft, fontSize: 12 } })],
              }} />
            </Panel>
            <Panel title={t('pHist')} unit="%">
              <Chart height={260} ariaLabel={t('pHist')} option={{
                legend: { top: 0, type: 'scroll' },
                grid: { top: 36, left: 44, right: 12, bottom: 24 },
                tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)),
                xAxis: timeAxis(),
                yAxis: valueAxis('%', { scale: false }),
                series: Object.entries(s.history).filter(([g]) => g !== 'OTHER_A').map(([g, pts]) => lineSeries((s.groups.find((x) => x.id === g) || { label: g }).label, pts, {
                  color: GROUP_COLOR[g], lineStyle: { width: g === 'C00019' ? 2.4 : 1.5, color: GROUP_COLOR[g] }, symbol: 'circle', symbolSize: 4, showSymbol: true })),
              }} />
            </Panel>
          </Grid>
          <Panel title={t('pParts')}>
            <DataTable maxHeight={420} columns={[
              { key: 'pname', label: t('colPart') },
              { key: 'pid', label: t('colId') },
              { key: 'group', label: t('colType'), render: (r) => (s.groups.find((g) => g.id === r.group) || { label: r.group }).label },
              { key: 'shares', label: t('colShares'), num: true, render: (r) => fmt.int(r.shares, lang) },
              { key: 'pct', label: t('colPct'), num: true, render: (r) => fmt.num(r.pct, 2, lang) },
              { key: 'value', label: t('colVal'), num: true, render: (r) => fmt.hkd(r.value, lang, 1) },
            ]} rows={s.participants} rowClass={(r) => (r.pid === 'C00019' ? 'hl' : '')} />
          </Panel>
        </>
      )}</Query>
    </Section>
  );
}

function Displacement({ t, lang }) {
  const q = useApi('custody/displacement', {});
  return (
    <Section id="displacement" title={t('secDisp')} intro={t('secDispIntro')}>
      <Query q={q}>{(d, meta) => (
        <>
          <Statement>{d.statement}</Statement>
          <Grid cols="c2">
            <Panel title={t('pDisp')} unit="pp / pp"><Chart height={290} ariaLabel={t('pDisp')} option={dispOption(d.rows, lang)} /></Panel>
            <Panel title={t('pDisp')}>
              <DataTable columns={[
                { key: 'label', label: t('colType') },
                { key: 'beta', label: t('colBeta'), num: true, render: (r) => fmt.signed(r.beta, 2, lang) },
                { key: 'ci', label: t('colCi'), num: true, render: (r) => `${fmt.signed(r.lo, 2, lang)} … ${fmt.signed(r.hi, 2, lang)}` },
                { key: 'r2', label: t('colR2'), num: true, render: (r) => fmt.num(r.r2_within, 2, lang) },
                { key: 'n', label: t('colObs'), num: true, render: (r) => fmt.int(r.n, lang) },
              ]} rows={d.rows} />
            </Panel>
          </Grid>
          {((meta && meta.notes) || []).map((n, i) => <p key={i} className="muted" style={{ fontSize: 13, marginTop: 10 }}>{n}</p>)}
        </>
      )}</Query>
    </Section>
  );
}

function ModelsTab({ t }) {
  const q = useApi('lab/scorecard', { module: 'custody' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return <Section intro={t('modelsIntro')}>{(q.data.experiments || []).map((e) => <Experiment key={e.id} exp={e} />)}</Section>;
}

const MT = {
  en: {
    fp: { t: 'Footprint', b: 'Each CCASS participant is assigned a type from its ID: C00019 on its own; CSDC\'s two Southbound accounts (A00003 Shanghai, A00004 Shenzhen); other custodians (C-prefixed); brokers (B-prefixed); other clearing accounts; investor participants; and shares outside CCASS (issued shares less the CCASS total). Values use the closing price on each date; constant-price values use the closing price on the end date for every date.',
      s: ['shares of stock i held by type g on date t', 'closing price of stock i on date t', 'issued shares of stock i'] },
    dec: { t: 'Exact decomposition of the change in held value', b: 'The three terms add up to the change with no residual. The price effect is what the starting holdings would have gained or lost; the holdings effect is the value of shares that moved in or out at starting prices; the interaction is shares that moved times the price change.',
      s: ['change in shares held', 'change in price'] },
    act: { t: 'Return gap attributed to stocks', b: 'Weights are taken on the start date. The sum over stocks is the difference between the price return on the account\'s starting holdings and on the market, the "mix" part of the gap. The remaining part of the gap is shares moving in or out relative to the market.',
      s: ['weight of stock i in the account at the start date', 'weight of stock i in the tracked market', 'price return of stock i'] },
    disp: { t: 'Displacement regression', b: 'Changes are between consecutive stored snapshots at least two weeks apart. Stock effects absorb stock-specific trends; period effects absorb anything common to all stocks in a period. Standard errors are clustered by period. Because the shares of all types add up to 100% of issued shares, the slopes across all types sum to −1.',
      s: ['change in the share of issued shares held by type g, percentage points', 'change in the Southbound share', 'stock and period effects'] },
  },
  zh: {
    fp: { t: '持有格局', b: '按 CCASS 参与者编号归类：C00019 单列；中国结算的两个南向账户（A00003 沪股通、A00004 深股通）；其他托管行（C 开头）；券商（B 开头）；其他结算账户；投资者户口持有人；以及不在 CCASS 的股份（已发行股份减 CCASS 合计）。市值按各日期的收盘价计算；按不变价格计算时，每个日期都用截止日的收盘价。',
      s: ['类型 g 在日期 t 持有股票 i 的股数', '股票 i 在日期 t 的收盘价', '股票 i 的已发行股份'] },
    dec: { t: '持有市值变化的精确分解', b: '三项相加正好等于变化，没有残差。价格效应是起始持股的涨跌；持股效应是按起始价格计算的转入转出股份的市值；交叉项是转移的股份乘以价格变化。',
      s: ['持股变化', '价格变化'] },
    act: { t: '把回报差距归到个股', b: '权重取起始日。对所有股票求和，等于账户起始持仓的价格回报与市场回报之差，即差距中的“持仓结构”部分。差距的其余部分是相对市场的股份转入转出。',
      s: ['股票 i 在账户中的起始权重', '股票 i 在跟踪市场中的权重', '股票 i 的价格回报'] },
    disp: { t: '南向增持与其他参与者减持的回归', b: '变化取相邻两个已保存快照之间，间隔至少两周。股票固定效应吸收个股自身的趋势，期间固定效应吸收同一期间所有股票共有的变化。标准误差按期间聚类。由于各类型的持股比例相加等于已发行股份的 100%，各类型斜率之和为 −1。',
      s: ['类型 g 占已发行股份比例的变化，百分点', '南向占比的变化', '股票和期间固定效应'] },
  },
};
const METHODS = [
  ['fp', 'baseline', ['s_{g,t} = \\dfrac{\\sum_i q_{i,g,t}\\,p_{i,t}}{\\sum_i N_{i,t}\\,p_{i,t}}'], ['q_{i,g,t}', 'p_{i,t}', 'N_{i,t}']],
  ['dec', 'enhanced', ['V_1 - V_0 = \\underbrace{\\textstyle\\sum_i q_{i,0}\\,\\Delta p_i}_{\\text{price}} + \\underbrace{\\textstyle\\sum_i p_{i,0}\\,\\Delta q_i}_{\\text{holdings}} + \\underbrace{\\textstyle\\sum_i \\Delta q_i\\,\\Delta p_i}_{\\text{interaction}}'], ['\\Delta q_i', '\\Delta p_i']],
  ['act', 'enhanced', ['\\text{gap}_{\\text{mix}} = \\sum_i \\left(w^{b}_{i} - w^{m}_{i}\\right) r_i'], ['w^{b}_{i}', 'w^{m}_{i}', 'r_i']],
  ['disp', 'enhanced', ['\\Delta s_{i,g,t} = \\beta_g\\,\\Delta s_{i,\\text{SB},t} + \\alpha_i + \\tau_t + \\varepsilon_{i,g,t}', '\\textstyle\\sum_g \\beta_g = -1'], ['\\Delta s_{i,g,t}', '\\Delta s_{i,\\text{SB},t}', '\\alpha_i,\\ \\tau_t']],
];

export default function Custody() {
  const t = useT(T);
  const { lang } = useApp();
  const [p, setP] = useState({});
  const q = useApi('custody/summary', p);
  const [mode, setMode] = useState('constant');
  const mt = MT[lang] || MT.en;

  const kpis = (d) => {
    const k = d.kpis;
    return [
      { label: t('kValue'), value: fmt.hkd(k.focus_value, lang), sub: t('kValueSub', { x: fmt.pct(k.focus_share, 1, lang) }) },
      { label: t('kChg'), value: `${fmt.signed(k.focus_change_pct, 1, lang)}%`, sub: t('kChgSub', { x: `${fmt.signed(k.market_change_pct, 1, lang)}%` }), tone: fmt.sign(k.focus_change_pct) },
      { label: t('kMix'), value: `${fmt.signed(k.gap_mix, 1, lang)} pp`, sub: t('kMixSub', { a: `${fmt.signed(k.book_return_pct, 1, lang)}%`, b: `${fmt.signed(k.market_return_pct, 1, lang)}%` }), tone: fmt.sign(k.gap_mix) },
      { label: t('kFlow'), value: `${fmt.signed(k.gap_flows, 1, lang)} pp`, sub: t('kFlowSub', { x: `${fmt.signed(k.holdings_change_pct, 1, lang)}%` }), tone: fmt.sign(k.gap_flows) },
      { label: t('kSb'), value: fmt.pct(k.csdc_share, 1, lang), sub: t('kSbSub', { x: fmt.signed(k.csdc_share_const_change, 2, lang) }) },
      { label: t('kConst'), value: `${fmt.signed(k.focus_share_const_change, 2, lang)} pp`, sub: t('kConstSub'), tone: fmt.sign(k.focus_share_const_change) },
    ];
  };

  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')} meta={q.meta} notes={false}>
      <Query q={q}>{(d, meta) => (
        <>
          <Controls>
            <SelectField label={t('cBase')} value={d.base} onChange={(v) => setP((s) => ({ ...s, base: v }))} width={170}
              options={d.dates.filter((x) => x < d.date).map((x) => ({ value: x, label: fmt.date(x, lang) }))} />
            <SelectField label={t('cDate')} value={d.date} onChange={(v) => setP((s) => ({ ...s, date: v }))} width={170}
              options={d.dates.filter((x) => x > d.base).map((x) => ({ value: x, label: fmt.date(x, lang) }))} />
            <RunButton onClick={() => q.run()} loading={q.loading} ran={!!q.data} />
          </Controls>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact={!q.replay} />
          <Section>
            <Statement>{d.statement}</Statement>
            <KPIs items={kpis(d)} />
            <div style={{ marginTop: 14 }}><Callout kind="note">{d.note}</Callout></div>
          </Section>
          <ModuleTabs render={{
            results: () => (
              <>
                <Section id="share" title={t('secShare')} intro={t('secShareIntro')} aside={<Segmented label={t('secShare')} value={mode} onChange={setMode} options={[{ value: 'constant', label: t('constant') }, { value: 'actual', label: t('actual') }]} />}>
                  <Panel title={t('pShare')} unit="%"><Chart height={340} ariaLabel={t('pShare')} option={shareOption(d, mode, lang)} /></Panel>
                </Section>
                <Section id="decomposition" title={t('secDec')} intro={t('secDecIntro')}>
                  <Panel title={t('pDec')} unit="%"><Chart height={300} ariaLabel={t('pDec')} option={decOption(d.decomposition, t, lang)} /></Panel>
                </Section>
                <Section title={t('secDrag')} intro={t('secDragIntro')}>
                  <Grid cols="c2">
                    <Panel title={t('pDrag')} unit={t('ppUnit')}><Chart height={380} ariaLabel={t('pDrag')} option={dragOption(d.drags, lang)} /></Panel>
                    <Panel title={t('pDrag')}>
                      <DataTable columns={[
                        { key: 'name', label: t('colStock'), render: (r) => `${r.code} ${r.name}` },
                        { key: 'w_book', label: t('colWb'), num: true, render: (r) => fmt.pct(r.w_book, 1, lang) },
                        { key: 'w_mkt', label: t('colWm'), num: true, render: (r) => fmt.pct(r.w_mkt, 1, lang) },
                        { key: 'ret', label: t('colRet'), num: true, render: (r) => `${fmt.signed(r.ret, 1, lang)}%` },
                        { key: 'contrib', label: t('colCon'), num: true, render: (r) => fmt.signed(r.contrib, 2, lang) },
                      ]} rows={[...d.drags].sort((a, b) => a.contrib - b.contrib)} />
                    </Panel>
                  </Grid>
                </Section>
                <Section title={t('secLeague')} intro={t('secLeagueIntro')}>
                  <DataTable columns={[
                    { key: 'name', label: t('colPart') },
                    { key: 'pid', label: t('colId') },
                    { key: 'group', label: t('colType'), render: (r) => (d.groups.find((g) => g.id === r.group) || { label: r.group }).label },
                    { key: 'value', label: t('colVal'), num: true, render: (r) => fmt.hkd(r.value, lang, 2) },
                    { key: 'share', label: t('colShare'), num: true, render: (r) => fmt.pct(r.share, 2, lang) },
                    { key: 'chg', label: t('colPrev'), num: true, render: (r) => (isNum(r.share_prev) ? fmt.signed(r.share - r.share_prev, 2, lang) : '—') },
                    { key: 'stocks', label: t('colN'), num: true },
                  ]} rows={d.league} rowClass={(r) => (r.pid === 'C00019' ? 'hl' : '')} />
                </Section>
                <StockLookup dates={d.dates} t={t} lang={lang} />
                <Displacement t={t} lang={lang} />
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
      )}</Query>
    </Page>
  );
}
