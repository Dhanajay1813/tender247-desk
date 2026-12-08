"""Tests use small made-up files (test fixtures only - not real tender data)."""
import sqlite3

import pandas as pd
import pytest

import common
from dashboard.dealers import dealer_table
from parser.excel import extract_bids, to_number


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    """Point the database at a temp folder so tests never touch real data."""
    real = common.settings

    def fake_settings():
        s = real()
        s["paths"]["db"] = str(tmp_path / "t.db")
        s["paths"]["import_dir"] = str(tmp_path / "import")          # never the real data/import
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(common, "FILTERS_FILE", tmp_path / "filters.yaml")   # never the real Filter board
    return tmp_path


def _board(**kw):
    common.save_filters(kw)


def _xlsx(tmp_path, rows, name="bids.xlsx"):
    f = tmp_path / name
    pd.DataFrame(rows).to_excel(f, header=False, index=False)
    return f


def test_header_found_below_title_rows(tmp_path):
    f = _xlsx(tmp_path, [
        ["Bid result sheet", None, None],
        [None, None, None],
        ["Rank", "Bidder Name", "Quoted Price"],
        ["L1", "Alpha Labs", "1,20,000"],
        ["L2", "Beta Tech", "₹ 1,35,500.50"],
    ])
    rows = extract_bids(f)
    assert [r["bidder"] for r in rows] == ["Alpha Labs", "Beta Tech"]
    assert rows[0]["rank"] == 1 and rows[0]["is_winner"] == 1
    assert rows[1]["price"] == 135500.50 and rows[1]["is_winner"] == 0


def test_sheet_without_bidder_column_is_skipped(tmp_path):
    f = _xlsx(tmp_path, [["Item", "Qty"], ["Kit", "2"]])
    assert extract_bids(f) == []


def test_to_number():
    assert to_number("Rs. 2,50,000") == 250000
    assert to_number("") is None


def test_categorise_default():
    assert common.categorise("Supply of something unrelated") == "Uncategorised"


def test_dealer_table_counts():
    tenders = pd.DataFrame({"tender_id": ["T1", "T2"], "category": ["IoT", "IoT"], "state": ["Kerala", "Goa"]})
    bids = pd.DataFrame({
        "tender_id": ["T1", "T1", "T2"],
        "bidder": ["Alpha", "Beta", "Alpha"],
        "price": [100.0, 110.0, 200.0],
        "is_winner": [1, 0, 1],
    })
    d = dealer_table(bids, tenders).set_index("bidder")
    assert d.loc["Alpha", "bids"] == 2 and d.loc["Alpha", "wins"] == 2
    assert d.loc["Beta", "avg_gap_vs_L1_%"] == 10.0


def test_db_schema_creates_tables():
    con = common.db()
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"tenders", "bids", "documents"} <= names


def test_to_number_indian_units():
    assert to_number("₹ 1.96 Cr.") == 19600000
    assert to_number("₹ 3.93 LAKH") == 393000
    assert to_number("₹ 72.00 K") == 72000
    assert to_number("REFER DOCUMENT") is None


def test_source_name():
    assert common.source_name("https://bidplus.gem.gov.in/") == "GeM"
    assert common.source_name("https://wbtenders.gov.in") == "WB-eTender"
    assert common.source_name(None, "GEM/2026/B/8302695") == "GeM"
    assert common.source_name("https://tenders.example-portal.in/x") == "tenders"
    assert common.source_name(None) == "Unknown"


def test_documents_unzipped_typed_and_renamed(tmp_path):
    import zipfile
    from collector.docs import file_documents
    z = tmp_path / "123.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("69854303.html", "<html><body><h1>Notice Inviting Tender</h1></body></html>")
        zf.writestr("../evil/BOQ_items.csv", "Item,Qty\nKit,2\n")
        zf.writestr("notes.txt", "nothing special here")
    out = tmp_path / "out"
    saved = file_documents([z], out, "Drone_UAV_GeM_T1")
    names = sorted(p.name for p in out.iterdir())
    assert names == ["Drone_UAV_GeM_T1_BOQ.csv", "Drone_UAV_GeM_T1_Other.txt", "Drone_UAV_GeM_T1_TenderDoc.html"]
    assert {s["original_name"] for s in saved} == {"69854303.html", "BOQ_items.csv", "notes.txt"}
    assert not z.exists()


def test_page_bidders_csv_parsed(tmp_path):
    f = tmp_path / "X_Bidders.csv"
    f.write_text("Company Name,Rates,Rank\nAlpha Drones,₹ 2.75 Lakh,L1\nBeta Aero,₹ 0,-\n")
    rows = extract_bids(f)
    assert rows[0]["bidder"] == "Alpha Drones" and rows[0]["price"] == 275000 and rows[0]["is_winner"] == 1
    assert rows[1]["price"] is None and rows[1]["rank"] is None


def test_old_database_gets_new_columns(tmp_root):
    con = sqlite3.connect(tmp_root / "t.db")
    con.execute("CREATE TABLE tenders (tender_id TEXT PRIMARY KEY, title TEXT)")
    con.commit(); con.close()
    con = common.db()
    cols = {r[1] for r in con.execute("PRAGMA table_info(tenders)")}
    assert {"stream", "source", "stage", "org_tender_id", "emd"} <= cols


SAVED_RESULT_PAGE = """<!DOCTYPE html>
<!-- saved from url=(0061)https://www.tender247.com/auth/result/555123/drone-survey-kit -->
<html><body>
<span class="text-[18px] font-semibold">Pune Municipal Corporation</span>
<div><p>Brief :</p><p>Supply of survey drone kit</p></div>
<div><span>Site Location</span><span>Pune, Maharashtra</span></div>
<div><span>Contract Value</span><span>₹ 4.50 Lakh</span></div>
<div><span>Result Stage</span><span>AOC</span></div>
<div><span>Website</span><span><a href="https://bidplus.gem.gov.in/">open</a></span></div>
<table><tr><th>Company Name</th><th>Rates</th><th>Rank</th></tr>
<tr><td>Alpha Drones Pvt Ltd</td><td>₹ 4.10 Lakh</td><td>L1</td></tr>
<tr><td>Beta Aero</td><td>₹ 4.40 Lakh</td><td>L2</td></tr></table>
</body></html>"""


def test_import_saved_result_page(tmp_root, monkeypatch):
    import zipfile
    from collector import importer
    from parser.run import main as parse_all
    real = common.settings

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), tenders_dir=str(tmp_root / "tenders"),
                          import_dir=str(tmp_root / "import"))
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    drop = tmp_root / "import" / "Drone_UAV"
    drop.mkdir(parents=True)
    (drop / "Supply of survey drone kit.html").write_text(SAVED_RESULT_PAGE, encoding="utf-8")
    (drop / "Supply of survey drone kit_files").mkdir()
    with zipfile.ZipFile(drop / "docs.zip", "w") as zf:
        zf.writestr("BOQ.xlsx", b"not really excel")
    importer.main()
    parse_all()

    con = common.db()
    t = con.execute("SELECT * FROM tenders").fetchone()
    assert t["tender_id"] == "R555123" and t["stream"] == "results" and t["source"] == "GeM"
    assert t["buyer"] == "Pune Municipal Corporation" and t["state"] == "Maharashtra" and t["value"] == 450000
    assert t["title"] == "Supply of survey drone kit" and t["stage"] == "AOC"
    bids = con.execute("SELECT bidder, rank, is_winner FROM bids ORDER BY rank").fetchall()
    assert [tuple(b) for b in bids] == [("Alpha Drones Pvt Ltd", 1, 1), ("Beta Aero", 2, 0)]
    kinds = {r[0] for r in con.execute("SELECT doc_type FROM documents")}
    assert kinds == {"Bidders", "Page", "BOQ"}
    assert list(drop.iterdir()) == []          # everything filed or parked in _done
    importer.main()                            # running again changes nothing
    assert con.execute("SELECT COUNT(*) FROM tenders").fetchone()[0] == 1


def test_block_page_detected():
    from collector.run import is_blocked
    sig = common.settings()["collector"]["stop_signals"]
    assert is_blocked("Just a moment...", "", sig)
    assert is_blocked("www.tender247.com", "Performing security verification", sig)
    assert is_blocked("Tender247", "Please verify you are human", sig)
    assert not is_blocked("Tender details - Tender247", "UAV supply tender", sig)


def _write(tmp_path, name, text):
    f = tmp_path / name
    f.write_text(text, encoding="utf-8")
    return f


def test_doc_types_from_real_wording(tmp_path):
    """Opening words copied from real GeM / NIC documents (no names or amounts)."""
    from collector.docs import doc_type
    cases = {
        "Participants": "List of Sellers Participated S.No. Seller Name Offered Item Participated On MSE/MII Status",
        "FinancialResult": "List of Sellers Qualified Financially S.No. Seller Name Offered Item Total Price Rank",
        "Contract": "Contract NO: GEMC-511687700000000 Status of the Contract: Order Accepted",
        "BidDetails": "Bid Number: GEM/2025/B/1234567 Bid Status: Active Quantity: 1",
        "ResultSummary": "Print Organisation Chain : Director Vocational Education Technical Summary : 3 bids received",
        "Syllabus": "GOVERNMENT OF INDIA DIRECTORATE GENERAL OF TRAINING COMPETENCY BASED CURRICULUM",
        "BOQ": "Item Number,Item Title,Item Description,Item Quantity,Unit of Measure",
    }
    for want, text in cases.items():
        assert doc_type(_write(tmp_path, "12345678.txt", text)) == want, want


def test_signature_stamp_ignored(tmp_path):
    from collector.docs import _text_start
    f = _write(tmp_path, "1.txt", "Digitally signed by SOME OFFICER Date: 2026.01.01 10:00:00 IST "
                                  "Location: Assam-AS Signature Not Verified Notice Inviting Tender")
    assert _text_start(f, 500) == "notice inviting tender"


def test_scanned_pdf_is_ocr_read(tmp_path):
    """A PDF whose page is only a picture of text gets OCR'd: typed correctly and a .ocr.txt is saved."""
    import shutil
    import fitz
    from collector.docs import file_documents, _tessdata
    if not shutil.which("tesseract") or not _tessdata():
        pytest.skip("tesseract not installed")
    src = fitz.open()
    page = src.new_page(width=600, height=300)
    page.insert_text((40, 120), "LIST OF SELLERS PARTICIPATED", fontsize=26)
    pix = page.get_pixmap(dpi=150)                     # picture of the page = a scan
    scan = fitz.open()
    scan.new_page(width=600, height=300).insert_image(fitz.Rect(0, 0, 600, 300), pixmap=pix)
    f = tmp_path / "99887766.pdf"
    scan.save(f)
    out = tmp_path / "out"
    saved = file_documents([f], out, "Drone_UAV_GeM_R1")
    assert saved[0]["doc_type"] == "Participants"
    assert saved[0]["ocr_text"] and "PARTICIPATED" in saved[0]["ocr_text"].read_text().upper()


def test_pickup_from_downloads(tmp_root, monkeypatch):
    """Page (Ctrl+S) + ZIP saved in Downloads -> moved to import/<Category>/<id>/ -> filed with its keyword."""
    import os
    import time
    import zipfile
    from collector import importer, pickup
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), tenders_dir=str(tmp_root / "tenders"),
                          import_dir=str(tmp_root / "import"))
        s["pickup"] = {"downloads_dir": str(dl), "max_age_hours": 12}
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(pickup, "settings", fake_settings)
    monkeypatch.setattr(pickup, "path", common.path)
    (dl / "Supply of survey drone kit.html").write_text(SAVED_RESULT_PAGE, encoding="utf-8")
    (dl / "Supply of survey drone kit_files").mkdir()
    with zipfile.ZipFile(dl / "Tender_555123.zip", "w") as zf:
        zf.writestr("BOQ.xlsx", b"not really excel")
    old = dl / "Tender_999999.zip"                 # an old download: must be left alone
    old.write_bytes(b"x")
    os.utime(old, (time.time() - 3 * 86400,) * 2)

    log = pickup.pickup("Drone_UAV", "University")
    assert log == ["+ 555123: page + Tender_555123.zip"]
    assert sorted(p.name for p in dl.iterdir()) == ["Tender_999999.zip"]
    importer.main()
    con = common.db()
    t = con.execute("SELECT tender_id, keyword FROM tenders").fetchone()
    assert tuple(t) == ("R555123", "University")
    kinds = {r[0] for r in con.execute("SELECT doc_type FROM documents")}
    assert kinds == {"Bidders", "Page", "BOQ"}


def test_pickup_page_only(tmp_root, monkeypatch):
    """Only Ctrl+S, no documents ZIP: page data and bidders are still filed."""
    from collector import importer, pickup
    from parser.run import main as parse_all
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), tenders_dir=str(tmp_root / "tenders"),
                          import_dir=str(tmp_root / "import"))
        s["pickup"] = {"downloads_dir": str(dl), "max_age_hours": 12}
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(pickup, "settings", fake_settings)
    monkeypatch.setattr(pickup, "path", common.path)
    (dl / "Supply of survey drone kit.html").write_text(SAVED_RESULT_PAGE, encoding="utf-8")
    assert pickup.pickup("Drone_UAV") == ["+ 555123: page (page only)"]
    importer.main()
    parse_all()
    con = common.db()
    t = con.execute("SELECT buyer, state, value FROM tenders").fetchone()
    assert tuple(t) == ("Pune Municipal Corporation", "Maharashtra", 450000)
    bids = con.execute("SELECT bidder, is_winner FROM bids ORDER BY rank").fetchall()
    assert [tuple(b) for b in bids] == [("Alpha Drones Pvt Ltd", 1), ("Beta Aero", 0)]


def test_buyer_type():
    from common import buyer_type
    assert buyer_type("Government ITI, Nagpur") == "Other"          # no groups yet: nothing preset
    _board(buyer_groups={"ITI": ["ITI", "Industrial Training Institute"], "Colleges": ["college", "university"]})
    assert buyer_type("Government ITI, Nagpur") == "ITI"
    assert buyer_type("Savitribai Phule Pune University") == "Colleges"
    assert buyer_type("Pune Municipal Corporation") == "Other"
    assert buyer_type(None, "Supply of kits to Govt ITI Aundh") == "ITI"


SAVED_LIST_PAGE = """<!DOCTYPE html>
<!-- saved from url=(0038)https://www.tender247.com/auth/result -->
<html><body><div id="list">
<div class="card"><h3>Supply of drone trainer kits</h3><span>Government ITI, Aundh, Pune</span>
  <a href="/auth/result/700001/drone-trainer">View</a></div>
<div class="card"><h3>Road repair works</h3><span>Pune Municipal Corporation</span>
  <a href="/auth/result/700002/road-repair">View</a></div>
<div class="card"><h3>IoT lab equipment</h3><span>Savitribai Phule Pune University</span>
  <a href="/auth/result/700003/iot-lab">View</a></div>
</div></body></html>"""


def test_saved_list_page_shortlists_target_buyers(tmp_root, monkeypatch):
    from collector import listpage, pickup
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), import_dir=str(tmp_root / "import"))
        s["pickup"] = {"downloads_dir": str(dl), "max_age_hours": 12}
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(listpage, "settings", fake_settings)
    monkeypatch.setattr(listpage, "path", common.path)
    monkeypatch.setattr(pickup, "settings", fake_settings)
    _board(buyer_groups={"ITI": ["ITI"], "Colleges": ["university"]}, only_buyer_groups=True)
    (dl / "Tender247.html").write_text(SAVED_LIST_PAGE, encoding="utf-8")
    assert pickup.find_new(dl, 12) == ([], [])          # a list page is not picked up as a tender
    [r] = listpage.process_new()
    assert (r["cards"], r["targets"], r["new"]) == (3, 2, 3)   # all kept, 2 match the board
    con = common.db()
    rows = con.execute("SELECT tender_id, buyer_type, url FROM shortlist ORDER BY tender_id").fetchall()
    assert [tuple(x)[:2] for x in rows] == [("R700001", "ITI"), ("R700002", "Other"), ("R700003", "Colleges")]
    assert rows[0]["url"] == "https://www.tender247.com/auth/result/700001/"
    assert list(dl.iterdir()) == []                     # page moved away, so it is read only once
    assert listpage.process_new() == []


def test_auto_sort_by_filter_board(tmp_root, monkeypatch):
    """Pick up with no category: sorted into <Buyer group>/<State>/Results/..., or Not_matching."""
    from collector import importer, pickup
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), tenders_dir=str(tmp_root / "tenders"),
                          import_dir=str(tmp_root / "import"))
        s["pickup"] = {"downloads_dir": str(dl), "max_age_hours": 12}
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(pickup, "settings", fake_settings)
    monkeypatch.setattr(pickup, "path", common.path)
    _board(buyer_groups={"Municipal": ["municipal"]}, states=["Maharashtra"])
    (dl / "a.html").write_text(SAVED_RESULT_PAGE, encoding="utf-8")
    (dl / "b.html").write_text(SAVED_RESULT_PAGE.replace("555123", "555124")
                               .replace("Pune, Maharashtra", "Bhopal, Madhya Pradesh"), encoding="utf-8")
    pickup.pickup(importer.AUTO)
    importer.main()
    con = common.db()
    rows = {r["tender_id"]: (r["category"], r["folder"]) for r in con.execute("SELECT * FROM tenders")}
    assert rows["R555123"][0] == "Municipal"
    assert rows["R555123"][1].endswith("Municipal/Maharashtra/Results/" + rows["R555123"][1].split("/")[-2]
                                       + "/GeM_R555123")
    assert rows["R555124"][0] == importer.NOT_MATCHING        # wrong state: kept, set aside


SAVED_COMPANY_PAGE = """<!DOCTYPE html><!-- saved from url=(0094)https://www.tender247.com/auth/analytics/company-profile?datefrom=2025-01-01&dateto=2026-12-31 -->
<html><body>
<div class="w-full"><div class="flex"><div class="min-w-0 font-semibold capitalize">Rival Labs Pvt Ltd</div></div></div>
<div class="w-full min-w-0 rounded-[16px]"><div class="flex"><div class="min-w-0">
 <h4>Participated Tenders</h4><h5><span>12 Tender</span></h5></div><div><img></div></div>
 <div class="mt-2"><span>&#8377; 1.50 Cr.</span></div></div>
<div class="w-full min-w-0 rounded-[16px]"><div class="flex"><div class="min-w-0">
 <h4>Awarded Tenders</h4><h5><span>3 Tender</span></h5></div><div><img></div></div>
 <div class="mt-2"><span>&#8377; 45.00 Lakh</span></div></div>
<table><thead><tr><th>State Name</th><th>Published Tender</th><th>Participated Tender</th><th>Awarded Tender</th></tr></thead>
<tbody><tr><td>Goa</td><td>40</td><td>2</td><td>1</td></tr></tbody></table>
<div class="flex h-full rounded-[14px]"><div><h2>Top Departments</h2></div>
 <span class="max-w-[180px] truncate">indian navy</span></div>
<button>Participated Tenders (12)</button>
<div class="w-full min-w-0">
 <div class="flex"><div class="flex"><span>1</span><span>|</span><span>Result ID : 555001</span><span>|</span>
  <span><span>Stage:</span> <span>AOC ( 03-10-2026 )</span></span><span>|</span><span>15-09-2026</span></div>
  <div class="flex shrink-0"><svg></svg>m/s other traders</div></div>
 <p><a href="https://www.tender247.com/auth/analytics/analytics-result/555001"><span>drone lab supply</span></a></p>
 <div class="mt-[5px]"><span>Panaji, Goa</span><span>|</span><span>directorate of skill</span><span>|</span><span>State Government</span></div>
 <div class="mt-[12px]"><div><span>List of Bidders</span><span><svg></svg><span>Contract Value :</span> &#8377; 4.83 Lakh (0.00% Below)</span>
  <span><span>Estimated Value:</span><span> &#8377; 5.00 Lakh </span></span></div></div>
</div>
</body></html>"""


def test_company_profile_page_read_and_filed(tmp_root, monkeypatch):
    from collector import company
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"]["db"] = str(tmp_root / "t.db")
        s["paths"]["companies_dir"] = str(tmp_root / "companies")
        s["pickup"]["downloads_dir"] = str(dl)
        return s

    monkeypatch.setattr(common, "settings", fake_settings)     # common.path() reads it too
    monkeypatch.setattr(company, "settings", fake_settings)
    (dl / "Tender 247.html").write_text(SAVED_COMPANY_PAGE, encoding="utf-8")
    (dl / "Tender 247_files").mkdir()
    con = common.db()
    con.execute("INSERT INTO bids(tender_id,bidder) VALUES ('R1','M/S Rival Labs Private Limited'),"
                "('R1','Akademika Lab Solutions'),('R1','New Comer Enterprises')")
    con.commit()
    assert [e["bidder"] for e in company.to_look_up()] == \
        ["M/S Rival Labs Private Limited", "New Comer Enterprises"]

    [r] = company.process_new()
    assert (r["name"], r["participated"], r["awarded"], r["results"], r["results_total"]) == \
        ("Rival Labs Pvt Ltd", 12, 3, 1, 12)
    assert "View More" in company.summary_line(r)
    c = con.execute("SELECT * FROM companies").fetchone()
    assert (c["key"], c["participated_value"], c["awarded_value"], c["date_from"], c["departments"]) == \
        ("rival labs private limited", 15000000, 4500000, "2025-01-01", "indian navy")
    res = con.execute("SELECT * FROM company_results").fetchone()
    assert (res["tender_id"], res["stage"], res["winner"], res["state"], res["department"],
            res["contract_value"], res["estimated_value"]) == \
        ("R555001", "AOC", "m/s other traders", "Goa", "directorate of skill", 483000, 500000)
    assert tuple(con.execute("SELECT state, awarded FROM company_states").fetchone()) == ("Goa", 1)
    assert not list(dl.iterdir())                                   # page + _files moved, not deleted
    assert len(list((tmp_root / "companies" / "Rival_Labs_Pvt_Ltd").glob("*/Tender 247_files"))) == 1
    # Rival is on file now; the winner from its results list is new to look up; Akademika never listed.
    assert [e["bidder"] for e in company.to_look_up()] == ["New Comer Enterprises", "m/s other traders"]
    assert company.process_new() == []


def test_company_phone_and_address_saved_by_company():
    from collector import company
    company.save_contact("M/S Rival Labs Pvt. Ltd.", " 98200 00000 ", "Panaji, Goa")
    assert company.contacts() == {"rival labs private limited": {"phone": "98200 00000", "address": "Panaji, Goa"}}
    company.save_contact("Rival Labs Private Limited", "", "")          # same company, both empty = forget
    assert company.contacts() == {}


RUN_PAGE = {
    "kind": "t247_run", "page": 1, "list_url": "https://www.tender247.com/auth/result",
    "cards": [
        {"result_id": "900001", "url": "https://www.tender247.com/auth/result/900001/ABC?tesd=06-03-2025",
         "title": "Supply Of Digital Multimeter", "stage": "AOC ( 18-11-2025 )", "published": "06-03-2025",
         "winner": "Alpha Traders", "place": "Gurgaon, Haryana", "buyer": "Test Department",
         "contract_value": "₹ 2.75 K", "estimated_value": "",
         "text": "Result ID : 900001 | Alpha Traders | Supply Of Digital Multimeter | Gurgaon, Haryana"},
        {"result_id": "900002", "url": "https://www.tender247.com/auth/result/900002/DEF?tesd=01-02-2025",
         "title": "Laying Of Fiber Cable", "place": "Patna, Bihar", "buyer": "Other Dept",
         "text": "Result ID : 900002 | Laying Of Fiber Cable | Patna, Bihar"},
    ],
    "bidders": {"900001": {"head": ["COMPANY NAME", "TECHNICAL", "FINANCIAL", "AOC", "RATES", "RANK"],
                           "rows": [{"COMPANY NAME": "Alpha Traders", "RATES": "₹ 2.75 K", "RANK": "L1"},
                                    {"COMPANY NAME": "Beta Instruments", "RATES": "₹ 3.00 K", "RANK": "L2"}]}},
}


def test_t247_run_page_files_bidders_by_state(tmp_root, monkeypatch):
    import json
    from collector import listpage, runfile
    real = common.settings
    dl = tmp_root / "Downloads"
    dl.mkdir()

    def fake_settings():
        s = real()
        s["paths"].update(db=str(tmp_root / "t.db"), tenders_dir=str(tmp_root / "tenders"),
                          import_dir=str(tmp_root / "import"))
        s["pickup"] = {"downloads_dir": str(dl), "max_age_hours": 12}
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    monkeypatch.setattr(runfile, "settings", fake_settings)
    monkeypatch.setattr(runfile, "path", common.path)
    monkeypatch.setattr(listpage, "settings", fake_settings)
    _board(keywords=["multimeter"])
    cfg = json.loads(runfile.write_config(tmp_root).read_text())
    assert cfg["keywords"] == ["multimeter"] and cfg["click_gap_seconds"] >= 1 and cfg["stop_signals"]
    (dl / "T247_run_20261207T100000_p1.json").write_text(json.dumps(RUN_PAGE), encoding="utf-8")
    [r] = runfile.process_new()
    assert (r["cards"], r["lists"], r["new"], len(r["filed"])) == (2, 1, 2, 1)
    df = runfile.bidders_by_state()
    assert list(df["Bidder"]) == ["Alpha Traders", "Beta Instruments"]
    assert set(df["State"]) == {"Haryana"} and list(df["Won"]) == ["Won", ""]
    assert df["Tender"].iloc[0] == "Supply Of Digital Multimeter" and df["Rate"].iloc[1] == 3000
    assert list(dl.iterdir()) == []                      # moved away, read once
    (dl / "T247_run_20261207T100500_p1.json").write_text(json.dumps(RUN_PAGE), encoding="utf-8")
    [again] = runfile.process_new()
    assert (again["new"], again["filed"]) == (0, [])     # same page again: nothing doubled


def test_score_counts_each_of_your_words_once():
    kws = ["multimeter", "digital multimeter", "Microprocessor", "Fiber Optic", "DSO"]
    text = "Supply of Digital Multimeter, microprocessor trainer kit and fiber-optic trainer"
    assert common.matched_words(text, kws) == ["digital multimeter", "Microprocessor", "Fiber Optic"]
    assert common.matched_words("Laying of OFC cable", kws) == []


def _pdf(tmp_path, name, lines):
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    for i, ln in enumerate(lines):
        page.insert_text((40, 40 + 14 * i), ln, fontsize=9)
    f = tmp_path / name
    doc.save(f)
    return f


def test_gem_result_pdfs_give_bidders(tmp_path):
    from parser.gem_pdf import read_pdf
    from parser.run import parse_tender
    _pdf(tmp_path, "fin.pdf", ["List of Sellers Qualified Financially", "S.No.", "Seller Name", "Offered Item",
                               "Total Price", "Rank", "1", "ALPHA LABS PRIVATE", "LIMITED(MSE,MII)",
                               "Item Categories : IoT Trainer Kit", "` 1298365.00", "L1", "2", "BETA TECH",
                               "Item Categories : IoT Trainer Kit", "`", "1397710.00", "L2"])
    _pdf(tmp_path, "part.pdf", ["List of Sellers Participated", "S.No.", "Seller Name", "Offered Item",
                                "Participated On", "EMD Status", "Status", "1", "ALPHA LABS PRIVATE LIMITED",
                                "Make : X", "29-01-2025", "Offline upload Qualified", "2", "BETA TECH", "Make : Y",
                                "29-01-2025", "MII", "Qualified", "3", "GAMMA CORP", "-", "28-01-2025", "MSE",
                                "Disqualified"])
    fin = read_pdf(tmp_path / "fin.pdf")
    assert [(r["bidder"], r["price"], r["rank"]) for r in fin] == [("ALPHA LABS PRIVATE LIMITED", 1298365.0, 1),
                                                                   ("BETA TECH", 1397710.0, 2)]
    assert [r["status"] for r in read_pdf(tmp_path / "part.pdf")] == ["Qualified", "Qualified", "Disqualified"]
    con = common.db()
    assert parse_tender(con, "R1", tmp_path) == 3
    rows = con.execute("SELECT bidder, is_winner, status FROM bids ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("ALPHA LABS PRIVATE LIMITED", 1, "Qualified"),
                                        ("BETA TECH", 0, "Qualified"), ("GAMMA CORP", 0, "Disqualified")]


def test_bid_sheet_wins_over_pdfs(tmp_path):
    from parser.run import parse_tender
    _pdf(tmp_path, "part.pdf", ["List of Sellers Participated", "S.No.", "Seller Name", "Status", "1", "OTHER CO",
                                "Make : X", "Qualified"])
    (tmp_path / "X_Bidders.csv").write_text("Company Name,Rates,Rank\nAlpha Drones,₹ 2.75 Lakh,L1\n")
    con = common.db()
    assert parse_tender(con, "R2", tmp_path) == 1


def test_card_fields_read():
    from collector.cardinfo import days_left, parse_card
    c = parse_card("1|Bid Value:₹ 9.50 Lakh|EMD:₹ 19.00 K|10-12-2026 3 Days Left|T247 ID-1 Get Reminders supply of "
                   "kits.Irrigation Department - Midnapore, West Bengal, IndiaBid / No Bid Decision")
    assert c == {"closing_date": "2026-12-10", "value": 950000.0, "emd": 19000.0, "city": "Midnapore",
                 "state": "West Bengal", "qty": None}
    assert parse_card("Bid Value:₹ Refer Docs|")["value"] is None
    from datetime import date
    assert days_left("2026-12-10", date(2026, 12, 8)) == 2 and days_left(None) is None


def test_live_matches_sorted_and_closed_left_out():
    from datetime import date
    from dashboard.insights import live_matches
    cards = pd.DataFrame({"tender_id": ["T1", "T2", "T3", "R4"], "stream": ["tenders"] * 3 + ["results"],
                          "url": ["u"] * 4, "status": ["to open"] * 4, "seen_at": ["x"] * 4,
                          "card_text": ["20-12-2026 IoT kit", "10-12-2026 drone", "01-12-2026 IoT", "IoT"]})
    out = live_matches(cards, ["IoT", "drone"], date(2026, 12, 8))
    assert list(out["tender_id"]) == ["T2", "T1"] and list(out["Days left"]) == [2, 12]


def _results():
    tenders = pd.DataFrame({"tender_id": ["R1", "R2", "R3"], "title": ["IoT trainer", "IoT lab", "Drone kit"],
                            "buyer": ["ITI A", "ITI B", "Univ C"], "state": ["Kerala", "Kerala", "Goa"],
                            "keyword": [None] * 3, "fetched_at": ["2026-12-01", "2026-12-02", "2026-12-03"],
                            "url": ["u1", "u2", "u3"]})
    bids = pd.DataFrame({
        "tender_id": ["R1", "R1", "R1", "R2", "R2", "R3", "R3"],
        "bidder": ["Big Co Pvt Ltd", "Small Traders", "Akademika Lab Solutions", "Big Co Private Limited",
                   "Small Traders", "Akademika Lab Solutions", "Big Co Pvt Ltd"],
        "price": [100.0, 120.0, 110.0, 200.0, 260.0, 50.0, 55.0],
        "rank": [1, 3, 2, 1, 2, 1, 2], "is_winner": [1, 0, 0, 1, 0, 1, 0]})
    return bids, tenders


def test_dealer_candidates_leave_out_us_and_competitors():
    from dashboard.insights import dealer_candidates
    bids, tenders = _results()
    out = dealer_candidates(bids, tenders, ["Big Co Pvt Ltd"], {"small traders": {"phone": "123"}},
                            {"min_bids_in_state": 2, "max_win_rate": 0.34})
    assert list(out["Company"]) == ["Small Traders"] and out["Bids"].iat[0] == 2 and out["Phone"].iat[0] == "123"
    assert dealer_candidates(bids, tenders, [], None, {"min_bids_in_state": 2, "max_win_rate": 0.34})[
        "Company"].tolist() == ["Small Traders"]          # Big Co wins everything: not a candidate


def test_price_check_and_scorecard():
    from dashboard.insights import competitor_watch, price_check, scorecard, word_prices
    bids, tenders = _results()
    p = price_check(bids, tenders).set_index("tender_id")
    assert p.loc["R1", "L1 price"] == 100 and p.loc["R1", "L2 above L1 %"] == 10.0
    assert p.loc["R1", "Our price"] == 110 and p.loc["R1", "We were above L1 %"] == 10.0
    assert p.loc["R2", "Others above L1 % (middle)"] == 30.0
    w = word_prices(p.reset_index(), ["IoT"]).iloc[0]
    assert w["Results"] == 2 and w["Middle L1"] == 150
    card = scorecard(bids, tenders)
    assert card["bids"] == 2 and card["wins"] == 1
    assert card["lost_to"].to_dict("records") == [{"Winner": "Big Co Pvt Ltd", "Times they beat us": 1}]
    summ, latest = competitor_watch(bids, tenders, ["Big Co Pvt Ltd", "Nobody Ltd"])
    s = summ.set_index("Competitor")
    assert s.loc["Big Co Pvt Ltd", "Bids"] == 3 and s.loc["Big Co Pvt Ltd", "Wins"] == 2
    assert s.loc["Nobody Ltd", "Bids"] == 0 and latest["Tender"].iat[0] == "Drone kit"


def test_excel_has_one_sheet_per_table():
    import io
    from dashboard.insights import excel_bytes
    data = excel_bytes({"A": pd.DataFrame({"x": [1]}), "B": pd.DataFrame(), "C": pd.DataFrame({"y": [2]})})
    assert list(pd.read_excel(io.BytesIO(data), sheet_name=None)) == ["A", "C"]


def test_highlight_marks_words_and_escapes():
    from dashboard.collect import highlight
    out = highlight("Supply of IoT kit [x] $5", ["iot"])
    assert ":orange-background[**IoT**]" in out and r"\[x\]" in out and r"\$5" in out


def test_clip_keeps_the_end():
    long = "x" * 5000 + " Indian Army - Barmer, Rajasthan, India"
    assert common.clip(long).endswith("Rajasthan, India") and len(common.clip(long)) < 3700
    assert common.clip("short") == "short"


def test_runner_config_buyer_words_only_when_switched_on(tmp_path):
    import json
    from collector.runfile import write_config
    _board(keywords=["IoT"], buyer_groups={"Education": ["university", "ITI"]}, only_buyer_groups=False)
    assert json.loads(write_config(tmp_path).read_text())["buyer_words"] == []
    _board(keywords=["IoT"], buyer_groups={"Education": ["university", "ITI"]}, only_buyer_groups=True)
    assert json.loads(write_config(tmp_path).read_text())["buyer_words"] == ["university", "ITI"]


def test_run_card_failing_board_is_not_filed(tmp_path, monkeypatch):
    from collector import runfile
    _board(keywords=["microcontroller"], buyer_groups={"Education": ["university"]}, only_buyer_groups=True)
    assert runfile._passes({"text": "Micro Controller spare part South Central Railway", "buyer": "Railway"}) is False
    assert runfile._passes({"text": "Microcontroller trainer kit Anna University", "buyer": "Anna University"})
    rows = runfile._bid_rows({"head": ["COMPANY NAME"], "rows": [{"COMPANY NAME": "M%2Fs Agromach"}]})
    assert rows[1] == ["M/s Agromach"]


def test_run_end_marks_list_covered(tmp_path, monkeypatch):
    import json
    from collector import runfile
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / "T247_run_x_p9.json").write_text(json.dumps({"page": 9, "cards": [], "bidders": {}, "end": True}))
    assert json.loads(runfile.write_config(tmp_path).read_text())["caught_up"] is False
    runfile.process_new(dl)
    assert json.loads(runfile.write_config(tmp_path).read_text())["caught_up"] is True


def test_run_card_place_and_winner_fallbacks():
    from collector import runfile
    assert runfile._place({"place": "Sangareddi, Telangana"}) == "Sangareddi, Telangana"
    assert runfile._place({"place": "National Institute Of Technolo...", "title": "Fibre repair at NIT Meghalaya"}) \
        == "Meghalaya"
    rows = runfile._winner_rows({"winner": "Megatech Solutions", "contract_value": "₹ 74.93 Lakh"})
    assert rows == [["COMPANY NAME", "RATES", "RANK"], ["Megatech Solutions", "₹ 74.93 Lakh", "L1"]]
    assert runfile._winner_rows({"winner": ""}) == []


def test_result_date_from_stage():
    from dashboard.insights import result_date
    assert str(result_date("AOC ( 14-08-2025 )").date()) == "2025-08-14"
    assert str(result_date("Financial (Refer To Docs.)", "2025-07-15").date()) == "2025-07-15"


def test_broad_words_need_a_lab_word_and_auto_leave_outs():
    from common import EMPTY_FILTERS, found_words, left_out_reason
    f = {**EMPTY_FILTERS, "keywords": ["FPGA"], "weak_keywords": ["Communication"], "exclude": ["welding"]}
    assert found_words("Video conferencing headphones and communication headsets", f) == []
    assert found_words("Communication lab trainer kit", f) == ["Communication"]
    assert found_words("FPGA development board", f) == ["FPGA"]
    assert left_out_reason("Submerged arc welding machine", f).startswith("leave-out")
    assert left_out_reason("IC, SMD, FPGA, Artix 7, FCBGA 484 Pins", f) == "spare part / chip number"
    assert left_out_reason("AI training lab at School of Signals, Kandy, Sri Lanka", f) == "outside India"
    assert left_out_reason("FPGA trainer kit, Pune, Maharashtra, India", f) == ""


def test_same_tender_listed_twice_shown_once():
    import pandas as pd
    from datetime import date
    from dashboard.insights import live_matches
    a = "1 | Bid Value: ₹ 1 Lakh | 20-12-2026 | T247 ID- 1 Get Reminders Supply of IoT lab kit - Pune, Maharashtra, India"
    b = a.replace("ID- 1 Get Reminders", "ID- 2 Get Reminders Corrigendum :")
    cards = pd.DataFrame([{"tender_id": "T1", "stream": "tenders", "card_text": a, "url": "u1"},
                          {"tender_id": "T2", "stream": "tenders", "card_text": b, "url": "u2"}])
    out = live_matches(cards, ["IoT"], date(2026, 12, 8))
    assert len(out) == 1 and out["Copies"].iat[0] == 2


def test_safety_check_finds_hidden_useful_tenders():
    import pandas as pd
    from common import EMPTY_FILTERS
    from dashboard.feedback import check
    fb = pd.DataFrame([{"tender_id": "T1", "verdict": "yes", "card_text": "FPGA trainer kit"},
                       {"tender_id": "T2", "verdict": "no", "card_text": "FPGA chip welding"}])
    r = check({**EMPTY_FILTERS, "keywords": ["FPGA"], "exclude": ["trainer"]}, fb)
    assert len(r["lost"]) == 1
    r = check({**EMPTY_FILTERS, "keywords": ["FPGA"], "exclude": ["welding"]}, fb)
    assert len(r["lost"]) == 0 and r["caught"] == 1
