// Desktop app only: tells the local server this page is open, so the server can stop once the
// app's window is closed. Served at /desktop.js and loaded by every page.
//
// In Docker (or `uvicorn app.main:app`) the server answers {"desktop": false} to the first check
// and this script does nothing more.
(function () {
  'use strict';

  const HEARTBEAT_MS = 15000;     // the server lets a page go after 150 s without one
  const FAILURES_BEFORE_NOTICE = 2;

  const client = Math.random().toString(36).slice(2) + Date.now().toString(36);
  let desktop = null;             // null: not known yet; true / false once the server answered
  let timer = null;
  let failures = 0;

  function body() {
    return JSON.stringify({ client: client });
  }

  function heartbeat() {
    fetch('/desktop/heartbeat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body(),
      cache: 'no-store',
      keepalive: true
    })
      .then(function (res) { return res.ok ? res.json() : { desktop: false }; })
      .then(function (data) {
        failures = 0;
        hideNotice();
        desktop = !!(data && data.desktop);
        if (!desktop) stop();
      })
      .catch(function () {
        // Only the desktop app stops its own server; elsewhere a failed request is just a blip.
        if (desktop !== true) return;
        failures += 1;
        if (failures >= FAILURES_BEFORE_NOTICE) showNotice();
      });
  }

  function start() {
    if (timer !== null || desktop === false) return;
    heartbeat();
    timer = setInterval(heartbeat, HEARTBEAT_MS);
  }

  function stop() {
    if (timer !== null) clearInterval(timer);
    timer = null;
  }

  function closing() {
    stop();
    if (desktop !== true) return;
    try {
      navigator.sendBeacon('/desktop/closing', new Blob([body()], { type: 'text/plain' }));
    } catch (e) { /* the server times the page out instead */ }
  }

  // ----- "the app has stopped" notice -----

  function showNotice() {
    if (document.getElementById('desktopStoppedNotice')) return;
    const note = document.createElement('div');
    note.id = 'desktopStoppedNotice';
    note.setAttribute('role', 'alert');
    note.style.cssText = [
      'position:fixed', 'left:16px', 'right:16px', 'bottom:20px', 'margin:0 auto', 'z-index:10000',
      'max-width:560px', 'padding:12px 16px', 'border-radius:10px', 'background:#7a1f1f',
      'color:#fff', 'font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif',
      'box-shadow:0 6px 24px rgba(0,0,0,.25)'
    ].join(';');
    note.textContent = 'IHRG Swiss Manager has stopped running, so changes can’t be saved. ' +
      'Close this window and open the app again: your tournament will still be there.';
    document.body.appendChild(note);
  }

  function hideNotice() {
    const note = document.getElementById('desktopStoppedNotice');
    if (note) note.remove();
  }

  // pagehide covers closing the window, reloading and moving to another page. A page kept in the
  // back/forward cache comes back through pageshow with persisted set.
  window.addEventListener('pagehide', closing);
  window.addEventListener('pageshow', function (event) {
    if (event.persisted) start();
  });

  start();
})();
