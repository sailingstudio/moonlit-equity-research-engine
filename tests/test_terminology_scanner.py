"""Regression cases for the release terminology scan using temporary files."""
from pathlib import Path
import pytest
from scripts.check_release_tree import scan_tree

@pytest.mark.parametrize("rel,text",[
    ("README.md","The " + "Second" + " Gate " + "is our flagship feature."),
    ("web/src/component.tsx","const label = '" + "Health" + "8" + "';"),
    ("docs/research.txt","An old " + "AL" + "SA" + " analysis."),
])
def test_scanner_rejects_retired_reader_facing_names(tmp_path,rel,text):
    target=tmp_path/rel;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(text)
    errors,_=scan_tree(tmp_path)
    assert any(rel in e for e in errors),errors

def test_scanner_allows_exact_immutable_wire_values_not_general_prose(tmp_path):
    target=tmp_path/"src"/"research_evidence.py";target.parent.mkdir()
    target.write_text('VERSION = "second-gate-evidence-v4"\n')
    errors,_=scan_tree(tmp_path)
    assert not errors,errors
    target.write_text(target.read_text()+'\nTITLE = "'+'Second'+' Gate'+'"\n')
    errors,_=scan_tree(tmp_path)
    assert errors

def test_scanner_rejects_new_retired_named_file(tmp_path):
    target=tmp_path/"web"/"src"/("old-" + "moon" + "ly" + ".ts")
    target.parent.mkdir(parents=True)
    target.write_text("export const x = 1;")
    errors,_=scan_tree(tmp_path)
    assert errors

def test_scanner_does_not_silently_exempt_changed_historical_receipt(tmp_path):
    rel="tests/fixtures/archived-v4-entry.json"
    target=tmp_path/rel;target.parent.mkdir(parents=True)
    target.write_bytes(b"not the original immutable fixture")
    errors,_=scan_tree(tmp_path)
    assert any(rel in error and "immutable" in error for error in errors)

def test_reader_facing_vocabulary_in_ui_source():
    root=Path(__file__).resolve().parents[1]/"web"/"src"
    text="\n".join(p.read_text() for p in root.rglob("*.tsx"))
    for phrase in ("Market evidence","Price & volume","Company & valuation","Evidence Passport","Data Spine",
                   "Entry review","Downside review","Upside review","View detailed market and company information",
                   "Historical price risk","Download Evidence Passport","Moonlit does not estimate missing values."):
        assert phrase in text,phrase


def test_studio_and_research_lab_roles(tmp_path):
    product=tmp_path/"web"/"src"/"brand.ts";product.parent.mkdir(parents=True)
    product.write_text("Sailing Studio: Data Spine and Evidence Passport")
    report=tmp_path/"research"/"report.md";report.parent.mkdir()
    report.write_text("Research by Sailing Studio Lab")
    errors,_=scan_tree(tmp_path)
    assert not errors,errors
    product.write_text("Software by Sailing Studio Lab")
    errors,_=scan_tree(tmp_path)
    assert any("research lab used as software attribution" in e for e in errors)


def test_research_origin_is_allowed_only_in_approved_provenance_docs(tmp_path):
    origin = "Sailing " + "Capital"
    (tmp_path / "NOTICE").write_text("Research origin: " + origin)
    (tmp_path / "README.md").write_text("Research origin: " + origin)
    errors, _ = scan_tree(tmp_path)
    assert not errors
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "product.ts").write_text("Software by " + origin)
    errors, _ = scan_tree(tmp_path)
    assert any("web/product.ts" in e and origin in e for e in errors)
