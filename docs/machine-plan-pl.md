# Moduł maszyny: stół, wyposażenie, detal (plan, 2026-12-14)

Plan uzgodniony z użytkownikiem. Etap 1 jest zaczęty (`machine_table.py`, opis niżej). Obecne `fixtures.py` (Others > Fixture) to
pierwszy, czysto wizualny krok: imadło ułożone wokół stocka setupu. Ten dokument opisuje, dokąd
zmierzamy i dlaczego.

## Zasada

Wyposażenie (imadła, listwy, później opory, płyty, kostki) to **wymienna część maszyny**, a nie część
programu. Maszyna jest osobnym modułem i nie miesza się z liczeniem ścieżek:

- **Programowanie** zostaje takie jak dziś: ścieżki i program liczą się od zera na detalu, tak jak
  operator sonduje detal.
- **Maszyna** ma jeden punkt odniesienia XYZ. Od niego liczy się położenie stołu, wyposażenia i
  detalu, a potem kolizje ze stołem i z wyposażeniem.
- **Łącznikiem** jest preset: miejsce zera detalu w osiach maszyny. Program go nie potrzebuje.
  Potrzebuje go tylko moduł maszyny, żeby przenieść ścieżkę do swoich osi.

## Łańcuch

```
maszyna (punkt odniesienia XYZ, osie maszyny)
  └─ stół (wymiary, rowki)
       └─ wyposażenie postawione na stole (pozycja + obrót; imadło może stać na boku)
            └─ detal zamocowany w wyposażeniu (reguły mocowania, patrz niżej)
                 └─ zero detalu = preset (wyliczony, nie wpisywany)
                      └─ ścieżki setupu (bez zmian)
```

Kolizje liczy się w osiach maszyny: ruchy z `model/machine.py` (liczone od zera setupu) przenosi się
przez preset do osi maszyny i sprawdza z bryłami stołu i wyposażenia. To rozwinięcie
`model/crashes.py`, który dziś sprawdza szybkie ruchy i chwyt narzędzia względem stocka.

## Gdzie co jest zapisane

| Co | Gdzie | Dlaczego |
|---|---|---|
| maszyna i stół | projekt (jeden na dokument) | wszystkie setupy są na tej samej maszynie |
| wyposażenie na stole i jego położenie | setup | każdy setup to osobne zamocowanie |
| położenie detalu w wyposażeniu | setup, jako **zamiar** | patrz „Wysunięcie” |
| preset | wyliczany, nie zapisywany | wynika z łańcucha |

Tak jak dziś, `model/` bez FreeCADa (pudełka, przekształcenia, reguły), `engine/` zapis w dokumencie,
`ui/` okna i rysowanie.

## Detal w imadle: reguły mocowania

Sprawdzone z użytkownikiem 14.12.2026. Detal w imadle ma mało swobody, a reszta wynika z mechaniki:

- **W poprzek szczęk:** stała szczęka to baza i detal przylega do niej. Luźna szczęka dosuwa się
  (snap) do przeciwnej ściany. Ani detalu, ani luźnej szczęki nie przesuwa się w poprzek ręcznie.
- **W pionie:** detal leży na najwyższej listwie. Wysokość zmienia się listwą, nie przesunięciem Z.
- **Wzdłuż szczęk:** jedyny swobodny ruch („Move” i wysunięcie).
- **Obrót wokół pionu:** tylko 90° i 180°. Dowolny kąt to **błąd** (detal pod kątem do szczęk). Obrót
  zmienia położenie detalu względem osi maszyny, więc **zmienia program** (to samo co Rotate 0-Point)
  i okno musi to powiedzieć. Przesunięcie wzdłuż szczęk programu nie zmienia.
- **Przewrócenie na inny bok** to nowy setup (Snap-0-Point / Next setup), a nie manipulacja w imadle.
- **Snap do stocka, nie do modelu:** szczęki łapią materiał, który faktycznie jest w imadle. W drugim
  setupie jest to materiał zostawiony przez pierwszy. Odlew o nierównej ścianie łapie się na najdalej
  wystającym punkcie i trzeba o tym uprzedzić.
- **Detal skośny do szczęk** (stock obrócony o dziwny kąt do osi imadła) jest zgłaszany jako błąd.

Osie imadła są bazą do liczenia przesunięć i wysunięć. Gdyby bazą było zero detalu, każda zmiana
zera zmieniałaby przesunięcie.

## Wysunięcie

- **Strona + wartość**, a nie jedna liczba ze znakiem: „X− / X+ w osiach imadła, ile mm”. Wartość
  ujemna oznacza, że koniec detalu jest schowany w szczęce. Jest też opcja „na środku”. Jedna liczba
  ze znakiem („+ z prawej, − z lewej”) myli się z „szczęka wychodzi poza detal”. Nie mówi też, której
  strony dotyczy przy długim detalu, a „prawa” zależy od tego, skąd się patrzy.
- **Zapisane jako zamiar** („X+ wystaje 9 mm”), a przeliczone przesunięcie tylko pokazane. Po zmianie
  naddatku albo stocka z poprzedniego setupu detal zostaje wysunięty tak, jak chciał użytkownik.
- Przy dwóch imadłach wysunięcie liczy się od zewnętrznego końca skrajnego imadła.

Okno: Others > **Manipulate detail** (wysunięcie, Move wzdłuż szczęk zsynchronizowany z wysunięciem,
obrót 90°/180°).

## Etapy

1. **Maszyna i stół:** zero maszyny (REF) jako punkt odniesienia, stół (z rowkami) jako bryła w jego osiach, maszyna wybierana razem z postprocesorem
   (`post/machines.py` zna już Bridgeporta V1000 i Soraluce T35).
   **Zrobione (14.12.2026):** `model/engine/ui machine_table.py`. Maszyna to ta od ostatnio wybranego
   postprocesora. Zna się ją po stole (1200 × 600, rowki 18 × 5 × 100, środkowy w osi stołu) i
   jednej danej: środku powierzchni stołu w REF (Bridgeport zmierzony: X +504,5, Z −211,046; Y −303
   przy stole wyśrodkowanym na przesuwie). Stół rysuje się pod imadłem: góra stołu pod łożem, środek
   stołu pod środkiem wyposażenia. W szczegółach Fixture widać wyliczony preset (zero setupu w REF).
   Osie setupu = osie maszyny (zero nieobrócone wokół Z). Soraluce nie ma jeszcze danych stołu.
2. **Wyposażenie na stole:** imadło (obecne bryły: łoże, prowadnice, korpusy, szczęki 125 × 40,
   komplet 24 listew) postawione na stole z pozycją i obrotem, również na boku. Jedno lub dwa imadła.
3. **Detal w imadle:**
   **Detal pod kątem zrobiony (14.12.2026):** kąt daje zero setupu (Snap-0-Point / Next setup na skośnej
   ścianie), imadło dalej snapuje się do stocka, a miękkie szczęki („Soft jaws cut to the part”) mają
   wycięty kształt detalu (komórki 0,5 mm w górę i 1 mm wzdłuż szczęk: V wzdłuż szczęk dla pręta
   obróconego wokół nich, kieszeń obrysu w czole szczęki dla płytki obróconej w drugą stronę), liczony
   z prawdziwego stocka (z poprzedniego setupu, z pliku albo blok stocka obrócony z zerem). **Move part zrobione (15.12.2026):** Others > Move part (też w menu Fixtures). Wysunięcie jako zamiar:
   koniec X−/X+ i ile mm za skrajną szczęką albo „In the middle”, zapisane na Fixture (`PartOut`) i
   trzymane po zmianie stocka. „Move along X” jest zsynchronizowane z wysunięciem. Wszystkie imadła
   jadą razem ze stołem, więc zmienia się preset, a program nie. Edit vise, Copy vise i okno Fixture
   zostawiają detal tam, gdzie siedzi (wysunięcie przeliczone). Obrót 90°/180°/270° = Rotate 0-Point,
   z ostrzeżeniem, że zmienia program. Dalej w tym etapie: reguły mocowania (snap luźnej szczęki,
   listwy, błąd przy skosie), preset wyliczony z łańcucha. Imadło przestaje być układane wokół stocka.
   **Pen stop zrobione (16.12.2026, user: zamiast ścinać bok w pierwszym mocowaniu):** Others > Pen stop (też w menu Fixtures). Pen T99 na
   początku setupu: zjazd obok gotowej ściany pod czapką (wysokość znajdowana sama), M0, odjazd w bok,
   potem w górę; okno, 3D, lista z oczkiem, Verify, postprocesor Bridgeport. Na razie jeden detal; kilka
   detali naraz (pen dla każdego) razem z kilkoma detalami w wyposażeniu.
4. **Kolizje:** ruchy maszyny przeniesione do osi maszyny i sprawdzone z wyposażeniem i stołem w Play
   i Verify.
   **Zaczęte (14.12.2026, user: „imadła i maszyna dopiero, jeśli ktoś je włączy”):** Fixture można
   wyłączyć (Turn off), a stół włączyć w oknie Fixture (domyślnie wyłączony). Przy włączonym Fixture
   Verify i Play sprawdzają narzędzie (model narzędzia z symulacji do pełnej długości, bez oprawki; Play w trakcie odtwarzania) z bryłami imadeł i
   stołu, na razie w osiach setupu (`fixture_crashes.py`). Tylko narzędzie wzdłuż Z.
5. **Później:** przesuwanie imadła razem z detalem.
   **Prosta wersja zrobiona (14.12.2026, user: „prymitywnie”):** ptaszek „Move the part with the vise”
   w Edit vise. Przesunięcie X/Y wpisane dla imadła przesuwa po stole to jedno imadło razem z detalem
   (user: „przesuwa się to jedno konkretne imadło”). Pozostałe imadła zostają na stole; przesuwają się
   stół i preset (`Fixture.moved`). Ptaszek startuje odznaczony przy każdym otwarciu okna (zapamiętany wyglądał
   jak imadło, którego nie da się przesunąć). Miękkie szczęki: wycięcie zostaje przy detalu, gdy imadło jedzie samo. Każde imadło to osobny obiekt (do 8): Copy vise / Delete vise w
   liście, pozostałe zostają na miejscu, więc da się ustawić np. 4 imadła w kwadrat albo 6. Stół stoi
   pod wyposażeniem w pierwotnym układzie, więc samo przesunięcie imadła przesuwa je po stole. Dalej:
   kilka detali i kilka imadeł naraz, inne wyposażenie (opór stały, płyta, kostka), 5 osi (wyposażenie
   na stole obrotowym obraca się z jego osiami: najpierw musi działać łańcuch 3-osiowy).

## Decyzje i otwarte pytania

**Punkt odniesienia: zero maszyny (REF)** (user 14.12.2026, „mniej punktów zerowych”). Na pionowym
centrum, takim jak Bridgeport V1000, X i Y przesuwa stół, a Z wrzeciennik. Zero maszyny jest więc
położeniem osi, a nie punktem na stole. Imadło przykręcone do stołu jedzie razem ze stołem. Wynika z
tego jedna stała dana maszyny: **gdzie jest środek powierzchni stołu, gdy osie stoją w REF**. To nie
jest kolejny punkt zerowy użytkownika, tylko dana z opisu maszyny wpisywana raz. Korzyści:

- wyliczony preset to te same liczby co w tabeli presetów TNC (współrzędne REF), więc da się je porównać z maszyną;
- zakresy przesuwów i kolizje liczy się w tych samych osiach.

W oknach wyposażenie można stawiać względem środka stołu albo rowka, bo to wygodniejsze niż duże
liczby od REF. Zapisywane jest jednak w osiach maszyny.

**Dane Bridgeporta V1000** (karta katalogowa 2024, do potwierdzenia na egzemplarzu):

- stół 1200 × 600 mm, rowki T 18 × 5 × 100 (szerokość 18, 5 rowków co 100 mm);
- przesuwy X/Y/Z 1020 × 610 × 610 mm, wrzeciono–stół 100–710 mm.

Brakuje (user uzupełni z internetu albo z maszyny):

- położenie środka stołu w REF (X, Y) i wysokość stołu względem REF Z (z wrzeciono–stół 710 mm przy Z w REF);
- położenie rowków względem środka stołu (środkowy rowek w osi stołu?).

Rozstaw rowków 100 mm i szerokość 18 mm user potwierdził na maszynie (14.12.2026). Znany jest też narożnik
przesuwów w REF. Środek stołu da się z niego wyliczyć tylko przy założeniu, że stół jest wyśrodkowany na
przesuwach; dlatego w opisie maszyny środek stołu jest osobną daną, a nie wynikiem. Jak go zmierzyć:

- X: przy wrzecionie skrajnie z lewej odległość osi wrzeciona od lewego końca stołu (środek = X − odległość + 600);
- Y: wrzeciono nad środkowym rowkiem;
- Z: dotknięcie stołu zmierzonym narzędziem przy aktywnym presecie o zerowym Z.

**Imadła zapisane obecną wersją** przechodzą do nowego układu (user). Obecne commity nie były wydane,
więc w praktyce dotyczy to tylko plików testowych.

**Otwarte:** czy preset ma być tylko wyliczany, czy też wpisywany (gdy operator zna położenie imadła
na stole albo zmierzył preset na maszynie)?

## Co zostaje z obecnego kodu

Bryły imadła i komplet listew (`model/fixtures.py`: łoże, prowadnice, korpusy, szczęki, listwy),
rysowanie (`ui/fixtures.draw`), wpisy w liście projektu i okna listew. Zmienia się źródło położenia:
ze stołu maszyny zamiast ze stocka. Do zmiany przy etapie 3: osobne przesuwanie każdej szczęki w
X/Y/Z znika (stała szczęka to baza, luźna robi snap), szczęce zostaje tylko listwa; pola
„Stock out at X−/X+” w Edit vise przechodzą do Manipulate detail jako strona + wartość.
