chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type !== "download-transcript") return;
  const tabId = sender.tab?.id;
  if (!tabId) {
    sendResponse({ ok: false, message: "Open a Skool lesson first." });
    return;
  }
  saveLesson(tabId)
    .then(sendResponse)
    .catch((error) => sendResponse({ ok: false, message: error?.message || "Could not save." }));
  return true;
});

async function readLesson(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId, allFrames: true },
    world: "MAIN",
    files: ["extract.js"],
  });
  const frames = await chrome.scripting.executeScript({
    target: { tabId, allFrames: true },
    world: "MAIN",
    func: () => (globalThis.__skoolTranscriptSave ? globalThis.__skoolTranscriptSave() : null),
  });
  const results = frames.map((frame) => frame.result).filter(Boolean);
  const transcript = results.map((result) => result.transcript).find(Boolean) || "";
  const description = results.map((result) => result.description).find(Boolean) || "";
  const described = results.find((result) => result.description && result.title);
  const title = described?.title || results.find((result) => result.title)?.title || "Lesson";
  const folder = described?.folder || results.find((result) => result.folder)?.folder || title;
  if (!transcript && !description) {
    return results.find((result) => result.message) || { ok: false, message: "Could not read this lesson." };
  }
  return { ok: true, title, folder, transcript, description };
}

async function saveLesson(tabId) {
  const root = await readDir();
  if (!root) return { ok: false, message: "Click the extension icon and choose a save folder." };
  if ((await root.queryPermission({ mode: "readwrite" })) !== "granted") {
    return { ok: false, message: "Click the extension icon and choose the save folder again." };
  }

  const lesson = await readLesson(tabId);
  if (!lesson?.ok) return lesson;

  const lessonDir = await root.getDirectoryHandle(lesson.folder, { create: true });
  if (lesson.transcript) await writeText(lessonDir, `${lesson.folder} Transcript.txt`, lesson.transcript);
  if (lesson.description) await writeText(lessonDir, `${lesson.folder} Description.txt`, lesson.description);

  const saved = [lesson.transcript ? "transcript" : "", lesson.description ? "description" : ""].filter(Boolean);
  return { ok: true, message: `Saved ${saved.join(" and ")} in ${lesson.folder}.` };
}
