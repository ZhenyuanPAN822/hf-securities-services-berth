import { useMemo, useState } from 'react';
import { Callout, Chart, Controls, DataTable, Experiment, Field, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query,
  RunButton, Section, SelectField, SliderField, Sources, Statement, axisTooltip, barSeries, fmt, isNum, lineSeries, markX, timeAxis, tone,
  useApi, useApp, useT, valueAxis, zeroLine } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Funds', title: 'Funds and ETFs',
    lede: 'The Hong Kong fund and ETF market from the regulator\'s statistics, who holds ETF units, and how a banded trustee fee on daily NAV behaves, worked through on the Tracker Fund of Hong Kong.',
    kEtf: 'ETFs and L&I products, market value', kEtfSub: '{n} products · {y} on a year earlier', kFlow: 'ETF net flows, year to date', kFlowSub: 'latest quarter {q}',
    kNav: 'HK-domiciled public funds, NAV', kNavSub: '{x} on the quarter', kMmf: 'Money-market fund subscriptions', kMmfSub: 'net, latest quarter; all funds {x}',
    kSb: 'Southbound holdings of ETFs', kSbSub: '{n} ETF Connect ETFs', kConn: 'ETF Connect net flow', kConnSub: 'latest quarter',
    secFee: 'Trustee fee on daily NAV: the Tracker Fund of Hong Kong', secFeeIntro: 'The trustee of Hong Kong\'s largest ETF is paid a fee on its net asset value, charged daily in bands: each slice of the fund pays its own rate, and since September 2025 the average rate is capped at 0.019% a year. The schedule below is the fund\'s published one; change the bands, the cap, the fund size or the market move and run.',
    band: 'Band', bandSize: 'Size, HK$bn', bandRate: 'Rate, % a year', rest: 'remainder', add: 'Add band', remove: 'Remove',
    cNav: 'Fund size, HK$bn', cMove: 'Market move', run: 'Run',
    cCap: 'Cap on the average rate, %', uncapped: 'Bands without the cap',
    kFee: 'Annual fee', kEff: 'Average rate', kMarg: 'Rate on the next dollar', kEl: 'Fee change for a 10% larger fund', kAcc: 'Accrued since {d}',
    pCurve: 'Annual fee and average rate by fund size', fee: 'Annual fee', eff: 'Average rate', here: 'Chosen size',
    pPath: 'TraHK fund size and the annual fee it implies', aum: 'Fund size', feeAnn: 'Annual fee at that size', change: 'Trustee change',
    pMonthly: 'Fee accrued each month', mBefore: 'Before the trustee change on {d}', mAfter: 'From the trustee change', pSplit: 'Change in fund size since {d}', market: 'Market (NAV per unit)', flows: 'Creations − redemptions', inter: 'Both together', totalChg: 'Total',
    hkdm: 'HK$m', hkdbn: 'HK$bn',
    secHold: 'Who holds Hong Kong ETFs', secHoldIntro: 'Southbound investors buy eligible Hong Kong ETFs through ETF Connect, and HKEXnews publishes their holding of each one every day. Where they own a large share, mainland demand drives the ETF\'s creations and redemptions.',
    colEtf: 'ETF', colSb: 'Southbound share', colSbChg: 'Change since {d}', colSbVal: 'Southbound value', colAum: 'Fund value, {d}', colUnits: 'Units since {d}',
    cEtf: 'ETF', pSbShare: 'Southbound share of units', pUnits: 'Units outstanding', sbUnits: 'Held through Southbound', otherUnits: 'Held by others', pCcass: 'Holders by CCASS participant type',
    unreliable: 'The Southbound share of this ETF is too small to infer units outstanding from it.',
    secMkt: 'The fund market', secMktIntro: 'Quarterly statistics from the Securities and Futures Commission. Hong Kong-domiciled funds are authorised unit trusts and mutual funds set up in Hong Kong; listed ETF values count units held in Hong Kong.',
    pNav: 'NAV of Hong Kong-domiciled public funds by type', pFlows: 'Net subscriptions by type, quarterly', pEtfMc: 'HKEX-listed ETFs and L&I products by asset class', pEtfFlow: 'Net flow into listed ETFs and L&I products, quarterly',
    pConn: 'ETF Connect: Southbound net flow and share of turnover', pMrf: 'Mutual Recognition of Funds: net sales, quarterly', mrfHk: 'Hong Kong funds sold in the Mainland', mrfMl: 'Mainland funds sold in Hong Kong',
    usdbn: 'US$bn', share: 'Share of turnover',
    modelsIntro: 'Each comparison names its baseline, error measure and test. Results are shown whichever way they went.', expLoading: 'Running the comparisons',
  },
  zh: {
    crumb: '基金', title: '基金与 ETF',
    lede: '从监管统计看香港基金和 ETF 市场：ETF 份额由谁持有，以及按每日资产净值分档收取的受托费如何变化（以盈富基金为例）。',
    kEtf: 'ETF 及杠杆反向产品市值', kEtfSub: '{n} 只产品 · 同比 {y}', kFlow: 'ETF 年初至今净流入', kFlowSub: '最近一季 {q}',
    kNav: '香港注册公众基金资产净值', kNavSub: '环比 {x}', kMmf: '货币市场基金净认购', kMmfSub: '最近一季；全部基金 {x}',
    kSb: '南向持有的 ETF', kSbSub: '{n} 只 ETF 通合资格 ETF', kConn: 'ETF 通净流入', kConnSub: '最近一季',
    secFee: '按每日资产净值收取的受托费：盈富基金', secFeeIntro: '香港最大的 ETF 按资产净值向受托人支付费用，每日计提、分档收费：基金规模的每一档各按其费率计算；自 2025 年 9 月起，平均费率以每年 0.019% 为上限。下方预设为基金公布的费率；可修改档位、上限、基金规模或市场涨跌，然后点击“运行”。',
    band: '档', bandSize: '档位规模（十亿港元）', bandRate: '年费率 %', rest: '其余部分', add: '增加一档', remove: '删除',
    cNav: '基金规模（十亿港元）', cMove: '市场涨跌', run: '运行',
    cCap: '平均费率上限（%）', uncapped: '不设上限的分档费',
    kFee: '年费', kEff: '平均费率', kMarg: '边际费率', kEl: '基金规模增加 10% 时的费用变化', kAcc: '{d} 起累计计提',
    pCurve: '不同基金规模下的年费和平均费率', fee: '年费', eff: '平均费率', here: '所选规模',
    pPath: '盈富基金规模及对应年费', aum: '基金规模', feeAnn: '该规模下的年费', change: '更换受托人',
    pMonthly: '每月计提的费用', mBefore: '{d} 更换受托人之前', mAfter: '更换受托人之后', pSplit: '{d} 以来基金规模的变化', market: '市场（每单位资产净值）', flows: '申购 − 赎回', inter: '交叉项', totalChg: '合计',
    hkdm: '百万港元', hkdbn: '十亿港元',
    secHold: '香港 ETF 由谁持有', secHoldIntro: '内地投资者经 ETF 通买入合资格的香港 ETF，披露易每天公布南向对每只 ETF 的持有量。南向占比高的 ETF，其申购和赎回主要由内地需求推动。',
    colEtf: 'ETF', colSb: '南向占比', colSbChg: '{d} 以来变化', colSbVal: '南向持有市值', colAum: '基金市值（{d}）', colUnits: '{d} 以来份额变化',
    cEtf: 'ETF', pSbShare: '南向持有份额占比', pUnits: '流通份额', sbUnits: '南向持有', otherUnits: '其他持有人', pCcass: '按 CCASS 参与者类型划分的持有结构',
    unreliable: '这只 ETF 的南向占比过低，无法据此推算流通份额。',
    secMkt: '基金市场', secMktIntro: '证监会季度统计。香港注册基金指在香港设立的认可单位信托及互惠基金；上市 ETF 市值只计在香港持有的份额。',
    pNav: '按类型划分的香港注册公众基金资产净值', pFlows: '按类型划分的季度净认购', pEtfMc: '港交所上市 ETF 及杠杆反向产品，按资产类别', pEtfFlow: '上市 ETF 及杠杆反向产品的季度净流入',
    pConn: 'ETF 通：南向净流入及占成交额的比例', pMrf: '基金互认：季度净销售', mrfHk: '在内地销售的香港基金', mrfMl: '在香港销售的内地基金',
    usdbn: '十亿美元', share: '占成交额',
    modelsIntro: '每项比较都写明基准、误差度量和检验，结果无论好坏都照实列出。', expLoading: '正在运行比较',
  },
};

const TYPE_COLOR = { Index: tone.blue, 'Money Market': tone.teal, Equity: tone.wine, Bond: tone.bronze, Mixed: tone.navy, 'Feeder Funds': tone.muted, 'Commodity and Virtual asset': tone.amber };
const ETF_COLOR = { 'ETF | Equity': tone.wine, 'ETF | Fixed Income & Currency': tone.bronze, 'ETF | Commodity': tone.amber, 'ETF | Virtual Asset': tone.blue, 'ETF | Multi Asset': tone.muted, 'L&I | Sub-total': tone.lineStrong };
const GROUP_COLOR = { C00019: tone.wine, CSDC: tone.blue, CUST: tone.teal, BROKER: tone.bronze, INVESTOR: tone.amber, OTHER_A: tone.muted, OUTSIDE: tone.lineStrong };
const bn = (x) => (isNum(x) ? x / 1e9 : null);
const scale = (pts, k) => (pts || []).map(([d, v]) => [d, isNum(v) ? v / k : null]);

// +US$5.7bn: the sign goes before the currency, as in +HK$88.5bn
const usdBn = (x) => { const s = fmt.signed(x / 1e9, 1); return /^[+−]/.test(s) ? `${s[0]}US$${s.slice(1)}bn` : `US$${s}bn`; };

const DEFAULT_TIERS = [{ size: '15', rate: '0.045' }, { size: '15', rate: '0.030' }, { size: '15', rate: '0.020' }, { size: '', rate: '0.015' }];

function FeeEngine({ t, lang }) {
  const [tiers, setTiers] = useState(DEFAULT_TIERS);
  const [navBn, setNavBn] = useState('');
  const [move, setMove] = useState(0);
  const [cap, setCap] = useState('0.019');
  const [params, setParams] = useState({});
  const q = useApi('funds/fee', params);
  const spec = (ts) => ts.map((x, i) => `${i === ts.length - 1 ? '' : x.size}:${x.rate}`).join(';');
  const run = () => {
    const p = { tiers: spec(tiers), move, cap: Number(cap) > 0 ? Number(cap) : 0 };
    if (navBn !== '') p.nav_bn = Number(navBn);
    if (JSON.stringify(p) === JSON.stringify(params)) q.run(); else setParams(p);
  };
  const setTier = (i, k) => (e) => setTiers((ts) => ts.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)));
  return (
    <Section id="fee" title={t('secFee')} intro={t('secFeeIntro')}>
      <Controls>
        <div className="tier-form" style={{ display: 'grid', gridTemplateColumns: 'auto minmax(64px, 120px) minmax(64px, 120px) auto', gap: '6px 10px', alignItems: 'center', maxWidth: '100%' }}>
          <span className="muted" style={{ fontSize: 13 }}>{t('band')}</span><span className="muted" style={{ fontSize: 13 }}>{t('bandSize')}</span><span className="muted" style={{ fontSize: 13 }}>{t('bandRate')}</span><span />
          {tiers.map((x, i) => [
            <span key={`n${i}`} className="num">{i + 1}</span>,
            i === tiers.length - 1 ? <span key={`s${i}`} className="muted">{t('rest')}</span>
              : <input key={`s${i}`} type="number" min="0" step="1" value={x.size} onChange={setTier(i, 'size')} aria-label={`${t('bandSize')} ${i + 1}`} />,
            <input key={`r${i}`} type="number" min="0" step="0.001" value={x.rate} onChange={setTier(i, 'rate')} aria-label={`${t('bandRate')} ${i + 1}`} />,
            <span key={`b${i}`}>{tiers.length > 1 && <button type="button" className="btn ghost small" onClick={() => setTiers((ts) => ts.filter((_, j) => j !== i))}>{t('remove')}</button>}</span>,
          ])}
          <span /><span><button type="button" className="btn ghost small" onClick={() => setTiers((ts) => [...ts.slice(0, -1), { size: '15', rate: ts[ts.length - 1].rate }, ts[ts.length - 1]])}>{t('add')}</button></span><span /><span />
        </div>
        <Field label={t('cNav')} width={150}>
          <input type="number" min="0" step="1" placeholder={q.data ? fmt.num(bn(q.data.at.latest_aum), 1) : ''} value={navBn} onChange={(e) => setNavBn(e.target.value)} aria-label={t('cNav')} />
        </Field>
        <Field label={t('cCap')} width={130}>
          <input type="number" min="0" step="0.001" value={cap} onChange={(e) => setCap(e.target.value)} aria-label={t('cCap')} />
        </Field>
        <SliderField label={t('cMove')} value={move} onChange={setMove} min={-40} max={40} step={5} format={(v) => `${v > 0 ? '+' : ''}${v}%`} width={220} />
        <RunButton onClick={run} loading={q.loading} ran={!!q.data} label={t('run')} />
      </Controls>
      <Query q={q}>{(d, meta) => (
        <>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact={!q.replay} />
          <Statement>{d.statement}</Statement>
          <KPIs items={[
            { label: t('kFee'), value: lang === 'zh' ? `${fmt.num(d.at.annual / 1e4, 0, lang)} 万港元` : `HK$${fmt.num(d.at.annual / 1e6, 1, lang)}m`, sub: fmt.hkd(d.at.nav, lang, 1) },
            { label: t('kEff'), value: `${fmt.num(d.at.effective, 4, lang)}%` },
            { label: t('kMarg'), value: `${fmt.num(d.at.marginal, 3, lang)}%` },
            { label: t('kEl'), value: `${fmt.signed(10 * d.at.elasticity, 1, lang)}%` },
            { label: t('kAcc', { d: fmt.date(d.since, lang) }), value: lang === 'zh' ? `${fmt.num(d.accrued_since / 1e4, 0, lang)} 万港元` : `HK$${fmt.num(d.accrued_since / 1e6, 1, lang)}m` },
          ]} />
          <Grid cols="c2">
            <Panel title={t('pCurve')} unit={t('hkdm')}>
              <Chart height={320} ariaLabel={t('pCurve')} option={{
                legend: { bottom: 0 }, grid: { top: 28, left: 52, right: 56, bottom: 74 },
                tooltip: { trigger: 'axis', valueFormatter: (v) => fmt.num(v, 2, lang) },
                xAxis: { type: 'value', name: t('hkdbn'), nameLocation: 'middle', nameGap: 24, splitNumber: 4, axisLabel: { hideOverlap: true, formatter: (v) => fmt.num(v, 0, lang) } },
                yAxis: [valueAxis(t('hkdm'), { scale: false }), valueAxis('%', { scale: false, splitLine: { show: false } })],
                series: [
                  lineSeries(t('fee'), d.curve.map(([x, f]) => [x / 1e9, f / 1e6]), { color: tone.wine, lineStyle: { width: 2.4, color: tone.wine }, showSymbol: false,
                    markLine: { symbol: 'none', label: { formatter: t('here'), color: tone.soft }, lineStyle: { color: tone.soft, type: 'dashed' }, data: [{ xAxis: d.at.nav / 1e9 }] } }),
                  lineSeries(t('eff'), d.curve.filter((r) => isNum(r[2])).map(([x, , e]) => [x / 1e9, e]), { yAxisIndex: 1, color: tone.blue, lineStyle: { width: 1.6, color: tone.blue, type: 'dashed' }, showSymbol: false }),
                  ...(d.at.cap ? [lineSeries(t('uncapped'), d.curve.map((r) => [r[0] / 1e9, r[3] / 1e6]), { color: tone.lineStrong, lineStyle: { width: 1.2, color: tone.muted, type: 'dotted' }, showSymbol: false })] : []),
                ],
              }} />
            </Panel>
            <Panel title={t('pPath')} unit={t('hkdbn')}>
              <Chart height={300} ariaLabel={t('pPath')} option={{
                legend: { top: 0 }, grid: { top: 40, left: 52, right: 56, bottom: 28 },
                tooltip: axisTooltip((v) => fmt.num(v, 1, lang)),
                xAxis: timeAxis(),
                yAxis: [valueAxis(t('hkdbn'), { scale: true }), valueAxis(t('hkdm'), { scale: true, splitLine: { show: false } })],
                series: [
                  lineSeries(t('aum'), d.path.map((r) => [r[0], r[1] / 1e9]), { color: tone.navy, lineStyle: { width: 2, color: tone.navy }, showSymbol: false, markLine: markX(d.trustee_change, t('change')) }),
                  lineSeries(t('feeAnn'), d.path.map((r) => [r[0], r[4] / 1e6]), { yAxisIndex: 1, color: tone.wine, lineStyle: { width: 1.6, color: tone.wine }, showSymbol: false }),
                ],
              }} />
            </Panel>
          </Grid>
          <Grid cols="c2">
            <Panel title={t('pMonthly')} unit={t('hkdm')}>
              <Chart height={260} ariaLabel={t('pMonthly')} option={{
                legend: { top: 0 }, grid: { top: 34, left: 48, right: 16, bottom: 28 }, tooltip: axisTooltip((v) => (v == null ? '—' : fmt.num(v, 2, lang))),
                xAxis: timeAxis(), yAxis: valueAxis(t('hkdm'), { scale: false }),
                series: [
                  barSeries(t('mBefore', { d: fmt.date(d.trustee_change, lang) }), d.monthly.filter(([x]) => x < d.trustee_change).map(([x, v]) => [x, v / 1e6]), { color: tone.lineStrong, itemStyle: { color: tone.lineStrong }, barMaxWidth: 14, stack: 'fee' }),
                  barSeries(t('mAfter', { d: fmt.date(d.trustee_change, lang) }), d.monthly.filter(([x]) => x >= d.trustee_change).map(([x, v]) => [x, v / 1e6]), { color: tone.wine, itemStyle: { color: tone.wine }, barMaxWidth: 14, stack: 'fee' }),
                ],
              }} />
            </Panel>
            <Panel title={t('pSplit', { d: fmt.date(d.split.from, lang) })} unit={t('hkdbn')}>
              <Chart height={260} ariaLabel={t('pSplit', { d: '' })} option={{
                grid: { top: 12, left: 48, right: 16, bottom: 40 }, tooltip: axisTooltip((v) => fmt.signed(v, 1, lang)),
                xAxis: { type: 'category', data: [t('market'), t('flows'), t('inter'), t('totalChg')], axisLabel: { interval: 0, fontSize: 11, width: 84, overflow: 'break' } }, yAxis: valueAxis(t('hkdbn'), { scale: false }),
                series: [barSeries('', [d.split.market, d.split.flows, d.split.interaction, d.split.aum1 - d.split.aum0].map((v, i) => ({ value: v / 1e9, itemStyle: { color: i === 3 ? tone.navy : v < 0 ? tone.red : tone.green } })),
                  { barCategoryGap: '40%', markLine: zeroLine(), label: { show: true, position: 'top', formatter: (p) => fmt.signed(p.value, 1, lang), color: tone.soft, fontSize: 12 } })],
              }} />
            </Panel>
          </Grid>
          {(meta.notes || []).map((n, i) => <p key={i} className="muted" style={{ fontSize: 13, marginTop: 6 }}>{n}</p>)}
        </>
      )}</Query>
    </Section>
  );
}

function EtfDetail({ etfs, t, lang }) {
  const [code, setCode] = useState(etfs[0] && etfs[0].code);
  const q = useApi('funds/etf', { code });
  const c = useApi('custody/stock', { code });
  return (
    <>
      <Controls>
        <SelectField label={t('cEtf')} value={code} onChange={setCode} width={360} options={etfs.map((e) => ({ value: e.code, label: `${e.code.slice(1)} ${e.name}` }))} />
      </Controls>
      <Grid cols="c2">
        <Panel title={t('pSbShare')} unit="%">
          {q.data ? <Chart height={260} ariaLabel={t('pSbShare')} option={{
            grid: { top: 12, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: true }),
            series: [lineSeries(t('pSbShare'), q.data.series.pct, { color: tone.blue, lineStyle: { width: 2, color: tone.blue }, showSymbol: false })],
          }} /> : <Loading lines={3} />}
        </Panel>
        <Panel title={t('pUnits')} unit={lang === 'zh' ? '百万份' : 'm units'}>
          {q.data ? (q.data.reliable ? <Chart height={260} ariaLabel={t('pUnits')} option={{
            legend: { top: 0 }, grid: { top: 36, left: 52, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis('', { scale: false }),
            series: [
              lineSeries(t('sbUnits'), scale(q.data.series.holding, 1e6), { color: tone.blue, areaStyle: { opacity: 0.25 }, stack: 'u', showSymbol: false, lineStyle: { width: 1, color: tone.blue } }),
              lineSeries(t('otherUnits'), scale(q.data.series.other, 1e6), { color: tone.lineStrong, areaStyle: { opacity: 0.35 }, stack: 'u', showSymbol: false, lineStyle: { width: 1, color: tone.muted } }),
            ],
          }} /> : <div className="state">{t('unreliable')}</div>) : <Loading lines={3} />}
        </Panel>
      </Grid>
      <Panel title={t('pCcass')} unit="%">
        {c.data ? <Chart height={240} ariaLabel={t('pCcass')} option={{
          grid: { top: 8, left: 160, right: 48, bottom: 24 }, tooltip: axisTooltip((v) => fmt.pct(v, 2, lang)), xAxis: valueAxis('%', { scale: false }),
          yAxis: { type: 'category', data: [...c.data.groups].sort((a, b) => a.pct - b.pct).map((g) => g.label), axisLabel: { width: 120, overflow: 'break', fontSize: 11 } },
          series: [barSeries('', [...c.data.groups].sort((a, b) => a.pct - b.pct).map((g) => ({ value: g.pct, itemStyle: { color: GROUP_COLOR[g.id] || tone.ink } })),
            { label: { show: true, position: 'right', formatter: (p) => fmt.pct(p.value, 1, lang), color: tone.soft, fontSize: 12 } })],
        }} /> : c.error ? <Callout kind="warn">{c.error.message}</Callout> : <Loading lines={3} />}
        {c.data && <p className="muted" style={{ fontSize: 13, margin: '6px 0 0' }}>{fmt.date(c.data.date, lang)} · HKEXnews CCASS</p>}
      </Panel>
    </>
  );
}

function ModelsTab({ t }) {
  const q = useApi('lab/scorecard', { module: 'funds' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return <Section intro={t('modelsIntro')}>{(q.data.experiments || []).map((e) => <Experiment key={e.id} exp={e} />)}</Section>;
}

const MT = {
  en: {
    fee: { t: 'Banded trustee fee', b: 'The fund\'s net asset value is cut into bands; each band is charged its own annual rate and the charges are added. Because the rates fall with size, the average rate falls as the fund grows and the fee rises less than one for one with the fund: the ratio of the marginal to the average rate is the fee\'s elasticity to fund size. A cap on the average rate overrides the bands wherever they would charge more: below that size the fee is the cap times NAV and moves one for one with the fund. The fee accrues every calendar day on that day\'s NAV, and each quarter is held to the cap on its average NAV.',
      s: ['net asset value', 'lower bound, width and annual rate of band k', 'elasticity of the fee to fund size'] },
    split: { t: 'Change in fund size: market and flows', b: 'The same exact three-term split used for custody holdings. Units outstanding times the change in NAV per unit is the market part; NAV per unit times the change in units is net creations; the product of the two changes is the rest.',
      s: ['units outstanding', 'NAV per unit'] },
    units: { t: 'Units outstanding from Southbound data', b: 'HKEXnews publishes each day the number of units held through Southbound Stock Connect and that number as a percentage of units in issue. Dividing one by the other gives units in issue. The percentage has two decimals, so the result is used only where the Southbound share is at least 1% (5% for changes).',
      s: ['units held through Southbound', 'Southbound share of units, %'] },
    e10: { t: 'Weekly creation and redemption forecast', b: 'For ETFs whose median Southbound share before June 2026 was at least 5%, next week\'s percentage change in units is regressed on last week\'s Southbound change in units (as a percentage of units), pooled across ETFs and re-estimated every week with data known at the time. It is scored against no change and against the ETF\'s own last week, out of sample from June 2026.',
      s: ['units outstanding', 'units held through Southbound'] },
  },
  zh: {
    fee: { t: '分档受托费', b: '将基金资产净值分为若干档，每档按其年费率收费，再加总。费率随规模递减，因此基金越大，平均费率越低，费用增幅小于基金规模增幅：边际费率与平均费率之比即费用对规模的弹性。分档收费高于平均费率上限时，改按上限收费：在该临界规模以下，费用等于上限乘以资产净值，与基金规模同比例变动。费用按当天资产净值逐个日历日计提，每季合计不超过按平均资产净值计算的上限。',
      s: ['资产净值', '第 k 档的下限、档位规模和年费率', '费用对基金规模的弹性'] },
    split: { t: '基金规模变化：市场和资金流', b: '与托管持股相同的精确三项分解。流通份额乘每单位资产净值的变化是市场部分；每单位资产净值乘份额变化是净申购；两项变化的乘积是其余部分。',
      s: ['流通份额', '每单位资产净值'] },
    units: { t: '用南向数据推算流通份额', b: '披露易每天公布南向持有的份额及其占已发行份额的百分比，两者相除即得已发行份额。该百分比只有两位小数，因此仅在南向占比不低于 1% 时使用（分析变化时不低于 5%）。',
      s: ['南向持有份额', '南向占比，%'] },
    e10: { t: '每周申购和赎回预测', b: '对 2026 年 6 月前南向占比中位数不低于 5% 的 ETF，把下周份额的百分比变化对上周南向份额变化（占份额百分比）回归，跨 ETF 合并，每周只用当时已知的数据重估。从 2026 年 6 月起进行样本外评分，对照“不变”和“沿用该 ETF 自身上周变化”。',
      s: ['流通份额', '南向持有份额'] },
  },
};
const METHODS = [
  ['fee', 'baseline', ['F(N)=\\sum_k r_k\\,\\min\\!\\big(\\max(N-L_k,0),\\,S_k\\big)', '\\varepsilon=\\dfrac{\\partial F/\\partial N}{F/N}=\\dfrac{r_{\\text{marginal}}}{r_{\\text{average}}}'], ['N', 'L_k,\\ S_k,\\ r_k', '\\varepsilon']],
  ['split', 'baseline', ['A_1-A_0=U_0\\,\\Delta n+n_0\\,\\Delta U+\\Delta U\\,\\Delta n'], ['U', 'n']],
  ['units', 'baseline', ['U_t=\\dfrac{H_t}{\\pi_t/100}'], ['H_t', '\\pi_t']],
  ['e10', 'enhanced', ['\\dfrac{U_{t+5}-U_t}{U_t}=a+b\\,\\dfrac{H_t-H_{t-5}}{U_{t-5}}+\\varepsilon'], ['U_t', 'H_t']],
];

export default function Funds() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('funds/summary', {});
  const mt = MT[lang] || MT.en;
  const kpis = (k) => [
    { label: t('kEtf'), value: fmt.hkd(k.etf_mcap, lang, 0), sub: t('kEtfSub', { n: k.etf_products, y: `${fmt.signed(k.etf_mcap_yoy, 1, lang)}%` }) },
    { label: t('kFlow'), value: fmt.hkd(k.etf_flow_ytd, lang, 1, true), sub: t('kFlowSub', { q: fmt.hkd(k.etf_flow_q, lang, 1, true) }), tone: fmt.sign(k.etf_flow_q) },
    { label: t('kNav'), value: lang === 'zh' ? `${fmt.num(k.fund_nav_usd / 1e8, 0, lang)} 亿美元` : `US$${fmt.num(k.fund_nav_usd / 1e9, 0, lang)}bn`, sub: t('kNavSub', { x: `${fmt.signed(k.fund_nav_qoq, 1, lang)}%` }), tone: fmt.sign(k.fund_nav_qoq) },
    { label: t('kMmf'), value: lang === 'zh' ? `${fmt.signed(k.mmf_flow_q_usd / 1e8, 0, lang)} 亿美元` : usdBn(k.mmf_flow_q_usd), sub: t('kMmfSub', { x: lang === 'zh' ? `${fmt.signed(k.fund_flow_q_usd / 1e8, 0, lang)} 亿美元` : usdBn(k.fund_flow_q_usd) }) },
    { label: t('kSb'), value: fmt.hkd(k.sb_etf_value, lang, 1), sub: t('kSbSub', { n: k.sb_etf_n }) },
    { label: t('kConn'), value: fmt.hkd(k.etf_connect_flow_q, lang, 1, true), sub: t('kConnSub'), tone: fmt.sign(k.etf_connect_flow_q) },
  ];
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')} meta={q.meta} notes={false}>
      <Query q={q}>{(d, meta) => (
        <>
          <Section>
            <Statement>{d.statement}</Statement>
            <KPIs items={kpis(d.kpis)} />
          </Section>
          <ModuleTabs render={{
            results: () => (
              <>
                <FeeEngine t={t} lang={lang} />
                <Section title={t('secHold')} intro={t('secHoldIntro')}>
                  <DataTable maxHeight={420} columns={[
                    { key: 'name', label: t('colEtf'), render: (r) => `${r.code.slice(1)} ${r.name}` },
                    { key: 'pct', label: t('colSb'), num: true, render: (r) => fmt.pct(r.pct, 1, lang) },
                    { key: 'pct_chg', label: t('colSbChg', { d: fmt.date(d.base_date, lang) }), num: true, render: (r) => (isNum(r.pct_chg) ? fmt.signed(r.pct_chg, 1, lang) : '—') },
                    { key: 'sb_value', label: t('colSbVal'), num: true, render: (r) => fmt.hkd(r.sb_value, lang, 1) },
                    { key: 'aum', label: t('colAum', { d: fmt.date(d.kpis.sb_date, lang) }), num: true, render: (r) => fmt.hkd(r.aum, lang, 1) },
                    { key: 'units', label: t('colUnits', { d: fmt.date(d.base_date, lang) }), num: true, render: (r) => (isNum(r.units_chg_pct) ? `${fmt.signed(r.units_chg_pct, 1, lang)}%` : '—') },
                  ]} rows={d.etfs} />
                  <p className="muted" style={{ fontSize: 13 }}>{(meta.notes || [])[0]}</p>
                  <EtfDetail etfs={d.etfs} t={t} lang={lang} />
                </Section>
                <Section id="market" title={t('secMkt')} intro={t('secMktIntro')}>
                  <Grid cols="c2">
                    <Panel title={t('pNav')} unit={t('usdbn')}>
                      <Chart height={300} ariaLabel={t('pNav')} option={{
                        legend: { top: 0, type: 'scroll' }, grid: { top: 40, left: 48, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('usdbn'), { scale: false }),
                        series: d.nav_by_type.types.map((ty) => lineSeries(ty.label, scale(d.nav_by_type.series[ty.id], 1e9), { stack: 'n', areaStyle: { opacity: 0.8 }, color: TYPE_COLOR[ty.id], lineStyle: { width: 0.5, color: TYPE_COLOR[ty.id] }, showSymbol: false })),
                      }} />
                    </Panel>
                    <Panel title={t('pFlows')} unit={t('usdbn')}>
                      <Chart height={300} ariaLabel={t('pFlows')} option={{
                        legend: { top: 0, type: 'scroll' }, grid: { top: 40, left: 48, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.signed(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('usdbn'), { scale: false }),
                        series: d.flows_by_type.types.map((ty) => barSeries(ty.label, scale(d.flows_by_type.series[ty.id], 1e9), { stack: 'f', itemStyle: { color: TYPE_COLOR[ty.id], borderRadius: 0 }, barMaxWidth: 16 })),
                      }} />
                    </Panel>
                    <Panel title={t('pEtfMc')} unit={t('hkdbn')}>
                      <Chart height={300} ariaLabel={t('pEtfMc')} option={{
                        legend: { top: 0, type: 'scroll' }, grid: { top: 40, left: 48, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('hkdbn'), { scale: false }),
                        series: Object.keys(ETF_COLOR).filter((k) => d.etf.mcap[k]).map((k) => barSeries(d.etf.labels[k], scale(d.etf.mcap[k], 1e9), { stack: 'e', itemStyle: { color: ETF_COLOR[k], borderRadius: 0 }, barMaxWidth: 18 })),
                      }} />
                    </Panel>
                    <Panel title={t('pEtfFlow')} unit={t('hkdbn')}>
                      <Chart height={300} ariaLabel={t('pEtfFlow')} option={{
                        grid: { top: 16, left: 48, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.signed(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('hkdbn'), { scale: false }),
                        series: [barSeries('', scale(d.etf.flow, 1e9).map(([x, v]) => ({ value: [x, v], itemStyle: { color: v < 0 ? tone.red : tone.green } })), { barMaxWidth: 18, markLine: zeroLine() })],
                      }} />
                    </Panel>
                    <Panel title={t('pConn')} unit={t('hkdbn')}>
                      <Chart height={300} ariaLabel={t('pConn')} option={{
                        legend: { top: 0 }, grid: { top: 40, left: 48, right: 48, bottom: 28 }, tooltip: { trigger: 'axis' }, xAxis: timeAxis(),
                        yAxis: [valueAxis(t('hkdbn'), { scale: false }), valueAxis('%', { scale: false, splitLine: { show: false } })],
                        series: [
                          barSeries(t('kConn'), scale(d.connect.net_flow, 1e3).map(([x, v]) => ({ value: [x, v], itemStyle: { color: v < 0 ? tone.red : tone.green } })), { barMaxWidth: 18 }),
                          lineSeries(t('share'), (d.connect.southbound_share_of_turnover || []).map(([x, v]) => [x, 100 * v]), { yAxisIndex: 1, color: tone.blue, lineStyle: { width: 2, color: tone.blue } }),
                        ],
                      }} />
                    </Panel>
                    <Panel title={t('pMrf')} unit={lang === 'zh' ? '十亿元人民币' : 'RMB bn'}>
                      <Chart height={300} ariaLabel={t('pMrf')} option={{
                        legend: { top: 0 }, grid: { top: 40, left: 48, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.signed(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis('', { scale: false }),
                        series: [
                          barSeries(t('mrfHk'), scale(d.mrf.HK, 1e9), { itemStyle: { color: tone.wine, borderRadius: 0 }, barMaxWidth: 10 }),
                          barSeries(t('mrfMl'), scale(d.mrf.Mainland, 1e9), { itemStyle: { color: tone.lineStrong, borderRadius: 0 }, barMaxWidth: 10 }),
                        ],
                      }} />
                    </Panel>
                  </Grid>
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
      )}</Query>
    </Page>
  );
}
