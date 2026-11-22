# Jak sprawdzić zmianę

Przed każdą budową wydania `sh tools/test-unit.sh` sprawdza m.in. wybór telefonu, cykle ponawiania, przełączanie ról USB, rejestrację Motorize, sterowanie, parametry H.264 i planszę oczekiwania. Testuje też zachowanie panelu, podpis aktualizacji, wznowienie przerwanej transakcji i przywracanie OEM. Testy C mostu i zmiany roli USB działają z ASan i UBSan. Skrypty startu, aktualizacji i przywracania pracują na tymczasowych drzewach plików.

Nowy przypadek można dodać jako `tests/unit/test_*.py`, program `tests/unit/*.c` lub plik panelu `tests/unit/*.test.cjs`. Skrypt wykrywa te pliki automatycznie. Wybrane starsze zestawy Pythona są wymienione w `tests/run_units.py`. Raport Pythona podaje osobno liczbę metod i wariantów parametrycznych.

W głównym katalogu repozytorium uruchamiamy `sh tools/test.sh`. Zestaw sprawdza most protokołu, wybór telefonu, odzyskiwanie połączenia, transakcje instalatora i ABI sterownika. Część testów instalatora wymaga zewnętrznych plików OEM (`DEXTEND_OEM_TEST_ROOT`). W wynikach uwzględniamy pominięte testy. Po zmianach pakowania lub wycofania [sprawdzamy też gotowy IMG](build.pl.md).

### Pokrycie mostu w 1.8-beta

Testy jednostkowe C wywołały wszystkie 64 funkcje w `probe.c` i wykonały 1190 z 1823 linii (65,3%, GCC `--coverage -O0`). Test kolejki Android Auto odbiera przez lokalne gniazdo z małym buforem cały strumień poleceń i sprawdza, czy po poleceniach przycisków przychodzi dokładnie jedna prośba o klatkę. Osobne przypadki sprawdzają granicę 27 i 28 wolnych bajtów, opróżnienie kolejki, Home, rozłączenie telefonu i oddanie ekranu.

### Pokrycie mostu w 1.7-beta

Testy jednostkowe C uruchamiane przed budową wywołały wszystkie 64 funkcje w `probe.c` i wykonały 1163 z 1819 linii (63,9%, GCC `--coverage -O0`). Sprawdzają dodatkową prośbę o klatkę przy starcie Android Auto po USB i Wi-Fi, także przy pełnej kolejce poleceń. Weryfikują też wznowienie obrazu, gdy w buforze licznika zostało potwierdzenie z poprzedniej sesji lub gdy licznik nie odpowiedział na EndService.

### Pomiar bazowy 1.4-beta

Pomiar GCC z `--coverage -O0` obejmuje trzy programy natywne. Liczba funkcji oznacza funkcje wywołane przynajmniej raz. Pokrycie linii pokazuje, ile kodu te wywołania rzeczywiście wykonały.

| Program | Przypadki | Funkcje | Linie wykonywalne |
|---|---|---:|---:|
| Most CarPlay/Android Auto (`probe.c`) | Testy C przed budową | 64/64 | 1070/1796 (59,6%) |
| Ten sam most | Testy C oraz sesje na emulowanym CCU | 64/64 | 1496/1796 (83,3%) |
| Plansza oczekiwania | Testy planszy H.264 | 12/12 | 122/135 (90,4%) |
| Zmiana roli USB iPhone’a | Testy odpowiedzi kontrolera i błędów zapisu | 1/1 | 38/38 (100%) |

### Próby sprzętowe

Na motocyklu osobno sprawdzamy obraz, sterowanie i dźwięk. Przy próbie restartu porównujemy identyfikator rozruchu przed i po. Po zmianie geometrii Android Auto sprawdzamy krawędzie mapy, pasek nawigacji i joystick na docelowym liczniku. W [dokumencie zgodności](compatibility.pl.md) zapisujemy sprzęt i wersję dodatku razem z wynikiem.

© 2026 Overev · [overev.com](https://overev.com/)
