"""Demande répartie selon le bâti Google Open Buildings (instantané d'essai minuscule)."""

import csv

import numpy as np
import pytest
from shapely.geometry import box, mapping

from app import config
from app.params.loader import charger
from app.plan import demande as dm

BBOX = (-1.53, 12.36, -1.51, 12.38)


@pytest.fixture
def params():
    return charger()


@pytest.fixture
def zones():
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": mapping(box(*BBOX)), "properties": {"nom": "Essai", "origine": "synthetique"}}]}


def _batiments(n=400, graine=1):
    rng = np.random.default_rng(graine)
    lon = rng.uniform(BBOX[0] + 0.001, BBOX[2] - 0.001, n)
    lat = rng.uniform(BBOX[1] + 0.001, BBOX[3] - 0.001, n)
    aire = rng.uniform(5, 2000, n)
    conf = rng.uniform(0.5, 1.0, n)
    return lon, lat, aire, conf


def _ecrire_csv(dossier, lon, lat, aire, conf):
    with (dossier / "open_buildings_2026-01-01.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lat", "lon", "aire_m2", "confiance", "plus_code"])
        for row in zip(lat, lon, aire, conf):
            w.writerow([*row, ""])


@pytest.fixture
def instantane(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SNAPSHOTS_DIR", tmp_path)
    dm._lire_open_buildings.cache_clear()
    dm._mailles_open_buildings.cache_clear()
    lon, lat, aire, conf = _batiments()
    _ecrire_csv(tmp_path, lon, lat, aire, conf)
    yield tmp_path, (lon, lat, aire, conf)
    dm._lire_open_buildings.cache_clear()
    dm._mailles_open_buildings.cache_clear()


def test_methode_et_conservation(params, zones, instantane):
    dem = dm.estimer(params, None, box(*BBOX), zones)
    assert dem.methode == "open_buildings"
    assert dem.population.sum() == pytest.approx(params.population.total)
    _, (lon, lat, aire, conf) = instantane
    gardes = (conf >= params.demande.confiance_min) & (aire >= params.demande.aire_min_m2)
    assert dem.nb_batiments.sum() == gardes.sum()
    assert dem.surface_batie_m2.sum() == pytest.approx(aire[gardes].sum(), rel=1e-4)
    r = dem.resume()
    assert r["batiments"] == gardes.sum() and r["source_bati"]["jeu"] == "Google Open Buildings v3"


def test_poids_plafonne(params, zones, instantane):
    """Un très grand bâtiment (marché, entrepôt) ne pèse pas plus que le plafond."""
    dossier, _ = instantane
    _ecrire_csv(dossier, [-1.525, -1.515], [12.365, 12.375], [5000.0, 100.0], [0.9, 0.9])
    dm._lire_open_buildings.cache_clear()
    dm._mailles_open_buildings.cache_clear()
    dem = dm.estimer(params, None, box(*BBOX), zones)
    grand, petit = dem.population.max(), dem.population[dem.population > 0].min()
    assert grand / petit == pytest.approx(params.demande.aire_max_m2 / 100.0)


def test_npz_prefere_et_equivalent(params, zones, instantane):
    dossier, (lon, lat, aire, conf) = instantane
    via_csv = dm.estimer(params, None, box(*BBOX), zones)
    np.savez_compressed(dossier / "open_buildings_2026-01-01.npz", lon=lon, lat=lat,
                        aire_m2=aire.astype(np.float32), confiance=conf.astype(np.float32))
    assert dm.instantane_open_buildings().suffix == ".npz"
    via_npz = dm.estimer(params, None, box(*BBOX), zones)
    assert np.allclose(np.sort(via_csv.population), np.sort(via_npz.population), rtol=1e-3)


def test_cache_relecture(params, zones, instantane):
    dm.estimer(params, None, box(*BBOX), zones)
    avant = dm._mailles_open_buildings.cache_info().hits
    dm.estimer(params, None, box(*BBOX), zones)
    assert dm._mailles_open_buildings.cache_info().hits == avant + 1


def test_desactivable(params, zones, instantane, monkeypatch):
    """Sans bâti (paramètre coupé), on retombe sur le proxy de voirie : il faut alors un réseau."""
    p = params.model_copy(update={"demande": params.demande.model_copy(update={"open_buildings": False})})
    with pytest.raises(AttributeError):
        dm.estimer(p, None, box(*BBOX), zones)  # le proxy lit le réseau (None ici)
