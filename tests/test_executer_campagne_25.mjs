import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtemp, mkdir, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, resolve } from 'node:path';
import { cheminPython, contenuReponse, preuveReussie, selectionner } from '../outils/executer_campagne_25.mjs';

function preuve(produit) {
  return {
    reponse: { content: [{ type: 'text', text: JSON.stringify({ produit }) }], isError: false },
    fermeture: { code: 0, signal: null },
  };
}

test('une fermeture réussie ne valide jamais un relevé non produit', () => {
  assert.equal(preuveReussie(preuve(false)), false);
  assert.equal(preuveReussie(preuve(true)), true);
  assert.equal(preuveReussie(preuve('true')), false);
});

test('les erreurs du processus et de l’outil bloquent le succès', () => {
  assert.equal(preuveReussie({ ...preuve(true), erreur: 'délai dépassé' }), false);
  assert.equal(preuveReussie({ ...preuve(true), erreur_outil: true }), false);
  assert.equal(preuveReussie({ ...preuve(true), fermeture: { code: 1 } }), false);
  assert.equal(preuveReussie({ ...preuve(true), fermeture: { code: 0, signal: 'SIGTERM' } }), false);
  const erreur = preuve(true);
  erreur.reponse.isError = true;
  assert.equal(preuveReussie(erreur), false);
});

test('les réponses structurées sont reconnues et les JSON invalides signalés', () => {
  assert.equal(preuveReussie({
    reponse: { structuredContent: { produit: true } }, fermeture: { code: 0 },
  }), true);
  assert.equal(contenuReponse(undefined), null);
  assert.throws(() => contenuReponse({ content: [{ type: 'text', text: '{ invalide' }] }), SyntaxError);
});

test('sélection complète ou courte sans doublons; identifiant inconnu refusé', () => {
  const cas = [{ id: 'P01-BOURASSA-E-002' }, { id: 'P02-BOURASSA-E-101' }];
  assert.deepEqual(selectionner(cas, []), cas);
  assert.deepEqual(selectionner(cas, ['P01']), [cas[0]]);
  assert.deepEqual(selectionner(cas, [cas[1].id, 'P02']), [cas[1]]);
  assert.throws(() => selectionner(cas, ['P99']), /Sélection inconnue/);
});

async function depotTemporaire(t) {
  const depot = await mkdtemp(resolve(tmpdir(), 'campagne python '));
  t.after(() => rm(depot, { recursive: true, force: true }));
  return depot;
}

async function creerPython(depot, relatif, mode = 0o755) {
  const chemin = resolve(depot, relatif);
  await mkdir(dirname(chemin), { recursive: true });
  await writeFile(chemin, 'interpreteur de test', { mode });
  return chemin;
}

test('le venv utilisable est choisi selon la plateforme, même dans un chemin avec espaces', async t => {
  const depot = await depotTemporaire(t);
  const posix = await creerPython(depot, '.venv/bin/python');
  const windows = await creerPython(depot, '.venv/Scripts/python.exe');
  assert.equal(cheminPython('linux', {}, depot), posix);
  assert.equal(cheminPython('darwin', {}, depot), posix);
  assert.equal(cheminPython('win32', {}, depot), windows);
});

test('ESTIMATEUR_PYTHON prime sur le venv, sans remplacer un choix explicite absent', async t => {
  const depot = await depotTemporaire(t);
  await creerPython(depot, '.venv/bin/python');
  for (const explicite of ['python-sur-PATH', resolve(depot, 'autre python absent')]) {
    assert.equal(cheminPython('linux', { ESTIMATEUR_PYTHON: explicite }, depot), explicite);
  }
});

test('sans venv, Python est cherché dans PATH selon la plateforme', async t => {
  const depot = await depotTemporaire(t);
  assert.equal(cheminPython('linux', {}, depot), 'python3');
  assert.equal(cheminPython('darwin', { ESTIMATEUR_PYTHON: '' }, depot), 'python3');
  assert.equal(cheminPython('win32', {}, depot), 'python');
});

test('un répertoire nommé python ne peut pas servir d’interpréteur', async t => {
  const depot = await depotTemporaire(t);
  await mkdir(resolve(depot, '.venv/bin/python'), { recursive: true });
  assert.equal(cheminPython('linux', {}, depot), 'python3');
});

test('un venv POSIX non exécutable laisse utiliser Python dans PATH', {
  skip: process.platform === 'win32' ? 'les permissions POSIX ne sont pas disponibles sur Windows' : false,
}, async t => {
  const depot = await depotTemporaire(t);
  await creerPython(depot, '.venv/bin/python', 0o644);
  assert.equal(cheminPython('linux', {}, depot), 'python3');
});
