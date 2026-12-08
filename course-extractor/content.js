(() => {
  const HOST_ID = "skool-transcript-download";

  function collect(root, selector, found) {
    root.querySelectorAll(selector).forEach((node) => found.push(node));
    root.querySelectorAll("*").forEach((node) => {
      if (node.shadowRoot) collect(node.shadowRoot, selector, found);
    });
  }

  function findTarget() {
    const found = [];
    collect(document, "mux-player, video, iframe", found);
    const visible = found.filter((element) => {
      const rect = element.getBoundingClientRect();
      return rect.width >= 280 && rect.height >= 160 && rect.bottom > 0 && rect.top < window.innerHeight;
    });
    visible.sort((a, b) => {
      const ar = a.getBoundingClientRect();
      const br = b.getBoundingClientRect();
      const aScore = ar.width * ar.height + (a.tagName === "IFRAME" ? 0 : 1);
      const bScore = br.width * br.height + (b.tagName === "IFRAME" ? 0 : 1);
      return bScore - aScore;
    });
    return visible[0] || (new URL(location.href).searchParams.has('md')
      ? document.querySelector('.tiptap.ProseMirror.skool-editor2[contenteditable="false"]') : null);
  }

  function mountButton() {
    let host = document.getElementById(HOST_ID);
    if (host) return host;

    host = document.createElement("div");
    host.id = HOST_ID;
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        :host {
          position: fixed;
          z-index: 2147483646;
          display: flex;
          flex-direction: column;
          align-items: flex-end;
          gap: 6px;
          pointer-events: none;
        }
        button {
          pointer-events: auto;
          border: 0;
          border-radius: 6px;
          padding: 7px 12px;
          background: #c53929;
          color: #fff;
          font: 600 13px/1 system-ui, sans-serif;
          white-space: nowrap;
          cursor: pointer;
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.28);
        }
        button:hover { background: #a82f22; }
        button:disabled { cursor: progress; opacity: 0.85; }
        p {
          pointer-events: none;
          max-width: 240px;
          margin: 0;
          padding: 6px 8px;
          border-radius: 6px;
          background: #fff;
          color: #1c1c1c;
          font: 12px/1.3 system-ui, sans-serif;
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
        }
      </style>
      <button type="button">Save lesson</button>
      <p hidden></p>
    `;
    host.style.display = "none";
    document.documentElement.append(host);

    const button = shadow.querySelector("button");
    const note = shadow.querySelector("p");
    let busy = false;
    let resetTimer = 0;

    const showNote = (text) => {
      note.hidden = !text;
      note.textContent = text || "";
    };

    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      if (busy) return;
      busy = true;
      button.disabled = true;
      button.textContent = "Saving...";
      showNote("");
      window.clearTimeout(resetTimer);
      let settled = false;
      const finish = async (response, runtimeError) => {
        if (settled) return;
        settled = true;
        busy = false;
        button.disabled = false;
        window.clearTimeout(giveUp);
        if (runtimeError || !response?.ok) {
          button.textContent = "Save lesson";
          showNote(response?.message || runtimeError?.message || "Could not save.");
          return;
        }
        button.disabled = true;
        button.textContent = 'Packaging...';
        try {
          const result = await lessonDownloadArchive(response.lesson, host);
          button.textContent = 'Save lesson';
          showNote(`${result.partial ? 'Partial package' : 'Package ready'}. ${result.missing.join('; ')}`);
        } catch (error) {
          button.textContent = 'Save lesson';
          showNote(error.message || 'Could not package the lesson');
        } finally {
          button.disabled = false;
        }
      };
      const giveUp = window.setTimeout(() => {
        finish(null, { message: "Saving took too long. Reload the extension and try again." });
      }, 180000);
      const port = chrome.runtime.connect({ name: "save-lesson" });
      port.onMessage.addListener((response) => finish(response));
      port.onDisconnect.addListener(() => {
        if (!settled) finish(null, chrome.runtime.lastError || { message: "The save stopped before it finished." });
      });
      port.postMessage({ type: "start" });
    });

    return host;
  }

  function place() {
    const host = mountButton();
    const target = findTarget();
    if (!target) {
      host.style.display = "none";
      return;
    }
    const rect = target.getBoundingClientRect();
    const top = Math.max(8, rect.top + 12);
    host.style.display = "flex";
    host.style.top = `${Math.round(top)}px`;
    host.style.right = `${Math.round(Math.max(8, window.innerWidth - rect.right + 12))}px`;
  }

  let frame = 0;
  function schedulePlace() {
    if (frame) return;
    frame = window.requestAnimationFrame(() => {
      frame = 0;
      place();
    });
  }

  if (globalThis.__skoolTranscriptMounted !== 11) {
    globalThis.__skoolTranscriptMounted = 11;
    document.getElementById(HOST_ID)?.remove();
    schedulePlace();
    window.addEventListener("scroll", schedulePlace, true);
    window.addEventListener("resize", schedulePlace);
    new MutationObserver(schedulePlace).observe(document.documentElement, { childList: true, subtree: true });
  }
})();
