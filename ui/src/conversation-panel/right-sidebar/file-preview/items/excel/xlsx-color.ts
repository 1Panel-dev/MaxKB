import type { Color } from 'exceljs'

export type CellColor = Partial<Color> & { tint?: number; indexed?: number }

/** Excel 默认主题色，文件未带主题时使用；顺序为 Excel 主题色序号：浅 1、深 1、浅 2、深 2、强调 1–6、超链接、已访问超链接。 */
export const DEFAULT_THEME_COLORS = [
  'FFFFFF',
  '000000',
  'E7E6E6',
  '44546A',
  '4472C4',
  'ED7D31',
  'A5A5A5',
  'FFC000',
  '5B9BD5',
  '70AD47',
  '0563C1',
  '954F72',
]

/** Excel 旧版索引色（0–63），64、65 为系统前景色与背景色，按未设置处理。 */
const INDEXED_COLORS = (
  '000000 FFFFFF FF0000 00FF00 0000FF FFFF00 FF00FF 00FFFF 000000 FFFFFF FF0000 00FF00 0000FF FFFF00 FF00FF 00FFFF ' +
  '800000 008000 000080 808000 800080 008080 C0C0C0 808080 9999FF 993366 FFFFCC CCFFFF 660066 FF8080 0066CC CCCCFF ' +
  '000080 FF00FF FFFF00 00FFFF 800080 800000 008080 0000FF 00CCFF CCFFFF CCFFCC FFFF99 99CCFF FF99CC CC99FF FFCC99 ' +
  '3366FF 33CCCC 99CC00 FFCC00 FF9900 FF6600 666699 969696 003366 339966 003300 333300 993300 993366 333399 333333'
).split(' ')

/** 主题 XML 中颜色的排列顺序为深 1、浅 1、深 2、浅 2，Excel 的主题色序号把每组深浅对调。 */
export function parseThemeColors(xml: string): string[] {
  const scheme = new DOMParser().parseFromString(xml, 'application/xml').getElementsByTagNameNS('*', 'clrScheme')[0]
  if (!scheme) return DEFAULT_THEME_COLORS
  const colors = Array.from(scheme.children, (element) => {
    const color = element.firstElementChild
    return (color?.getAttribute('val') && color.localName === 'srgbClr' ? color.getAttribute('val') : color?.getAttribute('lastClr')) ?? ''
  })
  const [dark1, light1, dark2, light2, ...rest] = colors
  const themeColors = [light1, dark1, light2, dark2, ...rest]
  return DEFAULT_THEME_COLORS.map((fallback, index) => (/^[0-9A-F]{6}$/i.test(themeColors[index] ?? '') ? themeColors[index]! : fallback))
}

/** 在 HSL 空间调整颜色亮度，返回 6 位十六进制。 */
export function adjustLightness(hex: string, adjust: (lightness: number) => number) {
  const [red, green, blue] = [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16) / 255) as [number, number, number]
  const max = Math.max(red, green, blue)
  const min = Math.min(red, green, blue)
  let hue = 0
  let saturation = 0
  let lightness = (max + min) / 2
  if (max !== min) {
    const delta = max - min
    saturation = lightness > 0.5 ? delta / (2 - max - min) : delta / (max + min)
    if (max === red) hue = (green - blue) / delta + (green < blue ? 6 : 0)
    else if (max === green) hue = (blue - red) / delta + 2
    else hue = (red - green) / delta + 4
    hue /= 6
  }
  lightness = Math.min(1, Math.max(0, adjust(lightness)))
  const toChannel = (offset: number) => {
    const k = (offset + hue * 12) % 12
    const amount = saturation * Math.min(lightness, 1 - lightness)
    const value = lightness - amount * Math.max(-1, Math.min(k - 3, 9 - k, 1))
    return Math.round(value * 255)
      .toString(16)
      .padStart(2, '0')
  }
  return `${toChannel(0)}${toChannel(8)}${toChannel(4)}`
}

/** 按 Excel 规则调整主题色明暗：tint 小于 0 变暗，大于 0 变亮。 */
function applyTint(hex: string, tint: number) {
  return adjustLightness(hex, (lightness) => (tint < 0 ? lightness * (1 + tint) : lightness * (1 - tint) + tint))
}

/** 解析单元格颜色：ARGB（忽略透明度，openpyxl 常写为 00）、主题色（含明暗调整）或旧版索引色。 */
export function resolveColor(color: CellColor | undefined, themeColors: string[]): string | undefined {
  if (!color) return undefined
  let hex: string | undefined
  if (typeof color.argb === 'string' && /^([0-9A-F]{2})?[0-9A-F]{6}$/i.test(color.argb)) hex = color.argb.slice(-6)
  else if (typeof color.theme === 'number') hex = themeColors[color.theme]
  else if (typeof color.indexed === 'number') hex = INDEXED_COLORS[color.indexed]
  if (!hex) return undefined
  return `#${color.tint ? applyTint(hex, color.tint) : hex}`
}
