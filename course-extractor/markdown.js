function mdPath(path) {
  return path.split('/').map(part => encodeURIComponent(part).replaceAll('(', '%28').replaceAll(')', '%29')).join('/');
}

function mdLabel(text) {
  return String(text).replace(/([\\\[\]])/g, '\\$1').replace(/\s+/g, ' ').trim();
}

// Convert the rendered editor content. Keep the original HTML alongside this reading copy.
function descriptionMarkdown(root, baseUrl) {
  function render(node) {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent.replace(/\s+/g, ' ');
    if (node.nodeType !== Node.ELEMENT_NODE) return '';
    const tag = node.tagName;
    const children = () => Array.from(node.childNodes, render).join('');
    switch (tag) {
      case 'BR': return '\n';
      case 'A': {
        const label = children().trim();
        try {
          const url = new URL(node.getAttribute('href'), baseUrl);
          if (['https:', 'http:', 'mailto:'].includes(url.protocol)) return '[' + mdLabel(label || url.href) + '](<' + url.href + '>)';
        } catch {}
        return label;
      }
      case 'PRE': {
        const code = node.textContent;
        const ticks = '`'.repeat(Math.max(3, ...(code.match(/`+/g) || []).map(run => run.length + 1)));
        return '\n\n' + ticks + '\n' + code + (code.endsWith('\n') ? '' : '\n') + ticks + '\n\n';
      }
      case 'CODE': {
        const ticks = '`'.repeat(Math.max(1, ...(node.textContent.match(/`+/g) || []).map(run => run.length + 1)));
        return ticks + ' ' + node.textContent + ' ' + ticks;
      }
      case 'STRONG': case 'B': return '**' + children() + '**';
      case 'EM': case 'I': return '*' + children() + '*';
      case 'BLOCKQUOTE': return '\n\n' + children().trim().split('\n').map(line => '> ' + line).join('\n') + '\n\n';
      case 'UL': case 'OL': {
        const start = Number(node.getAttribute('start') || 1);
        const items = Array.from(node.children).filter(child => child.tagName === 'LI');
        return '\n\n' + items.map((item, i) => {
          const marker = tag === 'OL' ? (start + i) + '. ' : '- ';
          return marker + render(item).trim().replace(/\n/g, '\n' + ' '.repeat(marker.length));
        }).join('\n') + '\n\n';
      }
      case 'IMG': {
        const src = node.getAttribute('src');
        return src ? '![' + mdLabel(node.alt || 'Lesson image') + '](<' + (src.startsWith('images/') ? mdPath(src) : new URL(src, baseUrl).href) + '>)' : '';
      }
      case 'P': case 'DIV': return '\n\n' + children().trim() + '\n\n';
      default:
        if (/^H[1-6]$/.test(tag)) return '\n\n' + '#'.repeat(Math.min(6, Number(tag[1]) + 2)) + ' ' + children().trim() + '\n\n';
        return children();
    }
  }
  return Array.from(root.childNodes, render).join('').trim();
}

function timestampedTranscript(vtt) {
  const paragraphs = [];
  let words = [], start = '', startSeconds = 0, previousEnd = 0;
  const flush = () => {
    if (words.length) paragraphs.push('**' + start + '** ' + words.join(' '));
    words = [];
  };
  const seconds = stamp => stamp.split(':').reduce((n, part) => n * 60 + Number(part), 0);
  for (const block of (vtt || '').replace(/\r/g, '').split(/\n[ \t]*\n/)) {
    const lines = block.split('\n');
    const i = lines.findIndex(line => /^\s*(?:\d+:)?\d{2}:\d{2}\.\d+\s+-->/.test(line));
    if (i < 0) continue;
    const [from,,to] = lines[i].trim().split(/\s+/);
    const text = new DOMParser().parseFromString(lines.slice(i+1).join(' ').replace(/<[^>]*>/g,''), 'text/html').body.textContent.trim();
    if (!text) continue;
    const at = seconds(from);
    if (words.length && (at-startSeconds >= 30 || at-previousEnd >= 3)) flush();
    if (!words.length) {start = from; startSeconds = at;}
    words.push(text);
    previousEnd = seconds(to);
  }
  flush();
  return paragraphs.join('\n\n');
}

function courseMarkdown(title, records) {
  const lines = ['# ' + title, '', '[Capture report](capture-report.json)', ''];
  let group;
  for (const record of records) {
    if (record.module !== group) {
      group = record.module;
      lines.push('## ' + (group || 'Lessons'), '');
    }
    if (record.markdown) lines.push('- [' + mdLabel(record.title) + '](' + mdPath(record.markdown) + ') — ' + record.coverage + (record.status==='partial'?' (partial capture)':''));
    else lines.push('- ' + mdLabel(record.title) + ' — captured with an earlier exporter.');
    for (const gap of record.ignored || []) lines.push('  - Ignored during review — ' + mdLabel(gap.message));
  }
  return lines.join('\n') + '\n';
}
