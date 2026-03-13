"""Raportowanie wyników: konsola, CSV, JSON i wykresy PNG."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import matplotlib.pyplot as plt


def wypisz_podsumowanie_konsola(wyniki: list[dict]) -> None:
    """Wypisz tabelę porównawczą metod w konsoli."""

    if not wyniki:
        print("Brak wyników do wypisania.")
        return

    df = pd.DataFrame(wyniki).copy()

    # Kolejność kolumn
    kolumny = [
        "metoda",
        "moc_calkowita",
        "zysk_procentowy_wzgledem_losowej",
        "srednia_moc_lancucha",
        "odchylenie_mocy_lancuchow",
        "czas_s",
    ]
    for k in kolumny:
        if k not in df.columns:
            df[k] = None

    df = df[kolumny]

    # Czytelne formatowanie
    df_fmt = df.copy()
    for c in ["moc_calkowita", "srednia_moc_lancucha", "odchylenie_mocy_lancuchow", "czas_s"]:
        df_fmt[c] = df_fmt[c].map(lambda x: f"{float(x):.6g}" if x is not None else "")
    df_fmt["zysk_procentowy_wzgledem_losowej"] = df_fmt["zysk_procentowy_wzgledem_losowej"].map(
        lambda x: f"{float(x):.3f}%" if x is not None else ""
    )

    print("\nTabela porównawcza metod:")
    print(df_fmt.to_string(index=False))


def zapisz_podsumowanie_csv(sciezka: Path, wyniki: list[dict]) -> None:
    """Zapisz wyniki metod do pliku CSV."""

    df = pd.DataFrame(wyniki).copy()

    # Usuń ciężkie szczegóły
    if "szczegoly" in df.columns:
        df = df.drop(columns=["szczegoly"])

    sciezka.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(sciezka, index=False)


def zapisz_najlepszy_podzial_json(sciezka: Path, podzial: list[list[str]]) -> None:
    """Zapisz najlepszy podział do JSON."""

    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(podzial, ensure_ascii=False, indent=2), encoding="utf-8")


def zapisz_szczegoly_json(sciezka: Path, szczegoly: dict[str, Any]) -> None:
    """Zapisz dodatkowe szczegóły do JSON (dla wykresów i diagnostyki)."""

    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(szczegoly, ensure_ascii=False, indent=2), encoding="utf-8")


def generuj_wykresy(sciezka_summary: Path, sciezka_details: Path, katalog_wynikow: Path) -> None:
    """Wygeneruj wymagane wykresy PNG."""

    if not sciezka_summary.exists():
        raise FileNotFoundError(f"Nie znaleziono pliku: {sciezka_summary}")
    if not sciezka_details.exists():
        raise FileNotFoundError(f"Nie znaleziono pliku: {sciezka_details}")

    katalog_wynikow.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(sciezka_summary)
    details = json.loads(sciezka_details.read_text(encoding="utf-8"))

    # 1) Porównanie metod: moc całkowita
    plt.figure()
    plt.bar(df["metoda"].astype(str), df["moc_calkowita"].astype(float))
    plt.xlabel("Metoda")
    plt.ylabel("Moc całkowita")
    plt.title("Porównanie metod (moc całkowita)")
    plt.xticks(rotation=20, ha="right")
    plt.tight_layout()
    plt.savefig(katalog_wynikow / "porownanie_metod.png", dpi=150)
    plt.close()

    # 2) Rozkład mocy łańcuchów dla najlepszego rozwiązania
    nazwa_najlepszej = details.get("nazwa_najlepszej_metody")
    metody = details.get("metody", {})
    moc_lancuchow = None
    if nazwa_najlepszej and nazwa_najlepszej in metody:
        moc_lancuchow = metody[nazwa_najlepszej].get("moc_lancuchow")

    if moc_lancuchow is not None:
        plt.figure()
        x = list(range(1, len(moc_lancuchow) + 1))
        plt.bar(x, [float(v) for v in moc_lancuchow])
        plt.xlabel("Indeks łańcucha")
        plt.ylabel("Moc łańcucha")
        plt.title(f"Rozkład mocy łańcuchów (najlepsza metoda: {nazwa_najlepszej})")
        plt.tight_layout()
        plt.savefig(katalog_wynikow / "rozklad_mocy_lancuchow.png", dpi=150)
        plt.close()

    # 3) Zysk procentowy względem losowego łączenia
    if "zysk_procentowy_wzgledem_losowej" in df.columns:
        plt.figure()
        plt.bar(df["metoda"].astype(str), df["zysk_procentowy_wzgledem_losowej"].astype(float))
        plt.axhline(0.0)
        plt.xlabel("Metoda")
        plt.ylabel("Zysk procentowy względem losowego łączenia")
        plt.title("Zysk procentowy względem losowego łączenia")
        plt.xticks(rotation=20, ha="right")
        plt.tight_layout()
        plt.savefig(katalog_wynikow / "zysk_procentowy.png", dpi=150)
        plt.close()
