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
