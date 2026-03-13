# Optymalizacja łączenia modułów fotowoltaicznych w łańcuchy

Narzędzie w Pythonie, które optymalizuje sposób łączenia modułów fotowoltaicznych w łańcuchy (połączenie szeregowe), aby zmaksymalizować sumę mocy całej instalacji dla zadanych scenariuszy pracy.

Projekt jest w 100% obliczeniowy (bez internetu, bez urządzeń, bez usług zewnętrznych).

## Wymagania

- Python 3.11+
- Zależności: numpy, pandas, matplotlib

## Instalacja (lokalnie)

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -U pip
pip install -e .
```

Po instalacji dostępna jest komenda:

```bash
lancuchy-fotowoltaiczne --help
```

## Format danych wejściowych

### Moduły (CSV)

Plik CSV musi mieć kolumny:

- `identyfikator_modulu` (tekst)
- `napiecie_obwodu_otwartego_v` (V)
- `prad_zwarcia_a` (A)
- `napiecie_w_punkcie_maksymalnej_mocy_v` (V)
- `prad_w_punkcie_maksymalnej_mocy_a` (A)
- `wspolczynnik_degradacji` (0–1, domyślnie 1)
- `wspolczynnik_zabrudzenia` (0–1, domyślnie 1)
- `wspolczynnik_zacienienia` (0–1, domyślnie 1)

### Scenariusze pracy (JSON)

Plik JSON jest listą scenariuszy. Każdy scenariusz zawiera:

- `nazwa`
- `mnoznik_poziomu_naslonecznienia` (0–1)
- opcjonalnie `nadpisania_zacienienia` (mapa `identyfikator_modulu -> 0–1`)

Jeśli nie podasz scenariuszy, użyty zostanie pojedynczy scenariusz domyślny.

## Szybki start

1) Wygeneruj przykładowe moduły:

```bash
lancuchy-fotowoltaiczne generate --liczba-modulow 60 --sciezka examples/moduly.csv --ziarno 123
```

2) Uruchom optymalizację dla 6 łańcuchów po 10 modułów każdy:

```bash
lancuchy-fotowoltaiczne optimize \
  --moduly examples/moduly.csv \
  --scenariusze examples/scenariusze.json \
  --liczba-lancuchow 6 \
  --dlugosc-lancucha 10 \
  --liczba-punktow-pradu 2000 \
  --iteracje 4000 \
  --ziarno 123
```

3) Wygeneruj wykresy na podstawie zapisanych wyników:

```bash
lancuchy-fotowoltaiczne plot --katalog-wynikow results
```

4) Oceń konkretny podział z pliku JSON:

```bash
lancuchy-fotowoltaiczne evaluate \
  --moduly examples/moduly.csv \
  --scenariusze examples/scenariusze.json \
  --podzial results/best_assignment.json \
  --liczba-punktow-pradu 2000
```

## Co znajdziesz w katalogu `results/`

Po komendzie `optimize` program zapisze:

- `best_assignment.json` – najlepszy znaleziony podział modułów na łańcuchy (lista list identyfikatorów)
- `summary.csv` – tabela porównawcza metod (moc całkowita, zysk procentowy względem losowej, czas obliczeń, metryki wyrównania)
- `details.json` – szczegóły potrzebne do wykresów (moc łańcuchów dla metod)
- `porownanie_metod.png` – porównanie metod
- `rozklad_mocy_lancuchow.png` – rozkład mocy łańcuchów dla najlepszego rozwiązania
- `zysk_procentowy.png` – zysk procentowy względem losowego łączenia

## Uwagi modelowe

- Model modułu wykorzystuje uproszczoną, dwusegmentową aproksymację charakterystyki prąd–napięcie na podstawie punktów katalogowych.
- Współczynniki degradacji, zabrudzenia i zacienienia wpływają domyślnie na prądy (mnożą parametry prądowe). Logika jest wydzielona tak, aby łatwo było ją zmienić.

## Uruchamianie testów

```bash
pip install -e .[dev]
pytest -q
```
