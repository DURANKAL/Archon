// Tiny dependency-free markdown renderer: paragraphs, lists, headings,
// **bold**, `inline code` and fenced code blocks. Tolerates half-streamed text
// (an unclosed ``` fence renders as an open code block).
import { useState } from 'react'

function inline(text, keyBase) {
  const out = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let last = 0
  let m
  let i = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const tok = m[0]
    if (tok.startsWith('**')) {
      out.push(
        <strong key={`${keyBase}-${i++}`} className="font-semibold text-text">
          {tok.slice(2, -2)}
        </strong>,
      )
    } else {
      out.push(
        <code
          key={`${keyBase}-${i++}`}
          className="rounded-md border border-line bg-card px-1.5 py-0.5 font-mono text-[0.85em] text-gold-hi"
        >
          {tok.slice(1, -1)}
        </code>,
      )
    }
    last = m.index + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

function CodeBlock({ lang, code }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1400)
    } catch {
      /* clipboard unavailable */
    }
  }
  return (
    <div className="my-3 overflow-hidden rounded-xl border border-line bg-sidebar">
      <div className="flex items-center justify-between border-b border-line px-3.5 py-1.5">
        <span className="text-xs capitalize text-mute">{lang || 'Code'}</span>
        <button
          onClick={copy}
          className="rounded text-xs text-mute transition-colors hover:text-gold-hi"
        >
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="overflow-x-auto px-4 py-3 font-mono text-[13px] leading-relaxed text-text">
        <code>{code}</code>
      </pre>
    </div>
  )
}

function renderText(text, keyBase) {
  const lines = text.split('\n')
  const blocks = []
  let para = []
  let list = null

  const flushPara = () => {
    if (para.length) {
      blocks.push(
        <p key={`${keyBase}-p${blocks.length}`} className="my-2 first:mt-0 last:mb-0">
          {inline(para.join(' '), `${keyBase}-p${blocks.length}`)}
        </p>,
      )
      para = []
    }
  }
  const flushList = () => {
    if (list) {
      const Tag = list.ordered ? 'ol' : 'ul'
      blocks.push(
        <Tag
          key={`${keyBase}-l${blocks.length}`}
          className={`my-2 space-y-1.5 pl-5 ${list.ordered ? 'list-decimal' : 'list-disc'} marker:text-gold`}
        >
          {list.items.map((it, i) => (
            <li key={i} className="pl-1">
              {inline(it, `${keyBase}-l${blocks.length}-${i}`)}
            </li>
          ))}
        </Tag>,
      )
      list = null
    }
  }

  for (const raw of lines) {
    const line = raw.trimEnd()
    const ul = /^[-*]\s+(.*)/.exec(line)
    const ol = /^\d+\.\s+(.*)/.exec(line)
    const h = /^(#{1,3})\s+(.*)/.exec(line)
    if (ul || ol) {
      flushPara()
      const ordered = Boolean(ol)
      if (!list || list.ordered !== ordered) {
        flushList()
        list = { ordered, items: [] }
      }
      list.items.push((ul || ol)[1])
    } else if (h) {
      flushPara()
      flushList()
      blocks.push(
        <h4 key={`${keyBase}-h${blocks.length}`} className="mb-1 mt-4 font-display text-[16px] font-semibold text-text">
          {inline(h[2], `${keyBase}-h${blocks.length}`)}
        </h4>,
      )
    } else if (line.trim() === '') {
      flushPara()
      flushList()
    } else {
      flushList()
      para.push(line)
    }
  }
  flushPara()
  flushList()
  return blocks
}

export function Markdown({ text }) {
  const parts = []
  const re = /```(\w*)\n([\s\S]*?)(```|$)/g
  let last = 0
  let m
  let i = 0
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(...renderText(text.slice(last, m.index), `t${i++}`))
    parts.push(<CodeBlock key={`c${i++}`} lang={m[1]} code={m[2].replace(/\n$/, '')} />)
    last = m.index + m[0].length
    if (m[0].length === 0) re.lastIndex++
  }
  if (last < text.length) parts.push(...renderText(text.slice(last), `t${i++}`))
  return <>{parts}</>
}
