"""Wczytywanie danych, walidacja i zapisy.

To tutaj są skupione:
- wczytanie CSV modułów + walidacja parametrów,
- wczytanie JSON scenariuszy,
- walidacja podziału na łańcuchy,
- generowanie przykładowych danych.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


KOLUMNY_WYMAGANE = [
    "identyfikator_modulu",
    "napiecie_obwodu_otwartego_v",
    "prad_zwarcia_a",
    "napiecie_w_punkcie_maksymalnej_mocy_v",
    "prad_w_punkcie_maksymalnej_mocy_a",
    "wspolczynnik_degradacji",
    "wspolczynnik_zabrudzenia",
    "wspolczynnik_zacienienia",
]


@dataclass(frozen=True)
class Scenariusz:
    """Opis scenariusza pracy instalacji."""

    nazwa: str
    mnoznik_poziomu_naslonecznienia: float
    nadpisania_zacienienia: dict[str, float]


def zapewnij_katalog(katalog: Path) -> None:
    katalog.mkdir(parents=True, exist_ok=True)


def wylicz_dlugosc_lancucha(liczba_modulow: int, liczba_lancuchow: int, dlugosc_lancucha: int | None) -> int:
    if dlugosc_lancucha is not None:
        return int(dlugosc_lancucha)
    if liczba_lancuchow <= 0:
        raise ValueError("Liczba łańcuchów musi być dodatnia.")
    if liczba_modulow % liczba_lancuchow != 0:
        raise ValueError(
            "Nie da się automatycznie wyliczyć długości łańcucha: liczba modułów nie dzieli się przez liczbę łańcuchów."
        )
    return liczba_modulow // liczba_lancuchow


def sprawdz_rozmiar_instalacji(liczba_modulow: int, liczba_lancuchow: int, dlugosc_lancucha: int) -> None:
    if liczba_lancuchow <= 0:
        raise ValueError("Liczba łańcuchów musi być dodatnia.")
    if dlugosc_lancucha <= 0:
        raise ValueError("Długość łańcucha musi być dodatnia.")
    if liczba_lancuchow * dlugosc_lancucha != liczba_modulow:
        raise ValueError(
            "Niezgodne rozmiary: liczba_łańcuchów × długość_łańcucha musi równać się liczbie modułów w pliku."
        )


def wczytaj_moduly_csv(sciezka: Path) -> pd.DataFrame:
    """Wczytaj moduły z CSV i zweryfikuj poprawność."""

    df = pd.read_csv(sciezka)

    brakujace = [c for c in KOLUMNY_WYMAGANE if c not in df.columns]
    if brakujace:
        raise ValueError(f"Brakuje wymaganych kolumn w CSV: {brakujace}")

    # Domyślne współczynniki
    for c in [
        "wspolczynnik_degradacji",
        "wspolczynnik_zabrudzenia",
        "wspolczynnik_zacienienia",
    ]:
        df[c] = df[c].fillna(1.0)

    # Walidacja podstawowa
    if df["identyfikator_modulu"].isna().any():
        raise ValueError("W kolumnie identyfikator_modulu są braki.")

    if df["identyfikator_modulu"].duplicated().any():
        duplikaty = df.loc[df["identyfikator_modulu"].duplicated(), "identyfikator_modulu"].tolist()
        raise ValueError(f"Zduplikowane identyfikatory modułów: {duplikaty[:10]}")

    num_cols = [
        "napiecie_obwodu_otwartego_v",
        "prad_zwarcia_a",
        "napiecie_w_punkcie_maksymalnej_mocy_v",
        "prad_w_punkcie_maksymalnej_mocy_a",
        "wspolczynnik_degradacji",
        "wspolczynnik_zabrudzenia",
        "wspolczynnik_zacienienia",
    ]

    for c in num_cols:
        if (df[c] < 0).any():
            raise ValueError(f"Wykryto wartości ujemne w kolumnie: {c}")

    # Relacje logiczne
    if not (df["napiecie_w_punkcie_maksymalnej_mocy_v"] < df["napiecie_obwodu_otwartego_v"]).all():
        raise ValueError("Musi zachodzić: napięcie w punkcie maksymalnej mocy < napięcie obwodu otwartego.")

    if not (df["prad_w_punkcie_maksymalnej_mocy_a"] < df["prad_zwarcia_a"]).all():
        raise ValueError("Musi zachodzić: prąd w punkcie maksymalnej mocy < prąd zwarcia.")

    for c in [
        "wspolczynnik_degradacji",
        "wspolczynnik_zabrudzenia",
        "wspolczynnik_zacienienia",
    ]:
        if not ((df[c] >= 0) & (df[c] <= 1)).all():
            raise ValueError(f"Współczynnik {c} musi być w zakresie [0, 1].")

    return df.reset_index(drop=True)


def wczytaj_scenariusze_json(sciezka: Path | None) -> list[Scenariusz]:
    """Wczytaj scenariusze z JSON. Gdy brak pliku, zwróć scenariusz domyślny."""

    if sciezka is None:
        return [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]

    raw = json.loads(Path(sciezka).read_text(encoding="utf-8"))
    if raw is None:
        return [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]

    if not isinstance(raw, list):
        raise ValueError("Scenariusze muszą być listą w pliku JSON.")

    scenariusze: list[Scenariusz] = []
    for i, s in enumerate(raw):
        if not isinstance(s, dict):
            raise ValueError(f"Scenariusz nr {i} nie jest obiektem JSON.")
        nazwa = str(s.get("nazwa", f"scenariusz_{i}"))
        mnoznik = float(s.get("mnoznik_poziomu_naslonecznienia", 1.0))
        if mnoznik < 0 or mnoznik > 1:
            raise ValueError(f"mnoznik_poziomu_naslonecznienia poza zakresem [0,1] w scenariuszu: {nazwa}")
        nadpisania = s.get("nadpisania_zacienienia", {}) or {}
        if not isinstance(nadpisania, dict):
            raise ValueError(f"nadpisania_zacienienia musi być mapą w scenariuszu: {nazwa}")

        mapka: dict[str, float] = {}
        for k, v in nadpisania.items():
            vv = float(v)
            if vv < 0 or vv > 1:
                raise ValueError(f"Nadpisanie zacienienia poza zakresem [0,1] dla modułu {k} w scenariuszu: {nazwa}")
            mapka[str(k)] = vv

        scenariusze.append(
            Scenariusz(nazwa=nazwa, mnoznik_poziomu_naslonecznienia=mnoznik, nadpisania_zacienienia=mapka)
        )

    if not scenariusze:
        scenariusze = [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]

    return scenariusze


def waliduj_podzial(
    moduly: pd.DataFrame,
    podzial: list[list[str]],
    liczba_lancuchow: int,
    dlugosc_lancucha: int,
) -> None:
    """Sprawdź czy podział jest poprawny (każdy moduł dokładnie raz, poprawne rozmiary)."""

    if not isinstance(podzial, list) or not podzial:
        raise ValueError("Podział musi być niepustą listą łańcuchów.")

    if len(podzial) != liczba_lancuchow:
        raise ValueError(f"Podział ma {len(podzial)} łańcuchów, oczekiwano: {liczba_lancuchow}.")

    for i, lancuch in enumerate(podzial):
        if not isinstance(lancuch, list):
            raise ValueError(f"Łańcuch {i} nie jest listą.")
        if len(lancuch) != dlugosc_lancucha:
            raise ValueError(
                f"Łańcuch {i} ma długość {len(lancuch)}, oczekiwano: {dlugosc_lancucha}."
            )

    wszystkie = [m for lancuch in podzial for m in lancuch]
    if len(wszystkie) != liczba_lancuchow * dlugosc_lancucha:
        raise ValueError("Nieprawidłowa liczba elementów w podziale.")

    if len(set(wszystkie)) != len(wszystkie):
        raise ValueError("W podziale są zduplikowane identyfikatory modułów.")

    zbior_modulow = set(moduly["identyfikator_modulu"].tolist())
    if set(wszystkie) != zbior_modulow:
        brak = sorted(list(zbior_modulow - set(wszystkie)))
        nadmiar = sorted(list(set(wszystkie) - zbior_modulow))
        raise ValueError(
            "Podział nie pokrywa dokładnie zbioru modułów. "
            f"Brakujące: {brak[:10]} | Nadmiarowe: {nadmiar[:10]}"
        )


def zapisz_przykladowe_moduly(
    sciezka: Path,
    liczba_modulow: int,
    rozrzut: float,
    usterki: bool,
    ziarno: int,
) -> None:
    """Wygeneruj przykładowy CSV z modułami.

    Parametry są losowane wokół typowych wartości katalogowych.
    """

    if liczba_modulow <= 0:
        raise ValueError("liczba_modulow musi być dodatnia")
    if rozrzut < 0:
        raise ValueError("rozrzut nie może być ujemny")

    rng = np.random.default_rng(ziarno)

    # Typowe wartości (przykładowe) dla modułu ~400 W
    voc0 = 49.5
    isc0 = 10.6
    vmp0 = 41.0
    imp0 = 9.8

    def losuj_wzglednie(x: float) -> np.ndarray:
        return x * (1.0 + rng.normal(0.0, rozrzut, size=liczba_modulow))

    voc = losuj_wzglednie(voc0).clip(35, 70)
    isc = losuj_wzglednie(isc0).clip(5, 18)

    # Wymuś vmp < voc
    vmp = (losuj_wzglednie(vmp0).clip(25, 65))
    vmp = np.minimum(vmp, voc * rng.uniform(0.75, 0.9, size=liczba_modulow))

    # Wymuś imp < isc
    imp = (losuj_wzglednie(imp0).clip(3, 16))
    imp = np.minimum(imp, isc * rng.uniform(0.75, 0.95, size=liczba_modulow))

    degradacja = np.ones(liczba_modulow)
    zabrudzenie = np.ones(liczba_modulow)
    zacienienie = np.ones(liczba_modulow)

    if usterki:
        # Z degradacją i zabrudzeniem zwykle łagodniej, zacienienie może być bardziej zmienne.
        degradacja = rng.uniform(0.92, 1.0, size=liczba_modulow)
        zabrudzenie = rng.uniform(0.9, 1.0, size=liczba_modulow)
        zacienienie = rng.uniform(0.7, 1.0, size=liczba_modulow)

        # Dodatkowe, mocniej zacienione elementy
        maska_cienia = rng.random(size=liczba_modulow) < 0.12
        zacienienie[maska_cienia] = rng.uniform(0.35, 0.65, size=maska_cienia.sum())

    df = pd.DataFrame(
        {
            "identyfikator_modulu": [f"M{idx:04d}" for idx in range(1, liczba_modulow + 1)],
            "napiecie_obwodu_otwartego_v": voc,
            "prad_zwarcia_a": isc,
            "napiecie_w_punkcie_maksymalnej_mocy_v": vmp,
            "prad_w_punkcie_maksymalnej_mocy_a": imp,
            "wspolczynnik_degradacji": degradacja,
            "wspolczynnik_zabrudzenia": zabrudzenie,
            "wspolczynnik_zacienienia": zacienienie,
        }
    )

    sciezka.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(sciezka, index=False)


def wczytaj_podzial_json(sciezka: Path) -> list[list[str]]:
    podzial = json.loads(Path(sciezka).read_text(encoding="utf-8"))
    if not isinstance(podzial, list):
        raise ValueError("Podział w JSON musi być listą łańcuchów.")
    return podzial


def zapisz_json(sciezka: Path, obiekt: Any) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(obiekt, ensure_ascii=False, indent=2), encoding="utf-8")
