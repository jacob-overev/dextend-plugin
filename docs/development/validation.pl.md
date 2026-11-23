# Jak sprawdzić zmianę

## 1.15-beta, build 202611230012

Polskie napisy planszy i panelu używają słowa „smartfon”. Nagłówek „Połączenie ze smartfonem” wykorzystuje dotychczasowe tło i krój pisma. Renderer z podpisanego obrazu pokazał pełną instrukcję wraz z sześciocyfrowym kodem. W teście ze zdarzeniami Bluetooth na SDL 4 i 5 po anulowaniu wróciła instrukcja dodawania smartfona.

## 1.15-beta, build 202611230011

Kod porównania pochodzi z bieżącego żądania HCI na hci0 po zgłoszeniu przez telefon możliwości wyświetlenia i potwierdzenia liczby. Fabryczny proces nadal obsługuje zgodę. Most przekazuje sześć cyfr bezpośrednio procesowi rysującemu dolną część planszy. Po zakończeniu parowania lub utracie łącza usuwa kod. Limit 60 s ogranicza czas wyświetlania przy braku końcowego zdarzenia.

W symulacji HCI na SDL 4 i 5 zdekodowano klatki przed żądaniem, z kodem zawierającym zera wiodące i po anulowaniu. Renderer ARM pochodził z podpisanego IMG. Sprawdzono podpis, budżet 1376 KiB z testowym radiem oraz aktualizacje z 1.14 przez USB i OTA. Osobne próby regresji objęły gesty oraz przejście od czarnej klatki do widocznego obrazu w obu integracjach. Na motocyklu pozostaje porównać kod z ekranem Androida i iPhone’a przy świeżym parowaniu, odczekać z decyzją i osobno sprawdzić przyjęcie oraz anulowanie.

## 1.14-beta, build 202611230010

Bazą są zmiany z gałęzi `candidate/verified-phone-image` utrwalone w `b63492f`, w tym kompaktowy dekoder OpenH264 i odtwarzanie wspólnych plików z archiwum serwisowego. Na programie ARM z podpisanego IMG odtworzono po cztery gesty Yamahy dla CarPlay i łącznie 48 gestów dla Android Auto po USB i Wi-Fi. Krótkie wychylenie poziome daje krok pokrętła, a przytrzymanie daje pojedynczy ruch w lewo lub prawo. W obu integracjach na SDL 4 i 5 plansza pozostała aktywna przy czarnej klatce, a następnie most podał sprawdzony obraz z ciemnym detalem. Instalator przeszedł 9 prób z przywracaniem OEM. Profil testowy z radiem wymagał 1375 KiB. Zachowanie na motocyklu pozostaje do potwierdzenia.

Przed każdą budową wydania `sh tools/test-unit.sh` sprawdza m.in. wybór telefonu, cykle ponawiania, przełączanie ról USB, rejestrację Motorize, sterowanie, parametry H.264 i planszę oczekiwania. Testuje też zachowanie panelu, podpis aktualizacji, wznowienie przerwanej transakcji i przywracanie OEM. Testy C mostu i zmiany roli USB działają z ASan i UBSan. Skrypty startu, aktualizacji i przywracania pracują na tymczasowych drzewach plików.

Nowy przypadek można dodać jako `tests/unit/test_*.py`, program `tests/unit/*.c` lub plik panelu `tests/unit/*.test.cjs`. Skrypt wykrywa te pliki automatycznie. Wybrane starsze zestawy Pythona są wymienione w `tests/run_units.py`. Raport Pythona podaje osobno liczbę metod i wariantów parametrycznych.

W głównym katalogu repozytorium uruchamiamy `sh tools/test.sh`. Zestaw sprawdza most protokołu, wybór telefonu, odzyskiwanie połączenia, transakcje instalatora i ABI sterownika. Część testów instalatora wymaga zewnętrznych plików OEM (`DEXTEND_OEM_TEST_ROOT`). W wynikach uwzględniamy pominięte testy. Po zmianach pakowania lub wycofania [sprawdzamy też gotowy IMG](build.pl.md).

### Ciemny obraz i budżet flash w zmianach do 1.13-beta

Na bazie `6fddf71` sprawdziliśmy programy ARM pod QEMU. W obu integracjach na SDL 4 i 5 animowana plansza była widoczna przy czarnej klatce. Pierwsza klatka po zmianie usługi zawierała ciemny detal o różnicy dwóch poziomów luminancji na czarnym tle. Osobno sprawdziliśmy zmianę samej barwy, szum jednego poziomu, odosobniony piksel i kolor poza kadrem AA.

Archiwa do zapisu miały 134 783 i 910 985 bajtów. Instalator z badaną konfiguracją radia wymagał 1375 KiB. Narzędzia tar i lzma z systemu OEM odtworzyły w RAM wszystkie 29 współdzielonych plików. Próby instalacji i wycofania korzystały z elementów instalatora w pamięci, przed kodowaniem IMG. Pomiar wygaszania fizycznego LCD podczas zmiany usługi pozostaje otwarty.

### Próby 1.9-beta z klientem i hostem SDL

Bazą był lokalny kandydat 1.8-beta, commit `8b8e834`. Testy mostu obejmują siedem wersji protokołu po USB (2, 3, 4 oraz 5.0–5.3), wieloramkową rejestrację, H.264 podzielony według MTU, zmianę okna HMI i obsługę odmowy projekcji. Pięć powtórzeń macierzy objęło również odmowę wideo w odpowiedzi rejestracyjnej, udostępnienie wyłącznie transportu dodatkowego, sprzeczny format i sprzeczny rozmiar w odpowiedzi na start wideo.

Program ARM pracował pod QEMU. Referencyjny SDL Core 8.2.0 z profilem przycisków Yamahy odbierał H.264 od symulowanego telefonu przez wejście produkcyjne `--live`, dekodował obraz, przekazywał przycisk i wznawiał projekcję przy v4 i v5.3. Do próby v5 stanowisko odmówiło wyłącznie pierwszego, starszego żądania startu. Negocjację kolejnej próby prowadził Core. Profil HMI tej próby zgłaszał obsługę RAW/H.264. W osobnej sesji bez tej możliwości most powstrzymał wysyłkę wideo. Na ponownie użytym stanowisku Core zwrócił także błąd „Buttons component does not respond”. Próby z nowo uruchomionym hostem potwierdziły obsługę przycisku dla obu wersji.

W pięciu sesjach v4, po siedem zmian stanu okna, porównano przesyłaną planszę bajt po bajcie. Testy C wywołały 78 z 82 funkcji mostu. Łącznie z próbami klienta na pseudoterminalu wywołały wszystkie 82 funkcje i wykonały 1753 z 2208 linii (79,4%, GCC `--coverage -O0`). Sprzętowy wynik 1.9-beta dla LYWW20 i LYWW24 pozostaje otwarty, w szczególności wybudzenie dekodera i odzyskanie obrazu bez wyłączania zapłonu.

W podpisanym obrazie `202611220007` program ARM przesłał do referencyjnego Core 39 zdekodowanych klatek w v4 i 38 w v5.3. W obu próbach stanowisko potwierdziło odebranie przycisku oraz nowe klatki po powrocie do nawigacji. Liczby klatek zależą od momentu zakończenia próby. Przed budową przeszło 213 metod testowych Pythona obejmujących 803 warianty parametryczne, a osobny zestaw emulatora zaliczył 42 testy. Ogólny zestaw hosta pominął 12 przypadków zależnych m.in. od przestrzeni montowań i gotowych artefaktów. Budowa osobno wykonała wszystkie 26 testów usług oraz 9 prób instalacji i odtworzenia OEM z końcowego IMG. W osobnej symulacji aktualizacji z 1.8-beta pozostały oba sparowania Bluetooth. Instalator wyzerował ręczny priorytet telefonu, który można było ponownie zapisać. Ponowna instalacja rozpoznała ten sam obraz, a deinstalacja przywróciła OEM.

**Odzyskiwanie połączenia w każdej wersji SDL.** Na programie ARM z obrazu 1.9-beta sprawdzono z symulowanym licznikiem dwa scenariusze dla każdej z siedmiu wersji. Każdą parę wersji i scenariusza powtórzono pięć razy. Wszystkie 70 prób przeszło. W v2, v3 i v4 brak jednego potwierdzenia wywołał wznowienie samej usługi wideo. Sesja sterująca i połączenie z telefonem przetrwały. W v5.0–v5.3 dongiel przesłał 12 kolejnych klatek bez starszych potwierdzeń. Gdy stanowisko przestało odbierać dane z USB, dongiel wykrył zastój. Po ponownym udostępnieniu transportu zestawił sesję z licznikiem i przyjął świeżą klatkę przez to samo połączenie z telefonem. We wszystkich wersjach osobny test utraty źródła bezprzewodowego CarPlay porównał pierwszą planszę z plikiem z obrazu oraz sprawdził, że przy powrocie telefonu pierwszą wysłaną klatką była klatka kluczowa. To próby transportu i kolejności klatek. Zachowanie fizycznego dekodera i menu Yamahy po takim zdarzeniu pozostaje do sprawdzenia. [Testy odzyskiwania](../../tests/test_recovery.py)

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
