"""Interfejs wiersza poleceń.

Komendy:
- generate  – generowanie przykładowych modułów (CSV)
- optimize  – porównanie metod i znalezienie najlepszego podziału na łańcuchy
- evaluate  – ocena wskazanego podziału (JSON)
- plot      – tworzenie wykresów na podstawie zapisanych wyników
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import data_io
from .optimizers import (
    laczenie_losowe,
    laczenie_podobnych,
    optymalizacja_symulowanym_wyzarzaniem,
)
from .reporting import (
    wypisz_podsumowanie_konsola,
    zapisz_podsumowanie_csv,
    zapisz_najlepszy_podzial_json,
    zapisz_szczegoly_json,
    generuj_wykresy,
)
from .string_simulation import ocen_podzial


def _dodaj_argumenty_lancuchow(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--liczba-lancuchow",
        type=int,
        required=True,
        help="Liczba łańcuchów w instalacji.",
    )
    parser.add_argument(
        "--dlugosc-lancucha",
        type=int,
        default=None,
        help=(
            "Długość łańcucha (liczba modułów w łańcuchu). "
            "Jeśli pominięta, zostanie obliczona jako liczba_modułów / liczba_łańcuchów (musi być całkowita)."
        ),
    )


def zbuduj_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lancuchy-fotowoltaiczne",
        description=(
            "Optymalizacja łączenia modułów fotowoltaicznych w łańcuchy szeregowe "
            "dla maksymalizacji sumy mocy (z uwzględnieniem scenariuszy pracy)."
        ),
    )

    sub = parser.add_subparsers(dest="komenda", required=True)

    p_gen = sub.add_parser("generate", help="Wygeneruj przykładowy plik modułów (CSV).")
    p_gen.add_argument("--liczba-modulow", type=int, default=60, help="Ile modułów wygenerować.")
    p_gen.add_argument(
        "--sciezka",
        type=Path,
        default=Path("examples/moduly.csv"),
        help="Ścieżka wyjściowa pliku CSV.",
    )
    p_gen.add_argument(
        "--rozrzut",
        type=float,
        default=0.06,
        help="Względny rozrzut parametrów katalogowych (np. 0.06 oznacza ~6%).",
    )
    p_gen.add_argument(
        "--usterki",
        action="store_true",
        help="Jeśli ustawione, losowo wprowadza degradację, zabrudzenie i zacienienie.",
    )
    p_gen.add_argument("--ziarno", type=int, default=123, help="Ziarno losowości.")

    p_opt = sub.add_parser("optimize", help="Uruchom porównanie metod i znajdź najlepszy podział.")
    p_opt.add_argument("--moduly", type=Path, required=True, help="Wejściowy plik CSV z modułami.")
    p_opt.add_argument(
        "--scenariusze",
        type=Path,
        default=None,
        help="Opcjonalny plik JSON ze scenariuszami pracy.",
    )
    _dodaj_argumenty_lancuchow(p_opt)
    p_opt.add_argument(
        "--agregacja",
        choices=["srednia", "suma"],
        default="srednia",
        help="Jak agregować wyniki po scenariuszach: średnia albo suma.",
    )
    p_opt.add_argument(
        "--liczba-punktow-pradu",
        type=int,
        default=2000,
        help="Ile punktów w siatce skanowania prądu łańcucha.",
    )
    p_opt.add_argument(
        "--iteracje",
        type=int,
        default=4000,
        help="Liczba iteracji optymalizacji symulowanym wyżarzaniem.",
    )
    p_opt.add_argument(
        "--brak-poprawy",
        type=int,
        default=800,
        help="Zatrzymaj po tylu iteracjach bez poprawy najlepszego wyniku.",
    )
    p_opt.add_argument(
        "--temperatura-start",
        type=float,
        default=1.0,
        help="Temperatura początkowa symulowanego wyżarzania.",
    )
    p_opt.add_argument(
        "--temperatura-koniec",
        type=float,
        default=0.02,
        help="Temperatura końcowa symulowanego wyżarzania.",
    )
    p_opt.add_argument(
        "--lokalne-ulepszanie",
        action="store_true",
        help="Po wyżarzaniu wykonaj krótkie, zachłanne ulepszanie.",
    )
    p_opt.add_argument(
        "--katalog-wynikow",
        type=Path,
        default=Path("results"),
        help="Gdzie zapisać wyniki.",
    )
    p_opt.add_argument("--ziarno", type=int, default=123, help="Ziarno losowości.")

    p_eval = sub.add_parser("evaluate", help="Oceń wskazany podział zapisany w JSON.")
    p_eval.add_argument("--moduly", type=Path, required=True, help="Wejściowy plik CSV z modułami.")
    p_eval.add_argument(
        "--scenariusze",
        type=Path,
        default=None,
        help="Opcjonalny plik JSON ze scenariuszami pracy.",
    )
    p_eval.add_argument("--podzial", type=Path, required=True, help="Plik JSON z podziałem na łańcuchy.")
    _dodaj_argumenty_lancuchow(p_eval)
    p_eval.add_argument(
        "--agregacja",
        choices=["srednia", "suma"],
        default="srednia",
        help="Jak agregować wyniki po scenariuszach: średnia albo suma.",
    )
    p_eval.add_argument(
        "--liczba-punktow-pradu",
        type=int,
        default=2000,
        help="Ile punktów w siatce skanowania prądu łańcucha.",
    )

    p_plot = sub.add_parser("plot", help="Wygeneruj wykresy na podstawie zapisanych wyników.")
    p_plot.add_argument(
        "--katalog-wynikow",
        type=Path,
        default=Path("results"),
        help="Katalog z plikami summary.csv i details.json.",
    )

    return parser


def cmd_generate(args: argparse.Namespace) -> int:
    data_io.zapisz_przykladowe_moduly(
        sciezka=args.sciezka,
        liczba_modulow=args.liczba_modulow,
        rozrzut=args.rozrzut,
        usterki=args.usterki,
        ziarno=args.ziarno,
    )
    print(f"Zapisano plik modułów: {args.sciezka}")
    return 0


def cmd_optimize(args: argparse.Namespace) -> int:
    moduly = data_io.wczytaj_moduly_csv(args.moduly)
    scenariusze = data_io.wczytaj_scenariusze_json(args.scenariusze) if args.scenariusze else None

    liczba_modulow = len(moduly)
    dlugosc_lancucha = data_io.wylicz_dlugosc_lancucha(
        liczba_modulow=liczba_modulow,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=args.dlugosc_lancucha,
    )

    data_io.sprawdz_rozmiar_instalacji(
        liczba_modulow=liczba_modulow,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=dlugosc_lancucha,
    )

    wyniki = []
    szczegoly = {}

    # Metoda 1: losowa (punkt odniesienia)
    podzial_losowy, metryki_losowe = laczenie_losowe(
        moduly,
        scenariusze=scenariusze,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=dlugosc_lancucha,
        liczba_punktow_pradu=args.liczba_punktow_pradu,
        agregacja=args.agregacja,
        ziarno=args.ziarno,
    )
    wyniki.append(metryki_losowe)
    szczegoly[metryki_losowe["metoda"]] = metryki_losowe["szczegoly"]

    # Metoda 2: podobne
    podzial_podobny, metryki_podobne = laczenie_podobnych(
        moduly,
        scenariusze=scenariusze,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=dlugosc_lancucha,
        liczba_punktow_pradu=args.liczba_punktow_pradu,
        agregacja=args.agregacja,
    )
    wyniki.append(metryki_podobne)
    szczegoly[metryki_podobne["metoda"]] = metryki_podobne["szczegoly"]

    # Metoda 3: symulowane wyżarzanie
    podzial_wyzarzanie, metryki_wyzarzanie = optymalizacja_symulowanym_wyzarzaniem(
        moduly,
        scenariusze=scenariusze,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=dlugosc_lancucha,
        liczba_punktow_pradu=args.liczba_punktow_pradu,
        agregacja=args.agregacja,
        iteracje=args.iteracje,
        brak_poprawy=args.brak_poprawy,
        temperatura_start=args.temperatura_start,
        temperatura_koniec=args.temperatura_koniec,
        lokalne_ulepszanie=args.lokalne_ulepszanie,
        ziarno=args.ziarno,
        podzial_startowy=podzial_podobny,
    )
    wyniki.append(metryki_wyzarzanie)
    szczegoly[metryki_wyzarzanie["metoda"]] = metryki_wyzarzanie["szczegoly"]

    # Uzupełnij zysk procentowy względem losowego
    moc_losowa = metryki_losowe["moc_calkowita"]
    for m in wyniki:
        if moc_losowa > 0:
            m["zysk_procentowy_wzgledem_losowej"] = 100.0 * (m["moc_calkowita"] - moc_losowa) / moc_losowa
        else:
            m["zysk_procentowy_wzgledem_losowej"] = 0.0

    # Wybór najlepszego
    najlepszy = max(wyniki, key=lambda x: x["moc_calkowita"])
    najlepsza_metoda = najlepszy["metoda"]

    if najlepsza_metoda == metryki_losowe["metoda"]:
        najlepszy_podzial = podzial_losowy
    elif najlepsza_metoda == metryki_podobne["metoda"]:
        najlepszy_podzial = podzial_podobny
    else:
        najlepszy_podzial = podzial_wyzarzanie

    # Zapis
    katalog = args.katalog_wynikow
    data_io.zapewnij_katalog(katalog)

    zapisz_najlepszy_podzial_json(katalog / "best_assignment.json", najlepszy_podzial)
    zapisz_podsumowanie_csv(katalog / "summary.csv", wyniki)
    zapisz_szczegoly_json(
        katalog / "details.json",
        {
            "liczba_lancuchow": args.liczba_lancuchow,
            "dlugosc_lancucha": dlugosc_lancucha,
            "liczba_punktow_pradu": args.liczba_punktow_pradu,
            "agregacja": args.agregacja,
            "ziarno": args.ziarno,
            "metody": szczegoly,
            "nazwa_najlepszej_metody": najlepsza_metoda,
            "moc_losowa": moc_losowa,
        },
    )

    wypisz_podsumowanie_konsola(wyniki)

    # Wykresy od razu (wygodnie), ale jest też osobna komenda plot.
    generuj_wykresy(
        sciezka_summary=katalog / "summary.csv",
        sciezka_details=katalog / "details.json",
        katalog_wynikow=katalog,
    )

    print(f"\nZapisano wyniki w: {katalog.resolve()}")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    moduly = data_io.wczytaj_moduly_csv(args.moduly)
    scenariusze = data_io.wczytaj_scenariusze_json(args.scenariusze) if args.scenariusze else None

    liczba_modulow = len(moduly)
    dlugosc_lancucha = data_io.wylicz_dlugosc_lancucha(
        liczba_modulow=liczba_modulow,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=args.dlugosc_lancucha,
    )

    data_io.sprawdz_rozmiar_instalacji(
        liczba_modulow=liczba_modulow,
        liczba_lancuchow=args.liczba_lancuchow,
        dlugosc_lancucha=dlugosc_lancucha,
    )

    podzial = json.loads(Path(args.podzial).read_text(encoding="utf-8"))

    wynik = ocen_podzial(
        moduly,
        podzial=podzial,
        scenariusze=scenariusze,
        liczba_punktow_pradu=args.liczba_punktow_pradu,
        agregacja=args.agregacja,
    )

    print("Ocena podziału:")
    for k in [
        "moc_calkowita",
        "srednia_moc_lancucha",
        "odchylenie_mocy_lancuchow",
    ]:
        print(f"- {k}: {wynik[k]:.6g}")

    return 0


def cmd_plot(args: argparse.Namespace) -> int:
    katalog = args.katalog_wynikow
    generuj_wykresy(
        sciezka_summary=katalog / "summary.csv",
        sciezka_details=katalog / "details.json",
        katalog_wynikow=katalog,
    )
    print(f"Zapisano wykresy w: {katalog.resolve()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = zbuduj_parser()
    args = parser.parse_args(argv)

    if args.komenda == "generate":
        return cmd_generate(args)
    if args.komenda == "optimize":
        return cmd_optimize(args)
    if args.komenda == "evaluate":
        return cmd_evaluate(args)
    if args.komenda == "plot":
        return cmd_plot(args)

    parser.error("Nieznana komenda.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
