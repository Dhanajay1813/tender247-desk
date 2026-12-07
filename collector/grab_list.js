// Grab the Tender247 LIST page the person is looking at, without Ctrl+S.
// Used by Claude (Claude in Chrome, javascript tool) on the tab in Claude's tab group.
// It only READS the open page (no clicks, no navigation) and saves a small copy
// "T247_list_<time>.html" into Chrome's Downloads. The Desk app's Watch / collector.listpage
// reads it like any saved list page: the first line is the same "saved from url=" marker Chrome writes,
// and each card is kept as <div><a href=tender link>id</a> card text</div>.
// Card = the biggest block around a tender link that holds no other tender's link (same rule as read_list()).
const re = /\/auth\/(tender|result|ask-ai)\/(\d+)\//;
const idOf = x => { const m = (x.getAttribute('href') || '').match(re); return m ? m[2] : null; };
const first = {};
for (const a of document.querySelectorAll('a')) { const id = idOf(a); if (id && !first[id]) first[id] = a; }
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
let out = `<!-- saved from url=(${location.href.length})${location.href} -->\n`
  + '<html><head><meta charset="utf-8"></head><body>\n';
for (const [id, a] of Object.entries(first)) {
  let box = a, up = a.parentElement;
  while (up) {
    const ids = new Set([...up.querySelectorAll('a')].map(idOf).filter(Boolean));
    if (ids.size > 1) break;
    box = up; up = up.parentElement;
  }
  out += `<div><a href="${esc(a.getAttribute('href'))}">${id}</a> `
    + `${esc(box.innerText.replace(/\s+/g, ' ').trim())}</div>\n`;
}
out += '</body></html>';
const name = 'T247_list_' + new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + '.html';
const l = document.createElement('a');
l.href = URL.createObjectURL(new Blob([out], { type: 'text/html' }));
l.download = name; document.body.appendChild(l); l.click(); l.remove();
({ name, cards: Object.keys(first).length, bytes: out.length });
