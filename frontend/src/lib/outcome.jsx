import { ArrowRight } from 'lucide-react';
import { fmt, isNum } from './format.js';

/** The two questions a comparison answers (backend/core/experiments.py) and the wording of their outcomes. The same
 * words are used on every page, in the model lab and in the README. */
const WORDS = {
  en: {
    ingredient: 'Against the simpler model', naive: 'Against the naive baseline', head: ['Compared with', 'Baseline → model', 'Change', 'Result'],
    outcome: {
      ingredient: { improved: 'Beats the simpler model', inconclusive: 'Too close to call', not_improved: 'Does not beat the simpler model', not_a_test: 'Not a test (holds by construction)' },
      naive: { improved: 'Beats the baseline', inconclusive: 'Too close to call', not_improved: 'Does not beat the baseline', not_a_test: 'Not a test (holds by construction)' },
    },
  },
  zh: {
    ingredient: '对比较简单的模型', naive: '对简单基准', head: ['比较对象', '基准 → 模型', '变化', '结论'],
    outcome: {
      ingredient: { improved: '胜过较简单的模型', inconclusive: '难分高下', not_improved: '未胜过较简单的模型', not_a_test: '不算检验（按构造成立）' },
      naive: { improved: '胜过基准', inconclusive: '难分高下', not_improved: '未胜过基准', not_a_test: '不算检验（按构造成立）' },
    },
  },
};
const words = (lang) => WORDS[lang] || WORDS.en;

export const kindLabel = (kind, lang) => words(lang)[kind] || kind;
export const outcomeLabel = (kind, outcome, lang) => (words(lang).outcome[kind] || {})[outcome] || outcome;
/** The entry that carries the single verdict of a result. */
export const primaryComparison = (comparisons) => (comparisons || []).find((c) => c.primary) || null;
/** Change of the metric from the reference to the model, in percent of the reference. */
export const metricChange = (c) => (isNum(c.change_pct) ? (c.lower_is_better ? -c.change_pct : c.change_pct) : null);

/** One row per comparison: what is compared, reference value → model value, change in percent, outcome. */
export function ComparisonRows({ comparisons, lang, compact = false }) {
  const val = (side, unit) => (side && isNum(side.value) ? `${fmt.num(side.value, side.digits ?? 2, lang)}${unit ? ` ${unit}` : ''}` : '—');
  return (
    <div className={`cmp${compact ? ' compact' : ''}`}>
      {!compact && <div className="cmp-row cmp-head" aria-hidden="true">{words(lang).head.map((h) => <span key={h}>{h}</span>)}</div>}
      {comparisons.map((c, i) => (
        <div className="cmp-row" key={i} title={c.test || undefined}>
          <div className="cmp-what"><span className="cmp-kind">{kindLabel(c.kind, lang)}</span><span className="cmp-label">{c.label}</span></div>
          <div className="cmp-nums num"><span>{val(c.reference)}</span><ArrowRight size={14} aria-hidden="true" /><b>{val(c.model, c.unit)}</b></div>
          <div className="cmp-chg num">{isNum(metricChange(c)) ? `${fmt.signed(metricChange(c), 1, lang)}%` : '—'}</div>
          <span className={`badge ${c.outcome === 'not_a_test' ? 'neutral' : c.outcome}`}>{outcomeLabel(c.kind, c.outcome, lang)}</span>
        </div>
      ))}
    </div>
  );
}
