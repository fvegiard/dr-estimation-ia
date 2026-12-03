"""Vérifie les points d'entrée du catalogue sans base ni service externe."""
import csv
import runpy
import shutil
import sqlite3
import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.mark.parametrize("script", ["build_db.py", "validate_quotes.py", "sync_cloud.py", "parity_cases.py"])
def test_script_importable_hors_depot(script, tmp_path):
    resultat = subprocess.run(
        [sys.executable, "-I", "-B", "-c",
         "import runpy, sys; runpy.run_path(sys.argv[1], run_name='verification_import')", str(SCRIPTS / script)],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    assert resultat.returncode == 0, resultat.stderr


def test_validation_aucune_soumission_ne_divise_pas_par_zero(monkeypatch, capsys):
    module = runpy.run_path(str(SCRIPTS / "validate_quotes.py"))
    fonction = module["main"]
    # Corpus synthétique vide : aucune lecture du catalogue de production.
    monkeypatch.setitem(fonction.__globals__, "load_units", lambda: None)
    monkeypatch.setitem(fonction.__globals__, "rows", lambda _nom: [])
    assert fonction() == []
    sortie = capsys.readouterr().out
    assert "0" in sortie and "aucune" in sortie.lower()
    assert "100.0%" not in sortie


def corpus_synthetique(raw, *, doublon=False):
    raw.mkdir()
    for nom in ("units", "unit_conversions"):
        shutil.copyfile(Path(__file__).parent / "fixtures" / f"{nom}.csv", raw / f"{nom}.csv")
    for nom in ("categories", "quotes", "quote_products", "quote_assemblies", "assemblies",
                "assembly_components", "labor_rates"):
        (raw / f"{nom}.csv").write_text("colonne_vide\n", encoding="utf-8")
    produit = {"PRO_ID": "SYNTH-1", "DESC": "Article synthétique", "COUBRUTUNI": "10", "COUESC": "0",
               "COUUM": "U", "TEMPUNI": "0.5", "TEMPUM": "U", "CLEMANU": "", "CODECAT": "",
               "CODEFOUR": "SYNTH", "DATECOUT": "", "PREFERED_ORIG": "0"}
    with (raw / "products.csv").open("w", newline="", encoding="utf-8") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=list(produit))
        writer.writeheader()
        writer.writerow(produit)
        if doublon:
            writer.writerow(produit)


def preparer_construction(monkeypatch, tmp_path, *, doublon=False):
    from dre_estimation.raw import load_units, rows

    raw = tmp_path / "raw"
    corpus_synthetique(raw, doublon=doublon)
    fonction = runpy.run_path(str(SCRIPTS / "build_db.py"))["main"]
    db = tmp_path / "dre.sqlite"
    monkeypatch.setitem(fonction.__globals__, "DB", db)
    monkeypatch.setitem(fonction.__globals__, "load_units", partial(load_units, raw))
    monkeypatch.setitem(fonction.__globals__, "rows", partial(rows, raw=raw))
    return fonction, db


def test_reconstruction_echouee_conserve_base_existante(monkeypatch, tmp_path):
    fonction, db = preparer_construction(monkeypatch, tmp_path, doublon=True)
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE temoin(valeur TEXT)")
        con.execute("INSERT INTO temoin VALUES ('version existante')")
    avant = db.read_bytes()
    with pytest.raises(sqlite3.IntegrityError):
        fonction()
    assert db.read_bytes() == avant
    assert not list(tmp_path.glob(".dre-build-*"))


def test_reconstruction_complete_utilisable_par_moteur(monkeypatch, tmp_path):
    from dre_estimation.store import Store

    fonction, db = preparer_construction(monkeypatch, tmp_path)
    fonction()
    catalogue = Store(db)
    try:
        resultat = catalogue.estimate([{"code": "SYNTH-1", "qty": 3}], labor_rate=50)
        assert resultat["totals"]["material_cost"] == 30
        assert resultat["totals"]["labor_hours"] == 1.5
        assert resultat["totals"]["cost_total"] == 105
        assert resultat["warnings"] == []
    finally:
        catalogue.con.close()
    assert not list(tmp_path.glob(".dre-build-*"))
