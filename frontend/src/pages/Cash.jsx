import { useState } from 'react';
import { Callout, Chart, Controls, DataTable, Experiment, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query, RunButton,
  Section, SliderField, Sources, Statement, axisTooltip, fmt, isNum, lineSeries, markX, timeAxis, tone, useApi, useApp, useT, valueAxis } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Client cash', title: 'Client cash and Hong Kong dollar rates',
    lede: 'Custody and fund clients leave cash with their bank, and the interest margin on it moves with HIBOR. This page follows Hong Kong dollar liquidity, the shift of deposits into US dollars, and how much of a rate move reaches deposit costs.',
    kOn: 'Overnight HIBOR', kOnSub: '1M {x}', kGap: 'Overnight HIBOR − US rate', kGapSub: 'average this year; last year {x}', kSpk: 'Days up 25 bp or more', kSpkSub: 'this year',
    kAb: 'Aggregate balance', kUsd: 'USD share of deposits', kUsdSub: 'HKD {x} · {d}', kComp: 'Composite deposit rate', kCompSub: '{d}',
    secLiq: 'Liquidity and period ends', secLiqIntro: 'Overnight HIBOR jumps in the last days of each month, quarter and year; before FINI started on 22 November 2023 it also jumped when large share offerings tied up cash. The aggregate balance is the banking system\'s cushion of HKD reserves.',
    pRates: 'Overnight and one-month HIBOR against the US overnight rate', on: 'Overnight HIBOR', m1: 'One-month HIBOR', us: 'US overnight (SOFR)', pAb: 'Aggregate balance', hkdbn: 'HK$bn',
    secDep: 'Deposits are moving into US dollars', secDepIntro: 'Share of customer deposits at all authorised institutions by currency. Client cash held in US dollars earns a US-dollar margin rather than a Hong Kong-dollar one.',
    pDep: 'Customer deposits by currency', hkd: 'Hong Kong dollar', usd: 'US dollar', oth: 'Other currencies',
    secPass: 'How deposit costs follow HIBOR', secPassIntro: 'The composite interest rate is the average cost of retail banks\' interest-bearing Hong Kong dollar funding. It follows one-month HIBOR with a lag and only partly.',
    pPass: 'Composite deposit rate and one-month HIBOR', comp: 'Composite rate', basis: 'HKMA change of basis, Jun 2019', crossed: 'US dollars overtake',
    secNii: 'What a rate move does to interest on client cash', secNiiIntro: 'A static, one-year view: the balance and its currency mix stay as they are, and the bank keeps the part of each rate move it does not pass to clients. This is how banks report interest-income sensitivity in their accounts.',
    cBal: 'Client cash, HK$bn', cShare: 'Share in HKD', cBh: 'HKD pass-through to clients', cBu: 'USD pass-through to clients', cSh: 'HKD rate move', cSu: 'USD rate move', bp: 'bp',
    pNii: 'Change in a year\'s interest income by HKD share', nii: 'Change in interest income',
    modelsIntro: 'Each comparison names its baseline, error measure and test. Results are shown whichever way they went.', expLoading: 'Running the comparisons',
    win: 'Window', days: 'Days', full: 'Calendar and liquidity', cal: 'Calendar only', zero: 'No change', ardl: 'ARDL', stat: 'Static beta',
  },
  zh: {
    crumb: '客户现金', title: '客户现金与港元利率',
    lede: '托管和基金客户把现金存放在银行，这部分现金的息差随 HIBOR 变动。本页跟踪港元流动性、存款向美元的转移，以及利率变动有多少传导至存款成本。',
    kOn: '隔夜 HIBOR', kOnSub: '1 个月 {x}', kGap: '隔夜 HIBOR − 美元利率', kGapSub: '今年平均；去年 {x}', kSpk: '单日升 25 基点以上', kSpkSub: '今年天数',
    kAb: '总结余', kUsd: '美元存款占比', kUsdSub: '港元 {x} · {d}', kComp: '综合存款利率', kCompSub: '{d}',
    secLiq: '流动性与期末效应', secLiqIntro: '隔夜 HIBOR 在每月、每季和年末的最后几天跳升；2023 年 11 月 22 日 FINI 推出之前，大型新股占用资金时也会跳升。总结余是银行体系港元储备的缓冲。',
    pRates: '隔夜及 1 个月 HIBOR 与美元隔夜利率', on: '隔夜 HIBOR', m1: '1 个月 HIBOR', us: '美元隔夜（SOFR）', pAb: '总结余', hkdbn: '十亿港元',
    secDep: '存款在转向美元', secDepIntro: '全部认可机构客户存款的币种结构。以美元持有的客户现金赚取的是美元息差，而不是港元息差。',
    pDep: '按币种划分的客户存款', hkd: '港元', usd: '美元', oth: '其他货币',
    secPass: '存款成本如何跟随 HIBOR', secPassIntro: '综合利率是零售银行计息港元资金的平均成本。它跟随 1 个月 HIBOR 变动，但有滞后，而且只是部分跟随。',
    pPass: '综合存款利率和 1 个月 HIBOR', comp: '综合利率', basis: '金管局 2019 年 6 月口径变更', crossed: '美元超过港元',
    secNii: '利率变动对客户现金利息的影响', secNiiIntro: '静态的一年期算法：余额和币种结构保持不变，利率变动中没有传导给客户的部分由银行留存。银行在财务报告中披露的利息收入敏感度即按此方法计算。',
    cBal: '客户现金（十亿港元）', cShare: '港元占比', cBh: '港元传给客户的比例', cBu: '美元传给客户的比例', cSh: '港元利率变动', cSu: '美元利率变动', bp: '基点',
    pNii: '不同港元占比下一年利息收入的变化', nii: '利息收入变化',
    modelsIntro: '每项比较都写明基准、误差度量和检验，结果无论好坏都照实列出。', expLoading: '正在运行比较',
    win: '窗口', days: '天数', full: '日历加流动性', cal: '仅含日历项', zero: '不变', ardl: 'ARDL', stat: '静态 beta',
  },
};

function Nii({ t, lang }) {
  const [p, setP] = useState({ balance_bn: 100, hkd_share: 50, beta_hkd: 50, beta_usd: 70, shock_hkd: 100, shock_usd: 100 });
  const [run, setRun] = useState(p);
  const q = useApi('cash/nii', run);
  const set = (k) => (v) => setP((s) => ({ ...s, [k]: v }));
  return (
    <Section title={t('secNii')} intro={t('secNiiIntro')}>
      <Controls>
        <SliderField label={t('cBal')} value={p.balance_bn} onChange={set('balance_bn')} min={10} max={1000} step={10} format={(v) => fmt.num(v, 0, lang)} width={200} />
        <SliderField label={t('cShare')} value={p.hkd_share} onChange={set('hkd_share')} min={0} max={100} step={5} format={(v) => `${v}%`} width={170} />
        <SliderField label={t('cBh')} value={p.beta_hkd} onChange={set('beta_hkd')} min={0} max={100} step={5} format={(v) => `${v}%`} width={170} />
        <SliderField label={t('cBu')} value={p.beta_usd} onChange={set('beta_usd')} min={0} max={100} step={5} format={(v) => `${v}%`} width={170} />
        <SliderField label={t('cSh')} value={p.shock_hkd} onChange={set('shock_hkd')} min={-200} max={200} step={25} format={(v) => `${v > 0 ? '+' : ''}${v} ${t('bp')}`} width={170} />
        <SliderField label={t('cSu')} value={p.shock_usd} onChange={set('shock_usd')} min={-200} max={200} step={25} format={(v) => `${v > 0 ? '+' : ''}${v} ${t('bp')}`} width={170} />
        <RunButton onClick={() => (JSON.stringify(p) === JSON.stringify(run) ? q.run() : setRun(p))} loading={q.loading} ran={!!q.data} />
      </Controls>
      <Query q={q}>{(d, meta) => (
        <>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact />
          <Statement>{d.statement}</Statement>
          <Panel title={t('pNii')} unit={t('hkdbn')}>
            <Chart height={260} ariaLabel={t('pNii')} option={{
              grid: { top: 16, left: 52, right: 16, bottom: 36 }, tooltip: axisTooltip((v) => fmt.signed(v, 2, lang)),
              xAxis: { type: 'value', name: t('cShare'), nameLocation: 'middle', nameGap: 24, min: 0, max: 100, axisLabel: { formatter: (v) => `${v}%` } },
              yAxis: valueAxis(t('hkdbn'), { scale: false }),
              series: [lineSeries(t('nii'), d.grid.map((g) => [g.share, g.total / 1e9]), { color: tone.wine, lineStyle: { width: 2.2, color: tone.wine },
                markLine: { symbol: 'none', lineStyle: { color: tone.soft, type: 'dashed' }, label: { show: false }, data: [{ xAxis: run.hkd_share }] } })],
            }} />
          </Panel>
        </>
      )}</Query>
    </Section>
  );
}

function ModelsTab({ t, lang }) {
  const q = useApi('lab/scorecard', { module: 'cash' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return (
    <Section intro={t('modelsIntro')}>
      {(q.data.experiments || []).map((e) => (
        <Experiment key={e.id} exp={e}>
          {e.status === 'ok' && e.windows && e.id === 'cash.hibor_forecast' && (
            <DataTable columns={[{ key: 'window', label: t('win') }, { key: 'n', label: t('days'), num: true },
              { key: 'rmse_full', label: `${t('full')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_full, 2, lang) },
              { key: 'rmse_cal', label: `${t('cal')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_cal, 2, lang) },
              { key: 'rmse_zero', label: `${t('zero')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_zero, 2, lang) }]} rows={e.windows} />
          )}
          {e.status === 'ok' && e.windows && e.id === 'cash.passthrough' && (
            <>
              <DataTable columns={[{ key: 'window', label: t('win') }, { key: 'n', label: lang === 'zh' ? '月数' : 'Months', num: true },
                { key: 'rmse_ardl', label: `${t('ardl')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_ardl, 1, lang) },
                { key: 'rmse_static', label: `${t('stat')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_static, 1, lang) },
                { key: 'rmse_zero', label: `${t('zero')} (bp)`, num: true, render: (r) => fmt.num(r.rmse_zero, 1, lang) }]} rows={e.windows} />
              {e.path && <div style={{ marginTop: 12 }}><Panel title={t('pPass')} unit="%"><Chart height={260} ariaLabel={t('pPass')} option={{
                legend: { top: 0 }, grid: { top: 40, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false }),
                series: [
                  lineSeries(t('comp'), e.path.map((r) => [r[0], r[1]]), { color: tone.ink, lineStyle: { width: 2.4, color: tone.ink } }),
                  lineSeries(t('ardl'), e.path.map((r) => [r[0], r[2]]), { color: tone.wine, lineStyle: { width: 1.6, color: tone.wine, type: 'dashed' } }),
                  lineSeries(t('stat'), e.path.map((r) => [r[0], r[3]]), { color: tone.blue, lineStyle: { width: 1.6, color: tone.blue, type: 'dashed' } }),
                ],
              }} /></Panel></div>}
            </>
          )}
          {e.status === 'ok' && e.coefficients && (
            <DataTable columns={[{ key: 'term', label: lang === 'zh' ? '项' : 'Term', render: (r) => r.label || r.term },
              { key: 'published', label: lang === 'zh' ? '公布值' : 'Published', num: true, render: (r) => fmt.signed(r.published, 1, lang) },
              { key: 'estimate', label: lang === 'zh' ? '重估' : 'Re-estimated', num: true, render: (r) => fmt.signed(r.estimate, 1, lang) },
              { key: 'ci', label: '95%', num: true, render: (r) => `${fmt.signed(r.lo, 1, lang)} … ${fmt.signed(r.hi, 1, lang)}` }]} rows={e.coefficients} />
          )}
        </Experiment>
      ))}
    </Section>
  );
}

const MT = {
  en: {
    e1: { t: 'Overnight HIBOR regression', b: 'Daily change in overnight HIBOR on mutually exclusive year-, quarter- and month-end flags (as in the memorandum\'s footnote 29: the last five trading days of December, and the last three of the other quarter ends and of other months), the previous day\'s change in the log aggregate balance, the change in the US overnight rate, an error-correction term in the levels of HIBOR and the US rate, and the previous day\'s change. The rebuild re-estimates it on 2016–2025 as in the memorandum, with its dividend-season and FINI flags. It leaves out the memorandum\'s IPO subscription terms (built from Bloomberg and HKEX IPO documents) and the Bloomberg USD/HKD risk reversal, and the changes in the Hang Seng Index, Southbound flows and HKEX turnover, which are not in Berth\'s data. The forecast version drops the same-day US change, re-estimates every day and forecasts the next day from January 2021. It uses the previous day\'s US overnight rate, which New York publishes on the morning of the forecast day, several hours after the Hong Kong fixing it is used to forecast.',
      s: ['overnight HIBOR, bp', 'period-end flags', 'aggregate balance', 'US overnight rate: SOFR, EFFR before April 2018'] },
    e2: { t: 'Deposit-cost pass-through', b: 'Monthly composite interest rate on one-month HIBOR, with a lag of both, estimated on 2006–2021. A version with a flag for the HKMA\'s June 2019 change of basis is run as a robustness check. From January 2022 the model is run forward on the HIBOR path that actually happened, starting from the December 2021 deposit cost. The static alternative moves the deposit cost by a fixed share of the change in HIBOR.',
      s: ['composite interest rate, %', 'one-month HIBOR, monthly average, %', 'long-run pass-through'] },
    nii: { t: 'Static interest-income sensitivity', b: 'Balance × currency share × (1 − pass-through) × rate move, for a year, with nothing else changing. It ignores hedges, repricing lags and any change in balances, which is why banks\' published sensitivities differ from it.', s: ['balance in currency c', 'pass-through to clients', 'rate move'] },
  },
  zh: {
    e1: { t: '隔夜 HIBOR 回归', b: '隔夜 HIBOR 日变化，对互斥的年末、季末、月末标记（按备忘录脚注 29：12 月最后五个交易日，其他季末和其他月份最后三个交易日）、前一天总结余对数变化、美元隔夜利率变化、HIBOR 与美元利率水平的误差修正项，以及前一天的变化回归。复算版本按备忘录在 2016–2025 年重估，含派息季和 FINI 标记；不含备忘录的 IPO 认购项（取自彭博和港交所 IPO 文件）和彭博的美元兑港元风险逆转，也不含恒生指数、南向资金和港交所成交额的变化（Berth 的数据里没有）。预测版本去掉同日美元变化，每日重估，从 2021 年 1 月起预测次日。它用前一天的美元隔夜利率，而纽约在预测当天早上才公布这个利率，比所预测的香港定盘晚几个小时。',
      s: ['隔夜 HIBOR，基点', '期末标记', '总结余', '美元隔夜利率：SOFR，2018 年 4 月前用 EFFR'] },
    e2: { t: '存款成本传导', b: '月度综合利率对 1 个月 HIBOR 回归，含两者的滞后项，用 2006–2021 年数据估计；另跑一个加入金管局 2019 年 6 月口径变更标记的版本作稳健性检验。从 2022 年 1 月起，以 2021 年 12 月的存款成本为起点，沿实际发生的 HIBOR 路径向前推算。静态模型按 HIBOR 变化的固定比例调整存款成本。',
      s: ['综合利率，%', '1 个月 HIBOR 月均，%', '长期传导'] },
    nii: { t: '静态利息收入敏感度', b: '余额 × 币种占比 ×（1 − 传导比例）× 利率变动，一年期，其他不变。它不考虑对冲、重定价滞后和余额变化，所以和银行公布的敏感度不同。', s: ['币种 c 的余额', '传给客户的比例', '利率变动'] },
  },
};
const METHODS = [
  ['e1', 'enhanced', ['\\Delta h_t=c+\\gamma_Y YE_t+\\gamma_Q QE_t+\\gamma_M ME_t+\\lambda\\,\\Delta\\ln AB_{t-1}+\\theta\\,\\Delta u_t+\\alpha_1 h_{t-1}+\\alpha_2 u_{t-1}+\\phi\\,\\Delta h_{t-1}+\\varepsilon_t'], ['h_t', 'YE_t,QE_t,ME_t', 'AB_t', 'u_t'], { text: 'Cheung, Luk and Yip (2026), HKMA Research Memorandum 04/2026', url: 'https://www.hkma.gov.hk/media/eng/publication-and-research/research/research-memorandums/2026/RM04.pdf' }],
  ['e2', 'enhanced', ['d_t=a+b_0h_t+b_1h_{t-1}+\\rho\\,d_{t-1}', '\\beta_{LR}=\\dfrac{b_0+b_1}{1-\\rho}'], ['d_t', 'h_t', '\\beta_{LR}'], { text: 'Dias and Scott (2025), FEDS 2025-083', url: 'https://doi.org/10.17016/FEDS.2025.083' }],
  ['nii', 'baseline', ['\\Delta NII=\\sum_c B_c\\,(1-\\beta_c)\\,\\Delta r_c'], ['B_c', '\\beta_c', '\\Delta r_c']],
];

export default function Cash() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('cash/summary', {});
  const mt = MT[lang] || MT.en;
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')} meta={q.meta}>
      <Query q={q}>{(d, meta) => {
        const k = d.kpis;
        return (
          <>
            <Section>
              <Statement>{d.statement}</Statement>
              <KPIs items={[
                { label: t('kOn'), value: `${fmt.num(k.hibor_on, 2, lang)}%`, sub: t('kOnSub', { x: `${fmt.num(k.hibor_1m, 2, lang)}%` }) },
                { label: t('kGap'), value: `${fmt.signed(k.gap_ytd, 0, lang)} bp`, sub: t('kGapSub', { x: `${fmt.signed(k.gap_prev, 0, lang)} bp` }) },
                { label: t('kSpk'), value: fmt.int(k.spikes_ytd, lang), sub: t('kSpkSub') },
                { label: t('kAb'), value: fmt.hkd(k.ab, lang, 1) },
                { label: t('kUsd'), value: fmt.pct(k.usd_share, 1, lang), sub: t('kUsdSub', { x: fmt.pct(k.hkd_share, 1, lang), d: fmt.date(k.dep_month, lang) }) },
                { label: t('kComp'), value: `${fmt.num(k.composite, 2, lang)}%`, sub: t('kCompSub', { d: fmt.date(k.composite_month, lang) }) },
              ]} />
            </Section>
            <ModuleTabs render={{
              results: () => (
                <>
                  <Section title={t('secLiq')} intro={t('secLiqIntro')}>
                    <Grid cols="c2">
                      <Panel title={t('pRates')} unit="%">
                        <Chart height={300} ariaLabel={t('pRates')} option={{
                          legend: { top: 0 }, grid: { top: 40, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false }),
                          series: [
                            lineSeries(t('on'), d.daily.hibor, { color: tone.wine, lineStyle: { width: 1.2, color: tone.wine }, showSymbol: false }),
                            lineSeries(t('m1'), d.daily.hibor1m, { color: tone.navy, lineStyle: { width: 2, color: tone.navy }, showSymbol: false }),
                            lineSeries(t('us'), d.daily.us, { color: tone.blue, lineStyle: { width: 1.6, color: tone.blue, type: 'dashed' }, showSymbol: false }),
                          ],
                        }} />
                      </Panel>
                      <Panel title={t('pAb')} unit={t('hkdbn')}>
                        <Chart height={300} ariaLabel={t('pAb')} option={{
                          grid: { top: 16, left: 52, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('hkdbn'), { scale: false }),
                          series: [lineSeries(t('pAb'), d.ab.map(([x, v]) => [x, v / 1e9]), { color: tone.teal, areaStyle: { opacity: 0.15 }, lineStyle: { width: 1.6, color: tone.teal }, showSymbol: false })],
                        }} />
                      </Panel>
                    </Grid>
                  </Section>
                  <Section id="deposits" title={t('secDep')} intro={t('secDepIntro')}>
                    <Panel title={t('pDep')} unit="%">
                      <Chart height={280} ariaLabel={t('pDep')} option={{
                        legend: { top: 0 }, grid: { top: 40, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.pct(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false }),
                        series: [
                          lineSeries(t('hkd'), d.shares.hkd, { color: tone.wine, lineStyle: { width: 2.2, color: tone.wine }, showSymbol: false }),
                          lineSeries(t('usd'), d.shares.usd, { color: tone.blue, lineStyle: { width: 2.2, color: tone.blue }, showSymbol: false, ...(k.first_cross ? { markLine: markX(k.first_cross, t('crossed')) } : {}) }),
                          lineSeries(t('oth'), d.shares.other, { color: tone.muted, lineStyle: { width: 1.4, color: tone.muted }, showSymbol: false }),
                        ],
                      }} />
                    </Panel>
                  </Section>
                  <Section title={t('secPass')} intro={t('secPassIntro')}>
                    <Panel title={t('pPass')} unit="%">
                      <Chart height={280} ariaLabel={t('pPass')} option={{
                        legend: { top: 0 }, grid: { top: 40, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false }),
                        series: [
                          lineSeries(t('m1'), d.hibor_m, { color: tone.lineStrong, lineStyle: { width: 1.4, color: tone.muted }, showSymbol: false }),
                          lineSeries(t('comp'), d.composite, { color: tone.ink, lineStyle: { width: 2.2, color: tone.ink }, showSymbol: false, markLine: markX(d.basis_break, t('basis')) }),
                        ],
                      }} />
                    </Panel>
                  </Section>
                  <Nii t={t} lang={lang} />
                </>
              ),
              models: () => <ModelsTab t={t} lang={lang} />,
              methods: () => (
                <Section>
                  {METHODS.map(([id, tier, formulas, syms, ref]) => (
                    <Method key={id} title={mt[id].t} tier={tier} formulas={formulas} symbols={syms.map((s, i) => [s, mt[id].s[i]])} reference={ref}><p>{mt[id].b}</p></Method>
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
