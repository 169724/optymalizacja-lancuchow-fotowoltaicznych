"""Metody tworzenia łańcuchów i optymalizacja.

Wymagane metody:
- łączenie losowe (punkt odniesienia)
- łączenie podobnych modułów (sortowanie po prądzie w punkcie maksymalnej mocy z uwzględnieniem mnożników bazowych)
- optymalizacja metodą symulowanego wyżarzania (zamiany modułów między łańcuchami)

Metryki każdej metody zawierają:
- moc całkowitą (cel optymalizacji)
- średnią moc łańcucha
- odchylenie mocy między łańcuchami
- czas obliczeń

Dodatkowo metryki zawierają "szczegoly" do raportowania i wykresów.
"""

from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd

from .data_io import Scenariusz, waliduj_podzial
from .string_simulation import ocen_podzial


def _podziel_na_kawalki(lista: list[str], dlugosc: int) -> list[list[str]]:
    return [lista[i : i + dlugosc] for i in range(0, len(lista), dlugosc)]


def _metryki(
    metoda: str,
    podzial: list[list[str]],
    wynik: dict,
    czas_s: float,
) -> dict:
    return {
        "metoda": metoda,
        "moc_calkowita": float(wynik["moc_calkowita"]),
        "srednia_moc_lancucha": float(wynik["srednia_moc_lancucha"]),
        "odchylenie_mocy_lancuchow": float(wynik["odchylenie_mocy_lancuchow"]),
        "czas_s": float(czas_s),
        "szczegoly": {
            "podzial": podzial,
            "moc_lancuchow": wynik["moc_lancuchow"],
            "liczba_scenariuszy": wynik.get("liczba_scenariuszy", 1),
        },
    }


def laczenie_losowe(
    moduly: pd.DataFrame,
    scenariusze: list[Scenariusz] | None,
    liczba_lancuchow: int,
    dlugosc_lancucha: int,
    liczba_punktow_pradu: int,
    agregacja: str,
    ziarno: int,
) -> tuple[list[list[str]], dict]:
    """Losowy podział modułów na łańcuchy."""

    start = time.perf_counter()

    rng = np.random.default_rng(ziarno)
    identyfikatory = moduly["identyfikator_modulu"].astype(str).tolist()
    rng.shuffle(identyfikatory)

    podzial = _podziel_na_kawalki(identyfikatory, dlugosc_lancucha)
    waliduj_podzial(moduly, podzial, liczba_lancuchow=liczba_lancuchow, dlugosc_lancucha=dlugosc_lancucha)

    wynik = ocen_podzial(
        moduly,
        podzial,
        scenariusze=scenariusze,
        liczba_punktow_pradu=liczba_punktow_pradu,
        agregacja=agregacja,
    )

    czas_s = time.perf_counter() - start
    return podzial, _metryki("laczenie_losowe", podzial, wynik, czas_s)


def laczenie_podobnych(
    moduly: pd.DataFrame,
    scenariusze: list[Scenariusz] | None,
    liczba_lancuchow: int,
    dlugosc_lancucha: int,
    liczba_punktow_pradu: int,
    agregacja: str,
) -> tuple[list[list[str]], dict]:
    """Tworzenie łańcuchów z modułów podobnych.

    Implementacja:
    - sortowanie modułów po prądzie w punkcie maksymalnej mocy z uwzględnieniem mnożników bazowych
      (degradacja, zabrudzenie, zacienienie; bez mnożnika nasłonecznienia)
    - budowa łańcuchów z sąsiednich elementów po sortowaniu
    """

    start = time.perf_counter()

    df = moduly.copy()

    # Mnożniki bazowe bez globalnego nasłonecznienia
    mnoznik_bazowy = (
        df["wspolczynnik_degradacji"].to_numpy(dtype=float)
        * df["wspolczynnik_zabrudzenia"].to_numpy(dtype=float)
        * df["wspolczynnik_zacienienia"].to_numpy(dtype=float)
    )

    imp_efektywny = df["prad_w_punkcie_maksymalnej_mocy_a"].to_numpy(dtype=float) * mnoznik_bazowy
    df["imp_efektywny"] = imp_efektywny

    df = df.sort_values("imp_efektywny", ascending=True)

    identyfikatory = df["identyfikator_modulu"].astype(str).tolist()
    podzial = _podziel_na_kawalki(identyfikatory, dlugosc_lancucha)

    waliduj_podzial(moduly, podzial, liczba_lancuchow=liczba_lancuchow, dlugosc_lancucha=dlugosc_lancucha)

    wynik = ocen_podzial(
        moduly,
        podzial,
        scenariusze=scenariusze,
        liczba_punktow_pradu=liczba_punktow_pradu,
        agregacja=agregacja,
    )

    czas_s = time.perf_counter() - start
    return podzial, _metryki("laczenie_podobnych", podzial, wynik, czas_s)


def _temperatura_liniowa(t0: float, t1: float, krok: int, kroki: int) -> float:
    if kroki <= 1:
        return t1
    alfa = krok / (kroki - 1)
    return (1 - alfa) * t0 + alfa * t1


def _lokalne_ulepszanie_zachlanne(
    moduly: pd.DataFrame,
    podzial: list[list[str]],
    scenariusze: list[Scenariusz] | None,
    liczba_punktow_pradu: int,
    agregacja: str,
    rng: np.random.Generator,
    proby: int = 600,
) -> tuple[list[list[str]], dict]:
    """Proste zachłanne ulepszanie przez próby zamian."""

    najlepszy_podzial = [list(x) for x in podzial]
    najlepszy_wynik = ocen_podzial(moduly, najlepszy_podzial, scenariusze, liczba_punktow_pradu, agregacja)
    najlepsza_moc = float(najlepszy_wynik["moc_calkowita"])

    liczba_lancuchow = len(najlepszy_podzial)
    dlugosc = len(najlepszy_podzial[0])

    for _ in range(proby):
        a, b = rng.integers(0, liczba_lancuchow, size=2)
        if a == b:
            continue
        ia = int(rng.integers(0, dlugosc))
        ib = int(rng.integers(0, dlugosc))

        kandydat = [list(x) for x in najlepszy_podzial]
        kandydat[a][ia], kandydat[b][ib] = kandydat[b][ib], kandydat[a][ia]

        wynik = ocen_podzial(moduly, kandydat, scenariusze, liczba_punktow_pradu, agregacja)
        moc = float(wynik["moc_calkowita"])
        if moc > najlepsza_moc:
            najlepsza_moc = moc
            najlepszy_podzial = kandydat
            najlepszy_wynik = wynik

    return najlepszy_podzial, najlepszy_wynik


def optymalizacja_symulowanym_wyzarzaniem(
    moduly: pd.DataFrame,
    scenariusze: list[Scenariusz] | None,
    liczba_lancuchow: int,
    dlugosc_lancucha: int,
    liczba_punktow_pradu: int,
    agregacja: str,
    iteracje: int,
    brak_poprawy: int,
    temperatura_start: float,
    temperatura_koniec: float,
    lokalne_ulepszanie: bool,
    ziarno: int,
    podzial_startowy: list[list[str]] | None = None,
) -> tuple[list[list[str]], dict]:
    """Optymalizacja metodą symulowanego wyżarzania.

    Rozwiązanie: podział modułów na łańcuchy.
    Ruch sąsiedztwa: zamiana dwóch modułów między dwoma łańcuchami.

    Akceptacja:
    - poprawa zawsze akceptowana
    - pogorszenie akceptowane z prawdopodobieństwem exp(delta / temperatura)
      gdzie delta = nowy - stary (ujemny dla pogorszenia)

    Zatrzymanie:
    - po liczbie iteracji
    - lub po `brak_poprawy` iteracjach bez poprawy najlepszego wyniku
    """

    start = time.perf_counter()

    if iteracje <= 0:
        raise ValueError("iteracje muszą być dodatnie")
    if brak_poprawy <= 0:
        raise ValueError("brak_poprawy musi być dodatnie")

    rng = np.random.default_rng(ziarno)

    if podzial_startowy is None:
        # Start od losowego
        identyfikatory = moduly["identyfikator_modulu"].astype(str).tolist()
        rng.shuffle(identyfikatory)
        podzial = _podziel_na_kawalki(identyfikatory, dlugosc_lancucha)
    else:
        podzial = [list(x) for x in podzial_startowy]

    waliduj_podzial(moduly, podzial, liczba_lancuchow=liczba_lancuchow, dlugosc_lancucha=dlugosc_lancucha)

    wynik = ocen_podzial(moduly, podzial, scenariusze, liczba_punktow_pradu, agregacja)
    moc = float(wynik["moc_calkowita"])

    najlepszy_podzial = [list(x) for x in podzial]
    najlepszy_wynik = wynik
    najlepsza_moc = moc

    bez_poprawy = 0
    iteracje_wykonane = 0

    for krok in range(iteracje):
        iteracje_wykonane = krok + 1
        temp = _temperatura_liniowa(temperatura_start, temperatura_koniec, krok, iteracje)
        temp = max(float(temp), 1e-12)

        # Wylosuj dwie różne grupy i indeksy w łańcuchach
        a, b = rng.integers(0, liczba_lancuchow, size=2)
        if a == b:
            continue
        ia = int(rng.integers(0, dlugosc_lancucha))
        ib = int(rng.integers(0, dlugosc_lancucha))

        kandydat = [list(x) for x in podzial]
        kandydat[a][ia], kandydat[b][ib] = kandydat[b][ib], kandydat[a][ia]

        # Ocena
        wynik_k = ocen_podzial(moduly, kandydat, scenariusze, liczba_punktow_pradu, agregacja)
        moc_k = float(wynik_k["moc_calkowita"])

        delta = moc_k - moc
        if delta >= 0:
            zaakceptuj = True
        else:
            prawd = math.exp(delta / temp)
            zaakceptuj = float(rng.random()) < prawd

        if zaakceptuj:
            podzial = kandydat
            wynik = wynik_k
            moc = moc_k

        if moc > najlepsza_moc:
            najlepsza_moc = moc
            najlepszy_podzial = [list(x) for x in podzial]
            najlepszy_wynik = wynik
            bez_poprawy = 0
        else:
            bez_poprawy += 1

        if bez_poprawy >= brak_poprawy:
            break

    if lokalne_ulepszanie:
        ulepszony_podzial, ulepszony_wynik = _lokalne_ulepszanie_zachlanne(
            moduly,
            najlepszy_podzial,
            scenariusze,
            liczba_punktow_pradu,
            agregacja,
            rng,
            proby=600,
        )
        if float(ulepszony_wynik["moc_calkowita"]) >= najlepsza_moc:
            najlepszy_podzial = ulepszony_podzial
            najlepszy_wynik = ulepszony_wynik
            najlepsza_moc = float(ulepszony_wynik["moc_calkowita"])

    czas_s = time.perf_counter() - start
    metryki = _metryki("symulowane_wyzarzanie", najlepszy_podzial, najlepszy_wynik, czas_s)

    # Dodatkowe informacje diagnostyczne
    metryki["szczegoly"]["iteracje_wykonane"] = int(iteracje_wykonane)

    return najlepszy_podzial, metryki
