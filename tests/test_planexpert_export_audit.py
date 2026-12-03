"""Fin d'export Plan Expert : horloge et I/O simulées, aucune connexion à la VM."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from serveur_mcp.planexpert_vm import server


@pytest.fixture
def simuler_export(monkeypatch):
    def interdit(*args, **kwargs):
        raise AssertionError("aucune commande externe ne doit partir de cet essai")

    monkeypatch.setattr(server, "sh", interdit)
    monkeypatch.setattr(server, "load_state", lambda: {"projet": "SYNTHETIQUE"})
    monkeypatch.setattr(server, "vm_ps", lambda *args, **kwargs: ("", 0))
    monkeypatch.setattr(server, "vnc", lambda *args, **kwargs: "")
    monkeypatch.setattr(server, "shot_path", lambda tag: f"synthetique-{tag}.png")
    monkeypatch.setattr(server, "_barre_export_visible", lambda path: True)

    def installer(tailles, *, delai_lecture=0):
        etat = {"temps": 0.0, "lectures": 0}

        def dormir(secondes):
            etat["temps"] += secondes

        def fichiers(*args, **kwargs):
            index = etat["lectures"]
            etat["lectures"] += 1
            etat["temps"] += delai_lecture
            taille = tailles[index]
            return [] if taille is None else [{"chemin": "synthetique.pdf", "octets": taille}]

        monkeypatch.setattr(server, "time", SimpleNamespace(
            time=lambda: etat["temps"], monotonic=lambda: etat["temps"], sleep=dormir))
        monkeypatch.setattr(server, "_vm_files", fichiers)
        return etat

    return installer


@pytest.mark.parametrize("tailles", [
    [100],                     # un seul échantillon ne prouve aucune stabilité
    [0, 0, 0],                 # fichier vide
    [100, 200, 300],            # taille encore croissante à l'échéance
    [100, 100, None],           # fichier disparu après sa première répétition
    [100, 100, None, 100, 100],  # la disparition annule les échantillons précédents
])
def test_pdf_inacheve_refuse_a_lecheance(simuler_export, tailles):
    simuler_export(tailles)
    with pytest.raises(RuntimeError, match="PDF"):
        server.op_export_plans_pdf(attente_max=10 * len(tailles) + 1)


@pytest.mark.parametrize("tailles", [[100, 100, 100], [100, None, 100, 100, 100]])
def test_pdf_positif_exige_trois_observations_consecutives(simuler_export, tailles):
    etat = simuler_export(tailles)
    # La dernière observation doit terminer avant l'échéance, pas à l'échéance.
    resultat = server.op_export_plans_pdf(attente_max=10 * len(tailles) + 1)
    assert etat["lectures"] == len(tailles)
    assert resultat["pdf_vm"] == "synthetique.pdf"
    assert resultat["octets"] == 100


def test_pdf_jamais_produit_reste_une_erreur(simuler_export):
    simuler_export([None, None, None])
    with pytest.raises(RuntimeError, match="PDF des plans non produit"):
        server.op_export_plans_pdf(attente_max=31)


def test_pdf_ne_peut_pas_devenir_valide_apres_echeance(simuler_export):
    etat = simuler_export([100, 100, 100])
    with pytest.raises(RuntimeError, match="non stabilisé"):
        server.op_export_plans_pdf(attente_max=25)
    assert etat["temps"] == 25
    assert etat["lectures"] == 2


def test_lecture_terminee_apres_echeance_ne_valide_pas_le_pdf(simuler_export):
    etat = simuler_export([100, 100, 100], delai_lecture=6)
    with pytest.raises(RuntimeError, match="non stabilisé"):
        server.op_export_plans_pdf(attente_max=45)
    assert etat["lectures"] == 3
    assert etat["temps"] == 48


def test_echeance_et_duree_independantes_de_horloge_murale(simuler_export, monkeypatch):
    simuler_export([100, 100, 100])

    def horloge_murale_interdite():
        raise AssertionError("le délai doit dépendre uniquement de l'horloge monotone")

    monkeypatch.setattr(server.time, "time", horloge_murale_interdite)
    resultat = server.op_export_plans_pdf(attente_max=31)
    assert resultat["duree_s"] == 30
    assert resultat["octets"] == 100
