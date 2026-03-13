import pandas as pd
import pytest

from src import data_io
from src.data_io import Scenariusz
from src.optimizers import laczenie_losowe
from src.string_simulation import maksymalna_moc_lancucha


def _proste_moduly(n: int) -> pd.DataFrame:
    # Parametry tak dobrane, aby maksimum było łatwe do przewidzenia.
    # Pmp = Vmp * Imp = 30 * 8 = 240 W na moduł
    df = pd.DataFrame(
        {
            "identyfikator_modulu": [f"M{i}" for i in range(n)],
            "napiecie_obwodu_otwartego_v": [40.0] * n,
            "prad_zwarcia_a": [10.0] * n,
            "napiecie_w_punkcie_maksymalnej_mocy_v": [30.0] * n,
            "prad_w_punkcie_maksymalnej_mocy_a": [8.0] * n,
            "wspolczynnik_degradacji": [1.0] * n,
            "wspolczynnik_zabrudzenia": [1.0] * n,
            "wspolczynnik_zacienienia": [1.0] * n,
        }
    )
    return df


def test_walidacja_podzialu_poprawny() -> None:
    df = _proste_moduly(6)
    podzial = [["M0", "M1", "M2"], ["M3", "M4", "M5"]]
    data_io.waliduj_podzial(df, podzial, liczba_lancuchow=2, dlugosc_lancucha=3)


def test_walidacja_podzialu_bledny_duplikat() -> None:
    df = _proste_moduly(4)
    podzial = [["M0", "M1"], ["M1", "M2"]]  # duplikat M1 i brak M3
    with pytest.raises(ValueError):
        data_io.waliduj_podzial(df, podzial, liczba_lancuchow=2, dlugosc_lancucha=2)


def test_moc_lancucha_dla_identycznych_modulow() -> None:
    df = _proste_moduly(2)
    scen = Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})

    wynik = maksymalna_moc_lancucha(df, scenariusz=scen, liczba_punktow_pradu=4000)

    # Oczekiwane maksimum ~ 2 * 240 = 480 W (w uproszczonym modelu powinno wyjść blisko)
    assert wynik.moc_maksymalna == pytest.approx(480.0, rel=0.03)


def test_powtarzalnosc_losowego_podzialu_po_ustawieniu_ziarna() -> None:
    df = _proste_moduly(12)
    scen = [Scenariusz(nazwa="domyslny", mnoznik_poziomu_naslonecznienia=1.0, nadpisania_zacienienia={})]

    podzial1, metryki1 = laczenie_losowe(
        df,
        scenariusze=scen,
        liczba_lancuchow=3,
        dlugosc_lancucha=4,
        liczba_punktow_pradu=2000,
        agregacja="srednia",
        ziarno=42,
    )
    podzial2, metryki2 = laczenie_losowe(
        df,
        scenariusze=scen,
        liczba_lancuchow=3,
        dlugosc_lancucha=4,
        liczba_punktow_pradu=2000,
        agregacja="srednia",
        ziarno=42,
    )

    assert podzial1 == podzial2
    assert metryki1["moc_calkowita"] == pytest.approx(metryki2["moc_calkowita"], rel=1e-12)
