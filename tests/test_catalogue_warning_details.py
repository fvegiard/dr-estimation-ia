"""Export MCP d'un catalogue SQLite synthétique : tous les avertissements restent visibles."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest
from mcp import Client
from openpyxl import load_workbook

from dre_estimation import server, xlsx
from dre_estimation.store import Store


@pytest.fixture
def catalogue_synthetique(tmp_path, monkeypatch):
    base = tmp_path / "catalogue.sqlite"
    with sqlite3.connect(base) as con:
        con.executescript("""
            CREATE TABLE unit_ratios (unit_from TEXT, unit_to TEXT, ratio REAL);
            CREATE TABLE products (
                code TEXT PRIMARY KEY, description TEXT, price REAL, price_unit TEXT,
                labor_hours REAL, labor_unit TEXT, supplier TEXT, mfr_no TEXT,
                price_date TEXT, labor_source TEXT
            );
            CREATE TABLE assemblies (code TEXT PRIMARY KEY);
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        """)
        con.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            ("ABSENT", "Prix et heures absents", 0, "U", 0, "U", "Test", "", "", "catalog"),
            ("PRODUIT-A", "Article A", 10, "U", 0.5, "U", "Test", "FAB-DOUBLE", "2026-12-03", "catalog"),
            ("PRODUIT-B", "Article B", 20, "U", 1, "U", "Test", "FAB-DOUBLE", "2026-12-03", "catalog"),
            ("HEURES-EST", "Heures estimees", 15, "U", 0.25, "U", "Test", "", "2026-12-03", "past quotes"),
        ])
        con.execute("INSERT INTO meta VALUES ('prices_as_of', '2026-12-03')")
    magasin = Store(base)
    monkeypatch.setattr(server, "_store", magasin)
    monkeypatch.setattr(xlsx, "OUT", tmp_path / "exports")
    yield magasin
    magasin.con.close()


def _exporter(lignes):
    async def appel():
        async with Client(server.mcp) as client:
            resultat = await client.call_tool("export_estimate_xlsx", {"title": "Essai synthetique", "lines": lignes})
            assert not resultat.is_error, resultat
            return json.loads(resultat.content[0].text)

    return asyncio.run(appel())


def test_export_mcp_expose_tous_les_details_et_conserve_le_compteur(catalogue_synthetique):
    lignes = [
        {"code": "ABSENT", "qty": 1},
        {"code": "PRODUIT-A", "qty": 0},
        {"code": "PRODUIT-A", "qty": 1, "unit": "INCOMPATIBLE"},
        {"code": "FAB-DOUBLE", "qty": 1},
        {"code": "HEURES-EST", "qty": 1},
        {"code": "INCONNU", "qty": 1},
        {"code": "PRODUIT-A", "qty": "abc"},
    ]
    attendu = catalogue_synthetique.estimate(lignes)
    resultat = _exporter(lignes)
    assert resultat["warning_details"] == attendu["warnings"]
    assert isinstance(resultat["warnings"], int)
    assert resultat["warnings"] == len(resultat["warning_details"])
    assert resultat["unpriced_lines"] == [
        w for w in attendu["warnings"] if w.startswith(("line 6:", "line 7:"))]
    texte = "\n".join(resultat["warning_details"])
    for motif in ("NO PRICE", "NO LABOR TIME", "QTY 0", "no conversion from", "mfr no.",
                  "labor estimated", "unknown code", "invalid line"):
        assert motif in texte
    assert resultat["totals"] == attendu["totals"]
    assert Path(resultat["file"]).is_file()
    classeur = load_workbook(resultat["file"], read_only=True)
    try:
        avertissements = [r[0] for r in list(classeur["Avertissements"].values)[1:]]
        assert avertissements == resultat["warning_details"]
    finally:
        classeur.close()


def test_export_sans_avertissement_garde_les_listes_vides(catalogue_synthetique):
    resultat = _exporter([{"code": "PRODUIT-A", "qty": 1}])
    assert resultat["warnings"] == 0
    assert resultat["warning_details"] == []
    assert resultat["unpriced_lines"] == []
