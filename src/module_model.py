"""Model modułu i aproksymacja napięcia jako funkcji prądu.

Wymaganie:
- uproszczona charakterystyka prąd–napięcie oparta na punktach katalogowych
- stabilna aproksymacja dwusegmentowa

Zasada bazowa (łatwa do zmiany w przyszłości):
- degradacja, zabrudzenie i zacienienie wpływają głównie na prądy (mnożą parametry prądowe)
- napięcia katalogowe pozostają niezmienione

W module są funkcje pomocnicze do przygotowania parametrów pod scenariusz i obliczania napięcia.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data_io import Scenariusz


@dataclass(frozen=True)
class ParametryModulu:
    """Parametry modułu w układzie punktów katalogowych."""

    identyfikator_modulu: str
    napiecie_obwodu_otwartego_v: float
    prad_zwarcia_a: float
    napiecie_w_punkcie_maksymalnej_mocy_v: float
    prad_w_punkcie_maksymalnej_mocy_a: float
    wspolczynnik_degradacji: float = 1.0
    wspolczynnik_zabrudzenia: float = 1.0
    wspolczynnik_zacienienia: float = 1.0


def mnoznik_pradu_dla_modulu(
    df_moduly: pd.DataFrame,
    scenariusz: Scenariusz,
) -> np.ndarray:
    """Zwróć wektor mnożników prądu dla modułów w danym scenariuszu.

    Domyślna polityka:
    - mnożnik = poziom_nasłonecznienia × degradacja × zabrudzenie × zacienienie
    - nadpisania zacienienia ze scenariusza zastępują kolumnę wspolczynnik_zacienienia dla wskazanych modułów

    Uwaga: ta funkcja jest celowo wydzielona, aby łatwo zmienić zasadę wpływu współczynników.
    """

    mnoznik = (
        float(scenariusz.mnoznik_poziomu_naslonecznienia)
        * df_moduly["wspolczynnik_degradacji"].to_numpy(dtype=float)
        * df_moduly["wspolczynnik_zabrudzenia"].to_numpy(dtype=float)
        * df_moduly["wspolczynnik_zacienienia"].to_numpy(dtype=float)
    )

    if scenariusz.nadpisania_zacienienia:
        # Zamień zacienienie tylko dla wskazanych modułów
        identyfikatory = df_moduly["identyfikator_modulu"].astype(str).to_numpy()
        mapa = scenariusz.nadpisania_zacienienia
        if mapa:
            nadpis = np.array([mapa.get(mid, np.nan) for mid in identyfikatory], dtype=float)
            maska = ~np.isnan(nadpis)
            if maska.any():
                # Usuń poprzednie zacienienie i wstaw nowe
                bez_zacienienia = (
                    float(scenariusz.mnoznik_poziomu_naslonecznienia)
                    * df_moduly["wspolczynnik_degradacji"].to_numpy(dtype=float)
                    * df_moduly["wspolczynnik_zabrudzenia"].to_numpy(dtype=float)
                )
                mnoznik[maska] = bez_zacienienia[maska] * nadpis[maska]

    return mnoznik


def przygotuj_parametry_pod_scenariusz(
    df_moduly: pd.DataFrame,
    scenariusz: Scenariusz,
) -> dict[str, np.ndarray]:
    """Przygotuj wektory parametrów (w tym prądy po modyfikacji) dla danego scenariusza."""

    voc = df_moduly["napiecie_obwodu_otwartego_v"].to_numpy(dtype=float)
    vmp = df_moduly["napiecie_w_punkcie_maksymalnej_mocy_v"].to_numpy(dtype=float)

    isc0 = df_moduly["prad_zwarcia_a"].to_numpy(dtype=float)
    imp0 = df_moduly["prad_w_punkcie_maksymalnej_mocy_a"].to_numpy(dtype=float)

    mnoznik = mnoznik_pradu_dla_modulu(df_moduly, scenariusz)
    isc = isc0 * mnoznik
    imp = imp0 * mnoznik

    # Ze względów numerycznych: bardzo małe wartości traktujemy jako 0.
    isc = np.where(isc < 1e-12, 0.0, isc)
    imp = np.where(imp < 1e-12, 0.0, imp)

    return {
        "voc": voc,
        "vmp": vmp,
        "isc": isc,
        "imp": imp,
    }


def napiecie_modulu_dla_pradu(
    prad_a: np.ndarray,
    voc_v: np.ndarray,
    vmp_v: np.ndarray,
    isc_a: np.ndarray,
    imp_a: np.ndarray,
) -> np.ndarray:
    """Dwusegmentowa aproksymacja napięcia jako funkcji prądu.

    Wejścia:
    - prad_a: wektor prądów (kształt: (M,))
    - voc_v, vmp_v, isc_a, imp_a: wektory parametrów modułów (kształt: (N,))

    Wyjście:
    - macierz napięć (kształt: (N, M))

    Zasada:
    - od 0 do prądu w punkcie maksymalnej mocy: odcinek łączący (0, voc) i (imp, vmp)
    - od imp do isc: odcinek łączący (imp, vmp) i (isc, 0)

    Zakłada się, że isc_a > imp_a > 0 dla modułów z niezerowym nasłonecznieniem.
    """

    # Broadcast
    i = np.asarray(prad_a, dtype=float)[None, :]  # (1, M)
    voc = np.asarray(voc_v, dtype=float)[:, None]  # (N, 1)
    vmp = np.asarray(vmp_v, dtype=float)[:, None]
    isc = np.asarray(isc_a, dtype=float)[:, None]
    imp = np.asarray(imp_a, dtype=float)[:, None]

    # Bezpieczne dzielenie (gdy imp==0 albo isc==imp, napięcie jest 0 dla wszystkich prądów >0)
    imp_bezpieczne = np.where(imp <= 0, 1.0, imp)
    roznica_bezpieczna = np.where((isc - imp) <= 0, 1.0, (isc - imp))

    k1 = (vmp - voc) / imp_bezpieczne
    k2 = (-vmp) / roznica_bezpieczna

    seg1 = i <= imp

    v = np.where(seg1, voc + k1 * i, vmp + k2 * (i - imp))

    # Dla prądów powyżej isc napięcie powinno być 0.
    v = np.where(i >= isc, 0.0, v)

    # Dla modułów z isc==0 wymuś 0.
    v = np.where(isc <= 0, 0.0, v)

    # Ograniczenie: napięcie nieujemne.
    return np.clip(v, 0.0, None)
