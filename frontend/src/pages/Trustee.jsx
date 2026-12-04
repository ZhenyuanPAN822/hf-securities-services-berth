import { useState } from 'react';
import { Callout, Chart, Controls, DataTable, Experiment, Field, Grid, Journey, KPIs, Loading, Method, ModuleTabs, Page, Panel, Query, RunButton,
  Section, Segmented, SliderField, Sources, Statement, axisTooltip, barSeries, fmt, isNum, lineSeries, timeAxis, tone, useApi, useApp, useT, valueAxis } from '../lib/kit.jsx';

const T = {
  en: {
    crumb: 'Trustee oversight', title: 'Trustee oversight for Hong Kong funds',
    lede: 'What a fund trustee checks, worked through on public data: whose ETFs are in the trustee book and how much they are worth now, whether the fee in a fund\'s accounts matches its schedule, how close two index funds run to the investment limits in the Code on Unit Trusts, and what a pricing error costs.',
    kBook: '30 largest HK ETFs', kBookSub: 'value on {d}', kLead: 'Largest trustee\'s share', kLeadSub: '{n} funds', kTop: 'Largest fund in that book', kEff: 'Book behaves like', kEffSub: 'equal-sized funds',
    kMove: 'Fee base since {d}', kMoveSub: 'at constant units',
    secBook: 'The trustee book', secBookIntro: 'Trustee named on page 1 of each fund\'s Product Key Facts Statement; value is units in issue from the October monthly return times the 30 October close, moved to the latest close at constant units.',
    pBook: 'Value by fund and trustee', hkdbn: 'HK$bn', pBy: 'By trustee',
    cRank: '#', cCode: 'Code', cName: 'Fund', cMgr: 'Manager', cTr: 'Trustee', cCust: 'Separate custodian', cAum: '30 Oct, HK$bn', cNow: 'Latest, HK$bn', cMove: 'Price change',
    cFunds: 'Funds', cShare: 'Share', cTopShare: 'Largest fund', cEff: 'Equal-sized equivalent',
    secFee: 'The fee in the accounts, rebuilt', secFeeIntro: 'The trustee fee of the Tracker Fund of Hong Kong, rebuilt from its daily NAV and the published schedule and compared with each reported period. The fund moved from a quarter-end to a daily NAV basis on 8 October 2025, when the trusteeship changed (notice to unitholders of 15 September 2025, section 3).',
    cPeriod: 'Period', cRep: 'Reported, HK$m', cModel: 'Rebuilt, HK$m', cErr: 'Difference', cDoc: 'Difference on quarter-end rule', feeKey: 'Difference: green within the ±{x}% tolerance, red outside it.', cBasis: 'Basis', bDaily: 'daily NAV', bMixed: 'both', bQ: 'quarter-end NAV',
    secLim: 'Investment limits', secLimIntro: 'Chapter 7 of the Code on Unit Trusts and Mutual Funds on two public portfolios: an equity index fund\'s daily creation basket and a bond index fund\'s weekly holdings file.',
    reading: 'Public securities', rFund: 'As the fund defines them', rNarrow: 'Strictest: governments and supranationals', groups: 'Issuer groups to combine, e.g. Alibaba: 09988, 00241',
    pMax: 'Largest single holding in the equity basket', maxw: 'Largest holding', cap8: 'Index cap 8%', lim10: 'Limit 10%',
    pTop: 'Holdings nearest the limits', cWeight: 'Weight', cHead: 'Headroom to 10%', cOfIss: 'Of issuer\'s listed shares', cGroup: 'Group',
    pGroups: 'Groups (7.1A, limit 20%)', cMembers: 'Members in basket',
    pBond: 'Bond index fund by issuer', cIssuer: 'Issuer', cClass: 'Type', cIssues: 'Issues', cLargest: 'Largest issue', cLimit: 'Limit', cRule: 'Rule', cAR: 'Annual report, 31 Jul 2026',
    cls: { government: 'Government', agency: 'Agency or quasi-government', multilateral: 'Supranational' },
    secNav: 'Pricing errors', secNavIntro: 'An error of 0.5% or more of NAV per unit, alone or added up with others, must be reported to the trustee and the SFC. In those cases the fund is compensated in full, and so is each investor whose total loss is more than HK$100 (UT Code 10.2A, 10.2B). Who deals at NAV decides who is owed money.',
    pre: 'Fund', pEtf: 'ETF (TraHK)', pRetail: 'Unlisted retail class', cErrPct: 'Error in NAV per unit', cDays: 'Dealing days affected', cSubs: 'Subscriptions a day, HK$m', cReds: 'Redemptions a day, HK$m', cTicket: 'One deal, HK$ (ETF: one creation unit)',
    kRep: 'Reportable', yes: 'Yes', no: 'No', kFund: 'Fund\'s loss', kInv: 'Investors\' loss', kThr: 'Investor compensated above', dealt: 'dealt in total', notTrig: 'Not triggered',
    pThr: 'Total an investor must have dealt to be owed compensation, by size of error', thr: 'Compensation line', thrAgg: 'Applies only if errors add up to 0.5%', deal: 'One typical deal',
    modelsIntro: 'Each rebuild names its tolerance and each comparison its baseline. Results are shown whichever way they went.', expLoading: 'Running the comparisons',
  },
  zh: {
    crumb: '受托监督', title: '香港基金的受托监督',
    lede: '用公开数据逐项演示基金受托人的核查工作：受托名册中有哪些 ETF、目前市值多少；基金账目中的费用是否与费率表相符；两只指数基金距离《单位信托守则》的投资限额有多近；定价误差须补偿多少。',
    kBook: '香港最大 30 只 ETF', kBookSub: '{d} 市值', kLead: '最大受托人占比', kLeadSub: '{n} 只基金', kTop: '该名册中最大的基金', kEff: '名册相当于', kEffSub: '只等规模基金',
    kMove: '{d} 以来费基变化', kMoveSub: '份额不变',
    secBook: '受托名册', secBookIntro: '受托人取自各基金产品资料概要第 1 页；市值 = 10 月月报的已发行份额 × 10 月 30 日收盘价，再在份额不变的情况下按最新收盘价更新。',
    pBook: '按基金和受托人划分的市值', hkdbn: '十亿港元', pBy: '按受托人',
    cRank: '#', cCode: '代码', cName: '基金', cMgr: '管理人', cTr: '受托人', cCust: '另设托管人', cAum: '10 月 30 日（十亿港元）', cNow: '最新（十亿港元）', cMove: '价格变化',
    cFunds: '基金数', cShare: '占比', cTopShare: '最大基金占比', cEff: '等规模基金当量',
    secFee: '复算账目中的受托费', secFeeIntro: '用盈富基金的每日资产净值和公布的费率复算受托费，与每个报告期的数字对照。2025 年 10 月 8 日更换受托人时，费用由按季末资产净值改为按每日资产净值计算（2025 年 9 月 15 日致单位持有人通告第 3 节）。',
    cPeriod: '期间', cRep: '报告（百万港元）', cModel: '复算（百万港元）', cErr: '差距', cDoc: '按季末规则的差距', feeKey: '差距：绿色表示在 ±{x}% 容忍度以内，红色表示超出。', cBasis: '计费口径', bDaily: '每日资产净值', bMixed: '两者', bQ: '季末资产净值',
    secLim: '投资限额', secLimIntro: '对两个公开组合套用《单位信托及互惠基金守则》第 7 章：一只股票指数基金每天的申购篮子，一只债券指数基金每周的持仓文件。',
    reading: '公共证券口径', rFund: '按基金自身的定义', rNarrow: '最严格：仅政府和超国家机构', groups: '需要合并计算的发行人集团，例如 阿里巴巴：09988, 00241',
    pMax: '股票篮子中最大单一持仓', maxw: '最大持仓', cap8: '指数上限 8%', lim10: '限额 10%',
    pTop: '最接近限额的持仓', cWeight: '权重', cHead: '距 10% 余量', cOfIss: '占发行人上市股份', cGroup: '集团',
    pGroups: '集团（7.1A，限额 20%）', cMembers: '篮子内成员数',
    pBond: '债券指数基金：按发行人划分', cIssuer: '发行人', cClass: '类别', cIssues: '期数', cLargest: '单期最大', cLimit: '限额', cRule: '条款', cAR: '年报，2026 年 7 月 31 日',
    cls: { government: '政府', agency: '政府机构或半政府机构', multilateral: '超国家机构' },
    secNav: '定价误差', secNavIntro: '每单位资产净值误差达 0.5%（单独或与其他误差合计）须向受托人和证监会报告；这类情况下基金全额获补偿，合计损失超过 100 港元的投资者也获补偿（守则 10.2A、10.2B）。谁按资产净值交易，决定了应向谁作出补偿。',
    pre: '基金', pEtf: 'ETF（盈富基金）', pRetail: '非上市零售类别', cErrPct: '每单位资产净值误差', cDays: '受影响交易日', cSubs: '每日认购（百万港元）', cReds: '每日赎回（百万港元）', cTicket: '单笔交易（港元；ETF 为一个申购单位）',
    kRep: '须报告', yes: '是', no: '否', kFund: '基金损失', kInv: '投资者损失', kThr: '投资者获补偿的界线', dealt: '合计交易额', notTrig: '未触发',
    pThr: '不同误差下，投资者合计交易额超过多少须补偿', thr: '补偿界线', thrAgg: '误差合计达 0.5% 时才适用', deal: '一笔典型交易',
    modelsIntro: '每项复算都写明容忍度，每项比较都写明基准，结果无论好坏都照实列出。', expLoading: '正在运行比较',
  },
};

const TR_COLOR = [tone.wine, tone.navy, tone.teal, tone.bronze, tone.muted];
const bn = (v) => v / 1e9;
const hk = (v, lang) => (lang === 'zh' ? (Math.abs(v) >= 1e8 ? `${fmt.num(v / 1e8, 1, lang)} 亿港元` : `${fmt.num(v / 1e4, 0, lang)} 万港元`) : (Math.abs(v) >= 1e9 ? `HK$${fmt.num(v / 1e9, 2, lang)}bn` : `HK$${fmt.num(v / 1e6, 1, lang)}m`));

function Book({ t, lang, d }) {
  const trs = d.by_trustee.map((b) => b.trustee);
  const color = (tr) => TR_COLOR[trs.indexOf(tr) % TR_COLOR.length];
  return (
    <Section id="book" title={t('secBook')} intro={t('secBookIntro')}>
      <Grid cols="c2">
        <Panel title={t('pBook')} unit={t('hkdbn')}>
          <Chart height={420} ariaLabel={t('pBook')} option={{
            grid: { top: 8, left: 150, right: 24, bottom: 24 }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => fmt.num(v, 1, lang) },
            xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: d.rows.map((r) => `${r.code} ${r.name.length > 22 ? `${r.name.slice(0, 21)}…` : r.name}`), axisLabel: { fontSize: 11 } },
            series: [{ type: 'bar', barMaxWidth: 12, data: d.rows.map((r) => ({ value: bn(r.aum), itemStyle: { color: color(r.trustee) } })) }],
          }} />
        </Panel>
        <Panel title={t('pBy')}>
          <DataTable columns={[
            { key: 'trustee', label: t('cTr'), render: (r) => <span><span style={{ display: 'inline-block', width: 10, height: 10, background: color(r.trustee), marginRight: 6, borderRadius: 2 }} />{r.trustee}</span> },
            { key: 'funds', label: t('cFunds'), num: true },
            { key: 'aum', label: t('cAum'), num: true, render: (r) => fmt.num(bn(r.aum), 1, lang) },
            { key: 'share', label: t('cShare'), num: true, render: (r) => fmt.pct(r.share, 1, lang) },
            { key: 'top_share', label: t('cTopShare'), num: true, render: (r) => fmt.pct(r.top_share, 1, lang) },
            { key: 'eff_n', label: t('cEff'), num: true, render: (r) => fmt.num(r.eff_n, 1, lang) },
          ]} rows={d.by_trustee} />
        </Panel>
      </Grid>
      <div style={{ marginTop: 12 }}>
        <DataTable maxHeight={420} columns={[
          { key: 'rank', label: t('cRank'), num: true }, { key: 'code', label: t('cCode') }, { key: 'name', label: t('cName') }, { key: 'manager', label: t('cMgr') },
          { key: 'trustee', label: t('cTr') }, { key: 'custodian', label: t('cCust'), render: (r) => r.custodian || '—' },
          { key: 'aum', label: t('cAum'), num: true, render: (r) => fmt.num(bn(r.aum), 1, lang) },
          { key: 'aum_now', label: t('cNow'), num: true, render: (r) => fmt.num(bn(r.aum_now), 1, lang) },
          { key: 'move', label: t('cMove'), num: true, render: (r) => (isNum(r.move) ? fmt.signed(r.move, 1, lang) + '%' : '—') },
        ]} rows={d.rows} />
      </div>
    </Section>
  );
}

function FeeCheck({ t, lang }) {
  const q = useApi('trustee/fee_check', {});
  const basis = { daily: t('bDaily'), mixed: t('bMixed'), quarter_end: t('bQ') };
  return (
    <Section id="fee-check" title={t('secFee')} intro={t('secFeeIntro')}>
      <Query q={q}>{(d) => (
        <>
          <Statement>{d.statement}</Statement>
          <DataTable columns={[
            { key: 'period', label: t('cPeriod'), render: (r) => (lang === 'zh' ? r.period_zh : r.period) },
            { key: 'reported', label: t('cRep'), num: true, render: (r) => fmt.num(r.reported / 1e6, 2, lang) },
            { key: 'model', label: t('cModel'), num: true, render: (r) => fmt.num(r.model / 1e6, 2, lang) },
            { key: 'error_pct', label: t('cErr'), num: true, render: (r) => <span className={Math.abs(r.error_pct) <= d.tolerance ? 'pos' : 'neg'}>{fmt.signed(r.error_pct, 2, lang)}%</span> },
            { key: 'error_doc_pct', label: t('cDoc'), num: true, render: (r) => (r.regime === 'daily' ? '—' : `${fmt.signed(r.error_doc_pct, 2, lang)}%`) },
            { key: 'regime', label: t('cBasis'), render: (r) => basis[r.regime] },
          ]} rows={d.rows} />
          <p className="muted" style={{ fontSize: 13, marginTop: 6 }}>{t('feeKey', { x: fmt.num(d.tolerance, 0, lang) })}</p>
        </>
      )}</Query>
    </Section>
  );
}

function Limits({ t, lang }) {
  const [fundDef, setFundDef] = useState(true);
  const [groups, setGroups] = useState('');
  const [params, setParams] = useState({ fund_definition: true });
  const q = useApi('trustee/limits', params);
  const run = () => {
    const p = { fund_definition: fundDef };
    if (groups.trim()) p.groups = groups.trim();
    if (JSON.stringify(p) === JSON.stringify(params)) q.run(); else setParams(p);
  };
  return (
    <Section id="limits" title={t('secLim')} intro={t('secLimIntro')}>
      <Controls>
        <Field label={t('reading')}>
          <Segmented value={fundDef ? 'fund' : 'narrow'} onChange={(v) => setFundDef(v === 'fund')} label={t('reading')}
            options={[{ value: 'fund', label: t('rFund') }, { value: 'narrow', label: t('rNarrow') }]} />
        </Field>
        <Field label={t('groups')} width={320}>
          <input type="text" value={groups} placeholder={q.data ? q.data.equity.groups.slice(0, 2).map((g) => `${g.group}: ${g.codes.join(',')}`).join('; ') : ''} onChange={(e) => setGroups(e.target.value)} aria-label={t('groups')} />
        </Field>
        <RunButton onClick={run} loading={q.loading} ran={!!q.data} />
      </Controls>
      <Query q={q}>{(d, meta) => (
        <>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact />
          <Statement>{d.statement}</Statement>
          <Grid cols="c2">
            <Panel title={t('pMax')} unit="%">
              <Chart height={280} ariaLabel={t('pMax')} option={{
                grid: { top: 16, left: 44, right: 16, bottom: 28 }, tooltip: axisTooltip((v) => fmt.num(v, 2, lang)), xAxis: timeAxis(), yAxis: valueAxis('%', { scale: false, min: 6, max: 11 }),
                series: [lineSeries(t('maxw'), d.equity.history.map((r) => [r[0], r[1]]), { color: tone.wine, lineStyle: { width: 2, color: tone.wine }, showSymbol: false,
                  markLine: { symbol: 'none', label: { position: 'insideEndTop', color: tone.soft }, data: [
                    { yAxis: d.hsi_cap, lineStyle: { color: tone.soft, type: 'dashed' }, label: { formatter: t('cap8') } },
                    { yAxis: 10, lineStyle: { color: tone.ink, type: 'solid', width: 1 }, label: { formatter: t('lim10') } }] } })],
              }} />
            </Panel>
            <Panel title={t('pGroups')}>
              <DataTable columns={[{ key: 'group', label: t('cGroup') }, { key: 'members', label: t('cMembers'), num: true },
                { key: 'weight', label: t('cWeight'), num: true, render: (r) => `${fmt.num(r.weight, 2, lang)}%` },
                { key: 'h', label: lang === 'zh' ? '距 20% 余量' : 'Headroom to 20%', num: true, render: (r) => `${fmt.num(20 - r.weight, 2, lang)} pp` }]} rows={d.equity.groups} />
              {(d.equity.skipped || []).length > 0 && <p className="muted" style={{ fontSize: 13, marginTop: 8 }}>{lang === 'zh' ? `不在申购篮子中、未计入：${d.equity.skipped.join('、')}` : `Not in the basket, left out: ${d.equity.skipped.join(', ')}`}</p>}
            </Panel>
          </Grid>
          <div style={{ marginTop: 12 }}>
            <Panel title={t('pTop')}>
              <DataTable maxHeight={360} columns={[{ key: 'code', label: t('cCode') }, { key: 'name', label: t('cName') },
                { key: 'weight', label: t('cWeight'), num: true, render: (r) => `${fmt.num(r.weight, 2, lang)}%` },
                { key: 'headroom', label: t('cHead'), num: true, render: (r) => `${fmt.num(r.headroom, 2, lang)} pp` },
                { key: 'of_issued', label: t('cOfIss'), num: true, render: (r) => (isNum(r.of_issued) ? `${fmt.num(r.of_issued, 2, lang)}%` : '—') },
                { key: 'group', label: t('cGroup'), render: (r) => r.group || '' }]} rows={d.equity.rows.slice(0, 20)} />
            </Panel>
          </div>
          <div style={{ marginTop: 12 }}>
            <Panel title={`${t('pBond')} · ${fmt.date(d.bond.as_of, lang)}`}>
              <DataTable maxHeight={420} rowClass={(r) => (r.headroom < 0.5 ? 'hl' : '')} columns={[{ key: 'issuer', label: t('cIssuer') }, { key: 'class', label: t('cClass'), render: (r) => (T[lang] || T.en).cls[r.class] || r.class },
                { key: 'weight', label: t('cWeight'), num: true, render: (r) => `${fmt.num(r.weight, 2, lang)}%` },
                { key: 'issues', label: t('cIssues'), num: true }, { key: 'largest', label: t('cLargest'), num: true, render: (r) => `${fmt.num(r.largest, 2, lang)}%` },
                { key: 'basis', label: t('cRule') }, { key: 'limit', label: t('cLimit'), num: true, render: (r) => `${r.limit}%${r.public ? (lang === 'zh' ? ' 每期' : ' per issue') : ''}` },
                { key: 'headroom', label: lang === 'zh' ? '余量' : 'Headroom', num: true, render: (r) => `${fmt.signed(r.headroom, 2, lang)} pp` },
                { key: 'ar', label: t('cAR'), num: true, render: (r) => (isNum(r.ar) ? `${fmt.num(r.ar, 2, lang)}%` : '') }]} rows={d.bond.issuers} />
            </Panel>
          </div>
        </>
      )}</Query>
    </Section>
  );
}

function NavError({ t, lang }) {
  const [preset, setPreset] = useState('etf');
  const [err, setErr] = useState(0.5);
  const [days, setDays] = useState(1);
  const [over, setOver] = useState({});
  const [params, setParams] = useState({ preset: 'etf', error_pct: 0.5, days: 1 });
  const q = useApi('trustee/nav_error', params);
  const run = () => {
    const p = { preset, error_pct: err, days, ...Object.fromEntries(Object.entries(over).filter(([, v]) => v !== '' && isNum(Number(v))).map(([k, v]) => [k, Number(v)])) };
    if (JSON.stringify(p) === JSON.stringify(params)) q.run(); else setParams(p);
  };
  const inp = q.data ? q.data.inputs : {};
  const num = (k, label, ph) => (
    <Field label={label} width={150}>
      <input type="number" min="0" value={over[k] ?? ''} placeholder={isNum(ph) ? String(Math.round(ph * 10) / 10) : ''} onChange={(e) => setOver((o) => ({ ...o, [k]: e.target.value }))} aria-label={label} />
    </Field>
  );
  return (
    <Section id="nav-error" title={t('secNav')} intro={t('secNavIntro')}>
      <Controls>
        <Field label={t('pre')}>
          <Segmented value={preset} onChange={(v) => { setPreset(v); setOver({}); }} label={t('pre')} options={[{ value: 'etf', label: t('pEtf') }, { value: 'retail', label: t('pRetail') }]} />
        </Field>
        <SliderField label={t('cErrPct')} value={err} onChange={setErr} min={-2} max={2} step={0.05} format={(v) => `${v > 0 ? '+' : ''}${v.toFixed(2)}%`} width={220} />
        <SliderField label={t('cDays')} value={days} onChange={setDays} min={1} max={20} step={1} format={(v) => String(v)} width={170} />
        {num('subs_m', t('cSubs'), preset === params.preset ? inp.subs_m : null)}
        {num('reds_m', t('cReds'), preset === params.preset ? inp.reds_m : null)}
        {num('ticket', t('cTicket'), preset === params.preset ? inp.ticket : null)}
        <RunButton onClick={run} loading={q.loading} ran={!!q.data} />
      </Controls>
      <Query q={q}>{(d, meta) => (
        <>
          <Journey trace={meta.trace} elapsedMs={meta.elapsed_ms} replayKey={q.replay} compact />
          <Statement>{d.statement}</Statement>
          <KPIs items={[
            { label: t('kRep'), value: d.reportable ? t('yes') : t('no') },
            { label: t('kFund'), value: hk(d.fund_loss, lang) },
            { label: t('kInv'), value: hk(d.investor_loss, lang) },
            { label: t('kThr'), value: !d.applies ? t('notTrig') : isNum(d.threshold) ? `HK$${fmt.int(d.threshold, lang)}` : '—', sub: d.applies && isNum(d.threshold) ? t('dealt') : undefined },
          ]} />
          <Panel title={t('pThr')} unit="HK$">
            <Chart height={260} ariaLabel={t('pThr')} option={{
              legend: { top: 0 }, grid: { top: 36, left: 72, right: 16, bottom: 36 }, tooltip: { trigger: 'axis', valueFormatter: (v) => `HK$${fmt.int(v, lang)}` },
              xAxis: { type: 'value', name: t('cErrPct'), nameLocation: 'middle', nameGap: 24, min: 0, max: 2, axisLabel: { formatter: (v) => `${v}%` } },
              yAxis: { type: 'log', min: 1000, axisLabel: { formatter: (v) => fmt.int(v, lang) } },
              series: [
                lineSeries(t('thrAgg'), d.grid.filter((g) => g.error <= 0.5).map((g) => [g.error, g.threshold]), { color: tone.soft, lineStyle: { width: 1.6, color: tone.soft, type: 'dotted' }, showSymbol: false,
                  markArea: { silent: true, itemStyle: { color: 'rgba(120,120,120,0.07)' }, data: [[{ xAxis: 0 }, { xAxis: 0.5 }]] } }),
                lineSeries(t('thr'), d.grid.filter((g) => g.applies).map((g) => [g.error, g.threshold]), { color: tone.wine, lineStyle: { width: 2.2, color: tone.wine }, showSymbol: false,
                  markLine: { symbol: 'none', label: { show: false }, lineStyle: { color: tone.soft, type: 'dashed' }, data: [{ xAxis: Math.abs(d.inputs.error_pct) }] } }),
                lineSeries(t('deal'), [[0, d.inputs.ticket], [2, d.inputs.ticket]], { color: tone.navy, lineStyle: { width: 1.4, color: tone.navy, type: 'dashed' }, showSymbol: false }),
              ],
            }} />
          </Panel>
        </>
      )}</Query>
    </Section>
  );
}

function ModelsTab({ t }) {
  const q = useApi('lab/scorecard', { module: 'trustee' });
  if (!q.data) return <Section intro={t('modelsIntro')}>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('expLoading')} />}</Section>;
  return <Section intro={t('modelsIntro')}>{(q.data.experiments || []).map((e) => <Experiment key={e.id} exp={e} />)}</Section>;
}

const MT = {
  en: {
    book: { t: 'Trustee book', b: 'For each of the 30 largest Hong Kong-domiciled ETFs, units in issue from the October 2026 monthly return on HKEXnews times the HKEX close on 30 October 2026; the trustee (or, for an open-ended fund company, the custodian) is the one named in the fund\'s Product Key Facts Statement. The equal-sized equivalent is one over the Herfindahl index of fund values within a trustee\'s book.', s: ['units in issue of fund i', 'close', 'share of fund i in the book'] },
    fee: { t: 'Trustee fee, rebuilt', b: 'Each calendar day carries the tiered annual fee on that day\'s NAV divided by 365; weekends and holidays carry the last dealing day\'s NAV, and units are taken after that day\'s creations and redemptions. From 19 September 2025 each quarter is held to its average NAV times 0.019% when that is lower. The sum over each reported period is compared with the trustee fee in the accounts; tolerance ±2%.', s: ['tiered annual fee', 'NAV on day d', 'average NAV and days in quarter q', 'cap, 0.019% a year'] },
    lim: { t: 'Investment limits', b: 'Equity: weights are shares per creation unit times the latest close; shares held are shares per creation unit times units outstanding over one million. 7.1 caps a single issuer at 10% of NAV, 7.1A a group at 20%, 7.2 the fund\'s holding at 10% of an issuer\'s ordinary shares; 8.6(h) lets an index fund exceed 10% in a constituent above 10% of its index, up to the index weight. Bonds: 7.4 caps one issue of government and other public securities at 30%, and 7.5 allows all assets in such securities provided they are spread over at least six issues; other issuers fall under 7.1.', s: ['shares per creation unit', 'units outstanding', 'issued shares of the listed class'] },
    nav: { t: 'Pricing error', b: 'An error e in NAV per unit is reportable when |e| ≥ 0.5%, or when errors that happen together or recur add up to 0.5% (10.2A and Note). Only then does 10.2B apply. If NAV is struck too high, subscribers overpay and the fund overpays redeemers; if too low, the reverse. The fund is compensated in full. An investor who dealt x in total at the wrong price over the affected days loses x × |e| and is compensated when that is more than HK$100, so the line is x > HK$100 / |e|. For an ETF the investors dealing at NAV are the participating dealers, so x adds up a dealer\'s creations or redemptions on all the affected days.', s: ['error as a share of NAV per unit', 'what one investor dealt in total over the affected days'] },
  },
  zh: {
    book: { t: '受托名册', b: '香港注册规模最大的 30 只 ETF，各取披露易 2026 年 10 月月报的已发行份额乘以港交所 2026 年 10 月 30 日收盘价；受托人（开放式基金型公司为托管人）取自基金产品资料概要。等规模基金当量是受托人名册内各基金市值赫芬达尔指数的倒数。', s: ['基金 i 的已发行份额', '收盘价', '基金 i 在名册中的占比'] },
    fee: { t: '受托费复算', b: '每个日历日按当天资产净值的分档年费除以 365；周末和假日沿用上一交易日的资产净值，份额取当天申购和赎回之后的数字。2025 年 9 月 19 日起，每季费用如高于平均资产净值 × 0.019%，则按后者。各报告期加总后与账目中的受托费对照，容忍度 ±2%。', s: ['分档年费', '第 d 天资产净值', '季度 q 的平均资产净值和天数', '上限，每年 0.019%'] },
    lim: { t: '投资限额', b: '股票：权重 = 每申购单位股数 × 最新收盘价；持股 = 每申购单位股数 × 流通单位 / 一百万。7.1 单一发行人不超过资产净值 10%，7.1A 集团不超过 20%，7.2 持股不超过发行人普通股 10%；8.6(h) 允许指数基金对占指数 10% 以上的成分股持有超过 10%，以指数权重为限。债券：7.4 政府及其他公共证券每期不超过 30%，7.5 允许全部投资于这类证券，但须至少分散于六期；其他发行人适用 7.1。', s: ['每申购单位股数', '流通单位', '上市类别已发行股份'] },
    nav: { t: '定价误差', b: '每单位资产净值误差 e 满足 |e| ≥ 0.5%，或同时发生、反复发生的误差合计达到 0.5% 时须报告（10.2A 及附注），这时才适用 10.2B。资产净值定价偏高时，认购者多付款项，基金也向赎回者多付款项；偏低时则相反。基金全额获补偿。一名投资者在受影响各日按错误价格合计交易 x，损失为 x × |e|，超过 100 港元即获补偿，因此界线是 x > 100 港元 / |e|。ETF 按资产净值交易的是参与证券商，x 是一家证券商在受影响各日的申购或赎回合计。', s: ['误差占每单位资产净值的比例', '一名投资者在受影响各日的合计交易额'] },
  },
};
const METHODS = [
  ['book', 'baseline', ['V_i=U_i\\,p_i', 'N_{\\text{eq}}=\\Big(\\sum_i s_i^2\\Big)^{-1}'], ['U_i', 'p_i', 's_i']],
  ['fee', 'reference', ['\\text{fee}_q=\\min\\!\\Big(\\sum_{d\\in q}\\tfrac{F(N_d)}{365},\\ \\bar N_q\\,c\\,\\tfrac{D_q}{365}\\Big)'], ['F(N)', 'N_d', '\\bar N_q,\\ D_q', 'c'],
    { text: 'Tracker Fund of Hong Kong, Prospectus (17 Apr 2026), PDF pp.50–51', url: 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0417/2026041700318.pdf' }],
  ['lim', 'baseline', ['w_i=\\dfrac{q_i\\,p_i}{\\sum_j q_j\\,p_j}\\le 10\\%,\\qquad \\dfrac{q_i\\,U/10^6}{N_i}\\le 10\\%'], ['q_i', 'U', 'N_i'],
    { text: 'SFC, Code on Unit Trusts and Mutual Funds, chapter 7 and 8.6', url: 'https://www.sfc.hk/-/media/EN/assets/components/codes/files-current/web/codes/section-ii-code-on-unit-trusts-and-mutual-funds/Section-II-code-on-unit-trusts-and-mutual-funds.pdf' }],
  ['nav', 'baseline', ['|e|\\ge 0.5\\%\\ \\Rightarrow\\ \\text{report; compensate the fund}', '|e|\\ge 0.5\\%\\ \\text{and}\\ x\\,|e|>100\\ \\Rightarrow\\ \\text{compensate the investor}'], ['e', 'x']],
];

export default function Trustee() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('trustee/summary', {});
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
                { label: t('kBook'), value: fmt.hkd(d.total, lang, 1), sub: t('kBookSub', { d: fmt.date(d.as_of, lang) }) },
                { label: t('kLead'), value: fmt.pct(k.lead_share, 1, lang), sub: t('kLeadSub', { n: k.lead_funds }) },
                { label: t('kTop'), value: fmt.pct(k.largest_share, 1, lang), sub: k.largest },
                { label: t('kEff'), value: fmt.num(k.eff_n, 1, lang), sub: t('kEffSub') },
                { label: t('kMove', { d: fmt.date(d.as_of, lang) }), value: `${fmt.signed(k.move, 1, lang)}%`, sub: t('kMoveSub') },
              ]} />
            </Section>
            <ModuleTabs render={{
              results: () => (
                <>
                  <Book t={t} lang={lang} d={d} />
                  <FeeCheck t={t} lang={lang} />
                  <Limits t={t} lang={lang} />
                  <NavError t={t} lang={lang} />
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
