import { useMemo, useState } from 'react';
import { C19Note, Callout, Chart, Controls, DataTable, Experiment, Field, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query, RunButton,
  Section, Segmented, Sources, Statement, axisTooltip, fmt, isNum, lineSeries, timeAxis, tone, useApi, useApp, useT, valueAxis } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Settlement and lending', title: 'Settlement, T+1 and securities lending',
    lede: 'Hong Kong moves its cash market from T+2 to T+1, targeted for the second half of 2028 subject to market readiness and regulatory approval (HKEX consultation conclusions, para. 24). This page counts how much working time clients in each city lose before each deadline, follows how CCASS settles today, and sets reportable short positions against the shares custodians hold.',
    kS: 'Settled on the due day', kSSub: 'CNS stock positions, {d}', kSI: 'Settlement instructions a day', kNet: 'CNS money after netting', kNetSub: 'from {x} gross', kShort: 'Reportable short positions', kShortSub: '{d}', kRatio: 'Short positions / custodian holdings', kRatioSub: '150 largest stocks',
    secT1: 'Working hours to each deadline', secT1Intro: 'Hours inside each city\'s 09:00–18:00 working day between the end of the Hong Kong closing auction on trade day T and each deadline on settlement day S. Times from HKEX\'s T+1 Information Paper (16 Oct 2026) and CLS\'s cut-off for next-day instructions.',
    day: 'Trade day', season: 'Clocks', winter: 'Winter time', summer: 'Summer time', days: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
    pHours: 'Working hours before the deadline', t2: 'T+2 (now)', t1: 'T+1', hours: 'hours',
    cDeadline: 'Deadline', cZone: 'Client in', cT2: 'T+2', cT1: 'T+1', cCut: 'Lost',
    short: { fx: 'FX into CLS', stock: 'Stock for the last CNS run', money: 'CHATS payment cut-off' }, arrow: 'Working hours, T+2 → T+1',
    sameCut: 'Under T+1 every deadline comes one working day sooner, so a client in each city loses the same {h} working hours (one 09:00–18:00 day) before each of them.',
    cNow: 'Now (T+2)', cNext: 'Under T+1', notIn: 'not in this schedule', showAll: 'Show all {n} steps', showChanged: 'Show only the {n} that change',
    tlNote: '{d} other steps keep their time of day and move one day earlier; {u} do not change.',
    pTimeline: 'CCASS timetable, current and T+1', cRegime: 'Schedule', cEvent: 'Event', cTime: 'Time (HKT)', cDay: 'Day', cPage: 'Source page',
    secCcass: 'How CCASS settles today', secCcassIntro: 'HKEX\'s monthly CCASS statistics. Netting is why the cash side is small next to the trading: buyers and sellers in the continuous net settlement system pay or receive only their net amounts.',
    pEff: 'Stock positions settled on the due day and the day after', sday: 'Due day', s1: 'Day after', pNet: 'Exchange-trade money obligations a day, gross and after netting', gross: 'Before netting', net: 'After netting', hkdbn: 'HK$bn',
    secLend: 'Short positions and the lendable pool', secLendIntro: 'Short sellers borrow the shares they sell, much of it from custody holdings lent through agency lending programmes. The SFC publishes reportable short positions weekly; CCASS shows what custodian participants hold.',
    pShorts: 'Reportable short positions', pRatio: 'Short positions as a share of custodian holdings', ratio: 'Short / custodian', pTop: 'Stocks where short positions take the most of custodian holdings', cCode: 'Code', cName: 'Stock',
    cShortV: 'Short position, HK$m', cOfIss: 'Of issued', cOfCust: 'Of custodian holdings', cC19: 'C00019 holds',
    modelsIntro: 'The T+1 calculation is a measurement against published schedules, not a forecast.', expLoading: 'Running',
  },
  zh: {
    crumb: '结算与证券借贷', title: '结算、T+1 与证券借贷',
    lede: '香港现货市场由 T+2 改为 T+1，目标是 2028 年下半年实施，视乎市场准备情况和监管批准（港交所咨询总结第 24 段）。本页计算各城市的客户在每个截止时间前减少了多少工作时间，跟踪 CCASS 目前的交收情况，并将申报淡仓与托管商持股对照分析。',
    kS: '到期日交收率', kSSub: 'CNS 股票仓位，{d}', kSI: '每日交收指示', kNet: '轧差后 CNS 资金', kNetSub: '轧差前 {x}', kShort: '申报淡仓', kShortSub: '{d}', kRatio: '淡仓 / 托管持股', kRatioSub: '市值最大的 150 只股票',
    secT1: '各截止时间前的工作小时数', secT1Intro: '从交易日 T 香港收市竞价结束到结算日 S 各截止时间，落在各城市 09:00–18:00 工作时间内的小时数。时间取自港交所 T+1 资料文件（2026 年 10 月 16 日）和 CLS 次日交收指令的截止时间。',
    day: '交易日', season: '时制', winter: '冬令时间', summer: '夏令时间', days: ['周一', '周二', '周三', '周四', '周五'],
    pHours: '截止前的工作小时数', t2: 'T+2（现行）', t1: 'T+1', hours: '小时',
    cDeadline: '截止', cZone: '客户所在地', cT2: 'T+2', cT1: 'T+1', cCut: '减少',
    short: { fx: '外汇进入 CLS', stock: '最后一轮 CNS 前备妥股份', money: 'CHATS 付款截止' }, arrow: '工作小时数：T+2 → T+1',
    sameCut: '改为 T+1 后，每个截止时间都提前一个工作日，因此各城市的客户在每个截止前都同样减少 {h} 个工作小时（一个 09:00–18:00 工作日）。',
    cNow: '现行（T+2）', cNext: 'T+1 下', notIn: '此时间表中没有', showAll: '显示全部 {n} 个步骤', showChanged: '只显示有变化的 {n} 个',
    tlNote: '另有 {d} 个步骤时刻不变、提前一天；{u} 个步骤不变。',
    pTimeline: 'CCASS 时间表：现行与 T+1', cRegime: '时间表', cEvent: '事项', cTime: '时间（香港）', cDay: '日', cPage: '出处页',
    secCcass: 'CCASS 目前的交收情况', secCcassIntro: '港交所 CCASS 月度统计。资金一方远小于成交额，是因为在持续净额交收制度下，买卖双方只支付或收取净额。',
    pEff: '到期日及次日交收的股票仓位', sday: '到期日', s1: '次日', pNet: '每日交易所成交的资金交收责任：轧差前后', gross: '轧差前', net: '轧差后', hkdbn: '十亿港元',
    secLend: '淡仓与可出借股份', secLendIntro: '卖空者须借入所卖出的股份，其中很多来自经代理证券借贷计划出借的托管持股。证监会每周公布申报淡仓；CCASS 显示托管商参与者的持股数量。',
    pShorts: '申报淡仓', pRatio: '淡仓占托管商持股的比例', ratio: '淡仓 / 托管持股', pTop: '淡仓占托管持股最多的股票', cCode: '代码', cName: '股票',
    cShortV: '淡仓（百万港元）', cOfIss: '占已发行', cOfCust: '占托管持股', cC19: 'C00019 持有',
    modelsIntro: 'T+1 计算是按已公布时间表进行的测算，不是预测。', expLoading: '正在运行',
  },
};

/** City x deadline grid of working hours; when every deadline loses the same time, one sentence says so instead of a column. */
function HoursTable({ d, dl, t, lang }) {
  const L = T[lang] || T.en;
  const cuts = d.rows.map((r) => r.cut).filter(isNum);
  const same = cuts.length > 0 && Math.max(...cuts) - Math.min(...cuts) < 0.05;
  if (!same) {
    return (
      <div style={{ marginTop: 12 }}>
        <DataTable columns={[{ key: 'deadline', label: t('cDeadline'), render: (r) => dl[r.deadline] }, { key: 'zone', label: t('cZone') },
          { key: 't2', label: t('cT2'), num: true, render: (r) => fmt.num(r.t2, 1, lang) }, { key: 't1', label: t('cT1'), num: true, render: (r) => fmt.num(r.t1, 1, lang) },
          { key: 'cut', label: t('cCut'), num: true, render: (r) => fmt.num(r.cut, 1, lang) }]} rows={d.rows} />
      </div>
    );
  }
  const zones = [...new Set(d.rows.map((r) => r.zone))];
  const cell = (z, k) => d.rows.find((r) => r.zone === z && r.deadline === k);
  const rows = zones.map((z) => ({ zone: z, ...Object.fromEntries(d.deadlines.map((x) => [x.key, cell(z, x.key)])) }));
  return (
    <div style={{ marginTop: 12 }}>
      <p style={{ margin: '0 0 8px', fontSize: 15 }}>{t('sameCut', { h: fmt.num(cuts[0], 0, lang) })}</p>
      <DataTable columns={[{ key: 'zone', label: t('cZone') }, ...d.deadlines.map((x) => ({
        key: x.key, label: (L.short && L.short[x.key]) || x.label, num: true,
        render: (r) => (r[x.key] ? <span><span className="muted">{fmt.num(r[x.key].t2, 1, lang)} →</span> <b>{fmt.num(r[x.key].t1, 1, lang)}</b></span> : '—'),
      }))]} rows={rows} />
      <p className="muted" style={{ fontSize: 13, marginTop: 6 }}>{t('arrow')}</p>
    </div>
  );
}

/** Current and T+1 CCASS timetables side by side; by default only the steps whose time of day changes, or that are new or dropped. */
function Timetable({ rows, t }) {
  const [all, setAll] = useState(false);
  const merged = useMemo(() => {
    const now = new Map(); const next = new Map(); const order = [];
    rows.forEach((r) => {
      const m = r.regime === 'T+1' ? next : now;
      m.set(r.event, r);
      if (!order.includes(r.event)) order.push(r.event);
    });
    return order.map((e) => {
      const a = now.get(e); const b = next.get(e);
      const kind = !a ? 'new' : !b ? 'gone' : a.time !== b.time ? 'time' : a.day !== b.day ? 'day' : 'same';
      const pages = [...new Set([a && a.page, b && b.page].filter(Boolean))].join('; ');
      const when = (r) => [r.time, r.day].filter((x) => x != null && x !== '').join(', ');
      return { event: e, now: a ? when(a) : null, next: b ? when(b) : null, page: pages, kind };
    });
  }, [rows]);
  const changed = merged.filter((r) => ['time', 'new', 'gone'].includes(r.kind));
  const shown = all ? merged : changed;
  const nDay = merged.filter((r) => r.kind === 'day').length;
  const nSame = merged.filter((r) => r.kind === 'same').length;
  const cellOf = (v) => (v == null ? <span className="muted">{t('notIn')}</span> : v);
  return (
    <div style={{ marginTop: 12 }}>
      <Panel title={t('pTimeline')}>
        <DataTable maxHeight={all ? 420 : undefined} columns={[{ key: 'event', label: t('cEvent') }, { key: 'now', label: t('cNow'), render: (r) => cellOf(r.now) },
          { key: 'next', label: t('cNext'), render: (r) => cellOf(r.next) }, { key: 'page', label: t('cPage') }]} rows={shown} />
        <p className="muted" style={{ fontSize: 13, marginTop: 8 }}>
          {!all && <>{t('tlNote', { d: nDay, u: nSame })} </>}
          <button type="button" className="btn ghost small" onClick={() => setAll((x) => !x)}>{all ? t('showChanged', { n: changed.length }) : t('showAll', { n: merged.length })}</button>
        </p>
      </Panel>
    </div>
  );
}

function T1({ t, lang }) {
  const [wd, setWd] = useState(1);
  const [season, setSeason] = useState('winter');
  const [params, setParams] = useState({ weekday: 1, season: 'winter' });
  const q = useApi('settlement/t1', params);
  const run = () => { const p = { weekday: wd, season }; if (JSON.stringify(p) === JSON.stringify(params)) q.run(); else setParams(p); };
  return (
    <Section id="t1" title={t('secT1')} intro={t('secT1Intro')}>
      <Controls>
        <Field label={t('day')}><Segmented value={wd} onChange={setWd} label={t('day')} options={(T[lang] || T.en).days.map((d, i) => ({ value: i, label: d }))} /></Field>
        <Field label={t('season')}><Segmented value={season} onChange={setSeason} label={t('season')} options={[{ value: 'winter', label: t('winter') }, { value: 'summer', label: t('summer') }]} /></Field>
        <RunButton onClick={run} loading={q.loading} ran={!!q.data} />
      </Controls>
      <Query q={q}>{(d, meta) => {
        const dl = Object.fromEntries(d.deadlines.map((x) => [x.key, x.label]));
        return (
          <>
            <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact />
            <Statement>{d.statement}</Statement>
            <Grid cols="c3">
              {d.deadlines.map((x) => {
                const rs = d.rows.filter((r) => r.deadline === x.key);
                return (
                  <Panel key={x.key} title={x.label} unit={t('hours')}>
                    <Chart height={240} ariaLabel={x.label} option={{
                      legend: { top: 0 }, grid: { top: 32, left: 36, right: 8, bottom: 38 }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => fmt.num(v, 1, lang) },
                      xAxis: { type: 'category', data: rs.map((r) => r.zone), axisLabel: { fontSize: 10.5, interval: 0, hideOverlap: false, width: 54, overflow: 'break', lineHeight: 12 } }, yAxis: { type: 'value', max: 20 },
                      series: [{ name: t('t2'), type: 'bar', barGap: '10%', data: rs.map((r) => r.t2), itemStyle: { color: tone.lineStrong } },
                        { name: t('t1'), type: 'bar', data: rs.map((r) => r.t1), itemStyle: { color: tone.wine } }],
                    }} />
                  </Panel>
                );
              })}
            </Grid>
            <HoursTable d={d} dl={dl} t={t} lang={lang} />
            <Timetable rows={d.timeline} t={t} />
          </>
        );
      }}</Query>
    </Section>
  );
}

function ModelsTab({ t }) {
  const q = useApi('lab/scorecard', { module: 'settlement' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return <Section intro={t('modelsIntro')}>{(q.data.experiments || []).map((e) => <Experiment key={e.id} exp={e} />)}</Section>;
}

const MT = {
  en: {
    t1: { t: 'Working hours to a deadline', b: 'For a trade at the end of the Hong Kong closing auction (16:10 HKT) on day T, settlement day S is the next (T+1) or second (T+2) weekday. The FX deadline is midnight Central European Time at the start of S, CLS\'s cut-off for instructions settling that day; the stock deadline is the last CNS batch run at 15:45 HKT on S; the money deadline is the 18:00 HKT CHATS cut-off on S. Hours are counted inside 09:00–18:00 local time on weekdays.', s: ['end of the closing auction on T', 'deadline on S', 'local time in city z'] },
    lend: { t: 'Short positions against custodian holdings', b: 'For each CCASS date, the latest weekly SFC short position on or before it is set against the shares held by custodian participants (CCASS IDs starting with C) times that day\'s close, summed over the 150 largest stocks.', s: ['reportable short position, HK$', 'shares held by custodian participants', 'close'] },
  },
  zh: {
    t1: { t: '截止前的工作小时数', b: '交易在 T 日香港收市竞价结束（香港时间 16:10）完成，结算日 S 是下一个（T+1）或第二个（T+2）工作日。外汇截止取 S 日开始时的欧洲中部时间午夜，即 CLS 当日交收指令的截止；股票截止取 S 日香港时间 15:45 最后一轮 CNS 批量交收；资金截止取 S 日香港时间 18:00 的 CHATS 截止。只计算工作日当地时间 09:00–18:00 内的小时数。', s: ['T 日收市竞价结束', 'S 日截止', '城市 z 的当地时间'] },
    lend: { t: '淡仓对照托管持股', b: '对每个 CCASS 日期，取当天或之前最近一周的证监会淡仓，对照托管商参与者（CCASS 编号以 C 开头）持股乘以当天收盘价，在市值最大的 150 只股票上加总。', s: ['申报淡仓（港元）', '托管商参与者持股', '收盘价'] },
  },
};
const METHODS = [
  ['t1', 'baseline', ['H_z=\\int_{t_0}^{t_d}\\mathbb{1}\\big[\\text{09:00}\\le \\ell_z(\\tau)<\\text{18:00},\\ \\text{weekday}\\big]\\,d\\tau'], ['t_0', 't_d', '\\ell_z'],
    { text: 'HKEX, Information Paper: Implementation of Accelerated Settlement for the Hong Kong Cash Market (16 Oct 2026)', url: 'https://www.hkex.com.hk/-/media/HKEX-Market/Services/Settlement-and-Depository/Accelerated-Settlement-for-the-Hong-Kong-Cash-Market-T1/T1-Information-Paper.pdf' }],
  ['lend', 'baseline', ['r_t=\\dfrac{\\sum_i S_{i,t}}{\\sum_i C_{i,t}\\,p_{i,t}}'], ['S_{i,t}', 'C_{i,t}', 'p_{i,t}']],
];

export default function Settlement() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('settlement/summary', {});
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
                { label: t('kS'), value: `${fmt.num(k.sday, 2, lang)}%`, sub: t('kSSub', { d: fmt.date(k.month, lang) }) },
                { label: t('kSI'), value: fmt.int(k.si_n, lang), sub: fmt.hkd(k.si_v, lang, 0) },
                { label: t('kNet'), value: fmt.hkd(k.net, lang, 1), sub: t('kNetSub', { x: fmt.hkd(k.gross, lang, 0) }) },
                { label: t('kShort'), value: fmt.hkd(k.short, lang, 1), sub: t('kShortSub', { d: fmt.date(k.short_date, lang) }) },
                { label: t('kRatio'), value: `${fmt.num(k.ratio, 1, lang)}%`, sub: t('kRatioSub') },
              ]} />
            </Section>
            <ModuleTabs render={{
              results: () => (
                <>
                  <T1 t={t} lang={lang} />
                  <Section title={t('secCcass')} intro={t('secCcassIntro')}>
                    <Grid cols="c2">
                      <Panel title={t('pEff')} unit="%">
                        <Chart height={260} ariaLabel={t('pEff')} option={{
                          legend: { top: 0 }, grid: { top: 36, left: 52, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: true }),
                          series: [lineSeries(t('sday'), d.series.sday, { color: tone.wine, lineStyle: { width: 2, color: tone.wine }, showSymbol: false }),
                            lineSeries(t('s1'), d.series.s1, { color: tone.navy, lineStyle: { width: 1.4, color: tone.navy, type: 'dashed' }, showSymbol: false })],
                        }} />
                      </Panel>
                      <Panel title={t('pNet')} unit={t('hkdbn')}>
                        <Chart height={260} ariaLabel={t('pNet')} option={{
                          legend: { top: 0 }, grid: { top: 36, left: 52, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 1, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('hkdbn'), { scale: false }),
                          series: [lineSeries(t('gross'), d.series.gross, { color: tone.lineStrong, lineStyle: { width: 1.6, color: tone.muted }, showSymbol: false }),
                            lineSeries(t('net'), d.series.net, { color: tone.wine, areaStyle: { opacity: 0.15 }, lineStyle: { width: 2, color: tone.wine }, showSymbol: false })],
                        }} />
                      </Panel>
                    </Grid>
                  </Section>
                  <Section id="lending" title={t('secLend')} intro={t('secLendIntro')}>
                    <Grid cols="c2">
                      <Panel title={t('pShorts')} unit={t('hkdbn')}>
                        <Chart height={260} ariaLabel={t('pShorts')} option={{
                          grid: { top: 16, left: 52, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 0, lang)), xAxis: timeAxis(), yAxis: valueAxis(t('hkdbn'), { scale: true }),
                          series: [lineSeries(t('pShorts'), d.shorts.map(([x, v]) => [x, v / 1e9]), { color: tone.navy, lineStyle: { width: 2, color: tone.navy }, showSymbol: false })],
                        }} />
                      </Panel>
                      <Panel title={t('pRatio')} unit="%">
                        <Chart height={260} ariaLabel={t('pRatio')} option={{
                          grid: { top: 16, left: 44, right: 12, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false }),
                          series: [lineSeries(t('ratio'), d.ratio.map((r) => [r[0], r[1]]), { color: tone.wine, lineStyle: { width: 2, color: tone.wine }, symbolSize: 6 })],
                        }} />
                      </Panel>
                    </Grid>
                    <div style={{ marginTop: 12 }}>
                      <Panel title={`${t('pTop')} · ${fmt.date(d.ccass_date, lang)}`}>
                        <DataTable columns={[{ key: 'code', label: t('cCode') }, { key: 'name', label: t('cName') },
                          { key: 'short_value', label: t('cShortV'), num: true, render: (r) => fmt.num(r.short_value / 1e6, 0, lang) },
                          { key: 'of_issued', label: t('cOfIss'), num: true, render: (r) => (isNum(r.of_issued) ? `${fmt.num(r.of_issued, 2, lang)}%` : '—') },
                          { key: 'of_cust', label: t('cOfCust'), num: true, render: (r) => (isNum(r.of_cust) ? `${fmt.num(r.of_cust, 1, lang)}%` : '—') },
                          { key: 'c19', label: t('cC19'), num: true, render: (r) => (isNum(r.c19) ? `${fmt.num(r.c19, 1, lang)}%` : '—') }]} rows={d.top} />
                      </Panel>
                      <C19Note style={{ marginTop: 12 }} />
                    </div>
                  </Section>
                </>
              ),
              models: () => <ModelsTab t={t} />,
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
