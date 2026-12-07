"""Read Tender247 Company Profile pages that you saved with Ctrl+S.

On Tender247: Analytics -> Company Profile -> search the company (box on the right) -> open it.
Click "View More" until every result shows (the page only shows 5 at first), then Ctrl+S ->
"Webpage, Complete" -> Save. The app finds the saved page in Downloads, stores the company's numbers
(participated / awarded / lost / L1 ...), its state-wise table and its results list in the database,
and moves the page into data/companies/<Company>/<date-time>/. The tool never opens Tender247 itself.
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from lxml import html as lhtml

from common import db, load_yaml, norm, now, path, safe_name, settings
from collector.importer import SAVED_URL
from parser.excel import to_number

PAGE_EXT = {".html", ".htm"}
RESULT_LINK = re.compile(r"/auth/analytics/analytics-result/(\d+)")
STAGE = re.compile(r"Stage:\s*(.*?)\s*\(\s*([\d-]+)\s*\)")
DATE = re.compile(r"\d{2}-\d{2}-\d{4}")
SHOWN = re.compile(r"Participated Tenders\s*\((\d+)\)")
# Words that differ between the same company's name in bidder lists and on its profile.
NAME_SWAPS = {"pvt": "private", "ltd": "limited", "co": "company", "corpn": "corporation", "&": "and"}


def company_key(name: str) -> str:
    """One spelling per company, so 'M/S ABC Pvt. Ltd.' and 'abc private limited' match."""
    words = [NAME_SWAPS.get(w, w) for w in norm(str(name).replace("&", " and ")).split()]
    if words[:2] == ["m", "s"]:
        words = words[2:]
    return " ".join(words)


def our_keys() -> set[str]:
    """Akademika's own names (config/dealer_rules.yaml -> our_company_names)."""
    names = load_yaml("dealer_rules.yaml").get("our_company_names") or []
    return {company_key(n) for n in names if n and n != "TODO"}


def profile_url(file: Path) -> str | None:
    """The address a saved page came from, if it is a Company Profile page; else None."""
    m = SAVED_URL.search(file.read_text(encoding="utf-8", errors="ignore")[:3000])
    base = settings()["company_profile"]["url"]
    return m.group(1) if m and m.group(1).split("?")[0].rstrip("/") == base.rstrip("/") else None


def _text(el) -> str:
    return " ".join(el.text_content().split()) if el is not None else ""


def _money(text: str) -> float | None:
    """'₹ 72.31 Cr.' -> 723100000; 'Refer Docs' -> None."""
    return to_number(text) if re.search(r"\d", text or "") else None


def _stats(tree) -> dict:
    """The summary boxes: {'participated_n': 98, 'participated_value': 723100000.0, ...}."""
    out = {}
    for label, short in settings()["company_profile"]["stats"].items():
        h = tree.xpath(f'//h4[normalize-space()="{label}"]')
        if not h:
            continue
        box = h[0].getparent().getparent().getparent()       # h4 < div < div.header < div.box
        count = re.search(r"\d+", _text(h[0].getnext()))
        out[f"{short}_n"] = int(count.group()) if count else None
        out[f"{short}_value"] = _money(_text(box).replace(_text(h[0].getparent()), ""))
    return out


def _states(tree) -> list[dict]:
    """State-wise table: state, published, participated, awarded."""
    rows = []
    for tr in tree.xpath('//table[.//th[contains(., "State Name")]]//tbody/tr'):
        cells = [_text(td) for td in tr.xpath("td")]
        if len(cells) >= 4 and cells[0]:
            nums = [int(c) if c.isdigit() else None for c in cells[1:4]]
            rows.append({"state": cells[0], "published": nums[0], "participated": nums[1], "awarded": nums[2]})
    return rows


def _card_names(tree, title: str) -> list[str]:
    """Names listed under a chart card (Top Departments, Tendering Ownership)."""
    card = tree.xpath(f'//h2[normalize-space()="{title}"]/ancestor::div[contains(@class, "rounded")][1]')
    if not card:
        return []
    names = [_text(t) for t in card[0].xpath(".//span[contains(@class, 'truncate')] | .//title")]
    return list(dict.fromkeys(n for n in names if n))


def _results(tree) -> list[dict]:
    """Every result shown on the page: id, stage, dates, winner, title, place, buyer, values."""
    base = settings()["tender247"]["base_url"]
    out = []
    for a in tree.xpath("//a[contains(@href, '/auth/analytics/analytics-result/')]"):
        rid = RESULT_LINK.search(a.get("href")).group(1)
        row = a
        while row is not None and "Result ID" not in _text(row):
            row = row.getparent()
        if row is None:
            continue
        head, meta = row.xpath("./div[1]"), a.getparent().getnext()
        stage = STAGE.search(_text(row))
        winner = _text(head[0].xpath("./div[2]")[0]) if head and head[0].xpath("./div[2]") else ""
        parts = [_text(s) for s in meta.xpath("./span") if _text(s) != "|"] if meta is not None else []
        place = parts[0] if parts else ""
        values = {}
        for lab in row.xpath(".//span[contains(., 'Value') and not(*)]"):
            key = "contract" if "Contract" in lab.text else "estimated"
            rest = _text(lab.getparent()).replace(_text(lab), "")
            values[key] = _money(rest.split("(")[0])
        dates = DATE.findall(_text(head[0])) if head else []
        out.append({
            "tender_id": f"R{rid}", "result_id": rid,
            "stage": stage.group(1) if stage else None, "stage_date": stage.group(2) if stage else None,
            "published": dates[-1] if dates else None, "winner": winner or None, "title": _text(a),
            "place": place, "state": place.split(",")[-1].strip() if place else None,
            "department": parts[1] if len(parts) > 1 else None, "ownership": parts[2] if len(parts) > 2 else None,
            "contract_value": values.get("contract"), "estimated_value": values.get("estimated"),
            "url": f"{base}/auth/result/{rid}/"})
    return out


def read_profile(file: Path) -> dict:
    """Everything on one saved Company Profile page."""
    tree = lhtml.fromstring(file.read_bytes())
    box = tree.xpath('//h4[normalize-space()="Participated Tenders"]/ancestor::div[contains(@class, "w-full")]'
                     '/preceding::div[contains(@class, "font-semibold") and contains(@class, "capitalize")][1]')
    name = _text(box[0]) if box else ""
    q = parse_qs(urlparse(profile_url(file) or "").query)
    shown = SHOWN.search(_text(tree))
    return {"name": name, "key": company_key(name), **_stats(tree),
            "date_from": (q.get("datefrom") or [None])[0], "date_to": (q.get("dateto") or [None])[0],
            "states": _states(tree), "departments": _card_names(tree, "Top Departments"),
            "ownership": _card_names(tree, "Tendering Ownership"), "results": _results(tree),
            "results_total": int(shown.group(1)) if shown else None}


STAT_COLS = [f"{s}_{k}" for s in ("participated", "awarded", "lost", "l1", "financial", "technical")
             for k in ("n", "value")]


def store(p: dict, folder: str) -> None:
    """Save (or refresh) one company in the database: companies, company_states, company_results."""
    con = db()
    cols = ["key", "name", *STAT_COLS, "date_from", "date_to", "departments", "ownership",
            "results_total", "folder", "saved_at"]
    vals = {**p, "departments": "; ".join(p["departments"]), "ownership": "; ".join(p["ownership"]),
            "folder": folder, "saved_at": now()}
    con.execute(f"INSERT OR REPLACE INTO companies({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [vals.get(c) for c in cols])
    con.execute("DELETE FROM company_states WHERE key=?", (p["key"],))
    con.executemany("INSERT INTO company_states VALUES (?,?,?,?,?)",
                    [(p["key"], s["state"], s["published"], s["participated"], s["awarded"]) for s in p["states"]])
    rcols = ["tender_id", "result_id", "stage", "stage_date", "published", "winner", "title", "place", "state",
             "department", "ownership", "contract_value", "estimated_value", "url"]
    con.executemany(f"INSERT OR REPLACE INTO company_results(key,{','.join(rcols)}) "
                    f"VALUES (?{',?' * len(rcols)})", [(p["key"], *[r[c] for c in rcols]) for r in p["results"]])
    con.commit()
    con.close()


def process_new(downloads: Path | None = None) -> list[dict]:
    """File every newly saved Company Profile page in Downloads. Returns one summary per page."""
    p = settings().get("pickup") or {}
    downloads = downloads or Path(p.get("downloads_dir", "~/Downloads")).expanduser()
    cutoff = time.time() - float(p.get("max_age_hours", 12)) * 3600
    pages = sorted((f for f in downloads.iterdir() if f.is_file() and f.suffix.lower() in PAGE_EXT
                    and f.stat().st_mtime >= cutoff and profile_url(f)), key=lambda f: f.stat().st_mtime)
    out = []
    for f in pages:
        prof = read_profile(f)
        if not prof["name"]:
            out.append({"file": f.name, "name": None})
            continue
        dest = path("companies_dir") / safe_name(prof["name"]) / time.strftime("%Y%m%d-%H%M%S")
        dest.mkdir(parents=True, exist_ok=True)
        assets = f.with_name(f.stem + "_files")
        for x in (f, assets) if assets.is_dir() else (f,):
            shutil.move(str(x), dest / x.name)
        store(prof, str(dest))
        out.append({"file": f.name, "name": prof["name"], "results": len(prof["results"]),
                    "results_total": prof["results_total"], "participated": prof.get("participated_n"),
                    "awarded": prof.get("awarded_n")})
    return out


def summary_line(r: dict) -> str:
    if not r["name"]:
        return f"{r['file']}: could not find the company name - was it a Company Profile page?"
    line = f"{r['name']}: {r['participated']} participated, {r['awarded']} awarded."
    if r["results_total"] and r["results"] < r["results_total"]:
        line += (f" Only {r['results']} of {r['results_total']} results were on the page: "
                 "click View More until all show, then save again.")
    return line


def to_look_up() -> list[dict]:
    """Bidders and winners we have seen whose Company Profile is not saved yet (Akademika left out)."""
    con = db()
    seen: dict[str, dict] = {}
    rows = con.execute("SELECT bidder AS name, tender_id FROM bids WHERE bidder IS NOT NULL "
                       "UNION ALL SELECT winner, tender_id FROM company_results WHERE winner IS NOT NULL").fetchall()
    have = {r[0] for r in con.execute("SELECT key FROM companies")}
    con.close()
    skip = have | our_keys()
    for name, tid in rows:
        k = company_key(name)
        if not k or k in skip:
            continue
        e = seen.setdefault(k, {"bidder": name, "tenders": set()})
        e["tenders"].add(tid)
    return sorted(({"bidder": e["bidder"], "seen_in": len(e["tenders"])} for e in seen.values()),
                  key=lambda e: (-e["seen_in"], e["bidder"]))


def contacts() -> dict[str, dict]:
    """Phone and address you typed in, by company key."""
    con = db()
    rows = con.execute("SELECT key, phone, address FROM company_contacts").fetchall()
    con.close()
    return {r["key"]: {"phone": r["phone"] or "", "address": r["address"] or ""} for r in rows}


def save_contact(name: str, phone: str, address: str) -> None:
    """Keep (or update) a company's phone and address. Both empty = forget them."""
    con = db()
    key = company_key(name)
    if not (phone or "").strip() and not (address or "").strip():
        con.execute("DELETE FROM company_contacts WHERE key=?", (key,))
    else:
        con.execute("INSERT OR REPLACE INTO company_contacts(key,name,phone,address,updated_at) VALUES (?,?,?,?,?)",
                    (key, name, (phone or "").strip(), (address or "").strip(), now()))
    con.commit()
    con.close()


if __name__ == "__main__":
    for r in process_new():
        print(summary_line(r))
