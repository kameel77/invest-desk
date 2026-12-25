# Model ML do prognozowania rynku: dane, trening, oczekiwania, bramki

**Data:** 2026-12-23
**Status:** model ryzyka w paper tradingu, ranking dużych spółek US odpadł (sekcje 12 i 13)
**Zakres:** badanie i paper trading. Dokument nie jest rekomendacją inwestycyjną.

Oznaczenia: **[F]** fakt sprawdzony w źródle lub w repo, **[Z]** założenie, **[O]** moja ocena.

---

## 1. Wniosek

1. **Nie trenować modelu, który zgaduje kurs lub kierunek rynku.** Trenować dwa modele: ryzyka (zmienność i korelacje, dobrze przewidywalne) oraz rankingu spółek (która będzie lepsza od innych w następnym miesiącu, przewidywalne słabo).
2. **Punktem odniesienia jest szeroki ETF kupiony i trzymany**, przy tym samym poziomie ryzyka. Model, który go nie bije po kosztach i podatku, nie ma wartości, nawet jeśli zarabia.
3. **Zysk maksymalizujemy w kolejności:** poziom ryzyka → podatek i koszty → dopiero na końcu prognozy. Pierwsze dwa dają wynik pewny, trzeci niepewny.
4. **Szansa, że model rankingowy przejdzie uczciwą bramkę: 10–20% [O].** Dlatego plan jest ułożony tak, żeby tanio odpaść wcześnie.
5. **Pilne: Stooq zapowiada wyłączenie darmowych danych historycznych 1 stycznia 2027 [F].** Pliki trzeba pobrać przed tą datą (sekcja 4.1).

---

## 2. Co już wiemy z tego repo [F]

| Badanie | Wynik | Lekcja dla ML |
|---|---|---|
| Trend + momentum | -2,02% poza próbką; fałd 5: trening +24,31%, test -22,86% | Nawet prosty dobór parametrów się przeucza. Model z setkami parametrów przeuczy się łatwiej |
| Rewersja GPW | ujemna we wszystkich 12 wariantach przy 0,35% prowizji | Koszt decyduje o wyniku |
| Rewersja US, 20 lat | +0,43% na transakcji, ale akcje +0,78%, ETF-y -0,14% | Przewaga siedzi tam, gdzie próba jest skażona survivorship bias |
| Rewersja US z filtrem SMA200 | 5/6 kryteriów, NO-GO; CAGR 3,2% wobec 9,1% SPY | Poprawa ryzyka nie zastępuje zwrotu |
| M1, trend na ETF | CAGR 7,26%, MDD -14%, Sharpe 0,79 wobec 0,64 SPY; kryterium CAGR ≥ SPY - 2 pp niespełnione (próg 9,16%) | Najlepsza jakość ryzyka w repo, ale 4/5 kryteriów, czyli NO-GO |

**Do ponownego użycia:** model kosztów (`app/costs.py`), block bootstrap i bramki (`tools/run_hypotheses.py`), symulatory (`app/portfolio_sim.py`, `app/etf_sim.py`), testy i CI.

**Czego brakuje:** próba to 52 dzisiejsze spółki i ETF-y. Do rankingu potrzeba setek spółek, razem z tymi, które upadły.

---

## 3. Co mówią badania

| Ustalenie | Źródło | Konsekwencja |
|---|---|---|
| Sieci neuronowe tłumaczą ok. 0,33–0,40% zmienności miesięcznych zwrotów spółek (R² poza próbką) | Gu, Kelly, Xiu 2020 (liczba za źródłem wtórnym) | Pojedyncza prognoza to prawie szum. Zarabia się na setkach małych przewag |
| Ok. 200 opublikowanych anomalii: mediana 48 pb/mies. do 2005 r., ale **7 pb/mies. po 2005 r. bez mikrospółek**, przed kosztami | [Chen, Welch 2026](https://arxiv.org/abs/2607.06502) | Na dużych spółkach US znane sygnały są praktycznie zużyte |
| Zyski strategii deep learning pochodzą głównie z mikrospółek, spółek w kłopotach i okresów wysokiej zmienności; koszty dalej je obniżają | [Avramov, Cheng, Metzker 2023](https://econpapers.repec.org/RePEc:inm:ormnsc:v:69:y:2023:i:5:p:2587-2619) | Backtest bez filtra płynności pokaże zysk, którego nie da się zrealizować |
| Gotowe modele bazowe szeregów czasowych (Chronos, TimesFM) na ogół wypadają słabo i nie biją stale mocnych benchmarków | [Rahimikia, Ni, Wang 2025/2026](https://arxiv.org/abs/2511.18578) | Nie zaczynać od „GPT dla giełdy” |
| LLM-y pamiętają dane finansowe z okresu treningu | [Lopez-Lira, Tang, Zhu 2025](https://arxiv.org/html/2504.14765v2) | Backtest „LLM czyta newsy z 2019 r.” jest nieważny. Uczciwy test tylko w przód |
| Skalowanie pozycji zmiennością nie podnosi stale Sharpe poza próbką | [Cederburg i in. 2020](https://ideas.repec.org/a/eee/jfinec/v138y2020i1p95-117.html) | Model ryzyka służy do trzymania profilu, nie do zarabiania |

---

## 4. Dane

### 4.1. Do zrobienia przed 1 stycznia 2027

[stooq.com/db/h](https://stooq.com/db/h/) podaje: *„As of January 1, 2027, data from this site will no longer be made available at all. No options for paid data access are planned.”* (kopia strony z 22.12.2026).

| Plik (ASCII, dzienne) | Rozmiar | Po co |
|---|---|---|
| Poland | 198 MB | Główne darmowe źródło długiej historii GPW |
| U.S. | 605 MB | Tani test wstępny modelu |
| World | 224 MB | Indeksy, waluty, surowce |
| Macroeconomy | 0,9 MB | Dane makro |
| Poland godzinowe | 34 MB | Opcjonalnie, szacowanie poślizgu |

Licencja: tylko użytek osobisty. **Repo jest publiczne, więc pliki trafiają do `data/` (jest w `.gitignore`), nigdy do gita.** Nie sprawdzono, czy zbiór zawiera spółki wycofane z obrotu; to pierwsza rzecz do sprawdzenia po pobraniu.

### 4.2. Jakich danych potrzebujemy

| Warstwa | Zawartość | Wartość dla modelu [O] | Kiedy |
|---|---|---|---|
| Ceny dzienne OHLCV + zdarzenia (splity, dywidendy) | Wszystkie spółki, **także wycofane**, min. 15–20 lat | Krytyczna | Faza 1 |
| Skład indeksów i uniwersum w czasie | Kto był notowany i płynny danego dnia | Krytyczna | Faza 2 |
| Fundamenty **point-in-time** | Wartości z dnia publikacji, nie po korektach | Wysoka | Faza 2 |
| Makro, waluty, surowce, nastroje | Szczegóły w sekcji 4.4 | Średnia, głównie dla modelu ryzyka | Faza 1 |
| Transakcje insiderów, 13F, krótka sprzedaż | Kto kupuje i sprzedaje | Średnia | Faza 2, jeśli jest w pakiecie |
| Rewizje prognoz analityków | Zmiany oczekiwań | Wysoka, ale droga | Pominąć na starcie |
| Tekst (raporty, ESPI/EBI, newsy) | Cechy wyciągane przez LLM | Niepewna | **Zbierać od teraz**, używać za 12+ mies. |
| Intraday, arkusz zleceń | Dane minutowe i tickowe | Niska przy naszym horyzoncie | Nie kupować |
| Dane alternatywne (karty, satelity) | | Cena poza skalą projektu | Nie kupować |

Każdy rekord musi mieć dwie daty: okres, którego dotyczy, i **moment, w którym stał się publiczny**. Model widzi tylko drugą. Bez tego każdy backtest na fundamentach jest zawyżony.

### 4.3. Skąd i za ile

Ceny sprawdzone 2026-12-23; PLN po kursie NBP z 22.12.2026 (4,1351).

| Źródło | Zakres | Koszt | Ocena |
|---|---|---|---|
| **[Sharadar](https://sharadar.com/subscribe), pełny pakiet** | US: fundamenty point-in-time, ceny, insiderzy, 13F, skład S&P 500, spółki wycofane, od lat 90. | $69/mies. lub $499/rok (ok. 2 060 zł) | **Pierwszy wybór dla US.** Plan roczny pozwala zachować pobrane dane po wygaśnięciu (wg strony dostawcy; potwierdzić w regulaminie) |
| [Norgate Platinum](https://norgatedata.com/stockmarketpackages.php) | US od 1990: ceny, spółki wycofane, historyczny skład indeksów; fundamenty tylko bieżące | $630/rok (ok. 2 610 zł) | Dobre ceny, brak historii fundamentów |
| [EODHD](https://eodhd.com/pricing) | Ponad 70 giełd, w tym GPW | $19,99/mies. ceny; $99,99/mies. całość | Jedyny sprawdzony kandydat na GPW z API, ale patrz niżej |
| SEC EDGAR | Sprawozdania US z datą złożenia | 0 | Darmowa alternatywa dla fundamentów, dużo czyszczenia |
| FRED / ALFRED | Makro US, ALFRED z wersjami historycznymi | 0 | Używać ALFRED, nie FRED, dla danych rewidowanych |
| NBP, GUS, ECB, Eurostat | Makro PL i UE | 0 | Uzupełnienie |
| [Open Source Asset Pricing](https://github.com/mk0417/open-asset-pricing-download) | Ponad 200 gotowych cech i portfeli czynników US | 0 | Kontrola, czy nasze cechy liczą się dobrze. Nie nadaje się do handlu na żywo |
| Yahoo (obecne) | 52 instrumenty | 0 | Zostaje do dashboardu. Brak spółek wycofanych |

**Test EODHD dla GPW [F]:** 618 aktywnych i 425 wycofanych akcji, PGNiG ma historię 2005–2022. Dwa problemy: (1) dla PGNiG `adjusted_close` jest równe `close` w całym okresie, mimo że spółka wypłacała dywidendy, więc zwroty są zaniżone; (2) wśród wycofanych nie znalazłem po nazwie m.in. Ganta, Petrolinvestu ani Elektrimu. Brak bankrutów zawyża backtest. Przed zakupem porównać z plikami Stooq i [archiwum wykluczeń GPW](https://www.gpw.pl/zawieszenia-i-wykluczenia-archiwum).

### 4.4. Dane spoza spółek: waluty, surowce, makro, nastroje

**Zasada:** zbieramy szeroko, do modelu wpuszczamy wąsko. Jedna wartość makro w danym miesiącu jest taka sama dla wszystkich spółek, więc 20 lat to tylko 240 obserwacji, a nie 240 tys. jak przy cechach 1000 spółek. Sto wskaźników na 240 miesiącach zawsze znajdzie wzór, który nie istnieje.

**Co mówią badania [F]:**

- [Goyal, Welch, Zafirov 2024](https://ideas.repec.org/a/oup/rfinst/v37y2024i11p3490-3557..html): z 29 nowszych wskaźników prognozujących rynek ponad 1/3 straciła istotność nawet w próbie, a połowa pozostałych działa słabo poza próbką. Kilka nadal działa rozsądnie.
- [Fan, Jahan-Parvar 2009](https://mpra.ub.uni-muenchen.de/15670/): zmiany ceny spot ropy zapowiadały późniejsze zwroty w niespełna 1/5 z 49 branż US. Dla cen kontraktów terminowych dowody były słabe. Dokument roboczy, stare dane.
- [Replikacja Gu, Kelly, Xiu](https://www.nicolasrapanos.com/post/empirical-asset-pricing-via-machine-learning) bez iloczynów cech spółek i makro osiągnęła R² podobne do oryginału. Pojedynczy wpis autora, nie recenzowane badanie.

**Trzy zastosowania, w kolejności pewności [O]:**

1. **Model A (ryzyko):** VIX, spready kredytowe i warunki finansowe jako stan rynku.
2. **Model B (ranking):** makro tylko przez wrażliwość spółki, np. `beta spółki do ropy × zmiana ceny ropy`. Taka cecha różni się między spółkami, więc daje się testować.
3. **Rozliczenie w PLN:** USD/PLN i EUR/PLN wchodzą do wyniku zawsze, niezależnie od tego, czy cokolwiek prognozują.

Prognozowania kierunku całego rynku z makro nie robimy.

| Grupa | Na co patrzą analitycy | Pierwszy zestaw | Źródło i historia |
|---|---|---|---|
| Stopy i krzywa | Koszt pieniądza, oczekiwania recesji | 10L-3M, realna 10L, 10L PL | FRED: `T10Y3M` od 1982, `DFII10` od 2003, `IRLTLT01PLM156N` od 2001 (mies.) |
| Inflacja | Presja na stopy i marże | Oczekiwana 10L | FRED: `T10YIE` od 2003 |
| Kredyt | Stres, zwykle widoczny przed akcjami | Baa-10L, excess bond premium | FRED: `BAA10Y` od 1986; [Fed EBP](https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv) od 1973 |
| Płynność i warunki finansowe | Ile pieniądza jest w systemie | NFCI; bilans Fed pomocniczo | FRED: `NFCI` od 1971, `WALCL` od 2002 |
| Gospodarka | Kierunek wzrostu | Wnioski o zasiłek, reguła Sahm, ankieta kredytowa banków | FRED: `ICSA` od 1967, `SAHMREALTIME` od 1959, `DRTSCILM` od 1990 |
| Waluty | Wynik eksporterów, przepływy na rynki wschodzące | USD (indeks), USD/PLN, EUR/PLN | FRED: `DTWEXBGS` od 2006; [API NBP](https://api.nbp.pl/en.html) od 2002 |
| Energia | Koszty i marże | Brent, gaz US, gaz UE, węgiel | FRED: `DCOILBRENTEU` od 1987, `DHHNGSP` od 1997, `PNGASEUUSDM` i `PCOALAUUSDM` od 1992 (mies.) |
| Metale | Cykl przemysłowy, ucieczka do bezpieczeństwa | Miedź, złoto, srebro | FRED: `PCOPPUSDM` od 1992 (mies.); dzienne ze Stooq |
| Zmienność i nastroje | Strach i chciwość | VIX, indeks niepewności polityki | FRED: `VIXCLS` od 1990, `USEPUINDXD` od 1985 |
| Pozycjonowanie | Gdzie jest tłok | Pozycje spekulantów na kontraktach | [CFTC COT](https://cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm) od 1986 |
| Wewnętrzny stan rynku | Czy wzrost jest szeroki | % spółek nad SMA200, rozrzut zwrotów, średnia korelacja | Liczone z cen, które i tak mamy |
| Wycena rynku | Oczekiwany zwrot długoterminowy | Tylko do założeń profilu, nie do sygnału | Do ustalenia |
| Kalendarz | Wyniki, posiedzenia banków centralnych | Znane z góry daty jako cecha ryzyka | Do ustalenia |

**Mapa wrażliwości GPW [Z], do sprawdzenia na danych, nie do wpisania na sztywno:** KGHM: miedź, srebro, USD/PLN. Orlen: ropa, marża rafineryjna, gaz. JSW: węgiel koksowy. PGE, Tauron, Enea: ceny energii, węgiel, CO2. Banki: stopy NBP i krzywa. Eksporterzy: EUR/PLN. Handel: płace i konsumpcja.

**Pułapki znalezione przy sprawdzaniu [F]:**

- FRED od kwietnia 2026 udostępnia tylko 3 lata popularnego spreadu high yield (`BAMLH0A0HYM2`, dziś od 2023-12-26). Do treningu używamy `BAA10Y` i EBP.
- Miesięczne ceny miedzi, gazu UE i węgla z FRED to średnie z miesiąca, nie ceny z ostatniego dnia. Do momentum i wrażliwości potrzebne są dane dzienne.
- EBP jest korygowany wstecz, NFCI także **[O]**. Potrzebne są wersje z danego dnia (ALFRED, gdy je ma) albo zapisywanie własnych kopii od teraz. Bez tego backtest jest zawyżony.
- COT podaje stan na wtorek, a publikacja następuje później. Używać daty publikacji.
- Darmowego źródła długiej historii cen energii z TGE i uprawnień CO2 nie potwierdzono. Historia WIBOR jest na zapytanie w [GPW Benchmark](https://www.gpwbenchmark.pl/en-dane-historyczne).
- Rodzina `driver` w `app/hypotheses.py` nie sprawdza znaku korelacji ani kierunku surowca (README, sekcja wyników). Nie jest dowodem za ani przeciw i nie nadaje się do ponownego użycia bez przepisania.

**Reguła wpuszczania do modelu (zapisana przed testami):**

1. Najpierw model na samych danych spółek. To punkt odniesienia.
2. Każdą grupę dodajemy w całości i osobno, z zapisanym wcześniej uzasadnieniem ekonomicznym i oczekiwanym znakiem.
3. Grupa zostaje, jeśli poprawia wynik netto poza próbką w obu połowach okresu. Inaczej wypada.
4. Limit na start: ok. 12 szeregów w modelu A i ok. 10 cech wrażliwości w modelu B.
5. Każda próba trafia do rejestru i podnosi próg Deflated Sharpe.

**Poza spółkami i makro, w kolejności opłacalności [O]:** rewizje prognoz analityków (wartościowe, ale drogie), insiderzy i krótka sprzedaż, powiązania dostawca-odbiorca, tekst komunikatów. Dane z kart, satelitów i arkusza zleceń pomijamy.

---

## 5. Modele

### 5.1. Model A: ryzyko (budować na pewno)

- **Prognozuje:** zmienność i korelacje na następny miesiąc.
- **Metoda:** HAR/EWMA jako punkt odniesienia, LightGBM jako pretendent, macierz kowariancji ze skurczeniem (Ledoit-Wolf).
- **Do czego:** wielkość pozycji tak, by portfel trzymał zadane ryzyko.
- **Test:** błąd QLIKE poza próbką niższy niż EWMA; zrealizowana zmienność w paśmie ±20% celu.
- **Dane:** darmowe.

### 5.2. Model B: ranking spółek (hipoteza do obalenia)

- **Prognozuje:** pozycję spółki w rankingu zwrotów na następny miesiąc względem sektora, nie cenę.
- **Uniwersum:** ok. 1000 najpłynniejszych spółek US, ustalane osobno dla każdego miesiąca.
- **Cechy, 40–80:** momentum 12-1, krótkoterminowe odwrócenie, zmienność, płynność, wycena, rentowność, jakość zysków, wzrost aktywów, zadłużenie, emisje i skupy akcji, insiderzy oraz wrażliwość na surowce, waluty i stopy (sekcja 4.4). Standaryzowane przekrojowo co miesiąc.
- **Metoda, w tej kolejności:** (1) średnia rang znanych czynników, (2) elastic net, (3) LightGBM z rankingiem, (4) mała sieć tylko wtedy, gdy (3) bije (2).
- **Zasada:** jeśli LightGBM nie bije średniej rang, używamy średniej rang.
- **Obliczenia:** wystarczy laptop. Zmierzone: 300 tys. wierszy × 100 cech, 300 drzew, 6,3 s na 4 rdzeniach. GPU nie jest potrzebne.

### 5.3. Wariant B-PL: małe i średnie spółki GPW

Argumenty za **[O]**: badania pokazują, że przewagi przetrwały głównie tam, gdzie duży kapitał się nie mieści. Mały portfel tam się mieści. Dochodzi 0% prowizji u brokera typu XTB i możliwe zwolnienie podatkowe w OKI (sekcja 7).

Argumenty przeciw: spready, mało spółek (słabsza statystyka), jakość danych. Dlatego drugi w kolejności, po sprawdzeniu metody na US.

### 5.4. Tekst i LLM: tylko w przód

Od teraz zapisywać komunikaty ze znacznikiem czasu pobrania. LLM zamienia tekst na cechy (zmiana prognozy, ton, typ zdarzenia), nie na decyzję. Pierwsza ocena po 12 miesiącach zbierania. Archiwum tego typu trudno odtworzyć później, a zbieranie prawie nic nie kosztuje.

### 5.5. Czego nie robić

- LSTM lub transformer na samych świecach jednej spółki: kilka tysięcy skorelowanych obserwacji, gwarantowane przeuczenie.
- Reinforcement learning do handlu: uczy się błędów symulatora.
- Day trading i kryptowaluty: koszt i konkurencja nie do przebicia przy tej skali.

---

## 6. Trening i walidacja

1. **Walk-forward:** trening na rosnącym oknie, walidacja 2 lata, test 1 rok, przesunięcie o rok. Nigdy losowy podział.
2. **Purging i embargo:** odstęp między treningiem a testem co najmniej tak długi, jak horyzont prognozy.
3. **Skarbiec:** ostatnie 3 lata nieużywane do żadnej decyzji, otwierane raz.
4. **Rejestr prób:** każdy wariant zapisany z datą i wynikiem. Z 200 wariantów bez żadnej przewagi najlepszy pokaże w 15-letnim teście Sharpe ok. 0,7, czysto przypadkiem. Dlatego raportujemy Deflated Sharpe Ratio z liczbą prób.
5. **Testy negatywne:** model na przetasowanych etykietach musi pokazać zero. Cecha opóźniona o dodatkowy miesiąc nie może dramatycznie zmienić wyniku. Celowo wstrzyknięty przeciek musi zostać wykryty.
6. **Portfel:** long-only, 30–50 spółek, bufor zmian (kupno z top 10%, sprzedaż po wypadnięciu z top 30%), limity na spółkę i sektor, bez dźwigni.

### Bramka modelu B (zapisana przed uruchomieniem, wszystkie wymagane)

| # | Kryterium | Próg |
|---|---|---|
| 1 | Nadwyżka netto nad ETF-em i nad równoważonym uniwersum, 90% CI (block bootstrap) | dolna granica > 0 |
| 2 | Information ratio po kosztach | ≥ 0,4 |
| 3 | LightGBM wobec średniej rang | lepszy netto, inaczej wdrażamy średnią rang |
| 4 | Koszty ×2 | nadwyżka ≥ 0 |
| 5 | Deflated Sharpe Ratio | ≥ 0,95 |
| 6 | Obie połowy okresu osobno | nadwyżka > 0 |
| 7 | MDD | w limicie wybranego profilu |
| 8 | Skarbiec, jedno otwarcie | nadwyżka > 0 |

**Ograniczenie, którego nie da się obejść:** przy information ratio 0,5 potrzeba ok. 25 lat wyników, by potwierdzić przewagę (5% błędu, 80% mocy). Paper trading przez 6–12 miesięcy sprawdza wykonanie, koszty i zgodność z backtestem. Nie dowodzi, że model zarabia.

---

## 7. Co możemy osiągnąć

### 7.1. Profil ryzyka wyznacza wynik

Symulacja Monte Carlo: 40 000 ścieżek, 10 lat, gotówka 3,75%, rozkład t z 5 stopniami swobody, przed podatkiem. Sharpe 0,5 to założenie dla rozsądnego, zdywersyfikowanego portfela **[Z]**. Miesiące są niezależne, więc realne obsunięcia mogą być głębsze.

| Profil | Zmienność roczna | CAGR, mediana | CAGR, słaby scenariusz (5%) | Typowe maks. obsunięcie | Złe obsunięcie (5%) |
|---|---|---|---|---|---|
| Ostrożny | 6% | 6,8% | 3,5% | -8% | -15% |
| Zrównoważony | 10% | 8,6% | 3,1% | -15% | -27% |
| Dynamiczny | 16% | 11,1% | 2,1% | -25% | -44% |

Wartość modelu widać w podniesieniu Sharpe: przy profilu zrównoważonym wzrost z 0,5 do 0,7 to CAGR 10,8% zamiast 8,6%. Taki skok byłby bardzo dobrym wynikiem.

### 7.2. Scenariusze dla modelu B [O]

| Scenariusz | Szansa | Efekt na części aktywnej |
|---|---|---|
| Brak przewagi po kosztach | 80–90% | 0; zostają model ryzyka, dane i pipeline |
| Umiarkowana przewaga | 8–15% | +1–2 pp rocznie |
| Dobra przewaga | 2–5% | +3–4 pp rocznie |

Część aktywna to maks. 10–20% portfela. Przy 20% udziału i +3 pp daje to +0,6 pp na całości.

### 7.3. Próg opłacalności

| Kapitał części aktywnej | Koszt danych $499 jako % kapitału | Zysk z +2 pp rocznie |
|---|---|---|
| 25 000 zł | 8,3% | 500 zł |
| 50 000 zł | 4,1% | 1 000 zł |
| 100 000 zł | 2,1% | 2 000 zł |
| 250 000 zł | 0,8% | 5 000 zł |

Poniżej ok. 100 tys. zł części aktywnej projekt nie zwraca się finansowo w rozsądnym czasie. Może mieć sens jako nauka lub produkt, ale to trzeba nazwać wprost.

### 7.4. Podatek i koszty: pewny zysk

- **IKE i IKZE:** brak podatku od zysków przy rebalansowaniu. [Limity 2027](https://www.bankier.pl/wiadomosc/Podano-limity-IKE-IKZE-OIPE-na-2027-rok-Ponad-72-tys-zl-bez-podatku-Belki-9224242.html): IKE 30 099 zł, IKZE 12 039,60 zł (18 059,40 zł przy działalności gospodarczej). Strategia o dużym obrocie powinna działać tu.
- **OKI od 1 stycznia 2027** ([Dz.U. 2026 poz. 1098](https://api.sejm.gov.pl/eli/acts/DU/2026/1098/text.pdf)): bez podatku Belki. Zwolnienie do 100 tys. zł obejmuje aktywa kwalifikowane, głównie polskie. **ETF-y na MSCI World czy S&P 500 [płacą 0,85% wartości w 2027 r. od pierwszej złotówki](https://etfkalkulator.pl/blog/oki/index.html).** Wspiera to wariant B-PL.
- **Zwykły rachunek:** przy 8% brutto coroczne realizowanie zysku daje 6,5% netto. Kupno i trzymanie przez 20 lat daje 7,1% netto. Model musi najpierw odrobić te 0,6 pp.
- **Przewalutowanie 0,5%** na transakcję w XTB przekreśla comiesięczną rotację spółek US z konta w PLN.

---

## 8. Plan i punkty odcięcia

| Faza | Zakres | Koszt danych | Warunek przejścia |
|---|---|---|---|
| **0. Zabezpieczenie danych** | Pobrać Stooq do 31.12.2026; sprawdzić kompletność; zacząć zapisywać komunikaty | 0 | Pliki zweryfikowane |
| **1. Model ryzyka + tani test** | Model A; magazyn Parquet/DuckDB z datą publikacji; model B na cenach ze Stooq, potem osobno z grupami z sekcji 4.4 | 0 | Nadwyżka netto > 0 na danych, które zwykle zawyżają wynik |
| **2. Właściwe badanie** | Sharadar, fundamenty, pełna bramka z sekcji 6 | ok. 2 060 zł | 8/8 kryteriów |
| **3. Paper trading** | 6–12 miesięcy, wpięcie w istniejący dashboard | 0 | Zgodność z backtestem, poślizg w założeniach |
| **4. Mały kapitał** | 5% portfela, potem do 20% | | Osobna decyzja; automatyczny stop przy przekroczeniu MDD profilu |

Faza 1 działa w jedną stronę: porażka kończy temat bez wydatków, sukces niczego nie dowodzi, tylko uzasadnia zakup danych.

### Struktura w repo

```
research/
  data/        # loadery, schemat z available_from, kontrole jakości
  models/      # risk.py, ranker.py
  validation/  # purged walk-forward, block bootstrap, rejestr prób; DSR w rank_study.py
```

Koszty i bramki wspólne z `app/costs.py` i `tools/run_hypotheses.py`. Zależności badawcze w osobnym `requirements-research.txt`, żeby nie obciążać serwera.

---

## 9. Główne ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| Przeuczenie | Rejestr prób, skarbiec, DSR, prosty punkt odniesienia |
| Przeciek z przyszłości | `available_from`, purging, testy negatywne w CI |
| Survivorship bias | Dane z wycofanymi spółkami; wynik fazy 1 nigdy nie jest dowodem |
| Zanik przewagi | Coroczna ponowna ocena bramki, automatyczny stop |
| Licencje danych | Użytek osobisty, dane poza publicznym repo. Produkt dla klientów wymaga licencji komercyjnych i analizy prawnej |
| Koszt czasu | Punkty odcięcia po każdej fazie |

---

## 10. Decyzje do podjęcia

1. **Profil ryzyka:** maksymalne obsunięcie, które wytrzymasz bez sprzedaży: -15%, -27% czy -44%?
2. **Kapitał części aktywnej:** powyżej czy poniżej 100 tys. zł? Od tego zależy, czy faza 2 ma sens finansowy.
3. **Cel:** inwestowanie własnych pieniędzy czy zalążek produktu? Produkt zmienia licencje, prawo i wybór danych.

---

## 11. Stan fazy 1 (2026-12-23)

**Gotowe:** katalog 21 serii makro z datą publikacji, pobieranie z FRED, Fed i NBP, magazyn z kopią każdego pobrania, kontrola archiwów Stooq, model ryzyka z walidacją i rejestrem prób (`reports/research_trials.jsonl`).

**Pierwszy wynik modelu ryzyka [F].** Kryteria zapisano w `research/risk_study.py` i w commicie przed pierwszym uruchomieniem. Dane: S&P 500, NASDAQ i ropa WTI, próbka z pakietu `arch`. Test poza próbką 2005–2015, 130 okresów miesięcznych. Ostatnie 3 lata nie zostały użyte.

| Model | Błąd QLIKE (niżej lepiej) | Różnica do EWMA, 90% CI |
|---|---|---|
| EWMA (punkt odniesienia) | 0,274 | |
| Zmienność z 60 dni (dziś w M1) | 0,278 | [-0,031; +0,041] |
| **HAR (wybrany)** | **0,232** | **[-0,071; -0,015]** |
| LightGBM | 0,230 | [-0,080; -0,010] |

- Wszystkie 3 kryteria spełnione. LightGBM nie jest istotnie lepszy od HAR, więc zostaje prostszy HAR.
- Portfel z celem 10% zrealizował 10,2% zmienności.
- Maksymalne obsunięcie: -24,3% wobec -30,5% przy stałym udziale o tej samej zmienności. EWMA daje tu praktycznie to samo (-24,0%), więc niższe obsunięcie pochodzi ze skalowania pozycji, a nie z lepszego modelu.

**Czego to nie dowodzi:** trzy instrumenty, w tym dwa bardzo podobne indeksy bez dywidend, bez kosztów zmian pozycji. Decyzję o użyciu modelu podejmujemy po przebiegu na koszyku ETF.

**Nie sprawdzono na żywo:** pobierania z FRED, Fed, NBP i Yahoo oraz prawdziwych plików Stooq. Środowisko, w którym powstał kod, nie ma do nich dostępu; testy używają podstawionych odpowiedzi.

### Test rankingu: opis (wyniki w sekcji 12)

`python -m tools.run_rank_test data/stooq/d_us_txt.zip` (plik U.S. ze Stooq). Zasady i kryteria są w `research/rank_study.py` i trafiły do repo przed uruchomieniem na danych rynkowych.

- **Portfel:** 1000 spółek US o największym obrocie w danym miesiącu, do 50 pozycji po równo, kupno z top 10% rankingu, sprzedaż po wypadnięciu z top 30%, wejście dzień po sygnale, koszt 0,10% na stronę.
- **Modele:** średnia rang 8 cech cenowych (domyślny), regresja liniowa, LightGBM. Opcja `--drivers` dodaje wrażliwość spółki na ropę, dolara i stopę realną. Bardziej złożony model zastępuje średnią rang tylko przy istotnej przewadze.
- **Kryteria, wszystkie wymagane:** (1) wynik netto powyżej uniwersum i ETF-u, (2) powyżej uniwersum w obu połowach okresu, (3) powyżej uniwersum przy kosztach ×2.
- **Odstępstwa od sekcji 5.2:** brak neutralizacji sektorowej (Stooq nie podaje sektorów); regresja ze stałym skurczeniem zamiast elastic net, żeby nic nie stroić.
- **Bez filtra ceny akcji:** ceny w archiwum są przeliczone po późniejszych splitach, więc taki filtr zdradzałby przyszłość.

**Ile wart jest werdykt [F, symulacja].** Szansa przejścia bramki zależnie od prawdziwej nadwyżki netto. Założenia: 12–17 lat testu, odchylenie od uniwersum 5–8% rocznie.

| Prawdziwa nadwyżka rocznie | Szansa przejścia |
|---|---|
| -2 pp | 1–6% |
| 0 (czysty szum) | 18–22% |
| +2 pp | 51–72% |
| +4 pp | 78–98% |

Przy szansie wyjściowej 15% zaliczony test podnosi ją do ok. 35%, a niezaliczony obniża do ok. 7% **[O]**. Brak upadłych spółek w archiwum dodatkowo zawyża wynik. Zaliczenie uzasadnia więc zakup danych, a nie inwestowanie.

---

## 12. Wyniki na danych rynkowych (2026-12-24)

### 12.1. Model ryzyka na koszyku ETF: GO [F]

SPY, TLT, GLD, EEM, DBC. Test 2012-12 – 2023-10, 130 okresów, ostatnie 3 lata nieużyte.

| Model | QLIKE | Różnica do EWMA, 90% CI |
|---|---|---|
| EWMA | 0,305 | |
| Zmienność z 60 dni (dziś w M1) | 0,351 | [-0,020; +0,143] |
| HAR | 0,270 | [-0,063; -0,011] |
| **HAR + VIX i spread kredytowy (wybrany)** | **0,250** | **[-0,085; -0,031]** |

3 z 3 kryteriów. Dane makro istotnie poprawiają prognozę ryzyka. Zmienność portfela 10,4% przy celu 10%. **Obsunięcia nie poprawiają się** (-21,7% wobec -19,9% przy stałym udziale o tej samej zmienności), więc model trzyma profil ryzyka, ale nie zwiększa zysku.

### 12.2. Ranking na dzisiejszych spółkach S&P 500 i S&P 600: wynik nieważny [F]

Stooq odrzuca połączenia ze środowiska badawczego, więc użyto Yahoo (1075 spółek, `tools/fetch_us_stocks.py`). Regresja pokazała 19,5% rocznie wobec 9,1% SPY i +5,9 pp nad uniwersum, formalnie 3 z 3 kryteriów. To artefakt:

- W próbie są tylko spółki, które dziś należą do indeksu. Na **losowym rynku bez żadnej przewidywalności** taka próba dawała regresji średnio +14 pp rocznie i zaliczała test w 21 z 21 symulacji. Pełna próba: 0 z 21.
- Najsilniejszą cechą była mała płynność (+10,7 pp), czyli kupowanie małych spółek, o których z góry wiadomo, że trafią do indeksu. Bez niej przewaga regresji przestaje być istotna (+3,0 pp, CI od -1,5 do +7,4).
- Średnia rang bez uczenia przegrała z uniwersum o 5,5 pp.

Program odrzuca teraz takie dane, a placebo jest stałym testem. Warunek dodano po pierwszym przebiegu; może on tylko zaostrzyć werdykt.

### 12.3. Klasyczny ranking na danych z upadłymi spółkami: ODPADA [F]

Portfele Kennetha Frencha z bazy CRSP, duże spółki US, 2006-01 – 2023-10, ostatnie 3 lata nieużyte. Zasady zapisane w `research/factor_study.py` przed pobraniem danych.

| Portfel | CAGR | Maks. obsunięcie | Nadwyżka nad rynkiem | 90% CI |
|---|---|---|---|---|
| Trend | 7,7% | -52% | -1,1 pp | [-4,1; +1,7] |
| Niska zmienność | 10,0% | -36% | +0,2 pp | [-3,0; +3,5] |
| Tania wycena | 5,9% | -63% | -1,8 pp | [-6,6; +3,1] |
| Rentowność | 11,2% | -46% | +1,8 pp | [+0,6; +3,0] |
| Niskie inwestycje | 9,4% | -55% | +0,4 pp | [-2,1; +3,0] |
| **Wszystkie razem (test właściwy)** | **9,1%** | **-50%** | **-0,1 pp** | **[-1,6; +1,4]** |
| Rynek | 9,2% | -50% | | |

0 z 3 kryteriów. Rentowność wygląda najlepiej, ale wybrano by ją po fakcie z pięciu; po korekcie na liczbę prób DSR = 0,88, poniżej progu 0,95. To najwyżej hipoteza do sprawdzenia w przód. Test obejmuje klasyczny ranking, nie modele uczone; te wymagałyby płatnych danych.

### 12.4. Decyzje [O]

1. **Nie wdrażać rankingu dużych spółek US i nie kupować Sharadar.** Szansę na opłacalną przewagę oceniam teraz na ok. 5%.
2. **Model ryzyka jest kandydatem do wdrożenia** zamiast zmienności z 60 dni, najpierw w paper tradingu.
3. **Otwarta pozostaje jedna hipoteza rankingu: małe i średnie spółki GPW** (sekcja 5.3). Wymaga pliku Poland ze Stooq, pobranego ręcznie do 31 grudnia. Najpierw `tools/verify_stooq.py`: jeśli nie ma w nim wycofanych spółek, testu nie da się zrobić uczciwie.
4. Rdzeń portfela bez zmian: szeroki ETF.

### 12.5. Test GPW: gotowy, zasady zapisane przed danymi (2026-12-24)

```bash
.venv/bin/python -m tools.verify_stooq data/stooq/d_pl_txt.zip
.venv/bin/python -m tools.run_rank_test data/stooq/d_pl_txt.zip --market gpw
```

- 150 spółek o najwyższych obrotach po pominięciu 20 największych, dane od 2000 roku, do 20 pozycji.
- Koszt 0,50% na stronę **[Z]**: zerowa prowizja, ale szerokie spready. Do sprawdzenia na prawdziwych zleceniach.
- Odniesienie: równoważone uniwersum i indeks WIG. Kryteria, skarbiec i wymóg spółek wycofanych jak w teście US.
- To jedna hipoteza. Jeśli odpadnie, nie próbujemy innych przedziałów wielkości ani kosztów.

Jak często test przepuszcza ranking (60 symulacji na wiersz, uproszczony rynek o obrocie 1,9x rocznie):

| Średnia przewaga nad uniwersum po kosztach | Zalicza |
|---|---|
| -1,6 pp (ranking bez wartości) | 10% |
| +1,8 pp | 32% |
| +5,3 pp | 93% |

Zaliczenie uzasadnia więc kontrolę danych i paper trading, nie inwestowanie. Małej przewagi test zwykle nie wykryje.

---

## 13. Model ryzyka w paper tradingu (2026-12-24)

Decyzja właściciela: podpiąć model ryzyka. `app/etf_paper.py` prowadzi osobny rachunek koszyka ETF (10 000 USD), niezależny od konta rewersji. Uruchamia go `tools/run_etf_paper.py`, także z `run_daily.sh`.

- **Sygnał:** jak w M1, instrument powyżej średniej z 10 miesięcy. Decyzja raz w miesiącu.
- **Rachunek z modelem:** proporcje z prognoz HAR + VIX + spread kredytowy, limit 30% na instrument, całość zmniejszana, gdy prognoza zmienności portfela przekracza 10%.
- **Rachunek kontrolny:** dotychczasowa reguła 60 dni. Te same dni i koszty.
- **Bez podglądania:** zapisywana jest decyzja z godziną, a zakup następuje na otwarciu pierwszej sesji po niej. Zapisanych decyzji nie da się nadpisać. Przy niekompletnych lub starych danych decyzja nie zapada.

### Backtest obu wersji, 2012-12 – 2023-11, bez skarbca [F]

| M1 z wielkością pozycji według | CAGR | Maks. obsunięcie | Sharpe |
|---|---|---|---|
| zmienności z 60 dni | 4,3% | -13,2% | 0,57 |
| modelu, tylko podmiana zmienności | 4,3% | -13,2% | 0,57 |
| modelu z celem 10% (wdrożone) | 3,6% | -11,7% | 0,50 |

- Sama podmiana nic nie daje, bo wagi wyznacza głównie limit 30% (średnia różnica wag 1,2%).
- Z celem 10% obsunięcie jest mniejsze o 1,6 pp kosztem 0,8 pp zwrotu rocznie. Cięcie wystąpiło w 28 ze 126 miesięcy.
- Lepsza prognoza ryzyka **nie przełożyła się na lepszy stosunek zysku do ryzyka**. Parametrów nie dostrajano.
- M1 nie zaliczyło własnej bramki (4 z 5 kryteriów), więc to obserwacja, nie droga do prawdziwych pieniędzy.

**Ocena po 12 miesiącach [O]:** model zostaje, jeśli zmienność mieści się w celu, a obsunięcie jest mniejsze niż w rachunku kontrolnym. Zwrotu z 12 miesięcy nie traktujemy jako dowodu.

---

## 14. Wpływ wskaźników makro na ceny akcji (2026-12-24)

49 branż US z bazy CRSP (z upadłymi spółkami) i dane FRED, ostatnie 3 lata nieużyte. Zasady zapisane w `research/macro_study.py` przed uruchomieniem.

**Wpływ w tym samym miesiącu, 2006–2023 [F].** Siedem wskaźników razem wyjaśnia typowo 9% ruchów branży względem rynku, najwięcej w górnictwie (26%) i ropie (24%). Liczby to zmiana branży względem rynku przy typowym miesięcznym ruchu wskaźnika w górę (jedno odchylenie standardowe).

| Wskaźnik w górę | Istotny dla | Zyskują | Tracą |
|---|---|---|---|
| Spread kredytowy | 35% branż | tytoń +1,4% | auta -2,7%, nieruchomości -2,0% |
| Dolar | 24% | handel +0,8% | górnictwo -3,0%, węgiel -2,6%, złoto -2,1% |
| Ropa | 22% | ropa +3,3%, węgiel +3,3% | rozrywka -1,1%, handel -0,8% |
| VIX | 18% | złoto +2,4% | stal -1,4% |
| Stopa realna | 16% | banki +1,4% | złoto -2,7%, auta -1,2% |
| Krzywa stóp | 12% | auta +1,2% | napoje -1,1% |
| Miedź (średnia miesięczna, więc wpływ zaniżony) | 10% | stal +0,8% | złoto -0,8% |

Przypadkiem istotnych byłoby ok. 5% branż.

**Przewidywanie następnego miesiąca: ODPADA [F].**

| Test | Wynik | 90% CI |
|---|---|---|
| Ranking 10 z 49 branż, 2011–2023 | 9,7% rocznie wobec 10,4% wszystkich branż i 11,6% rynku; nadwyżka -0,6 pp | [-3,7; +2,5] |
| Prognoza całego rynku, 2000–2023 | R² poza próbką -3,5%, czyli gorzej niż zwykła średnia | [-9,4; +1,5] |

**Wnioski [O]:** rynek uwzględnia te wskaźniki w ciągu tego samego miesiąca. Nadają się do prognozy ryzyka i do sprawdzania, czy portfel nie jest jednym dużym zakładem, na przykład na ropę. Nie dodajemy ich do rankingu GPW: jego zasady są zamknięte, a ten wynik nie daje powodu, by je zmieniać.

---

## 15. Ranking GPW: pierwszy przebieg i brakujące spółki (2026-12-24)

**Przebieg na pliku Stooq: NIEWAŻNY [F].** 2005-01 – 2023-08, śr. 139 spółek, zasady z 12.5 bez zmian.

| Model | Rocznie | Nadwyżka nad uniwersum | 90% CI | DSR |
|---|---|---|---|---|
| composite (wybrany) | 19,1% | +5,3 pp | [-0,4; +10,6] | 0,54 |
| ridge | 22,6% | +8,2 pp | [+2,8; +13,5] | 0,86 |
| lgbm | 20,7% | +6,3 pp | [+1,2; +11,1] | 0,71 |
| całe uniwersum / WIG | 12,2% / 4,9% | | | |

Trzy kryteria wyniku spełnione, ale warunek jakości danych nie: `d_pl_txt.zip` ma 409 akcji, tylko 19 zakończonych, bez PGNiG i Lotosu.

**Czy sam brak bankrutów mógł dać taki wynik? [S]** 40 symulacji nieprzewidywalnego rynku z ok. 900 spółkami, liczonych tylko na ocalałych: composite średnio -5,9 pp (odchylenie 1,8), ridge +0,1 pp (3,0). Żadna nie dała +5,3 ani +8,2 pp. To powód, żeby dokończyć test na pełnych danych, a nie dowód, że ranking działa: symulacja jest uproszczona.

**Nowe źródło: archiwum notowań GPW [F].** Zawiera spółki wycofane (sprawdzone: PGNiG, Lotos, Gant, Petrolinvest, GetBack, Bomi). Kolumna „Zmiana” uwzględnia dywidendy i podziały; miesięczne zwroty KGHM, PKO BP i PZU zgadzają się z Yahoo z medianą różnicy 0,01 pp (korelacja 0,993–0,9996). Przed 2001 kolumna nie pasuje do kursów, więc używamy samych kursów. Strona nie zabrania pobierania w `robots.txt` ani w zastrzeżeniach prawnych, ale nie daje też licencji: tylko użytek osobisty, dane poza repo.

**Decyzja:** powtarzamy ten sam test na pełnych danych (`tools.fetch_gpw_archive`, potem `run_rank_test --market gpw`), bez zmiany modeli i progów. Ten przebieg rozstrzyga.

**Google Colab** nie jest potrzebny: test liczy się w kilka minut, brakowało danych, a nie mocy.

### 15.1. Makro a spółki i branże z GPW (2026-12-24)

Dane Stooq i FRED, 2006-02 – 2023-11, zasady zapisane wcześniej w `research/gpw_macro_study.py`. Liczby to ruch względem WIG w tym samym miesiącu przy typowym wzroście wskaźnika.

**Wpływ [F]:**

| Wskaźnik w górę | Zyskują | Tracą |
|---|---|---|
| Miedź | górnictwo +4,3%, KGHM +3,2% | |
| Węgiel | JSW +5,2%, Bogdanka +3,4% | |
| Dolar | informatyka +1,5%, Asseco +1,6% | KGHM -2,8%, górnictwo -2,5% |
| Stopy PL | Pekao +1,2%, banki +0,8% | |
| Spread kredytowy | | odzież -4,4% |
| EUR/PLN (słabszy złoty) | motoryzacja +3,0% | Millennium -2,9%, mBank -2,1%, PKO -1,4% |

Z 13 założeń zapisanych przed testem 5 się potwierdziło, 8 pozostało bez rozstrzygnięcia, żadne nie wyszło odwrotnie. Nie potwierdziły się m.in. Orlen i ropa, energetyka i węgiel, LPP i EUR/PLN. Spółki z pliku Stooq to prawie wyłącznie dziś notowane, więc tabela nie opisuje bankrutów.

**Przewidywanie następnego miesiąca: ODPADA [F].** 3 z 13 branż, 2011–2023: -5,0% rocznie wobec 4,4% wszystkich branż; różnica -8,6 pp, 90% CI [-13,1; -4,2]. Wybór losowy przy takim samym mechanizmie kosztowałby ok. 9 pp rocznie prowizji i spreadu [S], więc strata wygląda na sam koszt obrotu. Odwrócenie sygnału niczego by nie dało i nie będzie testowane.

**Wniosek [O]:** tabela służy do kontroli koncentracji portfela, na przykład KGHM i JSW to w dużej części zakład na surowce. Nie służy do wyboru spółek.

### 15.2. Pełne archiwum GPW: audyt przed testem (2026-12-24)

Zapisane przed uruchomieniem testu rankingu.

- **Kompletność [F]:** 7004 z 7004 sesji od 1999, 786 spółek, w tym 384 wycofane; brak duplikatów. PGNiG, Lotos, Gant, GetBack, Petrolinvest i Bomi są w danych.
- **Znane wady [F]:** kilka skoków kursu wygląda na niepoprawione przez giełdę operacje na akcjach (np. 08OCTAVA -80% w 2007-02, ENERGOPOL -65% w 2006-12). Przy emisjach z prawem poboru „Zmiana” zakłada wykorzystanie praw (np. MEWA +250%, PCGUARD +135%).
- **Reguły:** dane zostają bez poprawek, test bez zmian, jeden przebieg rozstrzyga.
- **Kontrola dodatkowa, bez wpływu na werdykt:** ten sam przebieg z dziennymi zwrotami ograniczonymi do ±50%, żeby sprawdzić, czy wynik nie wisi na kilku takich dniach.

### 15.3. Pełne archiwum GPW: wynik (2026-12-24)

**Werdykt wg zapisanych reguł: NIEWAŻNY.** Trzy kryteria wyniku spełnione, próg jakości danych nie: 1,1% spółek kończy notowania rocznie, wymagane 2%.

2005-01 – 2023-08, 224 miesiące, śr. 150 spółek, po kosztach 0,50% na stronę **[F]**:

| Model | Rocznie | MDD | Nadwyżka nad uniwersum | 90% CI | Koszty ×2 | DSR |
|---|---|---|---|---|---|---|
| composite (wybrany) | 16,7% | -69% | +7,6 pp | [+2,4; +12,5] | +3,9 pp | 0,80 |
| ridge | 14,4% | -65% | +5,6 pp | [+0,3; +10,7] | +3,1 pp | 0,57 |
| lgbm | 16,2% | -63% | +7,2 pp | [+1,6; +12,2] | +3,9 pp | 0,77 |
| całe uniwersum / WIG | 6,9% / 4,9% | -78% / -67% | | | | |

**Dlaczego próg nie przeszedł, choć archiwum jest kompletne [F].** Próg powstał dla danych z USA i liczy tylko spółki, których notowania kończą się w miesiącu, gdy należą do 170 najpłynniejszych. Upadające spółki zwykle wcześniej tracą płynność i wypadają z tej grupy. Bezpośrednio: komplet 7004 sesji; na całym rynku notowania kończy 3,4% spółek rocznie; z 599 spółek, które były w uniwersum, 265 później wycofano (w Stooq było łącznie 19).

**Ocena [O]:** to najpewniej fałszywy alarm progu, a nie brak bankrutów. Zmiana progu po poznaniu wyniku byłaby jednak poluzowaniem reguły, więc kod i werdykt zostają bez zmian do decyzji właściciela.

**Kontrole bez wpływu na werdykt (policzone poza rejestrem prób) [F]:**

- Dzienne zwroty ograniczone do ±50%, zapowiedziane w 15.2: composite +7,5 pp [+2,4; +12,3]. Wynik nie wisi na skrajnych dniach.
- Połowy okresu: +8,0 i +7,3 pp. Bez 5 najlepszych miesięcy: +5,3 pp rocznie.
- Najgorsze lata względem uniwersum: 2005 -21 pp, 2009 -21 pp, 2020 -19 pp.

**Ryzyka:**

- DSR 0,80 to mniej niż zwyczajowe 0,95: przypadku nie da się wykluczyć.
- Spadek -69% nie pasuje do profilu ryzyka z celem 10% zmienności. Ranking wybiera spółki, nie chroni przed rynkiem.
- Mediana dziennego obrotu spółki w uniwersum to ok. 190 tys. zł, najmniejsze ok. 44 tys. zł. Strategia nadaje się tylko dla małego kapitału.
- Skarbiec od 2023-10 pozostaje nieużywany.

### 15.4. Paper trading rankingu GPW: zapisany wyjątek od reguły (2026-12-24)

**Decyzja właściciela:** ranking GPW trafia do paper tradingu, mimo że test z 15.3 ma werdykt NIEWAŻNY. Próg 2% i werdykt pozostają bez zmian. To obserwacja na papierze, nie podstawa do inwestowania.

`app/gpw_paper.py` i `tools/run_gpw_paper.py`, uruchamiane też z `run_daily.sh`:

- **Ranking:** composite, zasady z 12.5 (`rank_study.GPW`): 150 spółek po 20 największych, do 20 pozycji, 0,50% kosztu na stronę, 100 000 PLN. Wybór liczy ta sama funkcja co backtest (`rank_study.choose`).
- **Portfel porównawczy:** wszystkie 150 spółek po równo, bez kosztów. Obok zwrot WIG.
- **Bez podglądania:** decyzja zapisuje się raz w miesiącu, w pierwszych 10 dniach, na danych z końca poprzedniego miesiąca; realizacja na zamknięciu następnej sesji. Zapisanych decyzji nie da się nadpisać. Przy brakujących sesjach decyzja nie zapada. Pominięty miesiąc oznacza brak zmian w obu portfelach.
- **Uproszczenia:** ułamkowe akcje, brak wpływu zleceń na kurs, dywidendy bez podatku; spółka bez notowań zostaje po ostatnim kursie.

**Zgodność z backtestem [F]:** odtworzenie 31 miesięcy (sygnały 2021-01 – 2023-07, przed skarbcem): te same spółki co miesiąc, zwrot +77,9% wobec +78,3% w teście, uniwersum identyczne (+34,6%). Różnica wynika ze sposobu naliczania kosztów. To kontrola kodu, nie nowy dowód skuteczności.

**Jak to oceniać, zapisane przed startem:**

- Miarą jest nadwyżka rankingu nad portfelem porównawczym, nie sam zysk.
- Przegląd po 12 miesiącach. Jeśli ranking przegra z uniwersum o więcej niż 21 pp (najgorszy rok w teście), zamykamy temat.
- Sam dobry rok niczego nie dowodzi. Różnica waha się o ok. 13 pp rocznie, więc przy przewadze 7,6 pp potrzeba ok. 8 lat, żeby odróżnić ją od przypadku **[S]**. Papier sprawdza wykonalność i wyłapuje duże rozjazdy.
- Reguł nie zmieniamy w trakcie. Zmiana oznacza nowy rachunek od zera.

---

## 16. Niezawodność rachunków papierowych (2026-12-24)

Decyzje zapadają raz w miesiącu i nie da się ich odtworzyć wstecz, więc przeoczony termin albo utrata bazy psuje cały eksperyment.

- **Zadanie dzienne** (`tools/run_daily.py`) jest usługą launchd zamiast wpisu w cronie: cron nie nadrabia czasu, gdy komputer był wyłączony.
- **Kopia bazy** (`app/backup.py`) korzysta z mechanizmu SQLite i jest sprawdzana przed zapisem. Wcześniejsza kopia przed resetem konta brała sam plik bazy i mogła nie mieć ostatnich zapisów z pliku WAL; poprawione.
- **Powiadomienia** tylko o nowej decyzji, kroku nieudanym 3 razy i pominiętym miesiącu, żeby nie przywykać do alarmów.
- **Ograniczenie:** gdy komputer jest wyłączony od 1 do 10 dnia miesiąca, ranking GPW pomija ten miesiąc. Rozwiązaniem byłby serwer, ale aplikacja nie ma dziś logowania.

---

## 17. Kontrola ryzyka prawdziwego portfela (2026-12-25)

Zakładka „Mój portfel” pokazuje, jak mocno może wahać się portfel właściciela, skąd bierze się ryzyko i ile przenieść do gotówki, żeby zmieścić się w profilu z 7.1. Nie mówi, które spółki zarobią, i nie składa zleceń.

**Sprawdzian prognozy, zasady zapisane w kodzie przed uruchomieniem** (`research/holdings_study.py`, commit 18f19d0): losowe portfele z 200 najpłynniejszych spółek GPW, także później wycofanych, 2003-01 – 2023-08. Jedna metoda, bez wariantów; połowa wagi to równy ostatni rok, połowa to ostatnie tygodnie (EWMA). Jedno uruchomienie.

| Spółek | Kalibracja (cel 0,80–1,20) | QLIKE wobec 60 dni [90% CI] | Miesiące gorsze niż „słaby miesiąc” (cel 3–8%) |
|---|---|---|---|
| 1 (bez oceny) | 1,04 | -0,071 [-0,093; -0,050] | 3,2% |
| 5 | 1,03 | -0,031 [-0,047; -0,018] | 4,4% |
| 15 | 1,05 | -0,013 [-0,028; +0,002] | 5,4% |

**Wynik [F]: przechodzi.** Dla 15 spółek metoda nie jest wyraźnie lepsza od zwykłych 60 dni, tylko nie gorsza.

**Ograniczenia:**

- Test objął tylko GPW. Przy kilku rynkach naraz prognoza może być zaniżona, bo giełdy zamykają się o różnych porach; zakładka o tym mówi.
- „Słaby miesiąc” to nie najgorszy możliwy: mniej więcej raz na 20 miesięcy strata jest większa.
- „Najgorszy miesiąc” i „najgłębszy spadek” liczą dzisiejszy skład na najwyżej 5 latach notowań, więc nie obejmują 2008 ani 2020 roku.
- Zależności od miedzi, ropy, złota, walut i obligacji USA to historia, nie prognoza. Widać tylko wyraźne (|t| ≥ 3). Węgla brak: Yahoo przestało go notować pod koniec 2025.
- Pozycje są w lokalnej bazie i jej kopiach. Do Yahoo trafiają tylko symbole, bez liczby sztuk. Aplikacja nie ma logowania, więc nie należy wystawiać jej do sieci (`TD_HOST`).

---

## 18. Strategia do prowadzenia: ranking GPW z hamulcem ryzyka (2026-12-25)

**Cel właściciela:** strategia do realnego prowadzenia, z aplikacją, która podpowiada ruchy na prawdziwych danych.

### 18.1. Zasady zapisane przed pierwszym uruchomieniem

Pełny opis w `research/strategy_study.py`. Jedna strategia, bez wariantów:

- **Wybór spółek:** ranking composite bez żadnej zmiany (`rank_study.GPW`).
- **Hamulec raz w miesiącu:** gdy WIG kończy miesiąc poniżej średniej z 10 miesięcy, wszystko w gotówce. W innym wypadku udział akcji = 16% / prognoza wahań portfela, najwyżej 100%. Zmiany udziału poniżej 20 punktów pomijamy.
- Gotówka bez odsetek, koszt 0,50% na stronę.

Okresy otwierane po kolei, następny tylko po zaliczeniu poprzedniego: znany (2005-01 – 2023-08), nietknięty wczesny (przed 2005) i skarbiec (po 2023-08), jeden raz.

**Znane słabości, których zaliczenie nie naprawia:** ranking ma formalny werdykt NIEWAŻNY (próg 2% z 15.3) i DSR 0,80 wobec wymaganego 0,95. Siedem nietkniętych lat może przewagę obalić, ale nie dowieść (błąd ok. 5 pp rocznie).

### 18.2. Wynik (2026-12-25)

**Werdykt wg zapisanych zasad: ODPADA na skarbcu.** Ranking pokonał średnią segmentu, ale nie WIG, a wymagane było jedno i drugie. Skarbiec jest zużyty.

Po kosztach 0,50% na stronę, przed podatkiem **[F]**:

| Okres | Strategia (MDD) | Ranking bez hamulca (MDD) | Uniwersum | WIG (MDD) | Ranking nad uniwersum, 90% CI |
|---|---|---|---|---|---|
| 2000-01 – 2004-12, nietknięty | 22,9% (-7%) | 27,4% (-19%) | 12,3% | 5,9% (-46%) | +12,0 pp [+1,4; +22,2] |
| 2005-01 – 2023-08, znany | 14,9% (-19%) | 16,7% (-69%) | 6,9% | 4,9% (-67%) | +7,6 pp [+2,4; +12,5] |
| 2023-09 – 2026-10, skarbiec | 23,5% (-8%) | 26,7% (-8%) | 10,7% | **33,0%** (-9%) | +13,9 pp [+5,8; +21,9] |

- **Co się potwierdziło:** wybór spółek w obu nietkniętych okresach i hamulec w bessach (2008: 0% wobec -51% WIG).
- **Co się nie potwierdziło:** przewaga nad WIG w hossie dużych spółek. Strategia celowo pomija 20 największych, a one ciągnęły indeks. Cały okres 2000–2026: 17,0% wobec 8,1% WIG, lepiej w 17 z 27 lat kalendarzowych i w 77% trzyletnich okien.
- Od 2008 roku spokojniej: 11,1% rocznie wobec 6,4% WIG. Lata 2000–2007 (32% rocznie) zawyżają średnią i nie należy na nie liczyć.

**Próba podważenia, przed otwarciem skarbca, 2005–2023 [F]:**

| Zmiana | CAGR strategii | Ranking nad uniwersum |
|---|---|---|
| bez zmian | 14,2% | +7,7 pp |
| realizacja 5 sesji później | 13,1% | +6,8 pp |
| tylko spółki handlowane codziennie | 15,1% | +8,2 pp |
| bez 10 najlepszych spółek | 13,7% | +6,2 pp |
| 5 sesji później i koszt 1% na stronę | 10,2% | +3,1 pp |
| koszt 1,5% na stronę | 8,3% | +0,2 pp |

Liczby różnią się od tabeli wyżej, bo to jeden ciągły przebieg od 2000 roku. **Koszt transakcji decyduje o wszystkim**: przy 1,5% na stronę przewaga wyboru znika.

### 18.3. Prowadzenie w aplikacji

`app/gpw_strategy.py`, zakładka „Strategia GPW”, `/api/strategy`. Decyzja jest ta sama co na rachunku papierowym `strategy`; aplikacja przelicza ją na sztuki według prawdziwych kursów i kwoty właściciela. Zlecenia składa właściciel, a wykonane wpisuje do dziennika. Obok wyniku widać te same wpłaty w WIG.

- **Zgodność z testem [F]:** 70 miesięcy (2021-01 – 2026-10) przez kod produkcyjny dało +227% wobec +229% w teście.
- Pomijane są zmiany poniżej 20% pozycji, żeby nie płacić za drobne ruchy. Tego uproszczenia test nie obejmował.
- Zlecenie jest rozkładane na sesje tak, żeby nie przekraczać 10% dziennego obrotu spółki.

### 18.4. Zasady na przyszłość, zapisane przed startem [O]

1. Zacząć od rachunku papierowego albo kwoty, której strata nie boli. Przegląd po 12 miesiącach.
2. **Mierzyć prawdziwy koszt transakcji.** Jeśli średnio przekracza 1% na stronę, przerwać.
3. **Przerwać**, gdy spadek rachunku przekroczy 29% (półtora raza najgorszy w teście) albo ranking przegra z uniwersum o ponad 21 pp w 12 miesięcy.
4. Przegrana z WIG w pojedynczym roku nie jest powodem do przerwania: w teście zdarzyła się w 10 z 27 lat.
5. **Podatek:** obrót 5–8 razy rocznie oznacza coroczne rozliczenie zysków. Podatek 19% obniża 17,0% do ok. 14,1% rocznie, więc właściwe miejsce to IKE, IKZE lub OKI.
   **Doprecyzowanie z 2026-12-25, przed pierwszą decyzją:** porównanie z uniwersum robimy raz na 12 miesięcy od startu, jak w pierwotnym zapisie (sekcja 14). Granica 21 pp pochodzi z lat kalendarzowych. Sprawdzana co miesiąc zadziałałaby w teście w 22 z 311 okien, w tym w dobrych latach 2004, 2006 i 2010 **[F]**.
   Aplikacja liczy warunki 2 i 3 po każdej sesji (`gpw_strategy.guard`). Przekroczenie wyłącza zakupy, sprzedaże zostają. Koszt to różnica między ceną transakcji a zamknięciem tej samej sesji plus prowizja, oceniany od 20 transakcji.
6. Automatyczne wysyłanie zleceń przez API brokera to osobna decyzja właściciela, najwcześniej po przeglądzie.

---

## 19. Inny płynny rynek: duże spółki europejskie przez ETF-y (2026-12-25)

### 19.1. Zasady zapisane przed obejrzeniem jakichkolwiek zwrotów

Powód: na GPW nie ma już nietkniętych danych. Rentowność była jedyną obiecującą cechą w teście US (12.3) i zapisaną tam hipotezą do sprawdzenia; trend obronił się na GPW (18.2). Pełny opis w `research/europe_study.py`.

- Pół na pół: duże spółki europejskie z mocnym trendem i duże z wysoką rentownością. Odniesienie: cały rynek europejski.
- Trzy etapy, każdy po zaliczeniu poprzedniego: historia bez ostatnich 3 lat, skarbiec, a na końcu **prawdziwe ETF-y** (CEMR.DE i CEMQ.DE wobec EUNK.DE).
- Jedna próba, bez wariantów i innych regionów. Porażka na dowolnym etapie zamyka pomysł.

### 19.2. Wynik: ODPADA na pierwszym etapie (2026-12-25)

1990-11 – 2023-10, 396 miesięcy, po kosztach **[F]**: strategia 8,5% rocznie, rynek 7,1%, spadek -55% wobec -59%. Nadwyżka +1,1 pp, 90% CI [-0,4; +2,6]. Dodatnia w obu połowach i przy podwójnych kosztach, ale nie do odróżnienia od przypadku.

Skarbiec i etap ETF pozostają zamknięte. Pomysł jest zamknięty, bez prób z innym regionem, wagami lub cechami.

**Wniosek [O]:** dalsze przeszukiwanie historii zwiększa szansę, że coś wygra przypadkiem, a nie że zadziała. Najmocniejszym kandydatem zostaje strategia GPW z sekcji 18, z jej niezaliczonym kryterium. Nowy dowód mogą dać tylko kolejne miesiące.
