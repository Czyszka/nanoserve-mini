# Krok 0 + porównania — Qwen4 w harnessie C# (bez Avalonii)

**Status:** closed (2026-12-22; rozszerzenie i walidacja 2026-12-23) — Cz. 0–6 wykonane
(Qwen4 w LiteLLM DP4×TP1, smoke `serilog-2116` = 1.0; baseline 12 serilog ×1:
DeepSeek 9/12, Qwen4 6/12; runner z `--parallel` i transkryptami per przebieg).
**Rozszerzenie C# na 6 repo (bez Avalonii) wykonane**:
`results/raw/2026-12-22_swe_sharp_6repo/` — 12 zadań w Karotte (razem 24),
gold **12/12 = 1.0**, pusty **12/12 = 0.0**, offline; obraz 11,5 GB
(7 SDK, runtime 3.1/6/7/8, cache 4,7 GB). Inkling zatrzymany.
**Baseline 24 zadania ×1 (2026-12-23):** DeepSeek **15/24 (62,5%)**, Qwen4
**12/24 (50%)**; na 12 nowych repo remis 6/12 (te same zadania).
Strojenie (2026-12-23): kontekst 200k/160k i instrukcja z `dotnet build`/
`dotnet test` — oba bez poprawy score na podzbiorze 4 zadań (2/4, przebiegi
dłuższe), wycofane (`results/raw/2026-12-23_qwen4_tuning/NOTES.md`).
Diagnoza porażek (2026-12-23): 12 porażek Qwen4 to głównie hidden test patch
z dokładnym kontraktem API spoza issue (compile-errory, walidacja restsharp,
policy spectre); 9/12 porażek wspólnych z DeepSeekiem — nie błąd sędziego
(`results/raw/2026-12-23_qwen4_failure_diagnosis/NOTES.md`).
Filtr zadań (2026-12-23): `agent-evals/task_filter.json` wyklucza 7 zadań
API-ambiguous (domyślnie w runnerze, `--include-excluded` przywraca);
na 17 pozostałych Qwen4 i DeepSeek mają **12/17 (70,6%)** i te same 5 porażek.
**Walidacja pozostałych zadań (2026-12-23):** 83 dodane (80/80 gold=1.0,
80/80 empty=0.0), 3 wyłączone, 2 bez list testów → **104 zadania** w Karotte
(12 serilog + 92 swe_sharp), obraz 41,6 GB. Następny krok: decyzja o
włączeniu 80 nowych zadań do porównań i powtórzenia (5×).
**Kontekst:** #52, główny cel = harness C# (SWE-Sharp-Bench) z Qwen4; plan
nadrzędny `docs/plans/2026-12-11-qwen4-claude-code-potok.md` (kroki 0–3);
pilot `serilog` w Karotte zamknięty (§2f, plan
`docs/plans/2026-12-22-serilog-karotte-pilot.md`). **Bez Avalonii** (41 zadań).
**Maszyna:** ubuntusrv2; wagi Qwen4 pobrane
(`/SASRAID/.../models--Qwen--Qwen4-35B-A3B-FP8`, 57 GiB).

## Cel

1. Qwen4-35B-A3B-FP8 działa w tym samym harnessie co DeepSeek/Inkling:
   vLLM → LiteLLM → `claude-code` w Karotte → sędzia C# (score 0/1).
2. Wspólny runner porównań: ten sam zamrożony zestaw C#, ten sam agent,
   **Qwen4 base vs `deepseek-v4.1-flash` vs `inkling-2-small`**.
3. Po sygnale z serilog: rozszerzenie Karotte na 6 zwalidowanych repo
   (Polly, Spectre.Console, RestSharp, Autofac, MessagePack, Moq) → zestaw v0
   = **24 zadania / 7 repo**; potem decyzja o walidacji pozostałych ~85
   zadań (bez Avalonii, docelowo 109).

Finetuning (LoRA) pozostaje w Etapie II — dopiero po kroku 3 (bramka).

## Ustalenia z 2026-12-22 (fakty)

- Model: `Qwen4MoeForConditionalGeneration` (`qwen4_moe`); `text_config`:
  40 warstw, 256 ekspertów / 8 aktywnych, hidden 2048, natywne
  `max_position_embeddings=1048576`; FP8 block 128 dynamic; multimodalny
  (vision_config). `reasoning_effort`: `xhigh|high|low|off` (domyślnie high);
  `preserve_thinking` domyślnie włączone.
- Lokalne obrazy `vllm/vllm-openai:latest` (0.33.0) i `:nightly` (0.34.1rc)
  znają architektury `Qwen4Exp*` — **nie** `Qwen4Moe*`. Na Docker Hub jest
  tag **`vllm/vllm-openai:qwen4`** (`qwen4-x86_64-cu132`); trzeba go pobrać i
  sprawdzić parser `qwen4` (`--tool-call-parser qwen4 --reasoning-parser qwen4
  --enable-auto-tool-choice`, wg planu §2b).
- GPU: **brak wolnej wyspy** — `vllm-dsv41` na GPU 0–3, `vllm-inkling` na
  4–7. Plan Etapu I zakłada Qwen4 na jednej wyspie **zamiennie z Inklingiem**.
  To decyzja użytkownika przed Cz. 1 (nie restartujemy silników sami).
- LiteLLM (`~/perliczka_proj/serving/litellm-config.yaml`) ma modele
  `deepseek-v4.1-flash` i `inkling-2-small`; trzeba dodać wpis Qwen4 z
  `supported_endpoints: /v1/chat/completions, /v1/messages`.

## Kroki

### Cz. 0 — preflight (10 min)

- Decyzja slotu GPU: np. zatrzymać `vllm-inkling` (4–7) na czas eksperymentów
  z Qwen4 (Inkling wraca potem / zamiennie); `vllm-dsv41` zostaje nietknięty.
- Pobrać `vllm/vllm-openai:qwen4` (lub `qwen4-x86_64-cu132`); sprawdzić:
  obsługa `Qwen4MoeForConditionalGeneration`, parser `qwen4` w CLI/API,
  wymagane flagi z recepty vLLM (model card linkuje
  `recipes.vllm.ai/Qwen/Qwen4-35B-A3B`); zapisać wersję obrazu.
- Sprawdzić rozmiar/cache/VRAM (FP8 ~40 GB + osadzenia n-gramowe ~20 GB RAM
  hosta wg §2b; do potwierdzenia).

### Cz. 1 — serwowanie Qwen4 za LiteLLM (~30–60 min)

- Dodać serwis (compose prof. `qwen4`, wyspa 4–7, TP4) lub uruchomić kontener
  testowy: `--served-model-name qwen4-35b-a3b` (nazwa robocza), port np.
  8112, `--max-model-len` wg pamięci/okna (cel ≥ 262144, natywnie 1M),
  `--gpu-memory-utilization` ostrożnie, `/v1/models` i `/v1/chat/completions`
  + tool call.
- Dodać passthrough `/v1/messages` w LiteLLM (obsługa `tool_use`/tool-calling)
  — sprawdzić, czy `claude-code` może mówić do Qwen4 jak do pozostałych.
- Bramka A: `/v1/models` w LiteLLM pokazuje Qwen4; prosty request z
  narzędziem wraca z tool call; test `/v1/messages` przez LiteLLM.

### Cz. 2 — smoke: 1 zadanie C# z Qwen4 (~30 min)

- `karotte run --task serilog-2116 --agent claude-code --model
  hosted_vllm/qwen4-35b-a3b --proxy http://172.17.0.2:8100 --runtime docker`
  z `--agent-env CLAUDE_CODE_MAX_CONTEXT_TOKENS=…` (Qwen4 ma 1M;
  kompaktacja/output wg modelu) + transkrypt.
- Bramka B: przebieg kończy się scoringiem 0/1, są zdarzenia `token_usage`,
  brak błędu HTTP/parsera; zapis: model, flagi CC, score, tokeny, czas,
  uwagi o tool-callach (m.in. czy `reasoning_effort`/thinking działa).
- Jeśli tool-calling nie działa: zapisać pełny błąd i nie stroić w tym
  slocie; to jest sygnał, co wymaga konfiguracji.

### Cz. 3 — runner porównań (~1 h)

- Skrypt w `agent-evals/scripts/` (np. `run_eval_matrix.py`): pętla
  model × zadanie × powtórzenie, wywołuje `karotte run` (claude-code),
  zapisuje transkrypt per przebieg i wiersz do JSONL:
  `model, task, repeat, score, expected/passed, input_tokens, output_tokens,
  tool_calls, elapsed_s, errors`; wznowienie (pomija ukończone),
  `--dry-run`, stały proxy z `docker inspect`.
- Testy jednostkowe parsowania transkryptu/podsumowania; nie uruchamia
  modeli w testach.
- Bramka C: `--dry-run` pokazuje plan; jeden realny przebieg zapisuje wiersz
  i podsumowanie.

### Cz. 4 — baseline na serilog (~1–2 h, głównie czekanie)

- Modele: `qwen4-35b-a3b`, `deepseek-v4.1-flash`, `inkling-2-small`.
- Najpierw smoke: 1 zadanie × 1 powtórzenie na model; potem pełne
  **12 zadań serilog × 5 powtórzeń** (60 przebiegów/model).
- Uwaga slot: Qwen4 i Inkling dzielą wyspę 4–7 — przebiegi naprzemiennie
  (np. naprzemienne batche modeli) albo najpierw jeden model, potem drugi;
  DeepSeek na 0–3 może wtedy działać równolegle.
- Wynik: tabela per model (odsetek rozwiązanych, rozrzut, tokeny, czas) i
  per zadanie; zapis w `results/raw/<data>_qwen4_csharp_eval/`.

### Cz. 5 — rozszerzenie C# (następny plan)

- Generalizacja manifest/suita/sędzia/obraz z serilog na pozostałe 6 repo:
  `test_cmd`/nazwa solution/sdk per repo z `SPECS_*` (bez Avalonii); walidacja
  gold 12/12 = 1, pusty 12/12 = 0 → zestaw v0 = 24 zadania.
- Decyzja: walidować pozostałe ~85 zadań (bez Avalonii; łącznie 109) i które
  repo przenieść do Karotte; potem strojenie harnessu pod Qwen4.

### Cz. 6 — dokumentacja i commit

- Aktualizacja planu nadrzędnego (§2g?) i `agent-state.md`; commit wyników
  i runnera.

## Bramki / cięcie

| Bramka | Kryterium |
|---|---|
| A | Qwen4 w LiteLLM; `/v1/models`, chat + tool call, `/v1/messages` |
| B | `serilog-2116` + `claude-code` + Qwen4: scoring i `token_usage`, bez `error` |
| C | runner zapisuje poprawny wiersz i podsumowanie |

Cięcie: najpierw Cz. 0–2 (smoke); pełny baseline tylko jeśli B przejdzie.
Cz. 5 (6 repo) to osobny plan po pierwszych liczbach z serilog.

## Świadomie pominięte

- Avalonia, finetuning LoRA, walidacja pozostałych ~85 zadań w tym planie.
- Zmiany w `vllm-dsv41` (zostaje na 0–3; Qwen4 zamiennie z Inklingiem).
- Ranking/pełne 109 zadań bez wcześniejszego zamrożenia zestawu.

## Walidacja planu (2026-12-22, bez GPU)

Sprawdzone: config/model card Qwen4 (architektura, okno, reasoning), brak
`Qwen4Moe*` w lokalnych obrazach vLLM, tag `qwen4` na Docker Hub, obecny stan
GPU/kontenerów, wpisy LiteLLM. Niesprawdzone: faktyczna obsługa modelu przez
obraz `qwen4`, zachowanie `/v1/messages`/tool-calling, czasy generacji, VRAM
na TP4, czas 60 przebiegów/model.

## Otwarte decyzje

- Slot GPU: czy zatrzymujemy Inkling (4–7) na czas Qwen4 (i jak przełączamy)?
- Nazwa modelu w LiteLLM (`qwen4-35b-a3b`?).
- Konfiguracja `claude-code` dla Qwen4: okno (1M?), próg kompaktacji,
  `MAX_OUTPUT_TOKENS`, `reasoning_effort` (model domyślnie high/preserve).
