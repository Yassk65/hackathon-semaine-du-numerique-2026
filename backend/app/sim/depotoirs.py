"""Dépotoirs sauvages individuels : position, volume et cycle de vie, stockés en tableaux NumPy.

Cycle de vie : DETECTE (existe, personne ne l'a signalé) → SIGNALE (en file de vérification Laabal)
→ VERIFIE (validé pour enlèvement) → EN_EVACUATION (enlevé en partie, il en reste) → RESORBE (enlevé).
Un dépotoir qui disparaît hors Laabal (brûlage, récupération, ruissellement) passe à DISPARU.

Tableaux plutôt qu'un objet par dépotoir : la ville en compte plusieurs milliers et l'arbitrage NSGA-II
relance la simulation des dizaines de fois.
"""

from __future__ import annotations

import numpy as np

DETECTE, SIGNALE, VERIFIE, EN_EVACUATION, RESORBE, DISPARU = range(6)
NOMS_STATUTS = ("detecte", "signale", "verifie", "en_evacuation", "resorbe", "disparu")
ACTIFS = (DETECTE, SIGNALE, VERIFIE, EN_EVACUATION)
VOLUME_RESIDUEL_M3 = 0.05  # en deçà, le dépotoir est considéré comme résorbé


class Depotoirs:
    def __init__(self, capacite: int = 1024) -> None:
        self.n = 0
        self._capacite = capacite
        f = lambda: np.zeros(capacite)
        i = lambda: np.full(capacite, -1, dtype=np.int32)
        self.lon, self.lat, self.volume, self.volume_estime, self.volume_valide, self.fiabilite = f(), f(), f(), f(), f(), f()
        self.volume_enleve = f()
        self.zone, self.groupe = i(), i()
        self.cree, self.signale, self.verifie, self.evacue = i(), i(), i(), i()
        self.statut = np.zeros(capacite, dtype=np.int8)
        self.sensible = np.zeros(capacite, dtype=bool)
        self.camion = np.zeros(capacite, dtype=bool)  # demande un camion (volume estimé au-delà du seuil)

    def _agrandir(self, besoin: int) -> None:
        if self.n + besoin <= self._capacite:
            return
        nouvelle = max(self._capacite * 2, self.n + besoin)
        for nom, v in list(vars(self).items()):
            if isinstance(v, np.ndarray):
                extra = np.full(nouvelle - self._capacite, -1 if v.dtype == np.int32 else 0, dtype=v.dtype)
                setattr(self, nom, np.concatenate([v, extra]))
        self._capacite = nouvelle

    def ajouter(self, lon: np.ndarray, lat: np.ndarray, volume: np.ndarray, zone: np.ndarray | int,
                groupe: np.ndarray | int, jour: int, sensible: np.ndarray) -> np.ndarray:
        k = len(volume)
        self._agrandir(k)
        idx = np.arange(self.n, self.n + k)
        self.lon[idx], self.lat[idx], self.volume[idx] = lon, lat, volume
        self.zone[idx], self.groupe[idx], self.cree[idx] = zone, groupe, jour
        self.statut[idx] = DETECTE
        self.sensible[idx] = sensible
        self.n += k
        return idx

    # ------------------------------------------------------------------ vues
    def vue(self, nom: str) -> np.ndarray:
        return getattr(self, nom)[: self.n]

    def actifs(self) -> np.ndarray:
        return self.vue("statut") < RESORBE

    def priorite(self, jour: int, delai_critique: float, idx: np.ndarray) -> np.ndarray:
        """Priorité des dépotoirs idx : gravité (volume estimé, sinon réel), lieux sensibles, ancienneté au-delà
        du délai critique."""
        estime = self.volume_estime[idx]
        vol = np.where(estime > 0, estime, self.volume[idx])
        verifie = self.verifie[idx]
        attente = np.where(verifie >= 0, jour - verifie, 0)
        retard = np.maximum(attente - delai_critique, 0) / max(delai_critique, 1.0)
        return vol * (1 + 2 * self.sensible[idx]) * (1 + retard)

    def enlever_lot(self, ordre: np.ndarray, capacite_m3: float, jour: int) -> tuple[float, int]:
        """Enlève les dépotoirs dans l'ordre donné jusqu'à épuiser la capacité ; renvoie (m³ pris, résorbés)."""
        if not len(ordre) or capacite_m3 <= 0:
            return 0.0, 0
        cumul = np.cumsum(self.volume[ordre])
        n = int(np.searchsorted(cumul, capacite_m3, side="right"))
        entiers = ordre[:n]
        pris = float(cumul[n - 1]) if n else 0.0
        self.volume_enleve[entiers] += self.volume[entiers]
        self.volume[entiers] = 0.0
        self.statut[entiers] = RESORBE
        self.evacue[entiers] = jour
        resorbes = n
        if n < len(ordre) and capacite_m3 - pris > 1e-9:
            i = int(ordre[n])
            avant = self.statut[i]
            pris += self.enlever(i, capacite_m3 - pris, jour)
            resorbes += int(self.statut[i] == RESORBE and avant != RESORBE)
        return pris, resorbes

    def volume_par_zone(self, n_zones: int) -> np.ndarray:
        a = self.actifs()
        return np.bincount(self.vue("zone")[a], weights=self.vue("volume")[a], minlength=n_zones)

    def enlever(self, i: int, volume_max: float, jour: int) -> float:
        """Enlève jusqu'à volume_max m³ du dépotoir i ; renvoie le volume pris."""
        pris = min(self.volume[i], volume_max)
        self.volume[i] -= pris
        self.volume_enleve[i] += pris
        if self.volume[i] <= VOLUME_RESIDUEL_M3:
            self.volume_enleve[i] += self.volume[i]
            pris += self.volume[i]
            self.volume[i] = 0.0
            self.statut[i] = RESORBE
            self.evacue[i] = jour
        else:
            self.statut[i] = EN_EVACUATION
        return pris


def decaler(lon, lat, distance_m: np.ndarray, angle: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Positions à distance_m (m) de points (lon, lat), selon l'angle (radians)."""
    dlat = distance_m * np.sin(angle) / 111_320.0
    dlon = distance_m * np.cos(angle) / (111_320.0 * np.maximum(np.cos(np.radians(lat)), 0.01))
    return lon + dlon, lat + dlat
