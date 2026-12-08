// Stored ZIP archives avoid unsupported extension windows and folder pickers.
function lessonMemoryRoot() {
  const files = new Map();
  function directory(prefix) {
    return {
      getDirectoryHandle: async name => directory(prefix + name + '/'),
      getFileHandle: async (name, options = {}) => {
        const path = prefix + name;
        if (!files.has(path) && !options.create) throw new DOMException('Missing file', 'NotFoundError');
        return {
          getFile: async () => new File([files.get(path) || new Uint8Array()], name),
          createWritable: async () => ({write: async bytes => {
            files.set(path, bytes instanceof Blob ? new Uint8Array(await bytes.arrayBuffer()) : new Uint8Array(bytes));
          }, close: async () => {}}),
        };
      },
    };
  }
  return {root: directory(''), files};
}

function lessonZip(files) {
  const encoder = new TextEncoder(), chunks = [], entries = [];
  let offset = 0;
  const crc32 = bytes => {
    let crc = 0xffffffff;
    for (const b of bytes) {
      crc ^= b;
      for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
    return (crc ^ 0xffffffff) >>> 0;
  };
  for (const [path, bytes] of files) {
    const name = encoder.encode(path), crc = crc32(bytes);
    const header = new Uint8Array(30), view = new DataView(header.buffer);
    view.setUint32(0, 0x04034b50, true); view.setUint16(4, 20, true);
    view.setUint16(6, 0x0800, true); view.setUint32(14, crc, true);
    view.setUint32(18, bytes.length, true); view.setUint32(22, bytes.length, true);
    view.setUint16(26, name.length, true);
    entries.push({name, crc, length: bytes.length, offset});
    chunks.push(header, name, bytes); offset += header.length + name.length + bytes.length;
  }
  const centralStart = offset;
  for (const item of entries) {
    const header = new Uint8Array(46), view = new DataView(header.buffer);
    view.setUint32(0, 0x02014b50, true); view.setUint16(4, 20, true); view.setUint16(6, 20, true);
    view.setUint16(8, 0x0800, true); view.setUint32(16, item.crc, true);
    view.setUint32(20, item.length, true); view.setUint32(24, item.length, true);
    view.setUint16(28, item.name.length, true); view.setUint32(42, item.offset, true);
    chunks.push(header, item.name); offset += header.length + item.name.length;
  }
  const end = new Uint8Array(22), view = new DataView(end.buffer);
  view.setUint32(0, 0x06054b50, true); view.setUint16(8, entries.length, true); view.setUint16(10, entries.length, true);
  view.setUint32(12, offset - centralStart, true); view.setUint32(16, centralStart, true);
  return new Blob([...chunks, end], {type: 'application/zip'});
}

async function lessonDownloadArchive(lesson, host) {
  const memory = lessonMemoryRoot();
  const result = await savePackage(memory.root, lesson);
  const blob = lessonZip(memory.files);
  const shadow = host.shadowRoot;
  const prior = shadow.querySelector('a');
  if (prior) { URL.revokeObjectURL(prior.href); prior.remove(); }
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = lesson.folder + '.zip';
  link.textContent = 'Download lesson ZIP';
  link.style.cssText = 'pointer-events:auto;background:white;color:#a82f22;padding:8px 12px;border-radius:6px;font:600 13px system-ui;box-shadow:0 1px 4px #888';
  shadow.append(link);
  return result;
}
