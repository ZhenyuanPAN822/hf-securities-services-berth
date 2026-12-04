import { useState } from 'react';
import { C19Note, Callout, Experiment, Loading, ModelInventory, Page, Section, Tabs, useApi, useApp, useT } from '../lib/kit.jsx';
import { Scoreboard } from './Overview.jsx';

const T = {
  en: {
    crumb: 'Model lab', title: 'Every model and every comparison',
    lede: 'Each comparison names its baseline, its error measure and its test, and the result is shown whichever way it went. Model cards list what each model is for, how it is estimated and where it stops being reliable.',
    tests: 'Comparisons', models: 'Model cards', loading: 'Running the comparisons', open: 'Open the page',
    mods: { funds: 'Funds and ETFs', trustee: 'Trustee oversight', custody: 'Custody', connect: 'Stock Connect', cash: 'Client cash and rates', settlement: 'Settlement and lending' },
  },
  zh: {
    crumb: '模型实验室', title: '全部模型和全部比较',
    lede: '每项比较都写明基准、误差度量和检验，无论结果如何都照实列出。模型卡说明每个模型的用途、估计方法和失效的地方。',
    tests: '比较', models: '模型卡', loading: '正在运行比较', open: '打开页面',
    mods: { funds: '基金与 ETF', trustee: '受托监督', custody: '托管市场', connect: '港股通', cash: '客户现金与利率', settlement: '结算与证券借贷' },
  },
};
const ORDER = ['funds', 'trustee', 'custody', 'connect', 'cash', 'settlement'];

function Tests({ t, lang }) {
  const q = useApi('lab/scorecard', {});
  const L = T[lang] || T.en;
  if (!q.data) return <Section>{q.error ? <Callout kind="warn">{q.error.message}</Callout> : <Loading label={t('loading')} />}</Section>;
  const by = {};
  (q.data.experiments || []).forEach((e) => { (by[e.module] = by[e.module] || []).push(e); });
  return (
    <>
      <Section><Scoreboard experiments={q.data.experiments} lang={lang} /></Section>
      {ORDER.filter((m) => by[m]).map((m) => (
        <Section key={m} title={L.mods[m]} aside={<a href={`#/${m}`}>{t('open')}</a>}>
          {by[m].map((e) => <Experiment key={e.id} exp={e} />)}
        </Section>
      ))}
    </>
  );
}

export default function Research() {
  const t = useT(T);
  const { lang, query } = useApp();
  const [tab, setTab] = useState(query && query.tab === 'models' ? 'models' : 'tests');
  const L = T[lang] || T.en;
  return (
    <Page crumb={t('crumb')} title={t('title')} lede={t('lede')}>
      <C19Note style={{ marginBottom: 16 }} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'tests', label: t('tests') }, { id: 'models', label: t('models') }]} />
      <div role="tabpanel">{tab === 'tests' ? <Tests t={t} lang={lang} /> : <ModelInventory labels={{ ...L.mods, open: t('open') }} />}</div>
    </Page>
  );
}
