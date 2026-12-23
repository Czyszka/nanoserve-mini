# Baseline Qwen4 vs DeepSeek na serilog (2026-12-22, 1 powtórzenie)

Konfiguracja: Karotte + `claude-code`, ocena sędziego offline, proxy
`agent-evals-proxy`; Qwen4 `qwen4-35b-a3b` (obraz `vllm-openai:qwen4`,
DP4×TP1 na GPU 4–7, Python frontend, domyślny `reasoning_effort=high`),
DeepSeek `deepseek-v4.1-flash` (GPU 0–3). 12 zadań serilog × 1 powtórzenie
(bez Inklinga).

| model | rozwiązane | mean score | input tok (suma tur) | output tok | tool calls | avg czas |
|---|---:|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash | **9/12 (75%)** | 0.75 | 10 661 777 | 164 598 | 267 | 112 s |
| qwen4-35b-a3b | **6/12 (50%)** | 0.50 | 48 375 223 | 654 530 | 696 | 513 s |

Qwen4 zaliczone: 1897, 1926, 1927, 2083, 2103, 2116. Niezaliczone: 1890,
1903, 1906, 1908, 1955, 2055 (5 z 6 to `missing_tests` — brak wyników
oczekiwanych testów w TRX, do diagnozy na transkryptach w kolejnym biegu).
DeepSeek niezaliczone: 1890, 1903, 2055.

Uwagi:
- 1 powtórzenie na zadanie = bardzo mała próbka; wyniki są sygnałem
  porządkowym, nie istotne statystycznie. Następny sensowny krok: więcej
  zadań (6 repo bez Avalonii) i/lub powtórzenia.
- Qwen4 generuje ~4× więcej tokenów wejścia (rosnący kontekst przy
  `reasoning_effort=high`) i ~4× więcej wyjścia niż DeepSeek; test
  `reasoning_effort=low`/`preserve_thinking=false` nie skrócił przebiegu
  (score 1.0, 643 s, 106k output na `serilog-2116`) — wróciliśmy do domyślnych.
- Przy pierwszym starcie równoległym (4×) kontenery Karotte dostały chwilowy
  `ENOSPC` na `/tmp` (host zgłosił 0 MB wolnego, po zatrzymaniu runnera wróciło
  919 GB); równoległość 2× działa stabilnie (guard dysku w teście).
- Odkryty błąd runnera: wszystkie przebiegi dzieliły katalog montowany do
  `/out`; sprzątanie `collect_submission` usuwało pliki uid 1000 z tego
  montowania (transkrypty innych przebiegów). Poprawione: każdy przebieg ma
  własny katalog `transcripts/<model>/<task>_r<N>/transcript.json`.
- Transkrypty i logi z tego biegu są na serwerze w tym katalogu; w repo
  zostają `runs.jsonl`, `summary.json`, `summary.md`, `NOTES.md`.


## Baseline rozszerzony — 24 zadania (2026-12-23, 1 powtórzenie)

Dołożono 12 zadań z 6 repo (`swe_sharp`): autofac, moq, messagepack, polly,
restsharp, spectreconsole (Avalonia poza zakresem).

| model | wszystkie 24 | serilog 12 | 6 nowych repo 12 | input tok | output tok | tool calls | avg czas |
|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash | **15/24 (62,5%)** | 9/12 | 6/12 | 26,6 mln | 354k | 619 | 131 s |
| qwen4-35b-a3b | **12/24 (50%)** | 6/12 | 6/12 | 124,5 mln | 1,37 mln | 1601 | 540 s |

Obserwacje:
- Na 12 nowych zadaniach **oba modele mają identyczny wynik 6/12** — te same
  6 zadań zaliczone (autofac-1428, moq-1079/1081, polly-2068, restsharp-2021,
  spectreconsole-1552) i te same 6 niezaliczone (autofac-1451,
  messagepack-2056/2057, polly-2164, restsharp-2241, spectreconsole-1531).
  To sugeruje albo trudne/wąskie zadania, albo coś do diagnozy w sędzim
  dla tej grupy (gold przechodzi 12/12, więc problem jest w podejściu agentów).
- Cała różnica DeepSeek vs Qwen4 w 24 zadaniach pochodzi z serilog (9 vs 6).
- Koszt Qwen4: ~4,7× input, ~3,9× output, ~2,6× tool-calle, ~4,1× czas.
- 1 powtórzenie — nadal za mała próbka do wniosków statystycznych; to sygnał.
