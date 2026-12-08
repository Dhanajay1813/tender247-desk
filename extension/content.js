// T247 Run - a Start/Stop panel on the Tender247 Results list (https://www.tender247.com/auth/result).
//
// You press Start. For every result card that matches your Filter board keywords it clicks
// LIST OF BIDDERS, copies the bidder table, clicks Close, and after each page of cards it saves
// "T247_run_<time>_p<N>.json" into Downloads (the Desk app's Watch files it). Then it scrolls down so
// Tender247 loads the next 20, and goes on.
// Steady pace on purpose: the same wait before every click, a rest after every few pages, a page limit.
// Nothing here hides that it is a script. Any security check / warning text = it stops at once.
// Settings + keywords come from runner_config.json, written by the Desk app (Collect page).

(() => {
  const RID = /\/auth\/result\/(\d+)/;
  const idOf = a => ((a.getAttribute('href') || '').match(RID) || [])[1];
  const norm = s => ' ' + String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim() + ' ';
  const hasWord = (text, words) => (words || []).some(w => norm(w).trim() && norm(text).includes(norm(w)));
  // Your words found in the text; a word inside a longer found word counts once. Count = the score.
  const matched = (text, words) => {
    const found = [...new Set(words || [])].filter(w => hasWord(text, [w]));
    return found.filter(w => !found.some(o => o !== w && norm(o).includes(norm(w))));
  };
  const state = { running: false, stop: false };
  let cfg = null;

  // ---------- panel ----------
  const panel = document.createElement('div');
  panel.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;background:#fff;color:#111;'
    + 'border:2px solid #375F9B;border-radius:10px;padding:10px 12px;font:13px/1.4 sans-serif;width:270px;'
    + 'box-shadow:0 4px 16px rgba(0,0,0,.2)';
  const title = document.createElement('b');
  title.textContent = 'T247 Run';
  const msg = document.createElement('div');
  msg.style.margin = '6px 0';
  const btn = document.createElement('button');
  btn.style.cssText = 'padding:4px 14px;border-radius:6px;border:1px solid #375F9B;background:#375F9B;color:#fff;'
    + 'cursor:pointer';
  panel.append(title, msg, btn);
  document.body.appendChild(panel);
  const say = t => { msg.textContent = t; };
  const setBtn = () => { btn.textContent = state.running ? 'Stop' : 'Start'; };
  setBtn();
  say('Ready. Open Awarded / Total Results, then press Start.');
  // Tender247 changes pages without reloading: show the panel only while the Results list is open.
  const onResults = () => location.pathname.startsWith('/auth/result');
  const showPanel = () => { panel.style.display = onResults() || state.running ? 'block' : 'none'; };
  showPanel();
  setInterval(showPanel, 1000);
  btn.addEventListener('click', () => {
    if (state.running) { state.stop = true; say('Stopping after this step…'); } else { run(); }
  });

  // ---------- helpers ----------
  const blocked = () => {
    if (!location.pathname.startsWith('/auth/result')) return 'you left the Results page';
    const pops = [...document.querySelectorAll('[role=alert],[role=alertdialog],[role=status]')]
      .map(e => e.textContent).join(' ');
    const t = (document.title + ' ' + document.body.innerText.slice(0, 4000) + ' ' + pops).toLowerCase();
    return (cfg.stop_signals || []).find(w => t.includes(w.toLowerCase()));
  };
  // Wait `sec` seconds; false if Stop was pressed or a security check appeared meanwhile.
  const wait = async (sec, label) => {
    for (let left = sec; left > 0; left -= 0.5) {
      if (state.stop) return false;
      const b = blocked();
      if (b) { state.stop = true; state.why = b; return false; }
      if (label && Number.isInteger(left)) say(`${label} (${left} s)`);
      await new Promise(r => setTimeout(r, 500));
    }
    return !state.stop;
  };

  // Every result card on the page: the biggest block around its link that holds no other result's link.
  const cards = () => {
    const first = {};
    for (const a of document.querySelectorAll('a')) {
      const id = idOf(a);
      if (id && !first[id] && !a.closest('[role=dialog]')) first[id] = a;
    }
    return Object.entries(first).map(([id, a]) => {
      let box = a;
      while (box.parentElement) {
        const n = new Set([...box.parentElement.querySelectorAll('a')].map(idOf).filter(Boolean)).size;
        if (n > 1) break;
        box = box.parentElement;
      }
      return { id, a, box };
    });
  };

  // The fields shown on a result card.
  const cardInfo = c => {
    const lines = c.box.innerText.split('\n').map(s => s.trim()).filter(s => s && s !== '|');
    const titleText = (c.a.innerText || '').trim();
    const ti = lines.findIndex(l => titleText && l.startsWith(titleText.slice(0, 40)));
    const after = ti >= 0 ? lines.slice(ti + 1) : [];
    const winner = [...c.box.querySelectorAll('a')].find(a => /\/company\//.test(a.getAttribute('href') || ''));
    const ci = lines.findIndex(l => /^Contract Value/i.test(l));
    const est = lines.find(l => /^Estimated Value/i.test(l)) || '';
    // Some titles hold a cut-short copy before the full one: "Advanced Cardio... Advanced Cardiovascular Life ..."
    const dup = titleText.match(/^(.+?)\.\.\.\s+(.+)$/s);
    return {
      result_id: c.id,
      url: new URL(c.a.getAttribute('href'), location.origin).href,   // keeps ?tesd=<published date>
      title: dup && dup[2].startsWith(dup[1]) ? dup[2] : titleText,
      stage: (lines.find(l => /^Stage:/i.test(l)) || '').replace(/^Stage:\s*/i, ''),
      published: lines.find(l => /^\d{2}-\d{2}-\d{4}$/.test(l)) || '',
      winner: winner ? winner.innerText.trim() : '',
      place: after[0] || '',
      buyer: after[1] || '',
      ownership: after[2] && !/LIST OF BIDDERS/i.test(after[2]) ? after[2] : '',
      contract_value: ci >= 0 ? (lines[ci].replace(/^Contract Value\s*:?\s*/i, '') || lines[ci + 1] || '') : '',
      estimated_value: est.replace(/^Estimated Value\s*:?\s*/i, ''),
      text: lines.join(' | ').slice(0, 1500),
    };
  };

  // Full company name from its profile link when the table cuts it short ("Shree Radhey Krishan Enterpris...").
  const fullName = (text, href) => {
    if (!/\.\.\.$/.test(text) || !href) return text;
    let slug = href.split('/').filter(Boolean).pop() || '';
    try { slug = decodeURIComponent(slug); } catch (e) { /* keep as is */ }
    return slug.split('-').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ') || text;
  };

  // Click LIST OF BIDDERS on one card, copy the table, close it. null = this card has no such button.
  const readBidders = async c => {
    const b = [...c.box.querySelectorAll('button')].find(x => /^list of bidders$/i.test(x.innerText.trim()));
    if (!b) return null;
    b.scrollIntoView({ block: 'center' });
    b.click();
    let d = null;
    for (let i = 0; i < (cfg.list_wait_seconds || 15) * 2; i++) {
      d = [...document.querySelectorAll('[role=dialog]')].find(x => x.innerText.includes(c.id));
      if (d && d.querySelector('tr td')) break;
      if (!(await wait(0.5))) break;
    }
    if (!d) throw new Error(`the bidder list for ${c.id} did not open`);
    const rows = [...d.querySelectorAll('tr')];
    const head = rows.length ? [...rows[0].cells].map(x => x.innerText.trim()) : [];
    const out = rows.slice(1).map(r => {
      const cells = [...r.cells].map(x => x.innerText.trim());
      const link = r.querySelector('a');
      const row = {};
      head.forEach((h, i) => { row[h] = cells[i] || ''; });
      const nameKey = head[0] || 'COMPANY NAME';
      row[nameKey] = fullName(row[nameKey] || '', link && link.getAttribute('href'));
      row.profile = link ? link.getAttribute('href') : '';
      return row;
    }).filter(r => Object.values(r).some(Boolean));
    const close = [...d.querySelectorAll('button')].find(x => /^close$/i.test(x.innerText.trim()));
    if (close) close.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    for (let i = 0; i < 10 && document.querySelector('[role=dialog]'); i++) await wait(0.5);
    return { head, rows: out };
  };

  const save = (page, items, bidders, end = false) => {
    const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15);
    const body = JSON.stringify({ kind: 't247_run', list_url: location.href, saved_at: new Date().toISOString(),
      page, cards: items, bidders, end }, null, 1);
    const l = document.createElement('a');
    l.href = URL.createObjectURL(new Blob([body], { type: 'application/json' }));
    l.download = `T247_run_${stamp}_p${page}.json`;
    document.body.appendChild(l); l.click(); l.remove();
  };

  // ---------- the run ----------
  async function run() {
    try {
      cfg = await (await fetch(chrome.runtime.getURL('runner_config.json'), { cache: 'no-store' })).json();
    } catch (e) {
      say('No settings yet: open the Tender247 Desk app → Collect once, then reload this page.');
      return;
    }
    if (!(cfg.keywords || []).length && !(cfg.weak_keywords || []).length) { say('No keywords: fill the Filter board in the Desk app first.'); return; }
    Object.assign(state, { running: true, stop: false, why: '' });
    setBtn();
    const seen = new Set();
    const known = new Set((cfg.seen_ids || []).map(String));      // results read in earlier runs
    let page = 0, newPages = 0, knownStreak = 0, hits = 0, lists = 0;
    try {
      while (!state.stop && newPages < cfg.max_pages) {
        const fresh = cards().filter(c => !seen.has(c.id));
        if (!fresh.length) {
          state.why = 'reached the end of the list';
          save(page + 1, [], {}, true);                           // tells the Desk app the whole list was covered
          break;
        }
        page += 1;
        const isKnown = fresh.every(c => known.has(String(c.id)));
        const items = [], bidders = {};
        for (const c of fresh) {
          if (state.stop) break;
          seen.add(c.id);
          const info = cardInfo(c);
          items.push(info);
          // specific words always count; broad words only next to a lab word (same rule as the Desk app)
          const broad = (cfg.weak_keywords || []).length && hasWord(info.text, cfg.lab_words) ? cfg.weak_keywords : [];
          info.words = matched(info.text, [...(cfg.keywords || []), ...broad]);
          if (info.words.length < (cfg.min_score || 1) || hasWord(info.text, cfg.exclude)) continue;
          if (cfg.skip_parts && cfg.parts_re && new RegExp(cfg.parts_re, 'i').test(info.text)) continue;
          if (cfg.only_india && cfg.abroad_re && new RegExp(cfg.abroad_re, 'i').test(info.text)) continue;
          // only your buyers: the buyer's name decides (as in the Desk app), the whole card only if no buyer is shown
          if ((cfg.buyer_words || []).length && !hasWord(info.buyer || info.text, cfg.buyer_words)) continue;
          if ((cfg.done_ids || []).includes(String(c.id))) continue;   // already filed in the Desk app
          hits += 1;
          if (!(await wait(cfg.click_gap_seconds, `Page ${page}: opening bidders of ${c.id}`))) break;
          const got = await readBidders(c);
          if (got) { bidders[c.id] = got; lists += 1; }
        }
        if (isKnown && !Object.keys(bidders).length) {
          knownStreak += 1;                                       // nothing new here: no file, not counted
          say(`Page ${page}: already read before, skipping ahead.`);
          if (cfg.caught_up && knownStreak >= (cfg.known_pages_to_stop || 3)) {
            state.why = 'caught up with the results read before';
            break;
          }
        } else {
          knownStreak = 0;
          newPages += 1;
          save(page, items, bidders);
          say(`Page ${page} saved: ${items.length} results, ${Object.keys(bidders).length} bidder lists.`);
          if (state.stop || newPages >= cfg.max_pages) break;
          const longEvery = cfg.long_rest_every_pages || 0;
          if (longEvery && newPages % longEvery === 0) {
            if (!(await wait(cfg.long_rest_seconds || 300, `Break after ${newPages} new pages`))) break;
          } else if (newPages % cfg.pages_per_batch === 0
              && !(await wait(cfg.batch_pause_seconds, `Rest after ${newPages} new pages`))) break;
        }
        const gap = isKnown && !Object.keys(bidders).length ? (cfg.known_page_gap_seconds || 2) : cfg.click_gap_seconds;
        if (!(await wait(gap, isKnown ? 'Skipping pages read before' : 'Loading the next 20'))) break;
        window.scrollTo(0, document.documentElement.scrollHeight);
        for (let i = 0; i < 40 && !cards().some(c => !seen.has(c.id)); i++) {
          if (!(await wait(0.5))) break;
        }
      }
    } catch (e) {
      state.why = String(e.message || e);
    }
    const end = state.why ? `Stopped: ${state.why}.` : (newPages >= cfg.max_pages ? `Page limit (${cfg.max_pages} new pages).` : 'Stopped.');
    say(`${end} ${page} pages, ${hits} matched, ${lists} bidder lists saved.`);
    Object.assign(state, { running: false, stop: false });
    setBtn();
  }
})();
