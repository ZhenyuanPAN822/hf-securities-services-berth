import { DataTable, Page, Query, Section, fmt, srcLabel, useApi, useApp, useT } from '../lib/kit.jsx';

const T = {
  en: {
    title: 'Data sources', crumb: 'Platform',
    lede: 'Every dataset behind the analysis: who publishes it, how often, the latest observation it contains and when this site last fetched it. A failed refresh keeps the previous copy and marks it.',
    keptTitle: 'History this service keeps',
    keptIntro: 'The HKEXnews shareholding search looks back about twelve months and HKEX keeps about one month of daily quotation sheets. This service stores what it collects each day, so its history grows beyond those windows.',
    dataset: 'Dataset', provider: 'Publisher', first: 'First day', last: 'Latest day', days: 'Days', latest: 'Latest observation', retrieved: 'Retrieved', cadence: 'Cadence', rows: 'Rows', status: 'Status', ok: 'Current', stale: 'Stale copy',
    cadenceTitle: 'What updates when',
    c1: 'HIBOR fixings, the aggregate balance and the base rate: every business day (HKMA API).',
    c2: 'Stock Connect Southbound shareholding for every eligible security: every trading day (HKEXnews).',
    c3: 'CCASS participant shareholding for the 150 largest Southbound-eligible stocks, a list fixed on the 3 December 2026 close: every Friday and month end (HKEXnews); any other stock on request.',
    c4: 'Closing prices: HKEX daily quotation sheets from the day this service started collecting them; earlier closes from Yahoo Finance, a secondary source.',
    c5: 'Customer deposits by currency: monthly (HKMA Monthly Statistical Bulletin).',
    c6: 'Authorised funds, net asset value and flows: quarterly (SFC fund statistics).',
    c7: 'Aggregated reportable short positions: weekly (SFC).',
    c8: 'SOFR: every US business day (Federal Reserve Bank of New York).',
    c9: 'Tracker Fund of Hong Kong NAV, units outstanding and creation basket: every dealing day (the manager\'s summary filed on HKEXnews).',
    count: 'datasets retrieved', count1: 'dataset retrieved',
    docsTitle: 'Filings and documents read into the service', docsIntro: 'Fund documents, holdings files and rule books. Figures taken from them are entered with their page references and kept with the service; market data refreshes on its own.', docDate: 'As of',
  },
  zh: {
    title: '数据源', crumb: '平台',
    lede: '分析所用的每一份数据：发布机构、更新频率、所含最新观测的日期，以及本站最近一次取得数据的时间。刷新失败时保留上一份数据并加以标注。',
    keptTitle: '本站自行保存的历史数据',
    keptIntro: '披露易的持股查询只能回溯约十二个月，港交所每日报价表只保留约一个月。本站每天保存取得的数据，因此历史数据会超出这两个时限。',
    dataset: '数据集', provider: '发布机构', first: '起始日', last: '最新日', days: '天数', latest: '最新观测', retrieved: '取得时间', cadence: '更新频率', rows: '行数', status: '状态', ok: '最新', stale: '旧数据',
    cadenceTitle: '各类数据的更新节奏',
    c1: 'HIBOR 定盘、总结余、基本利率：每个工作日（金管局 API）。',
    c2: '港股通南向持股（全部合资格证券）：每个交易日（披露易）。',
    c3: '市值最大的 150 只南向合资格股票（名单按 2026 年 12 月 3 日收盘市值确定，之后不变）的 CCASS 参与者持股：每周五和每月末（披露易）；其他股票在查询时即时读取。',
    c4: '收盘价：自本站开始保存起采用港交所每日报价表；更早的收盘价来自 Yahoo Finance（次级来源）。',
    c5: '按币种划分的客户存款：每月（金管局《金融数据月报》）。',
    c6: '认可基金数量、资产净值和资金流向：每季度（证监会基金统计）。',
    c7: '淡仓申报汇总：每周（证监会）。',
    c8: 'SOFR：每个美国工作日（纽约联储）。',
    c9: '盈富基金资产净值、已发行单位和申购篮子：每个交易日（基金经理在披露易发布的概要）。',
    count: '份数据已取得', count1: '份数据已取得',
    docsTitle: '本站读入的披露文件', docsIntro: '基金文件、持仓文件和规则文本。从中摘取的数字连同页码一起录入，随本站保存；市场数据自动更新。', docDate: '截至',
  },
};

/** One row per dataset name: the most recent retrieval. */
function latestPerDataset(items) {
  const seen = new Map();
  items.forEach((r) => {
    const cur = seen.get(r.dataset);
    if (!cur || String(r.retrieved_at) > String(cur.retrieved_at)) seen.set(r.dataset, r);
  });
  return Array.from(seen.values());
}

export default function Data() {
  const t = useT(T);
  const { lang } = useApp();
  const q = useApi('sources', {});
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')}>
      <Section title={t('cadenceTitle')}>
        <ul style={{ margin: 0, paddingLeft: 20, color: 'var(--ink-soft)', lineHeight: 1.9, maxWidth: '90ch' }}>
          {['c1', 'c2', 'c9', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8'].map((k) => <li key={k}>{t(k)}</li>)}
        </ul>
      </Section>
      <Query q={q}>
        {(d) => (
          <>
            <Section title={t('keptTitle')} intro={t('keptIntro')}>
              <DataTable
                columns={[
                  { key: 'dataset', label: t('dataset'), render: (r) => (r.url ? <a href={r.url} target="_blank" rel="noreferrer">{r.dataset}</a> : r.dataset) },
                  { key: 'provider', label: t('provider') },
                  { key: 'first', label: t('first'), num: true, render: (r) => fmt.date(r.first, lang) },
                  { key: 'last', label: t('last'), num: true, render: (r) => fmt.date(r.last, lang) },
                  { key: 'days', label: t('days'), num: true, render: (r) => fmt.int(r.days, lang) },
                  { key: 'rows', label: t('rows'), num: true, render: (r) => fmt.int(r.rows, lang) },
                ]}
                rows={d.kept || []}
              />
            </Section>
            {(d.documents || []).length > 0 && (
              <Section title={t('docsTitle')} intro={t('docsIntro')}>
                <DataTable
                  columns={[
                    { key: 'dataset', label: t('dataset'), render: (r) => (r.url ? <a href={r.url} target="_blank" rel="noreferrer">{r.dataset}</a> : r.dataset) },
                    { key: 'provider', label: t('provider') },
                    { key: 'as_of', label: t('docDate'), num: true, render: (r) => (r.as_of ? fmt.date(r.as_of, lang) : '—') },
                  ]}
                  rows={d.documents}
                />
              </Section>
            )}
            {Object.entries(d.providers || {}).map(([prov, all]) => [prov, latestPerDataset(all)]).map(([prov, items]) => (
              <Section key={prov} title={srcLabel(prov, lang)} aside={`${items.length} ${t(items.length === 1 ? 'count1' : 'count')}`}>
                <DataTable
                  columns={[
                    { key: 'dataset', label: t('dataset'), render: (r) => (r.url ? <a href={r.url} target="_blank" rel="noreferrer">{srcLabel(r.dataset, lang)}</a> : srcLabel(r.dataset, lang)) },
                    { key: 'cadence', label: t('cadence'), render: (r) => srcLabel(r.cadence, lang) },
                    { key: 'as_of', label: t('latest'), num: true, render: (r) => (r.as_of ? (String(r.as_of).length > 10 ? r.as_of : fmt.date(r.as_of, lang)) : '—') },
                    { key: 'retrieved_at', label: t('retrieved'), num: true, render: (r) => fmt.time(r.retrieved_at, lang) },
                    { key: 'rows', label: t('rows'), num: true, render: (r) => fmt.int(r.rows, lang) },
                    { key: 'status', label: t('status'), render: (r) => <span className={`badge ${r.status === 'ok' ? 'improved' : 'inconclusive'}`}>{r.status === 'ok' ? t('ok') : t('stale')}</span> },
                  ]}
                  rows={items}
                />
              </Section>
            ))}
          </>
        )}
      </Query>
    </Page>
  );
}
