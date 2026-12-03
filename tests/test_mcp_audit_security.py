"""Les liens de livrables emploient la clé de l'instance HTTP qui les a produits."""
from __future__ import annotations

import hmac
import json
import os
from urllib.parse import urlsplit

import pymupdf
import pytest
from starlette.testclient import TestClient

from serveur_mcp import serveur


@pytest.fixture
def dossier_reprise(tmp_path, monkeypatch):
    monkeypatch.setenv("ESTIMATEUR_BASE", str(tmp_path))
    monkeypatch.setenv("ESTIMATEUR_URL_PUBLIQUE", "https://estimation.example")
    dossier = tmp_path / "S-TEST"
    for nom in ("entree", "travail", "sortie"):
        (dossier / nom).mkdir(parents=True)
    with pymupdf.open() as document:
        document.new_page().insert_text((20, 40), "Plan original synthetique")
        document.save(dossier / "entree" / "plan.pdf")
    (dossier / "travail" / "blocs-index.csv").write_text("signature\n", encoding="utf-8")
    (dossier / "sortie" / "S-TEST-LIVRABLES-PNG.zip").write_bytes(b"PK livrable synthetique")
    # Cette régression vise le vrai transport MCP et sa génération de liens;
    # l'extraction et les rendus possèdent leurs propres essais bout en bout.
    monkeypatch.setattr(serveur, "lancer", lambda *args, **kwargs: "")
    monkeypatch.setattr(serveur, "_signatures_a_etiqueter", lambda d: {"inconnues": 0})
    monkeypatch.setattr(serveur, "produire_livrables", lambda *args, **kwargs: {
        "produit": True, "zip": "sortie/S-TEST-LIVRABLES-PNG.zip"})
    return dossier


def _message_rpc(reponse):
    assert reponse.status_code == 200, reponse.text
    if reponse.headers["content-type"].startswith("application/json"):
        return reponse.json()
    messages = [json.loads(ligne[5:].strip()) for ligne in reponse.text.splitlines()
                if ligne.startswith("data:") and ligne[5:].strip()]
    return messages[-1]


def _reprise_http(client, cle):
    entetes = {"Accept": "application/json, text/event-stream"}
    if cle:
        entetes["Authorization"] = "Bearer " + cle
    initialisation = client.post("/mcp", headers=entetes, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "audit-synthetique", "version": "1"}}})
    assert "result" in _message_rpc(initialisation)
    entetes["MCP-Session-Id"] = initialisation.headers["mcp-session-id"]
    entetes["MCP-Protocol-Version"] = "2025-06-18"
    confirme = client.post("/mcp", headers=entetes, json={
        "jsonrpc": "2.0", "method": "notifications/initialized"})
    assert confirme.status_code == 202
    catalogue = _message_rpc(client.post("/mcp", headers=entetes, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}))
    outil = next(o for o in catalogue["result"]["tools"] if o["name"] == "relever_automatique")
    assert "ctx" not in outil["inputSchema"]["properties"], "la clé et le contexte ne sont jamais une entrée client"
    resultat = _message_rpc(client.post("/mcp", headers=entetes, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "relever_automatique", "arguments": {"dossier": "S-TEST", "reprendre": True}}}))["result"]
    assert not resultat.get("isError"), resultat
    return json.loads(next(c["text"] for c in resultat["content"] if c["type"] == "text"))


def _chemin(lien):
    url = urlsplit(lien)
    return url.path + "?" + url.query


@pytest.mark.parametrize("cle_env", [None, "environnement-synthetique-32-caracteres"])
def test_cle_explicite_signe_et_protege_sans_repli_env(dossier_reprise, monkeypatch, cle_env):
    if cle_env is None:
        monkeypatch.delenv("ESTIMATEUR_MCP_CLE", raising=False)
    else:
        monkeypatch.setenv("ESTIMATEUR_MCP_CLE", cle_env)
    cle_instance = "instance-synthetique-32-caracteres"
    app = serveur.application_http("0.0.0.0", cle=cle_instance)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.post("/mcp", json={}).status_code == 401
        livrable = _reprise_http(client, cle_instance)
        reponse = client.get(_chemin(livrable["lien_zip"]))
        assert reponse.status_code == 200
        assert reponse.content == b"PK livrable synthetique"
        relatif = "S-TEST/S-TEST-LIVRABLES-PNG.zip"
        for mauvaise_cle in (b"", (cle_env or "autre").encode()):
            jeton = hmac.new(mauvaise_cle, relatif.encode(), "sha256").hexdigest()[:32]
            assert client.get(f"/livrables/{relatif}?jeton={jeton}").status_code == 403
    assert os.environ.get("ESTIMATEUR_MCP_CLE") == cle_env


def test_deux_instances_ne_partagent_pas_leurs_signatures(dossier_reprise, monkeypatch):
    monkeypatch.setenv("ESTIMATEUR_MCP_CLE", "environnement-distinct-des-instances")
    cle_a, cle_b = "instance-a-synthetique-32-caracteres", "instance-b-synthetique-32-caracteres"
    app_a = serveur.application_http("0.0.0.0", cle=cle_a)
    app_b = serveur.application_http("0.0.0.0", cle=cle_b)
    with TestClient(app_a, base_url="http://127.0.0.1:8765") as client_a, \
            TestClient(app_b, base_url="http://127.0.0.1:8766") as client_b:
        liens_a = _reprise_http(client_a, cle_a)
        liens_b = _reprise_http(client_b, cle_b)
        chemin_a, chemin_b = _chemin(liens_a["lien_zip"]), _chemin(liens_b["lien_zip"])
        assert chemin_a != chemin_b
        assert client_a.get(chemin_a).status_code == 200
        assert client_b.get(chemin_b).status_code == 200
        assert client_a.get(chemin_b).status_code == 403
        assert client_b.get(chemin_a).status_code == 403


@pytest.mark.parametrize("cle_env", [None, "environnement-a-ne-pas-utiliser-ici"])
def test_local_sans_cle_ne_genere_pas_de_signature_vide(dossier_reprise, monkeypatch, cle_env):
    if cle_env is None:
        monkeypatch.delenv("ESTIMATEUR_MCP_CLE", raising=False)
    else:
        monkeypatch.setenv("ESTIMATEUR_MCP_CLE", cle_env)
    app = serveur.application_http("127.0.0.1", cle="")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        livrable = _reprise_http(client, "")
        assert livrable["produit"] is True
        assert "lien_zip" not in livrable
        relatif = "S-TEST/S-TEST-LIVRABLES-PNG.zip"
        jeton = hmac.new(b"", relatif.encode(), "sha256").hexdigest()[:32]
        assert client.get(f"/livrables/{relatif}?jeton={jeton}").status_code == 403
    assert os.environ.get("ESTIMATEUR_MCP_CLE") == cle_env
