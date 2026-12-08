const status = document.getElementById("status");
const choose = document.getElementById("choose");
const port = chrome.runtime.connect({ name: "saver" });

let root = null;
let pendingLesson = null;

function savedMessage(dirName, lesson) {
  const saved = [lesson.transcript ? "transcript" : "", lesson.description ? "description" : ""].filter(Boolean);
  return `Saved ${saved.join(" and ")} in ${dirName} / ${lesson.folder}.`;
}


function remember(handle) {
  root = handle;
  document.title = handle.name;
  port.postMessage({ type: "folder", name: handle.name });
}

async function showWindow() {
  const current = await chrome.tabs.getCurrent();
  if (current?.id) await chrome.tabs.update(current.id, {active: true});
}

async function parkWindow() {
  // Keep the saver tab open to retain the selected directory handle.
}

function showChoose(text, label) {
  status.textContent = text;
  choose.hidden = false;
  choose.disabled = false;
  choose.textContent = label;
}

async function saveWithCurrent(lesson) {
  const result = await savePackage(root, lesson);
  status.textContent = `Saved. Later downloads will use ${root.name}.`;
  choose.hidden = true;
  port.postMessage({ type: "write-done", ok: true, message: `${result.partial ? "Partial" : "Saved"}: ${result.path}. ${result.missing.join("; ")}` });
  pendingLesson = null;
  await parkWindow();
}

async function onWrite(lesson) {
  if (!root) {
    const remembered = await readDir();
    if (remembered?.name === 'skool-downloads' && await remembered.queryPermission({mode: 'readwrite'}) === 'granted') remember(remembered);
  }
  if (root) {
    try {
      await saveWithCurrent(lesson);
      return;
    } catch (error) {
      if (error?.name !== "NotAllowedError") {
        port.postMessage({ type: "write-done", ok: false, message: error?.message || "Could not save." });
        return;
      }
      root = null;
    }
  }
  pendingLesson = lesson;
  showChoose("Choose Marketing / skool-downloads. Course and module folders are created inside it.", "Choose folder and save");
  await showWindow();
}

choose.addEventListener("click", async () => {
  let handle;
  try {
    handle = await window.showDirectoryPicker({
      mode: "readwrite",
      id: "skool-transcript-dir",
      startIn: "downloads",
    });
  } catch (error) {
    if (error?.name !== "AbortError") status.textContent = error?.message || "Could not choose that folder.";
    return;
  }

  if (handle.name !== 'skool-downloads') {
    status.textContent = 'Choose the skool-downloads root folder, not a course or module folder.';
    return;
  }
  choose.disabled = true;
  try {
    await writeDir(handle);
    remember(handle);
    if (!pendingLesson) {
      status.textContent = `Next downloads will save in ${handle.name}.`;
      choose.hidden = true;
      await parkWindow();
      return;
    }
    await saveWithCurrent(pendingLesson);
  } catch (error) {
    status.textContent = error?.message || "Could not save.";
    if (pendingLesson) {
      port.postMessage({ type: "write-done", ok: false, message: error?.message || "Could not save." });
      pendingLesson = null;
    }
  } finally {
    choose.disabled = false;
  }
});

port.onMessage.addListener(async (message) => {
  if (message?.type === "change-folder") {
    showChoose("Pick a folder. Downloads after this will use it, until you pick a different one.", root ? "Change folder" : "Choose folder");
    await showWindow();
    return;
  }
  if (message?.type === "write-lesson") await onWrite(message.lesson);
});

port.postMessage({ type: "ready" });
