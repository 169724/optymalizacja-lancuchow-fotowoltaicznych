"""Pakiet projektu: optymalizacja łączenia modułów fotowoltaicznych w łańcuchy.

Moduły:
- cli: interfejs wiersza poleceń
- data_io: wczytywanie, walidacja, zapisy
- module_model: model modułu i aproksymacja napięcia jako funkcji prądu
- string_simulation: obliczenia mocy łańcucha i agregacja po scenariuszach
- optimizers: metody tworzenia łańcuchów
- reporting: raportowanie i wykresy
"""

__all__ = [
    "cli",
    "data_io",
    "module_model",
    "string_simulation",
    "optimizers",
    "reporting",
]

__version__ = "0.1.0"
