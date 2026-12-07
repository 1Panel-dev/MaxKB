/**
 * <echarts_rander> 标签内容（图表配置 JSON）转为图表脚本，交给沙箱 iframe 渲染。
 * 支持三种格式：ECharts option 本身；{ option, style } 附带图表容器样式；
 * { actionType: 'EVAL', option: '脚本', style? } 脚本可修改 option 与 style.value。
 */

type ChartStyle = Record<string, string>

interface ChartOptionPayload {
  actionType?: unknown
  option?: unknown
  style?: unknown
}

const DEFAULT_STYLE: ChartStyle = { height: '220px', width: '100%' }

const isPlainObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

// 样式在 iframe 内作用于图表容器，默认尺寸打底
const applyStyleScript = (styleExpression: string) =>
  `Object.assign(document.getElementById('main').style, ${JSON.stringify(DEFAULT_STYLE)}, ${styleExpression} || {});`

/** 返回图表脚本；内容不是合法的配置 JSON 时返回空字符串。 */
export function toEchartsScript(source: string): string {
  let payload: unknown
  try {
    payload = JSON.parse(source)
  } catch {
    return ''
  }
  if (!isPlainObject(payload)) return ''
  const { actionType, option, style } = payload as ChartOptionPayload
  const chartStyle = isPlainObject(style) ? style : null

  if (actionType === 'EVAL') {
    // 与旧版沙箱一致：脚本在 option、style 已声明的作用域中执行
    return [
      `var style = { value: ${JSON.stringify(chartStyle)} };`,
      'var option = {};',
      `eval(${JSON.stringify(String(option ?? ''))});`,
      applyStyleScript('style.value'),
    ].join('\n')
  }

  const chartOption = option ?? payload
  return [applyStyleScript(JSON.stringify(chartStyle)), `option = ${JSON.stringify(chartOption)};`].join('\n')
}
