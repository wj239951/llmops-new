// 轻量 Markdown 渲染器（无第三方依赖）。
// 安全策略：先整体做 HTML 转义，再把有限的 Markdown 语法转成白名单标签；
// 链接只放行 http(s)。针对流式场景做了容错：未闭合的代码块按「正在输出」渲染。

function esc(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function inline(src: string): string {
  // 先把行内代码抠出来占位，避免内部被加粗/斜体规则误伤
  const codes: string[] = []
  let s = src.replace(/`([^`\n]+)`/g, (_m, c: string) => {
    codes.push(`<code class="md-ic">${c}</code>`)
    return `\u0000${codes.length - 1}\u0000`
  })
  s = s
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/__([^_\n]+)__/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>')
    .replace(/~~([^~\n]+)~~/g, '<del>$1</del>')
    .replace(
      /\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>',
    )
    // 引用角标：[1] / [来源1] / 【1】
    .replace(/\[(?:来源\s*)?(\d{1,2})\]|【(?:来源\s*)?(\d{1,2})】/g, (_m, a?: string, b?: string) =>
      `<sup class="md-cite" data-cite="${a ?? b}">${a ?? b}</sup>`,
    )
  return s.replace(/\u0000(\d+)\u0000/g, (_m, i: string) => codes[Number(i)] ?? '')
}

function splitRow(line: string): string[] {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim())
}

export function renderMarkdown(raw: string): string {
  if (!raw) return ''
  const lines = esc(raw.replace(/\r\n/g, '\n')).split('\n')
  const out: string[] = []
  let i = 0
  let para: string[] = []

  const flushPara = () => {
    if (para.length) {
      out.push(`<p>${para.map(inline).join('<br>')}</p>`)
      para = []
    }
  }

  while (i < lines.length) {
    const line = lines[i] ?? ''

    // 代码块
    const fence = line.match(/^\s*```\s*([\w+-]*)/)
    if (fence) {
      flushPara()
      const lang = fence[1] || 'text'
      const buf: string[] = []
      i++
      let closed = false
      while (i < lines.length) {
        const l = lines[i] ?? ''
        if (/^\s*```\s*$/.test(l)) {
          closed = true
          i++
          break
        }
        buf.push(l)
        i++
      }
      out.push(
        `<div class="md-code${closed ? '' : ' md-code-open'}"><div class="md-code-head"><span>${lang}</span><button class="md-copy" data-copy="1">复制</button></div><pre><code>${buf.join('\n')}</code></pre></div>`,
      )
      continue
    }

    // 空行
    if (!line.trim()) {
      flushPara()
      i++
      continue
    }

    // 标题
    const h = line.match(/^(#{1,6})\s+(.*)$/)
    if (h) {
      flushPara()
      const lv = Math.min((h[1] ?? '#').length + 1, 6)
      out.push(`<h${lv}>${inline(h[2] ?? '')}</h${lv}>`)
      i++
      continue
    }

    // 分割线
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      flushPara()
      out.push('<hr>')
      i++
      continue
    }

    // 表格：当前行含 |，下一行是 |---|---|
    const next = lines[i + 1] ?? ''
    if (line.includes('|') && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(next)) {
      flushPara()
      const head = splitRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && (lines[i] ?? '').includes('|') && (lines[i] ?? '').trim()) {
        rows.push(splitRow(lines[i] ?? ''))
        i++
      }
      out.push(
        `<div class="md-table-wrap"><table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rows
          .map((r) => `<tr>${head.map((_c, k) => `<td>${inline(r[k] ?? '')}</td>`).join('')}</tr>`)
          .join('')}</tbody></table></div>`,
      )
      continue
    }

    // 引用
    if (/^\s*&gt;\s?/.test(line)) {
      flushPara()
      const buf: string[] = []
      while (i < lines.length && /^\s*&gt;\s?/.test(lines[i] ?? '')) {
        buf.push((lines[i] ?? '').replace(/^\s*&gt;\s?/, ''))
        i++
      }
      out.push(`<blockquote>${buf.map(inline).join('<br>')}</blockquote>`)
      continue
    }

    // 列表（有序 / 无序）
    const ul = /^\s*[-*+]\s+/
    const ol = /^\s*\d+[.)]\s+/
    if (ul.test(line) || ol.test(line)) {
      flushPara()
      const ordered = ol.test(line)
      const re = ordered ? ol : ul
      const items: string[] = []
      while (i < lines.length && re.test(lines[i] ?? '')) {
        let item = (lines[i] ?? '').replace(re, '')
        i++
        // 续行（缩进的非列表行）
        while (
          i < lines.length &&
          /^\s{2,}\S/.test(lines[i] ?? '') &&
          !ul.test(lines[i] ?? '') &&
          !ol.test(lines[i] ?? '')
        ) {
          item += '<br>' + (lines[i] ?? '').trim()
          i++
        }
        items.push(`<li>${inline(item)}</li>`)
      }
      out.push(ordered ? `<ol>${items.join('')}</ol>` : `<ul>${items.join('')}</ul>`)
      continue
    }

    para.push(line)
    i++
  }
  flushPara()
  return out.join('')
}
