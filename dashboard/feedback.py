"""Your 👍 / 👎 on live tenders: how accurate the matching is, which words to leave out, and a safety check
before you change the Filter board (does the change hide tenders you said were useful?)."""
from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from common import db, filters, found_words, left_out_reason, norm, now

YES, NO = "👍 Useful", "👎 Not for us"
# Words that say nothing about the product (never suggested as leave-out words)
_PLAIN = set("""supply of and the for in at to with a an or by from on under no yes qty quantity msme exemption startup
bid value emd refer docs ending today day days left get reminders t247 id india tender tenders procurement purchase
installation commissioning equipment equipments items item lot set sets nos various department government college
university institute technology school of india state district office principal director dr  q1 q2 q3 q4 v2 v3 b
lakh k cr rs inr""".split())


def load() -> pd.DataFrame:
    con = db()
    df = pd.read_sql("SELECT * FROM feedback", con)
    con.close()
    return df


def save(tender_id: str, verdict: str | None, card_text: str) -> None:
    """verdict: 'yes', 'no' or None (= remove your mark)."""
    con = db()
    if verdict:
        con.execute("INSERT OR REPLACE INTO feedback VALUES (?,?,?,?)", (tender_id, verdict, card_text, now()))
    else:
        con.execute("DELETE FROM feedback WHERE tender_id=?", (tender_id,))
    con.commit()
    con.close()


def accuracy(fb: pd.DataFrame | None = None) -> tuple[int, int, float | None]:
    """(useful, not useful, % useful) of the tenders you marked."""
    fb = load() if fb is None else fb
    yes, no = int((fb["verdict"] == "yes").sum()), int((fb["verdict"] == "no").sum())
    return yes, no, (yes / (yes + no) * 100 if yes + no else None)


def _words(text: str) -> set[str]:
    t = str(text or "")
    if "Reminders" in t:
        t = t[t.find("Reminders") + 9:]
    toks = [w for w in norm(t).split() if len(w) > 2 and not w.isdigit() and w not in _PLAIN]
    pairs = {f"{a} {b}" for a, b in zip(toks, toks[1:])}
    return set(toks) | pairs


def suggest_leave_outs(fb: pd.DataFrame | None = None, top: int = 8) -> list[tuple[str, int]]:
    """Words found in 2+ tenders you marked 👎 and in none you marked 👍 (and not one of your keywords)."""
    fb = load() if fb is None else fb
    f = filters()
    mine = {norm(w) for w in list(f["keywords"]) + list(f["weak_keywords"] or []) + list(f["lab_words"] or [])}
    already = {norm(w) for w in f["exclude"]}
    good = set().union(*[_words(t) for t in fb.loc[fb["verdict"] == "yes", "card_text"]]) if (fb["verdict"] == "yes").any() else set()
    bad = Counter(w for t in fb.loc[fb["verdict"] == "no", "card_text"] for w in _words(t))
    out = [(w, n) for w, n in bad.most_common() if n >= 2 and w not in good and w not in mine and w not in already
           and not any(w in m.split() for m in mine)]
    return out[:top]


def check(new_filters: dict, fb: pd.DataFrame | None = None) -> dict:
    """Safety check for a Filter board change: which 👍 tenders it would hide, which 👎 it would leave out."""
    fb = load() if fb is None else fb

    def passes(t: str) -> bool:
        return bool(found_words(t, new_filters)) and not left_out_reason(t, new_filters)
    yes = fb[fb["verdict"] == "yes"]
    no = fb[fb["verdict"] == "no"]
    lost = yes[~yes["card_text"].map(passes)]
    caught = no[~no["card_text"].map(passes)]
    return {"yes": len(yes), "kept": len(yes) - len(lost), "lost": lost, "no": len(no), "caught": len(caught)}


def short(text: str, n: int = 110) -> str:
    t = re.sub(r"\s+", " ", str(text or ""))
    if "Reminders" in t:
        t = t[t.find("Reminders") + 9:]
    return t.strip(" |")[:n]
