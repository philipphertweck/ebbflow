import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const css = readFileSync(new URL('../../app/assets/css/main.css', import.meta.url), 'utf8')
function tokens(selector: string): Record<string, string> {
  const block = css.match(new RegExp(`^${selector} \\{([\\s\\S]*?)^\\}`, 'm'))![1]!
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/g)].map(m => [m[1]!, m[2]!]))
}
const light = tokens(':root')
// What .dark does not set stays as in light mode.
const modes = { light, dark: { ...light, ...tokens('\\.dark') } }

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}
const ratio = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi! + 0.05) / (lo! + 0.05)
}

const TILES = ['sky', 'green', 'mint', 'orange', 'peach', 'lemon']
// text token -> the backgrounds it stands on
const TEXT: [string, string[]][] = [
  ['ink', ['bg', 'panel', 'line', ...TILES]],
  ['muted', ['bg', 'panel']],
  ['link', ['bg', 'panel']],
  ['red', ['bg', 'panel']],
  ['pos', ['bg', 'panel']],
  ['warn', ['bg', 'panel']],
  ['on-blue', ['blue']],
  ['on-signal', ['signal']],
  // the current navigation entry
  ['bg', ['ink']]
]
const MARKS = ['cat-1', 'cat-2', 'cat-3', 'cat-4', 'cat-5', 'cat-6', 'cat-7', 'cat-8', 'cat-none', 'chart-income']

describe.each(Object.entries(modes))('contrast in %s mode', (_, t) => {
  it.each(TEXT.flatMap(([text, backs]) => backs.map(back => [text, back])))('%s on %s', (text, back) => {
    expect(ratio(t[text!]!, t[back!]!)).toBeGreaterThanOrEqual(4.5)
  })
  it.each(MARKS)('%s against page and panel', (mark) => {
    for (const back of ['bg', 'panel']) expect(ratio(t[mark]!, t[back]!), back).toBeGreaterThanOrEqual(3)
  })
  // The category icon on its square: color-mix(in srgb, hue var(--cat-tint), var(--bg)).
  it.each(MARKS.filter(m => m.startsWith('cat-')))('%s icon on its square', (mark) => {
    const share = Number(css.match(/--cat-tint: (\d+)%/)![1]) / 100
    const square = [1, 3, 5].map(i => Math.round(parseInt(t[mark]!.slice(i, i + 2), 16) * share + parseInt(t.bg!.slice(i, i + 2), 16) * (1 - share))
      .toString(16).padStart(2, '0'))
    expect(ratio(t[mark]!, `#${square.join('')}`)).toBeGreaterThanOrEqual(3)
  })
  // The orange of the approved look: 3:1 against the page, just under on the light panel.
  it('expenses against page and panel', () => {
    expect(ratio(t['chart-expenses']!, t.bg!)).toBeGreaterThanOrEqual(3)
    expect(ratio(t['chart-expenses']!, t.panel!)).toBeGreaterThanOrEqual(2.9)
  })
})
