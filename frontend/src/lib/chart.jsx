import { useEffect, useMemo, useRef } from 'react';
import * as echarts from 'echarts';
import { useApp } from './app.jsx';
import { hkOption } from './hk.js';

// Series colours in order of use: charcoal, teal, slate blue, sand, wine, grey, green, plum.
export const palette = ['#2e3236', '#0f7c74', '#3a679a', '#b08a52', '#7b1e2c', '#9aa0a6', '#4f8a3c', '#6d5582'];
export const tone = {
  ink: '#1d1f21', soft: '#404244', muted: '#6c6f72', line: '#e6e7e4', lineStrong: '#c8cac6', blue: '#3a679a', teal: '#0f7c74',
  bronze: '#b08a52', navy: '#2e3236', green: '#0c7469', red: '#a1252b', sky: '#cbd9e8', cream: '#f6f6f5', amber: '#946512', wine: '#7b1e2c',
};
const FONT = '"Inter Variable", Inter, "Noto Sans SC", "PingFang SC", sans-serif';
const FONT_HK = '"Inter Variable", Inter, "Noto Sans HK", "PingFang HK", sans-serif';

const theme = (FONT) => {
const axisCommon = {
  axisLine: { lineStyle: { color: tone.lineStrong } },
  axisTick: { show: false },
  axisLabel: { color: tone.muted, fontSize: 12, fontFamily: FONT },
  splitLine: { lineStyle: { color: tone.line } },
  nameTextStyle: { color: tone.muted, fontSize: 12, fontFamily: FONT },
};

return {
  color: palette,
  backgroundColor: 'transparent',
  textStyle: { fontFamily: FONT, color: tone.ink },
  grid: { left: 8, right: 16, top: 58, bottom: 8, containLabel: true }, // room for the legend row and the axis unit under it
  legend: { top: 0, left: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 3, itemGap: 16, textStyle: { color: tone.soft, fontSize: 12, fontFamily: FONT } },
  tooltip: {
    backgroundColor: '#fff', borderColor: tone.lineStrong, borderWidth: 1, padding: [8, 12],
    textStyle: { color: tone.ink, fontSize: 12.5, fontFamily: FONT }, extraCssText: 'box-shadow:0 8px 24px rgba(22,24,26,.12);border-radius:2px;',
    axisPointer: { lineStyle: { color: tone.bronze, type: 'dashed' }, crossStyle: { color: tone.bronze } },
  },
  categoryAxis: { ...axisCommon, splitLine: { show: false } },
  valueAxis: { ...axisCommon, axisLine: { show: false } },
  timeAxis: { ...axisCommon, axisLabel: { ...axisCommon.axisLabel, hideOverlap: true }, splitLine: { show: false } },
  line: { symbol: 'none', lineStyle: { width: 2 }, emphasis: { focus: 'series' } },
  bar: { barMaxWidth: 34, itemStyle: { borderRadius: 0 } },
};
};
echarts.registerTheme('berth', theme(FONT));
echarts.registerTheme('berth-hk', theme(FONT_HK)); // 粵語: Hong Kong glyph forms

/** A legend row and an axis unit both sit above the plot; when a chart has both, keep enough headroom
 *  for the unit to sit under the legend instead of on top of it. */
function withHeadroom(option) {
  const arr = (x) => (Array.isArray(x) ? x : x ? [x] : []);
  const hasLegend = arr(option.legend).some((l) => l && l.show !== false);
  const named = [...arr(option.yAxis), ...arr(option.xAxis)].some((a) => a && a.name && (a.type === 'value' || a.type === 'log' || !a.type) && a.nameLocation !== 'middle');
  if (!hasLegend || !named) return option;
  const lift = (g) => ({ ...g, top: Math.max(typeof g.top === 'number' ? g.top : 0, 58) });
  if (Array.isArray(option.grid)) return option; // multi-grid layouts place their own legends
  return { ...option, grid: lift(option.grid || { left: 8, right: 16, bottom: 8, containLabel: true }) };
}

/** ECharts wrapper. Pass a normal option object; the house theme supplies colours, fonts and grid. */
export function Chart({ option: given, height = 340, onEvents, ariaLabel }) {
  const { ui } = useApp();
  const option = useMemo(() => (ui === 'yue' && given ? hkOption(given) : given), [given, ui]); // canvas text is not in the page
  const ref = useRef(null);
  const inst = useRef(null);
  useEffect(() => {
    inst.current = echarts.init(ref.current, ui === 'yue' ? 'berth-hk' : 'berth', { renderer: 'canvas', locale: ui === 'en' ? 'EN' : 'ZH' });
    const ro = new ResizeObserver(() => inst.current && inst.current.resize());
    ro.observe(ref.current);
    return () => { ro.disconnect(); inst.current.dispose(); inst.current = null; };
  }, []);
  useEffect(() => {
    if (!inst.current || !option) return;
    inst.current.setOption({ animationDuration: 500, animationEasing: 'cubicOut', ...withHeadroom(option) }, true);
    if (onEvents) Object.entries(onEvents).forEach(([ev, fn]) => { inst.current.off(ev); inst.current.on(ev, fn); });
  }, [option, onEvents]);
  return <div ref={ref} className="chart" style={{ height }} role="img" aria-label={ariaLabel || 'chart'} />;
}

// ---- option helpers ----
export const timeAxis = (extra = {}) => ({ type: 'time', ...extra });
export const valueAxis = (name, extra = {}) => ({ type: 'value', name, nameLocation: 'end', nameGap: 12, scale: true, ...extra });
export const axisTooltip = (valueFormatter) => ({ trigger: 'axis', valueFormatter });
export const lineSeries = (name, data, extra = {}) => ({ name, type: 'line', data, showSymbol: false, ...extra });
export const barSeries = (name, data, extra = {}) => ({ name, type: 'bar', data, ...extra });
/** Shaded band between lower and upper arrays of [x, y]: stack trick with a transparent base. */
export function bandSeries(name, lower, upper, color = tone.blue, opacity = 0.14) {
  const diff = upper.map((p, i) => [p[0], p[1] - lower[i][1]]);
  return [
    { name: `${name}-base`, type: 'line', data: lower, stack: `band-${name}`, lineStyle: { opacity: 0 }, symbol: 'none', silent: true, tooltip: { show: false }, legendHoverLink: false },
    { name, type: 'line', data: diff, stack: `band-${name}`, lineStyle: { opacity: 0 }, areaStyle: { color, opacity }, symbol: 'none', silent: true, tooltip: { show: false } },
  ];
}
export const zeroLine = (color = tone.lineStrong) => ({ silent: true, symbol: 'none', lineStyle: { color, type: 'solid', width: 1 }, data: [{ yAxis: 0 }], label: { show: false } });
export const markX = (x, label, color = tone.bronze) => ({ silent: true, symbol: 'none', lineStyle: { color, type: 'dashed' }, data: [{ xAxis: x }], label: { formatter: label, color: tone.soft, fontSize: 11 } });
export const diverging = (v) => (v >= 0 ? tone.green : tone.red);
export { echarts };
