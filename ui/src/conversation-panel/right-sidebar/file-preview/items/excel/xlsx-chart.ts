import type { EChartsCoreOption } from 'echarts/core'
import type { CSSProperties } from 'vue'
import { adjustLightness } from './xlsx-color'
import { childElement, childElements, descendantElement } from './xlsx-drawing'

/** 引用区域的数据：texts 为按单元格格式显示的文本，numbers 为数值（非数值为 null），format 为首个数值单元格的数字格式。 */
export interface ChartRangeData {
  texts: string[]
  numbers: (number | null)[]
  format?: string
}

/** 图表取数与数值格式化，由工作簿解析方提供。 */
export interface ChartDataSource {
  readRange(reference: string): ChartRangeData | undefined
  formatNumber(value: number, format?: string): string
}

export interface ChartPreview {
  option: EChartsCoreOption
  /** 图表区背景与边框 */
  frameStyle: CSSProperties
}

type ChartKind = 'line' | 'area' | 'bar' | 'scatter' | 'pie' | 'doughnut'

const CHART_KINDS: Readonly<Record<string, ChartKind>> = {
  lineChart: 'line',
  line3DChart: 'line',
  areaChart: 'area',
  area3DChart: 'area',
  barChart: 'bar',
  bar3DChart: 'bar',
  scatterChart: 'scatter',
  bubbleChart: 'scatter',
  pieChart: 'pie',
  pie3DChart: 'pie',
  ofPieChart: 'pie',
  doughnutChart: 'doughnut',
}

/** 主题色名到 Excel 主题色序号（见 xlsx-color 的 DEFAULT_THEME_COLORS） */
const SCHEME_COLOR_INDEX: Readonly<Record<string, number>> = {
  lt1: 0,
  bg1: 0,
  dk1: 1,
  tx1: 1,
  lt2: 2,
  bg2: 2,
  dk2: 3,
  tx2: 3,
  accent1: 4,
  accent2: 5,
  accent3: 6,
  accent4: 7,
  accent5: 8,
  accent6: 9,
  hlink: 10,
  folHlink: 11,
}

const LINE_DASH: Readonly<Record<string, 'dashed' | 'dotted'>> = {
  dash: 'dashed',
  lgDash: 'dashed',
  dashDot: 'dashed',
  lgDashDot: 'dashed',
  lgDashDotDot: 'dashed',
  sysDash: 'dashed',
  sysDashDot: 'dashed',
  sysDashDotDot: 'dashed',
  dot: 'dotted',
  sysDot: 'dotted',
}

const MARKER_SYMBOLS: Readonly<Record<string, string>> = {
  circle: 'circle',
  square: 'rect',
  diamond: 'diamond',
  triangle: 'triangle',
  star: 'pin',
}

const TEXT_COLOR = '#595959'
const AXIS_LINE_COLOR = '#BFBFBF'
const GRID_LINE_COLOR = '#D9D9D9'
const EMU_PER_POINT = 12700
const POINT_TO_PIXEL = 4 / 3

const getValue = (element: Element | undefined, name: string) => childElement(element, name)?.getAttribute('val') ?? undefined

// 布尔属性元素：存在且未写 val 时为真
function isEnabled(element: Element | undefined, name: string, fallback = false) {
  const flag = childElement(element, name)
  if (!flag) return fallback
  const value = flag.getAttribute('val')
  return value === null || value === '1' || value === 'true'
}

/** 解析 DrawingML 颜色（srgbClr、schemeClr、sysClr、prstClr），含亮度调整 lumMod / lumOff / shade / tint。 */
function readColor(colorElement: Element | undefined, themeColors: string[]): string | undefined {
  if (!colorElement) return undefined
  const value = colorElement.getAttribute('val') ?? ''
  if (colorElement.localName === 'prstClr') return value || undefined
  const hex =
    colorElement.localName === 'srgbClr'
      ? value
      : colorElement.localName === 'sysClr'
        ? colorElement.getAttribute('lastClr')
        : colorElement.localName === 'schemeClr'
          ? themeColors[SCHEME_COLOR_INDEX[value] ?? -1]
          : undefined
  if (!hex || !/^[0-9A-F]{6}$/i.test(hex)) return undefined
  const modifier = (name: string) => {
    const modifierValue = getValue(colorElement, name)
    return modifierValue === undefined ? undefined : Number(modifierValue) / 100000
  }
  const lumMod = modifier('lumMod')
  const lumOff = modifier('lumOff')
  const shade = modifier('shade')
  const tint = modifier('tint')
  if (lumMod === undefined && lumOff === undefined && shade === undefined && tint === undefined) return `#${hex}`
  return `#${adjustLightness(hex, (lightness) => {
    let adjusted = lightness * (lumMod ?? 1) + (lumOff ?? 0)
    if (shade !== undefined) adjusted *= shade
    if (tint !== undefined) adjusted = adjusted * tint + (1 - tint)
    return adjusted
  })}`
}

/** 读取填充颜色：纯色、渐变取第一个色标，noFill 返回 transparent。 */
function readFillColor(element: Element | undefined, themeColors: string[]): string | undefined {
  if (!element) return undefined
  if (childElement(element, 'noFill')) return 'transparent'
  const solid = childElement(element, 'solidFill')
  if (solid) return readColor(solid.firstElementChild ?? undefined, themeColors)
  const gradientStop = descendantElement(childElement(element, 'gradFill'), 'gs')
  return readColor(gradientStop?.firstElementChild ?? undefined, themeColors)
}

function readLine(shapeProperties: Element | undefined, themeColors: string[]) {
  const line = childElement(shapeProperties, 'ln')
  const width = line?.getAttribute('w')
  return {
    color: readFillColor(line, themeColors),
    width: width ? (Number(width) / EMU_PER_POINT) * POINT_TO_PIXEL : undefined,
    type: LINE_DASH[getValue(line, 'prstDash') ?? ''],
  }
}

function readRichText(rich: Element | undefined) {
  if (!rich) return ''
  return Array.from(rich.getElementsByTagNameNS('*', 'p'), (paragraph) =>
    Array.from(paragraph.getElementsByTagNameNS('*', 't'), (text) => text.textContent ?? '').join(''),
  )
    .filter(Boolean)
    .join('\n')
}

/** 读取数据：优先按引用从单元格取数，引用无法解析（外部链接、名称等）时使用图表缓存或字面量。 */
function readData(element: Element | undefined, source: ChartDataSource): ChartRangeData | undefined {
  if (!element) return undefined
  const reference = descendantElement(element, 'f')?.textContent?.trim()
  const fromCells = reference ? source.readRange(reference) : undefined
  if (fromCells) return fromCells
  const cache = ['numCache', 'strCache', 'numLit', 'strLit'].map((name) => descendantElement(element, name)).find(Boolean)
  if (!cache) return undefined
  const texts: string[] = Array.from({ length: Number(getValue(cache, 'ptCount') ?? 0) }, () => '')
  childElements(cache, 'pt').forEach((point) => {
    texts[Number(point.getAttribute('idx') ?? texts.length)] = childElement(point, 'v')?.textContent ?? ''
  })
  return {
    texts,
    numbers: texts.map((text) => (text === '' || Number.isNaN(Number(text)) ? null : Number(text))),
    format: childElement(cache, 'formatCode')?.textContent ?? undefined,
  }
}

function readTitle(title: Element | undefined, source: ChartDataSource) {
  const text = childElement(title, 'tx')
  if (!text) return undefined
  const rich = childElement(text, 'rich')
  return rich ? readRichText(rich) : readData(childElement(text, 'strRef'), source)?.texts.join(' ')
}

// 标题字号与加粗取自第一个设置了的文字属性；未设置时按 Excel 默认标题（加粗）
function readTitleFont(title: Element | undefined) {
  const properties = [
    ...Array.from(title?.getElementsByTagNameNS('*', 'rPr') ?? []),
    ...Array.from(title?.getElementsByTagNameNS('*', 'defRPr') ?? []),
  ]
  const size = properties.map((element) => element.getAttribute('sz')).find(Boolean)
  const bold = properties.map((element) => element.getAttribute('b')).find((value) => value !== null)
  return { fontSize: size ? (Number(size) / 100) * POINT_TO_PIXEL : 18, fontWeight: bold === '0' ? 'normal' : 'bold' }
}

interface ParsedSeries {
  name: string
  categories?: ChartRangeData
  values?: ChartRangeData
  xValues?: ChartRangeData
  element: Element
}

function readSeries(group: Element, source: ChartDataSource): ParsedSeries[] {
  return childElements(group, 'ser')
    .sort((first, second) => Number(getValue(first, 'order') ?? 0) - Number(getValue(second, 'order') ?? 0))
    .map((series, index) => {
      const nameElement = childElement(series, 'tx')
      const name =
        childElement(nameElement, 'v')?.textContent ?? readData(childElement(nameElement, 'strRef'), source)?.texts[0] ?? `Series${index + 1}`
      return {
        name,
        element: series,
        categories: readData(childElement(series, 'cat'), source),
        values: readData(childElement(series, 'val') ?? childElement(series, 'yVal'), source),
        xValues: readData(childElement(series, 'xVal'), source),
      }
    })
}

// 数据标签：显示数值 / 类别名 / 百分比（饼图）
function readLabel(series: Element, group: Element, kind: ChartKind, format: (value: number) => string) {
  const labels = childElement(series, 'dLbls') ?? childElement(group, 'dLbls')
  if (!labels || isEnabled(labels, 'delete')) return undefined
  const showValue = isEnabled(labels, 'showVal')
  const showCategory = isEnabled(labels, 'showCatName')
  const showPercent = isEnabled(labels, 'showPercent')
  if (!showValue && !showCategory && !showPercent) return undefined
  return {
    show: true,
    color: TEXT_COLOR,
    position: kind === 'pie' || kind === 'doughnut' ? 'outside' : 'top',
    formatter: (params: { name: string; value: unknown; percent?: number }) => {
      const value = Array.isArray(params.value) ? params.value[1] : params.value
      return [
        showCategory ? params.name : '',
        showValue && typeof value === 'number' ? format(value) : '',
        showPercent && params.percent !== undefined ? `${params.percent}%` : '',
      ]
        .filter(Boolean)
        .join(' ')
    },
  }
}

function legendOption(chart: Element) {
  const legend = childElement(chart, 'legend')
  if (!legend) return { show: false }
  const position = getValue(legend, 'legendPos') ?? 'r'
  const base = { show: true, type: 'scroll', textStyle: { color: TEXT_COLOR, fontSize: 12 }, itemWidth: 16, itemHeight: 8 }
  if (position === 'b') return { ...base, bottom: 4, left: 'center' }
  if (position === 't') return { ...base, top: 36, left: 'center' }
  if (position === 'l') return { ...base, left: 4, top: 'middle', orient: 'vertical' }
  if (position === 'tr') return { ...base, right: 4, top: 36, orient: 'vertical' }
  return { ...base, right: 4, top: 'middle', orient: 'vertical' }
}

function chartFrameStyle(chartSpace: Element, themeColors: string[]): CSSProperties {
  const shape = childElement(chartSpace, 'spPr')
  const background = readFillColor(shape, themeColors)
  const line = childElement(shape, 'ln')
  const borderColor = line ? readFillColor(line, themeColors) : '#D9D9D9'
  return {
    backgroundColor: background ?? '#FFFFFF',
    border: borderColor && borderColor !== 'transparent' ? `1px solid ${borderColor}` : 'none',
  }
}

function axisNameStyle(axis: Element | undefined, source: ChartDataSource) {
  const name = readTitle(childElement(axis, 'title'), source)
  return name ? { name, nameLocation: 'middle', nameTextStyle: { color: TEXT_COLOR, fontSize: 13, fontWeight: 'bold' } } : {}
}

/** 数值轴：最值、反向、网格线、数字格式（未链接源数据时使用坐标轴自己的格式）。 */
function valueAxisOption(axis: Element | undefined, source: ChartDataSource, fallbackFormat: string | undefined, scale: boolean) {
  const scaling = childElement(axis, 'scaling')
  const min = getValue(scaling, 'min')
  const max = getValue(scaling, 'max')
  const numberFormat = childElement(axis, 'numFmt')
  const format =
    numberFormat && numberFormat.getAttribute('sourceLinked') !== '1' ? (numberFormat.getAttribute('formatCode') ?? undefined) : fallbackFormat
  return {
    type: 'value',
    show: !isEnabled(axis, 'delete'),
    min: min === undefined ? undefined : Number(min),
    max: max === undefined ? undefined : Number(max),
    scale: scale && min === undefined,
    inverse: getValue(scaling, 'orientation') === 'maxMin',
    position: getValue(axis, 'axPos') === 'r' ? 'right' : getValue(axis, 'axPos') === 't' ? 'top' : undefined,
    splitLine: { show: Boolean(childElement(axis, 'majorGridlines')), lineStyle: { color: GRID_LINE_COLOR } },
    axisLine: { show: false },
    axisLabel: { color: TEXT_COLOR, formatter: (value: number) => source.formatNumber(value, format) },
    ...axisNameStyle(axis, source),
  }
}

function pieOption(group: Element, kind: ChartKind, source: ChartDataSource, themeColors: string[]) {
  const [series] = readSeries(group, source)
  if (!series?.values) return undefined
  const format = (value: number) => source.formatNumber(value, series.values?.format)
  const pointColors = new Map(
    childElements(series.element, 'dPt').map((point) => [Number(getValue(point, 'idx')), readFillColor(childElement(point, 'spPr'), themeColors)]),
  )
  const holeSize = Number(getValue(group, 'holeSize') ?? 50)
  return {
    // 饼图默认按数据点轮换主题强调色
    color: themeColors.slice(4, 10).map((hex) => `#${hex}`),
    tooltip: { trigger: 'item', valueFormatter: (value: unknown) => (typeof value === 'number' ? format(value) : String(value ?? '')) },
    series: [
      {
        type: 'pie',
        name: series.name,
        radius: kind === 'doughnut' ? [`${(holeSize * 0.65).toFixed(0)}%`, '65%'] : '65%',
        center: ['50%', '55%'],
        label: readLabel(series.element, group, kind, format) ?? { show: false },
        data: series.values.numbers.map((value, index) => ({
          name: series.categories?.texts[index] ?? String(index + 1),
          value,
          itemStyle: pointColors.get(index) ? { color: pointColors.get(index) } : undefined,
        })),
      },
    ],
  }
}

/** 类别图（折线、面积、柱形 / 条形及其组合）与散点图，最多一主一次两条数值轴。 */
function axisChartOption(
  plotArea: Element,
  groups: Array<{ element: Element; kind: ChartKind }>,
  chart: Element,
  source: ChartDataSource,
  themeColors: string[],
) {
  const axes = new Map(
    Array.from(plotArea.children)
      .filter((element) => ['catAx', 'valAx', 'dateAx', 'serAx'].includes(element.localName))
      .map((element) => [getValue(element, 'axId') ?? '', element]),
  )
  const scatter = groups.every((group) => group.kind === 'scatter')
  const horizontal = groups.some((group) => group.kind === 'bar' && getValue(group.element, 'barDir') === 'bar')
  const valueAxisIds: string[] = []
  const series: Record<string, unknown>[] = []
  let categoryAxis: Element | undefined
  let xValueAxis: Element | undefined
  let categories: string[] = []
  let firstFormat: string | undefined
  let colorIndex = 0
  const accentColors = themeColors.slice(4, 10).map((hex) => `#${hex}`)
  const blanksAsSpan = getValue(chart, 'dispBlanksAs') === 'span'

  groups.forEach(({ element: group, kind }, groupIndex) => {
    if (scatter !== (kind === 'scatter')) return
    const axisIds = childElements(group, 'axId').map((axisId) => axisId.getAttribute('val') ?? '')
    const valueAxisId = scatter ? axisIds[1] : axisIds.find((axisId) => axes.get(axisId)?.localName === 'valAx')
    if (scatter) xValueAxis ??= axes.get(axisIds[0] ?? '')
    else categoryAxis ??= axisIds.map((axisId) => axes.get(axisId)).find((axis) => axis && axis.localName !== 'valAx')
    if (valueAxisId && !valueAxisIds.includes(valueAxisId) && valueAxisIds.length < 2) valueAxisIds.push(valueAxisId)
    const valueAxisIndex = Math.max(0, valueAxisIds.indexOf(valueAxisId ?? ''))
    const grouping = getValue(group, 'grouping') ?? 'standard'
    const stacked = grouping === 'stacked' || grouping === 'percentStacked'
    const groupSeries = readSeries(group, source)
    // 百分比堆积：按类别换算为各系列所占比例
    const totals =
      grouping === 'percentStacked'
        ? groupSeries.reduce<number[]>((sums, item) => {
            item.values?.numbers.forEach((value, index) => (sums[index] = (sums[index] ?? 0) + Math.abs(value ?? 0)))
            return sums
          }, [])
        : undefined
    const gapWidth = Number(getValue(group, 'gapWidth') ?? 150)
    const overlap = Number(getValue(group, 'overlap') ?? (stacked ? 100 : 0))
    const lineMarkers = isEnabled(group, 'marker', kind === 'line')
    const scatterStyle = getValue(group, 'scatterStyle') ?? 'marker'

    groupSeries.forEach((item) => {
      if (!item.values) return
      if (!categories.length && item.categories) categories = item.categories.texts
      const format = totals ? '0%' : item.values.format
      firstFormat ??= format
      const formatValue = (value: number) => source.formatNumber(value, format)
      const shape = childElement(item.element, 'spPr')
      const line = readLine(shape, themeColors)
      const defaultColor = accentColors[colorIndex++ % accentColors.length]
      const seriesColor = kind === 'line' || kind === 'scatter' ? line.color : readFillColor(shape, themeColors)
      const color = seriesColor && seriesColor !== 'transparent' ? seriesColor : defaultColor
      const marker = childElement(item.element, 'marker')
      const markerSymbol = getValue(marker, 'symbol')
      const showSymbol = markerSymbol ? markerSymbol !== 'none' : kind === 'scatter' || (kind === 'line' && lineMarkers)
      const values = totals
        ? item.values.numbers.map((value, index) => (value === null || !totals[index] ? null : value / totals[index]!))
        : item.values.numbers
      const axisIndex = horizontal ? { xAxisIndex: valueAxisIndex } : { yAxisIndex: valueAxisIndex }
      const common = {
        name: item.name,
        ...axisIndex,
        stack: stacked ? `stack-${groupIndex}` : undefined,
        label: readLabel(item.element, group, kind, formatValue),
        tooltip: { valueFormatter: (value: unknown) => (typeof value === 'number' ? formatValue(value) : String(value ?? '—')) },
        itemStyle: { color },
      }
      if (kind === 'bar') {
        series.push({
          ...common,
          type: 'bar',
          data: values,
          barGap: `${-overlap}%`,
          barCategoryGap: `${Math.round((gapWidth / (gapWidth + 100)) * 100)}%`,
        })
      } else if (kind === 'scatter') {
        const xValues = item.xValues?.numbers
        // 散点图样式为 marker / none 或系列线条为 noFill 时只画点
        const showLine = line.color !== 'transparent' && scatterStyle !== 'marker' && scatterStyle !== 'none'
        series.push({
          ...common,
          type: showLine ? 'line' : 'scatter',
          lineStyle: { color, width: line.width ?? 2, type: line.type },
          showSymbol,
          symbol: MARKER_SYMBOLS[markerSymbol ?? ''] ?? 'circle',
          smooth: isEnabled(item.element, 'smooth'),
          data: values.map((value, index) => [xValues?.[index] ?? index + 1, value]),
        })
      } else {
        series.push({
          ...common,
          type: 'line',
          data: values,
          showSymbol,
          symbol: MARKER_SYMBOLS[markerSymbol ?? ''] ?? 'circle',
          smooth: isEnabled(item.element, 'smooth'),
          connectNulls: blanksAsSpan,
          lineStyle: { color, width: line.width ?? 2, type: line.type },
          areaStyle: kind === 'area' ? { color, opacity: 1 } : undefined,
        })
      }
    })
  })
  if (!series.length) return undefined

  const lineLike = groups.every((group) => group.kind !== 'bar' && group.kind !== 'area')
  const valueAxes = (valueAxisIds.length ? valueAxisIds : ['']).map((axisId, index) => ({
    ...valueAxisOption(axes.get(axisId), source, firstFormat, lineLike),
    ...(index === 1 && !getValue(axes.get(axisId), 'axPos') ? { position: horizontal ? 'top' : 'right' } : {}),
    nameGap: 0,
    nameRotate: horizontal ? 0 : 90,
  }))
  const firstAxis = scatter
    ? { ...valueAxisOption(xValueAxis, source, undefined, true), nameGap: 0 }
    : {
        type: 'category',
        data: categories,
        show: !isEnabled(categoryAxis, 'delete'),
        inverse: getValue(childElement(categoryAxis, 'scaling'), 'orientation') === 'maxMin',
        boundaryGap: groups.some((group) => group.kind === 'bar') || getValue(categoryAxis, 'crossBetween') !== 'midCat',
        axisLine: { lineStyle: { color: AXIS_LINE_COLOR } },
        axisTick: { show: false },
        axisLabel: { color: TEXT_COLOR, hideOverlap: true, rotate: !horizontal && categories.length > 12 ? 45 : 0 },
        ...axisNameStyle(categoryAxis, source),
        nameGap: 0,
        nameRotate: horizontal ? 90 : 0,
      }
  return {
    color: accentColors,
    tooltip: { trigger: scatter ? 'item' : 'axis', confine: true },
    xAxis: horizontal ? valueAxes : firstAxis,
    yAxis: horizontal ? firstAxis : valueAxes,
    series,
  }
}

/** 把图表 XML 转换为 ECharts 配置；雷达图、股价图、曲面图等不支持的类型返回 undefined。 */
export function toChartPreview(chartDocument: Document, source: ChartDataSource, themeColors: string[]): ChartPreview | undefined {
  const chartSpace = chartDocument.documentElement
  const chart = childElement(chartSpace, 'chart')
  const plotArea = childElement(chart, 'plotArea')
  if (!chart || !plotArea) return undefined
  const groups = Array.from(plotArea.children)
    .filter((element) => CHART_KINDS[element.localName])
    .map((element) => ({ element, kind: CHART_KINDS[element.localName]! }))
  if (!groups.length) return undefined
  const [firstGroup] = groups as [(typeof groups)[number]]
  const pie = firstGroup.kind === 'pie' || firstGroup.kind === 'doughnut'
  const plotOption = pie
    ? pieOption(firstGroup.element, firstGroup.kind, source, themeColors)
    : axisChartOption(plotArea, groups, chart, source, themeColors)
  if (!plotOption) return undefined

  // 没有标题元素时，Excel 对单系列图表以系列名作为标题
  const titleElement = childElement(chart, 'title')
  const autoTitle =
    !titleElement && !isEnabled(chart, 'autoTitleDeleted') && pie ? (plotOption.series[0] as { name?: string } | undefined)?.name : undefined
  const title = readTitle(titleElement, source) ?? autoTitle
  const titleFont = readTitleFont(titleElement)
  const legend = legendOption(chart)
  return {
    option: {
      animation: false,
      title: title ? { text: title, left: 'center', top: 8, textStyle: { color: '#333333', ...titleFont } } : undefined,
      legend,
      grid: {
        top: title ? 52 : 16,
        bottom: legend.show && 'bottom' in legend ? 40 : 16,
        left: legend.show && 'left' in legend && legend.left === 4 ? 96 : 16,
        right: legend.show && 'right' in legend ? 96 : 16,
      },
      ...plotOption,
    },
    frameStyle: chartFrameStyle(chartSpace, themeColors),
  }
}
