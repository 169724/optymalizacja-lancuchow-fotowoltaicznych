"""Silnik obliczeniowy: moc łańcucha i agregacja po scenariuszach.

Kluczowa funkcja:
- maksymalna moc łańcucha modułów połączonych szeregowo (skan prądu w siatce)

Wydajność:
- obliczenia wektorowe w numpy
- brak pętli po punktach prądu

Uwaga: pętle po łańcuchach / scenariuszach pozostają (to naturalna granularność zadania).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .data_io import Scenariusz, waliduj_podzial, wczytaj_scenariusze_json
from .module_model import przygotuj_parametry_pod_scenariusz, napiecie_modulu_dla_pradu


@dataclass(frozen=True)
class WynikLancucha:
    """Wynik maksymalnej mocy łańcucha."""

    moc_maksymalna: float
    prad_w_maksimum: float
    napiecie_w_maksimum: float


def maksymalna_moc_lancucha(
    df_lancuch: pd.DataFrame,
    scenariusz: Scenariusz,
    liczba_punktow_pradu: int = 2000,
) -> WynikLancucha:
    """Oblicz maksymalną moc łańcucha w danym scenariuszu.

    Algorytm:
    - wyznacz prąd zwarcia łańcucha jako minimum prądów zwarcia modułów (po modyfikacjach)
    - skanuj prąd od 0 do tego minimum w równej siatce
    - dla każdego prądu policz napięcie każdego modułu: napięcie(prąd)
    - zsumuj napięcia (połączenie szeregowe)
    - moc = prąd × napięcie_łańcucha

    Zwraca maksymalną moc oraz prąd i napięcie w maksimum.
    """

    if liczba_punktow_pradu < 10:
        raise ValueError("liczba_punktow_pradu powinna być co najmniej 10")

    p = przygotuj_parametry_pod_scenariusz(df_lancuch, scenariusz)
    voc = p["voc"]
    vmp = p["vmp"]
    isc = p["isc"]
    imp = p["imp"]

    max_prad = float(np.min(isc)) if len(isc) else 0.0
    if max_prad <= 0:
        return WynikLancucha(moc_maksymalna=0.0, prad_w_maksimum=0.0, napiecie_w_maksimum=0.0)

    prady = np.linspace(0.0, max_prad, liczba_punktow_pradu)

    v_mod = napiecie_modulu_dla_pradu(
        prady,
        voc_v=voc,
        vmp_v=vmp,
        isc_a=isc,
        imp_a=imp,
    )

    v_lancucha = v_mod.sum(axis=0)  # (M,)
    moce = prady * v_lancucha

    idx = int(np.argmax(moce))
    return WynikLancucha(
        moc_maksymalna=float(moce[idx]),
        prad_w_maksimum=float(prady[idx]),
        napiecie_w_maksimum=float(v_lancucha[idx]),
    )


def _agreguj(wartosci: list[float], agregacja: str) -> float:
    if agregacja == "srednia":
        return float(np.mean(wartosci)) if wartosci else 0.0
    if agregacja == "suma":
        return float(np.sum(wartosci)) if wartosci else 0.0
    raise ValueError("agregacja musi być jedną z wartości: 'srednia', 'suma'")


def ocen_podzial(
    moduly: pd.DataFrame,
    podzial: list[list[str]],
    scenariusze: list[Scenariusz] | None = None,
    liczba_punktow_pradu: int = 2000,
    agregacja: str = "srednia",
) -> dict:
    """Policz metryki dla wskazanego podziału.

    Metryki:
    - moc_calkowita: suma maksymalnych mocy łańcuchów, zagregowana po scenariuszach
    - srednia_moc_lancucha
    - odchylenie_mocy_lancuchow

    Dodatkowo zwraca listę mocy łańcuchów (zagregowanych po scenariuszach) jako "moc_lancuchow".
    """

    if scenariusze is None:
        scenariusze = [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]

    liczba_lancuchow = len(podzial)
    if liczba_lancuchow <= 0:
        raise ValueError("Podział musi mieć co najmniej jeden łańcuch.")

    dlugosc_lancucha = len(podzial[0]) if podzial else 0
    waliduj_podzial(moduly, podzial, liczba_lancuchow=liczba_lancuchow, dlugosc_lancucha=dlugosc_lancucha)

    # Indeks dla szybkiego filtrowania
    indeks = moduly.set_index("identyfikator_modulu", drop=False)

    moc_lancuchow_agregowana: list[float] = []
    moc_lancuchow_szczegoly: list[dict] = []

    for i, lancuch in enumerate(podzial):
        df_l = indeks.loc[lancuch].reset_index(drop=True)

        moce_po_scenariuszach: list[float] = []
        punkty: list[dict] = []

        for s in scenariusze:
            wynik = maksymalna_moc_lancucha(df_l, s, liczba_punktow_pradu=liczba_punktow_pradu)
            moce_po_scenariuszach.append(wynik.moc_maksymalna)
            punkty.append(
                {
                    "scenariusz": s.nazwa,
                    "moc_maksymalna": wynik.moc_maksymalna,
                    "prad_w_maksimum": wynik.prad_w_maksimum,
                    "napiecie_w_maksimum": wynik.napiecie_w_maksimum,
                }
            )

        moc_ag = _agreguj(moce_po_scenariuszach, agregacja)
        moc_lancuchow_agregowana.append(moc_ag)
        moc_lancuchow_szczegoly.append({"indeks_lancucha": i, "punkty": punkty, "moc_agregowana": moc_ag})

    moc_calkowita = float(np.sum(moc_lancuchow_agregowana))
    srednia_moc_lancucha = float(np.mean(moc_lancuchow_agregowana))
    odchylenie_mocy_lancuchow = float(np.std(moc_lancuchow_agregowana, ddof=0))

    return {
        "moc_calkowita": moc_calkowita,
        "srednia_moc_lancucha": srednia_moc_lancucha,
        "odchylenie_mocy_lancuchow": odchylenie_mocy_lancuchow,
        "moc_lancuchow": moc_lancuchow_agregowana,
        "moc_lancuchow_szczegoly": moc_lancuchow_szczegoly,
        "liczba_scenariuszy": len(scenariusze),
    }


def przygotuj_scenariusze_z_pliku(sciezka: str | None) -> list[Scenariusz]:
    """Wygodny pomocnik dla kodu, który pracuje na ścieżce."""

    if sciezka is None:
        return [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]
    return wczytaj_scenariusze_json(Path(sciezka))
