// Tournament file: keeps the whole tournament (the same object the pages keep in browser storage
// under "ihrg-swiss-manager:tournament") in a .json file the organiser chooses, plus a copy on the
// server (/state/tournament). Served at /tournament-file.js and used by Setup, Pairing, Results
// and Home as window.TournamentFile.
//
// File shape:
//   { "format": "ihrg-swiss-tournament", "formatVersion": 1, "savedAt": ISO time,
//     "reason": "Round 2 results committed", "tournament": { ...browser storage object... } }
//
// Saving to a chosen file uses the File System Access API (Chrome and Edge). The chosen file is
// remembered in IndexedDB, so later saves go to the same file without asking where. After the
// browser restarts, Chrome asks once whether the page may edit the file again; every save is
// started by a click, so that question can be shown.
(function () {
  'use strict';

  const STORAGE_KEY = 'ihrg-swiss-manager:tournament';
  const FORMAT = 'ihrg-swiss-tournament';
  const FORMAT_VERSION = 1;
  const DB_NAME = 'ihrg-swiss-manager';
  const DB_STORE = 'files';
  const SAVE_FILE_KEY = 'saveFile';
  const FLASH_KEY = 'ihrg-swiss-manager:flash';
  // The tournament the "No save file is chosen" message was last shown for: it is shown once
  // per tournament, not after every save.
  const NO_FILE_NOTICE_KEY = 'ihrg-swiss-manager:no-file-notice';
  // The tournament exactly as it was last written to the save file (or downloaded), so the Save
  // button can say whether there are changes the file doesn't have yet.
  const FILE_STATE_KEY = 'ihrg-swiss-manager:file-state';
  const FILE_TYPES = [{ description: 'IHRG tournament file', accept: { 'application/json': ['.json'] } }];

  // Checked when used (not once at load), so the answer is always current.
  function canChooseFile() { return typeof window.showSaveFilePicker === 'function'; }
  function canOpenWithHandle() { return typeof window.showOpenFilePicker === 'function'; }

  // ---------- IndexedDB: the chosen file's handle ----------

  function openDb() {
    return new Promise(function (resolve, reject) {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = function () { req.result.createObjectStore(DB_STORE); };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error); };
    });
  }

  function dbRequest(mode, run) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        const tx = db.transaction(DB_STORE, mode);
        const req = run(tx.objectStore(DB_STORE));
        tx.oncomplete = function () { db.close(); resolve(req ? req.result : undefined); };
        tx.onerror = tx.onabort = function () { db.close(); reject(tx.error); };
      });
    });
  }

  let saveFile;   // undefined = not read yet, null = none, else { handle, name, chosenAt }

  async function getSaveFile() {
    if (saveFile === undefined) {
      try { saveFile = (await dbRequest('readonly', function (s) { return s.get(SAVE_FILE_KEY); })) || null; }
      catch (e) { saveFile = null; }
    }
    return saveFile;
  }

  async function setSaveFile(handle) {
    saveFile = { handle: handle, name: handle.name, chosenAt: new Date().toISOString() };
    try { await dbRequest('readwrite', function (s) { return s.put(saveFile, SAVE_FILE_KEY); }); }
    catch (e) { /* remembered for this page only */ }
    notify();
  }

  // Stop saving to the chosen file (the file itself is not touched).
  async function forgetSaveFile() {
    saveFile = null;
    try { await dbRequest('readwrite', function (s) { return s.delete(SAVE_FILE_KEY); }); }
    catch (e) { /* nothing stored */ }
    notify();
  }

  // ---------- The file's contents ----------

  function readState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const data = raw ? JSON.parse(raw) : null;
      return data && typeof data === 'object' ? data : null;
    } catch (e) {
      return null;
    }
  }

  function wrap(state, reason) {
    return { format: FORMAT, formatVersion: FORMAT_VERSION, savedAt: new Date().toISOString(),
             reason: reason || '', tournament: state };
  }

  // The tournament inside a parsed file, or an Error with a message for the organiser.
  function unwrap(data) {
    if (!data || typeof data !== 'object' || data.format !== FORMAT) {
      throw new Error('This isn’t an IHRG Swiss Manager tournament file.');
    }
    if (typeof data.formatVersion !== 'number' || data.formatVersion < 1) {
      throw new Error('This tournament file is damaged: it has no format version.');
    }
    if (data.formatVersion > FORMAT_VERSION) {
      throw new Error('This file was saved by a newer version of IHRG Swiss Manager.');
    }
    const t = data.tournament;
    if (!t || typeof t !== 'object' || Array.isArray(t)) throw new Error('This file has no tournament in it.');
    if (t.rounds !== undefined && !Array.isArray(t.rounds)) throw new Error('This tournament file is damaged: its rounds can’t be read.');
    return t;
  }

  function suggestedName(state, name) {
    const base = String(name || (state && state.tournamentName) || 'IHRG tournament')
      .replace(/[\\/:*?"<>|]+/g, '-').replace(/\s+/g, ' ').trim().slice(0, 80) || 'IHRG tournament';
    return base + '.json';
  }

  // ---------- Saving ----------

  async function canWrite(handle) {
    if (typeof handle.queryPermission !== 'function') return true;
    const opts = { mode: 'readwrite' };
    if ((await handle.queryPermission(opts)) === 'granted') return true;
    try { return (await handle.requestPermission(opts)) === 'granted'; }
    catch (e) { return false; }   // no click to ask on
  }

  async function writeFile(handle, text) {
    const w = await handle.createWritable();
    try {
      await w.write(text);
      await w.close();
    } catch (e) {
      try { await w.abort(); } catch (ignored) { /* already closed */ }
      throw e;
    }
  }

  async function postServerCopy(data) {
    const res = await fetch('/state/tournament', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  let lastResult = null;
  let queue = Promise.resolve();

  // Save the tournament as it is now in browser storage: to the chosen file (if any) and to the
  // server. Saves run one at a time, in order. Resolves to
  //   { file: 'saved' | 'none' | 'denied' | 'failed', server: 'saved' | 'failed', name, savedAt }.
  function save(reason, options) {
    const opts = options || {};
    const run = async function () {
      const state = readState();
      if (!state) return { file: 'none', server: 'skipped', name: null };
      const data = wrap(state, reason);
      const result = { file: 'none', server: 'failed', name: null, savedAt: data.savedAt, reason: data.reason,
                       tournament: String(state.startedAt || state.tournamentName || '') };
      const chosen = await getSaveFile();
      if (chosen) {
        result.name = chosen.name;
        try {
          if (await canWrite(chosen.handle)) {
            await writeFile(chosen.handle, JSON.stringify(data, null, 2));
            result.file = 'saved';
            rememberFileState(state);
          } else {
            result.file = 'denied';
          }
        } catch (e) {
          result.file = 'failed';
          result.error = e && e.message ? e.message : String(e);
        }
      }
      try { await postServerCopy(data); result.server = 'saved'; }
      catch (e) { result.server = 'failed'; }
      lastResult = result;
      if (!opts.quiet) report(result);
      notify();
      return result;
    };
    queue = queue.then(run, run);
    return queue;
  }

  function report(r) {
    const file = r.name ? '“' + r.name + '”' : '';
    if (r.file === 'saved') {
      show(r.server === 'saved' ? 'Saved to ' + file + '.' : 'Saved to ' + file + '. The server copy couldn’t be updated.',
           r.server === 'saved' ? 'ok' : 'warn');
    } else if (r.file === 'denied') {
      show('Not saved to ' + file + ': permission to edit the file wasn’t given. ' +
           (r.server === 'saved' ? 'Saved on the server.' : 'It’s still saved in this browser.') +
           ' Choose the save file again in Tournament Setup if this keeps happening.', 'error');
    } else if (r.file === 'failed') {
      show('Couldn’t save to ' + file + (r.error ? ' (' + r.error + ')' : '') + '. ' +
           (r.server === 'saved' ? 'Saved on the server.' : 'It’s still saved in this browser.'), 'error');
    } else if (r.server === 'saved') {
      if (noFileNoticeShown(r.tournament)) return;
      show('Saved on the server. No save file is chosen: choose one in Tournament Setup to keep a .json copy.', 'info');
    } else if (r.server === 'failed') {
      show('Couldn’t save a copy on the server. The tournament is still saved in this browser.', 'error');
    }
  }

  // True if the "No save file is chosen" message was already shown for this tournament;
  // otherwise records that it is being shown now.
  function noFileNoticeShown(tournament) {
    try {
      if (localStorage.getItem(NO_FILE_NOTICE_KEY) === tournament) return true;
      localStorage.setItem(NO_FILE_NOTICE_KEY, tournament);
    } catch (e) { /* storage blocked: show it */ }
    return false;
  }

  // ---------- Choosing a save file (Tournament Setup) ----------

  // Opens the system "Save as" window, suggesting "<name>.json". Resolves to the save result,
  // or null if cancelled.
  async function chooseSaveFile(name) {
    if (!canChooseFile()) {
      downloadCopy('Downloaded copy', name);
      return null;
    }
    let handle;
    try {
      handle = await window.showSaveFilePicker({ suggestedName: suggestedName(readState(), name), types: FILE_TYPES });
    } catch (e) {
      if (e && e.name === 'AbortError') return null;   // cancelled
      throw e;
    }
    await setSaveFile(handle);
    return save('Save file chosen');
  }

  // Browsers without "Save as" access: download the current tournament once.
  function downloadCopy(reason, name) {
    const state = readState() || {};
    rememberFileState(state);
    const blob = new Blob([JSON.stringify(wrap(state, reason), null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = suggestedName(state, name);
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  }

  // ---------- Opening a file (Home: Load previous tournament) ----------

  function pickWithInput() {
    return new Promise(function (resolve) {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.json,application/json';
      input.addEventListener('change', function () { resolve(input.files && input.files[0] ? input.files[0] : null); });
      input.addEventListener('cancel', function () { resolve(null); });
      input.click();
    });
  }

  function parseOpened(text, handle, name) {
    let data;
    try { data = JSON.parse(text); }
    catch (e) { throw new Error('“' + name + '” isn’t a readable .json file.'); }
    return { data: data, state: unwrap(data), handle: handle, name: name };
  }

  // Opens the system "Open" window. Resolves to { data, state, handle, name } or null if cancelled;
  // rejects with a readable Error if the file isn't a tournament file.
  async function openFile() {
    if (canOpenWithHandle()) {
      let handles;
      try { handles = await window.showOpenFilePicker({ multiple: false, types: FILE_TYPES }); }
      catch (e) {
        if (e && e.name === 'AbortError') return null;
        throw e;
      }
      const file = await handles[0].getFile();
      return parseOpened(await file.text(), handles[0], file.name);
    }
    const file = await pickWithInput();
    if (!file) return null;
    return parseOpened(await file.text(), null, file.name);
  }

  // The tournament last saved on the server, as { data, state } (null if none or unreadable).
  async function serverCopy() {
    try {
      const res = await fetch('/state/tournament', { cache: 'no-store' });
      if (!res.ok) return null;
      const body = await res.json();
      if (!body || !body.has_state) return null;
      return { data: body.file, state: unwrap(body.file) };
    } catch (e) {
      return null;
    }
  }

  // Make an opened tournament the current one: browser storage, save file and server copy.
  // A file opened through the system "Open" window becomes the save file (later saves go back
  // into it); otherwise no save file is chosen.
  async function adopt(opened) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(opened.state));
    rememberFileState(opened.state);
    if (opened.handle) await setSaveFile(opened.handle);
    else await forgetSaveFile();
    try { await postServerCopy(opened.data); } catch (e) { /* the file is still the source */ }
  }

  // Discard the server copy (Set up a new tournament).
  async function clearServerCopy() {
    try { await fetch('/state/tournament', { method: 'DELETE' }); } catch (e) { /* server offline */ }
  }

  // ---------- Message bar (bottom of the page) ----------

  let bar = null;
  let hideTimer = null;

  function ensureBar() {
    if (bar) return bar;
    const style = document.createElement('style');
    style.textContent =
      '.tf-bar{position:fixed;left:50%;bottom:20px;z-index:1000;display:flex;align-items:flex-start;gap:12px;' +
      'width:max-content;max-width:min(560px,calc(100vw - 32px));padding:12px 12px 12px 16px;border-radius:10px;' +
      'transform:translate(-50%,8px);opacity:0;transition:opacity 160ms ease,transform 160ms ease;' +
      'font:500 15px/1.45 var(--font-body,"Work Sans","Segoe UI",system-ui,sans-serif);' +
      'background:var(--color-ink,#1C2230);color:#fff;box-shadow:0 8px 24px rgba(28,34,48,.22);}' +
      '.tf-bar.is-visible{opacity:1;transform:translate(-50%,0);}' +
      '.tf-bar[hidden]{display:none;}' +
      '.tf-bar.is-error{background:#FBE9E7;color:#7A1A12;border:1.5px solid #B42318;}' +
      '.tf-bar.is-warn,.tf-bar.is-info{background:#FDEFD8;color:#6B2C05;border:1.5px solid #B54708;}' +
      '.tf-bar p{margin:2px 0;flex:1 1 auto;}' +
      '.tf-bar button{flex:none;min-width:32px;min-height:32px;border:0;border-radius:8px;background:transparent;' +
      'color:inherit;font:inherit;font-size:20px;line-height:1;cursor:pointer;}' +
      '.tf-bar button:hover{background:rgba(127,127,127,.18);}' +
      '.tf-bar button:focus-visible{outline:3px solid var(--color-focus,#2F4A6D);outline-offset:1px;}' +
      '@media (prefers-reduced-motion:reduce){.tf-bar{transition:none;}}';
    document.head.appendChild(style);
    bar = document.createElement('div');
    bar.className = 'tf-bar';
    bar.hidden = true;
    const text = document.createElement('p');
    text.setAttribute('role', 'status');
    text.setAttribute('aria-live', 'polite');
    const close = document.createElement('button');
    close.type = 'button';
    close.setAttribute('aria-label', 'Dismiss');
    close.textContent = '×';
    close.addEventListener('click', hide);
    bar.append(text, close);
    document.body.appendChild(bar);
    return bar;
  }

  function hide() {
    if (!bar) return;
    clearTimeout(hideTimer);
    bar.classList.remove('is-visible');
    hideTimer = setTimeout(function () { bar.hidden = true; }, 200);
  }

  // kind: 'ok' (hides after 5 s), 'info' / 'warn' (8 s) or 'error' (stays until dismissed).
  function show(message, kind) {
    const el = ensureBar();
    clearTimeout(hideTimer);
    el.className = 'tf-bar' + (kind && kind !== 'ok' ? ' is-' + kind : '');
    const text = el.querySelector('p');
    text.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    text.textContent = '';
    el.hidden = false;
    // Set the text after a frame so screen readers announce repeated messages.
    requestAnimationFrame(function () {
      text.textContent = message;
      el.classList.add('is-visible');
    });
    if (kind !== 'error') hideTimer = setTimeout(hide, kind === 'ok' || !kind ? 5000 : 8000);
  }

  // A message to show on the next page (e.g. after loading a file and moving to Pairing).
  function flash(message, kind) {
    try { sessionStorage.setItem(FLASH_KEY, JSON.stringify({ message: message, kind: kind || 'ok' })); }
    catch (e) { /* storage blocked */ }
  }

  function showFlash() {
    let f = null;
    try { f = JSON.parse(sessionStorage.getItem(FLASH_KEY) || 'null'); sessionStorage.removeItem(FLASH_KEY); }
    catch (e) { f = null; }
    if (f && f.message) show(f.message, f.kind);
  }

  // ---------- Save button (Results, Pairing and Standings) ----------
  // Writes the tournament as it is now, including results typed for lanes that aren't finished
  // and a round that isn't committed, to the save file. With no save file chosen yet, it asks
  // for one once (Chrome and Edge) and keeps using it; other browsers download a copy.
  // Pages with an edit mode register beforeSave(), which saves (or refuses) open edits first.

  function rememberFileState(state) {
    try { localStorage.setItem(FILE_STATE_KEY, JSON.stringify(state)); } catch (e) { /* storage full or blocked */ }
  }

  function fileIsCurrent() {
    try {
      const saved = localStorage.getItem(FILE_STATE_KEY);
      const now = localStorage.getItem(STORAGE_KEY);
      return !!saved && !!now && JSON.stringify(JSON.parse(saved)) === JSON.stringify(JSON.parse(now));
    } catch (e) { return false; }
  }

  let beforeSave = null;
  let saving = false;

  async function saveNow() {
    if (saving) return null;
    saving = true;
    updateSaveButtons();
    try {
      if (beforeSave) {
        let ok = false;
        try { ok = await beforeSave(); } catch (e) { ok = false; }
        if (ok === false) return null;   // the page explains what to fix
      }
      if (!readState()) { show('There is no tournament to save yet.', 'info'); return null; }
      const chosen = await getSaveFile();
      if (chosen) return await save('Saved with the Save button');
      if (canChooseFile()) {
        const r = await chooseSaveFile();
        if (!r) show('Not saved to a file: no file was chosen. The tournament is still saved in this browser.', 'info');
        return r;
      }
      downloadCopy('Saved with the Save button');
      const r = await save('Saved with the Save button', { quiet: true });
      show('Downloaded a copy of the tournament. This browser can’t update one file in place: use Chrome or Edge for that.', 'info');
      return r;
    } catch (e) {
      show('Couldn’t save: ' + (e && e.message ? e.message : String(e)), 'error');
      return null;
    } finally {
      saving = false;
      updateSaveButtons();
    }
  }

  const saveButtons = [];

  function updateSaveButtons() {
    if (!saveButtons.length) return;
    const current = fileIsCurrent();
    const name = saveFile && saveFile.name;
    saveButtons.forEach(function (b) {
      b.button.disabled = saving;
      b.label.textContent = saving ? 'Saving…' : 'Save';
      b.status.textContent = saving ? '' : !readState() ? ''
        : current ? (name ? 'Saved to ' + name : 'Saved')
        : 'Unsaved changes';
      b.status.className = 'tf-save-status' + (current || saving ? '' : ' is-dirty');
      b.button.title = (name ? 'Save to ' + name : 'Choose a save file and save') + ' (Ctrl+S)';
    });
  }

  function ensureSaveStyle() {
    if (document.getElementById('tf-save-style')) return;
    const style = document.createElement('style');
    style.id = 'tf-save-style';
    style.textContent =
      '.tf-save{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;}' +
      '.tf-save-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:0 16px;' +
      'border-radius:var(--radius-md,10px);border:1.5px solid var(--color-primary,#2F4A6D);background:var(--color-primary,#2F4A6D);' +
      'color:#fff;font:600 15px/1 var(--font-body,"Work Sans","Segoe UI",system-ui,sans-serif);cursor:pointer;}' +
      '.tf-save-btn:hover{background:var(--color-primary-hover,#22374F);border-color:var(--color-primary-hover,#22374F);}' +
      '.tf-save-btn:disabled{opacity:.6;cursor:progress;}' +
      '.tf-save-btn:focus-visible{outline:2px solid var(--color-focus,#2F4A6D);outline-offset:2px;}' +
      '.tf-save-btn svg{width:18px;height:18px;flex:none;}' +
      '.tf-save-status{font-size:13px;color:var(--color-ink-muted,#4F5A6B);}' +
      '.tf-save-status.is-dirty{color:#8A4B00;font-weight:600;}';
    document.head.appendChild(style);
  }

  // Adds the Save button to `container` (first child when `first` is true).
  function mountSaveButton(container, first) {
    if (!container) return;
    ensureSaveStyle();
    const wrapEl = document.createElement('div');
    wrapEl.className = 'tf-save';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tf-save-btn';
    button.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M17 21v-8H7v8"/><path d="M7 3v5h8"/></svg>';
    const label = document.createElement('span');
    button.appendChild(label);
    const status = document.createElement('span');
    status.className = 'tf-save-status';
    status.setAttribute('aria-live', 'polite');
    button.addEventListener('click', saveNow);
    wrapEl.append(button, status);
    if (first) container.insertBefore(wrapEl, container.firstChild); else container.appendChild(wrapEl);
    saveButtons.push({ button: button, label: label, status: status });
    if (saveButtons.length === 1) {
      document.addEventListener('keydown', function (e) {
        if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 's' || e.key === 'S')) {
          e.preventDefault();
          saveNow();
        }
      });
      // The pages write to browser storage directly, so check for changes now and then.
      setInterval(updateSaveButtons, 1500);
      window.addEventListener('storage', updateSaveButtons);
      onChange(updateSaveButtons);
      getSaveFile().then(updateSaveButtons);
    }
    updateSaveButtons();
  }

  // ---------- Change listeners (e.g. Setup's "Saving to …" line) ----------

  const listeners = [];
  function onChange(fn) { listeners.push(fn); }
  function notify() {
    listeners.forEach(function (fn) {
      try { fn({ saveFile: saveFile || null, lastResult: lastResult }); } catch (e) { /* ignore */ }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', showFlash);
  else showFlash();

  window.TournamentFile = {
    get canChooseFile() { return canChooseFile(); },
    get canOpenWithHandle() { return canOpenWithHandle(); },
    getSaveFile: getSaveFile,
    chooseSaveFile: chooseSaveFile,
    forgetSaveFile: forgetSaveFile,
    save: save,
    downloadCopy: downloadCopy,
    openFile: openFile,
    serverCopy: serverCopy,
    adopt: adopt,
    clearServerCopy: clearServerCopy,
    wrap: wrap,
    unwrap: unwrap,
    show: show,
    flash: flash,
    onChange: onChange,
    lastResult: function () { return lastResult; },
    saveNow: saveNow,
    mountSaveButton: mountSaveButton,
    set beforeSave(fn) { beforeSave = typeof fn === 'function' ? fn : null; }
  };
})();
