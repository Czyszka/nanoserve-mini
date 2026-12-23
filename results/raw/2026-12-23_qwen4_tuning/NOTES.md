# Strojenie harnessu pod Qwen4 — kontekst i instrukcja (2026-12-23)

Podzbiór 4 zadań × 1 powtórzenie na Qwen4 (`qwen4-35b-a3b`), `--parallel 2`,
domyślne proxy i obraz Karotte. Punkt odniesienia: baseline 24 zadań
(`results/raw/2026-12-22_qwen4_csharp_eval/`), ten sam podzbiór.

## Eksperyment 1 — kontekst/kompaktacja (200k/160k)

`--context-tokens 200000 --auto-compact-window 160000`
(`results/raw/2026-12-23_qwen4_tuning_ctx200k/`).

## Eksperyment 2 — instrukcja (dotnet build/test, bez edycji testów)

Dodane do instrukcji obu suit (potem wycofane, brak korzyści):
„Before finishing, build the project and run the relevant tests (for example
`dotnet build` and `dotnet test`) to verify that your fix compiles and
existing tests pass. Keep test files unchanged; do not edit tests to make
them pass.”
Przebieg z domyślnym kontekstem 1M/900k
(`results/raw/2026-12-23_qwen4_tuning_instr/`).

## Wyniki

| zadanie | baseline (1M/900k) | ctx 200k/160k | instrukcja |
|---|---|---|---|
| autofac-1428 | **1.0** / 206 s / 31 tooli | **1.0** / 192 s / 22 | **1.0** / 179 s / 34 |
| serilog-1897 | **1.0** / 360 s / 43 | **1.0** / 429 s / 51 | **1.0** / 899 s / 71 |
| serilog-1955 | 0.0 / 833 s / 95 | 0.0 / 1328 s / 101 | 0.0 / 962 s / 88 |
| messagepack-2056 | 0.0 / 1335 s / 174 | 0.0 / 3206 s / 314 | 0.0 / 2097 s / 187 |
| **razem rozwiązane** | **2/4** | **2/4** | **2/4** |

Wnioski:
- Żadna z dwóch zmian nie poprawiła wyniku (te same 4 wyniki punktowe).
- Kompaktacja 200k/160k wydłużyła przebiegi (messagepack 2,4×, serilog-1955
  1,6×) i zwiększyła liczbę tur/tool-calli — Qwen4 po kompaktacji „kręcił się”
  bardziej; kontekst nadal rósł do limitu.
- Instrukcja o `dotnet build`/`dotnet test` wydłużyła 3 z 4 przebiegów
  (serilog-1897 2,5×) i zwiększyła output/input; brak wpływu na score.
- Zmiany wycofane; zostają ustawienia baseline (1M/900k, obecna instrukcja).
- To sygnał, że problem nie leży w kontekście/kompaktacji ani w braku
  przypomnienia o testach — wymaga diagnozy transkryptów niezaliczonych zadań
  (np. dlaczego Qwen4 nie poprawia właściwych miejsc / nie kończy).
- Uwaga: 1 powtórzenie, mała próbka; wyniki porządkowe.
