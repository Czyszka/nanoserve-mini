# Diagnoza niezaliczonych zadań Qwen4 — baseline 24 zadania (2026-12-23)

Źródła: `results/raw/2026-12-22_qwen4_csharp_eval/` (`runs.jsonl`, logi
`logs/qwen4-35b-a3b/*.log`, transkrypty dla 12 zadań spoza serilog i dla
serilog-1955 z eksperymentu `2026-12-23_qwen4_tuning_{ctx200k,instr}`),
dataset `~/work/prose/misc/SWE-Sharp-Bench/data/benchmark/swe-sharp-bench.csv`,
artefakty uczniów w `transcripts/qwen4-35b-a3b/*_artifacts/repo`.

## Klasyfikacja 12 porażek Qwen4

| zadanie | wynik | co się stało | wspólne z DeepSeek? |
|---|---|---|---|
| serilog-1890 | 0/6 (compile) | test patch woła `WriteTo.Logger(child, bool attemptDispose)`; Qwen4 dodał inny kształt API → `CS1503` bool→`LogEventLevel` | tak (też compile) |
| serilog-1903 | 2/3 (1 failed) | nadmiernie usunął/zmienił `SelfLog` warning; hidden test oczekuje ostrzeżenia przy `{0}{1}` z jednym argumentem, braku przy `{0}{0}` | tak (ten sam test) |
| serilog-1906 | 0/1 (compile) | hidden test wymaga `PropertyValueConverter` z 7 arg. i `Destructure.AsDictionary<T>()`; Qwen4 mają inny ctor/API → `CS1729`/`CS1061` | nie (DeepSeek przeszedł) |
| serilog-1908 | 0/1 (compile) | hidden test wymaga eventu `LoggingLevelSwitch.MinimumLevelChanged` + `LoggingLevelSwitchChangedEventArgs` (issue proponuje `EnableNotifications`/`DisableNotifications`); Qwen4 nie ma eventu → `CS1061` | nie (DeepSeek przeszedł) |
| serilog-1955 | 0/6 (compile) | Qwen4 użył `string?` na TraceId/SpanId; hidden test przekazuje `System.Diagnostics.ActivityTraceId`/`ActivitySpanId` → `CS1503` | nie (DeepSeek przeszedł) |
| serilog-2055 | 0/15 (compile) | hidden test wymaga typu `FailureAwareBatchScheduler` i konkretnego kształtu `IBatchedLogEventSink`; Qwen4 brak → `CS0246`/`CS0535` | tak |
| autofac-1451 | 1/2 | naprawił zgłoszenie (`AutoActivate`), ale hidden test sprawdza też szerszy przypadek SingleInstance z `OnActivated` (`RegisterInstance(...).As<object>()`); Qwen4 nie zmienił ścieżki `RegisterSingleInstance` | tak (ten sam test) |
| messagepack-2056 | 0/1 | hidden test: formatter generyczny z ograniczeniem `where T : ICloneable` i snapshot generacji; zmiana Qwen4 w `AnalyzerOptions` nie pokrywa przypadku (gold zmienia equality danych incremental generatora) | tak |
| messagepack-2057 | 0/2 | hidden test: `MsgPack003` na memberze + code fix `A?`/`List<A>`; Qwen4 sam zobaczył 5 failing istniejących testów w ostatnim runie i zadeklarował sukces | tak |
| polly-2164 | 3/4 | overflow fallback Qwen4 zwraca `TimeSpan.MaxValue`, a hidden test `ExponentialWithJitter_Ok` dla 1024/1025 porównuje z contrib (`MaxValue.Ticks - 1000`) → `ContainInConsecutiveOrder` fail; + szum coverlet w logach | tak |
| restsharp-2241 | 6/9 | Qwen4 naprawił zgłoszenie (nadpisanie default `User-Agent`), ale hidden test patch dodaje walidację `RestRequest.AddHeader(null/""/null value)` (ArgumentNullException/ArgumentException) — poza opisem issue | tak |
| spectreconsole-1531 | 1/3 | hidden test wymaga, by opcja `--version` pojawiała się tylko po `SetApplicationVersion` (i nie było jej wcale, gdy nie ustawiono); Qwen4 ukrył ją tylko przy konflikcie z własną opcją | tak (minimalnie inne 2 testy) |

## Wnioski

1. **To nie błąd sędziego/harnessu** — gold/empty walidują się czysto, a
   porażki to rzeczywiste compile-errory test patch albo failed testy.
2. **Dominujący wzorzec: hidden test patch koduje dokładny kontrakt API lub
   dodatkowe zachowania spoza `problem_statement`** (sygnatury konstruktorów,
   nazwy eventów/klas, typy `ActivityTraceId`, walidacja argumentów w
   restsharp, policy `--version` w spectre). Na 9 z 12 porażek oba modele
   (Qwen4 i DeepSeek) padają na tych samych testach — to cecha zadań, nie
   różnica jakości modeli.
3. **Porażki tylko Qwen4** (1906, 1908, 1955) to również nietrafienie
   złotego API (string vs ActivityTraceId, inny kształt konstruktora/metody),
   a nie błąd kontekstu/kompaktacji.
4. **Problem weryfikacji**: w messagepack-2057 Qwen4 zobaczył 5 czerwonych
   testów we własnym ostatnim biegu i zakończył z „complete”; podobnie w
   innych zadaniach testy istniejące przechodzą, a hidden nie są dostępne.
   Instrukcja „uruchom dotnet test” (eksperyment 2) tego nie naprawiła,
   bo agent i tak uruchamiał testy — brakuje mu sygnału o hidden testach.
5. Długie konteksty/tury (messagepack-2056: 162 tury, 28,6M input u Qwen4)
   to efekt uboczny trudności zadania i słabej konwergencji po stronie Qwen4,
   nie przyczyna porażki; kompaktacja 200k tylko wydłużyła.

## Implikacje dla harnessu

- Benchmark nadaje się do porównań (te same wyniki punktowe, powtarzalny
  sędzia), ale **nie do strojenia samym promptingiem/kontekstem** — sufit
  wyznaczają niejednoznaczne kontrakty API w test patchach.
- Kandydaci na wykluczenie/oznaczenie „API-contract-ambiguous” przy
  budowie zestawu treningowego/eval: zadania z compile-errorami lub
  testami spoza issue (co najmniej serilog-1890/1906/1908/1955, 2055,
  restsharp-2241, spectreconsole-1531; do decyzji po powtórzeniach).
- Ewentualne dalsze kroki harnessu: (a) powtórzenia 5× dla stabilności,
  (b) filtr zadań, (c) walidacja pozostałych ~85 zadań bez Avalonii,
  (d) dopiero potem LoRA / zmiany modelu.

## Filtr zadań API-ambiguous (2026-12-23)

W `agent-evals/task_filter.json` wykluczono 7 zadań z 24 (domyślnie pomijane
przez `run_eval_matrix.py`; `--include-excluded` przywraca):
`serilog-1890`, `serilog-1906`, `serilog-1908`, `serilog-1955`,
`serilog-2055`, `restsharp-2241`, `spectreconsole-1531`.
Pozostały zestaw 17 zadań: 5 serilog + 12 z 6 repo.

Baseline na filtrze (te same przebiegi, bez ponownego uruchamiania):

| model | rozwiązane | niezaliczone (identyczne dla obu) |
|---|---:|---|
| deepseek-v4.1-flash | **12/17 (70,6%)** | autofac-1451, messagepack-2056, messagepack-2057, polly-2164, serilog-1903 |
| qwen4-35b-a3b | **12/17 (70,6%)** | autofac-1451, messagepack-2056, messagepack-2057, polly-2164, serilog-1903 |

Po filtrze oba modele mają identyczny wynik i te same 5 porażek — filtr
usuwa zadania, na których wyniki dywersyfikowały się z powodu niejednoznacznych
kontraktów API. To dobry zestaw do porównań harnessu/treningu; 5 wspólnych
porażek to twarde przypadki (do osobnej analizy lub dalszego zawężenia, jeśli
zestaw ma być „czysty”).
