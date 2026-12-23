# Agent State - nanoserve-mini

Repo-tracked handoff state for Claude Code, Codex, and human work. Keep it concise
and current. Maintained by the `sync-state` / `tidy-docs` routines (see
`docs/templates/`); Git is the archive.

---

## Summary cursor

- Last summarized commit: `0d05227`
- Last summarized at: 2026-08-11 (prezentacja dostarczona; prep DCGM + runbook
  drabinki; wieczorem: porządki repo i runbooki demo — przed sesją 2026-08-12)

---

## Current phase

**Phase 1** (plan zakładał tygodnie 1-3 z 12; stan na 2026-08-11: projekt na
razie zatrzymany w fazie 1, maj→sierpień) — vLLM serving baseline +
observability + multi-model proxy.

Phase 1 minimum milestone met: proxy/benchmark done, W1 write-up complete (all 8 threads, `5fc9648`), Grafana dashboard validated under batched load for W1 (fuller panel hardening continues under #34).

Live state:

- Kimi-K2.6 runs on the 8×H200 NVL server through Docker Compose as service `vllm`, exposed on port 8000, using TP=8 + Eagle3 speculative decoding. Compose defaults updated 2026-06-05 (`6c9db1c`): Kimi `--gpu-memory-utilization 0.6` (was 0.65), added `--max-num-batched-tokens 4096`, speculative-config now carries `"max_model_len":8192`.
- DeepSeek-V4-Flash runs alongside Kimi as service `vllm-small`, exposed on port 8004; current compose default is `DEEPSEEK_GPU_MEM_UTIL:-0.2` after the 2026-06-05 T3 sweep (was 0.25); speculative-config gained `"max_model_len":8192`.
- OpenWebUI is running in compose, but the 2026-05-27 start snapshot showed it as unhealthy.
- LiteLLM Proxy runs on port 4000 and routes by `model` to Kimi and DeepSeek. Smoke tests through proxy passed for both upstreams.
- `run_bench_suite.py` has been run through LiteLLM Proxy for both Kimi K2.6 and DeepSeek-V4-Flash; results are committed.
- Prometheus + Grafana configuration exists under `serving/compose/`, including provisioned dashboards: Phase 1 vLLM (`vllm-phase1.json`, panele zwalidowane pod obciążeniem 2026-06-05), GPU hardware DCGM (`dcgm-gpu.json`) i korelacyjny vLLM+DCGM (`vllm-dcgm-combined.json`) — oba DCGM czekają na deploy exportera (sesja 2026-08-12).
- Kimi K2.6 TTFT/TPOT parsing fixed (issue #31): `measure_ttft_once.py` now records a separate `ttft_any_token_seconds` / `tpot_any_token_seconds` covering reasoning-trace text (`delta.reasoning` / `delta.reasoning_content`) while `ttft_seconds` stays final-answer-only. Verified against the committed stream-debug artifacts.

Phase 1 deliverables still owed:

- **Prometheus + Grafana dashboard** — DONE (2026-06-05: walidacja nazw metryk + panele pod obciążeniem; screenshoty przed/po NVLink 2026-08-03). Rozszerzenie o DCGM w toku pod #34.
- **W1 write-up** — DONE (2026-06-05): all 8 threads written from committed evidence with `## Evidence` provenance; index baseline table + KV-budget synthesis filled (`5fc9648`).

---

## Current known status

- GitHub repo exists: `https://github.com/Czyszka/nanoserve-mini.git`.
- Local Windows laptop bootstrap is done; Python workflow uses `uv`; `ruff` + `pytest` configured; `.gitattributes` normalises line endings.
- Local research PDFs and Claude/Codex worktrees stay outside Git (`docs/**/papers/`, `.claude/worktrees/`, `.uv-cache-codex/`).
- **Server**: ubuntusrv2 (Ubuntu 24.04, 8×H200 NVL 143 GB, CUDA 13.2, driver
  595.58.03) z **NVLink 4-way** (07-31: dwie wyspy NV6 GPU 0-3 / 4-7,
  cross-island SYS; macierz `topo -m` i topologia w `infrastructure.md` §2.2;
  zyski i synteza: `results/summaries/2026-08-03-nvlink-day-summary.md`,
  T9 §14). Datasheet Supermicro SYS-521GE-TNRT zmirrorowany w
  `docs/operations/sys-521ge-tnrt.md`.
- **Reguła wygrzewki (od 08-03, obowiązkowa):** pomiar zawsze po
  benchu-wygrzewce na odrzut (`benchmark-methodology.md`, "Engine warm-up
  rule").
- **Kimi + DeepSeek + OpenWebUI + LiteLLM compose**: canonical compose lives at `serving/compose/docker-compose.kimi-k2.6.yml`.
- **Silnik Kimi: vLLM v0.26.0 (od 08-07) + drafter Eagle3.** Obowiązkowy
  workaround `--compilation-config pass_config.fuse_allreduce_rms=false` (race
  przy capture grafów CUDA na TP8/wyspach 4+4; diagnoza w
  `results/raw/2026-08-07_kimi_v026_*`); DeepSeek (`vllm-small`) nadal na 0.20.
  DFlash odrzucony po A/B 08-07 (`results/runs/2026-08-07_kimi_dflash_ab/NOTES.md`);
  benche c1 Kimi ZAWSZE na SWE custom — porównywalność z historią (szczegóły
  w tabeli decyzji).
- **Observability compose**: `serving/compose/docker-compose.observability.yml`
  (Prometheus + Grafana + renderer + od 2026-08-11 `dcgm-exporter` — prep
  laptopowy, deploy 2026-08-12) plus `serving/compose/prometheus/prometheus.yml`
  i provisioning w `serving/compose/grafana/provisioning/`.
- Benchmark/metrics producer scripts on `main` (`benchmarks/scripts/`):
  `request_once`, `measure_ttft_once`, `run_sequential_benchmark`,
  `collect_metrics_snapshot`, `sample_gpu_metrics`, `run_bench_suite`.

---

## Important project docs

Read these before non-trivial changes:

- `AGENTS.md` / `CLAUDE.md` - agent rules, validation, scope boundaries, secrets/results policy.
- `docs/project/roadmap.md` - durable scope, phases, Definition of Done, and out-of-scope boundaries.
- `docs/operations/infrastructure.md` - machine roles, server/laptop workflow, and environment policy.
- `docs/operations/benchmark-methodology.md` - benchmark modes, result schema contract, and `--run-id` layout.
- `serving/compose/` and `serving/runbooks/` - live stack configuration and operational commands.
- `docs/README.md` - full documentation map when more context is needed.

Do not rewrite the roadmap/scope document unless explicitly asked.

---

## Current technical direction

Benchmark scripts use MLPerf-inspired lite modes. The script ↔ `benchmark_mode` ↔
schema table, the `--run-id` output layout, and the `run_bench_suite.py`
one-command launcher are documented in `docs/operations/benchmark-methodology.md`;
schema identifiers are exported from `benchmarks/scripts/_schemas.py`.

---

## In flight

Active issues and where each stands — the project's live pulse. One line each:
status, not a task list. Update when work moves.

- **#52 — potok Qwen4 w Claude Code:** plan nadrzędny
  `docs/plans/2026-12-11-qwen4-claude-code-potok.md` (ewaluacja → harness →
  destylacja LoRA → pakiet offline 2×A6000; runner Karotte, zadania z
  prawdziwych zgłoszeń). **Sesje 2026-12-16 i 2026-12-22 wykonane**
  (`results/raw/2026-12-16_agent_evals_env/`, `results/raw/2026-12-22_agent_evals_gold/`,
  wyniki w §2d–2f planu): Karotte zbudowany, `builtin` i `claude-code`
  przechodzą zadanie próbne; po poprawce harnessu (`449a4e9`) gold
  SWE-Sharp-Bench zaliczony **24/24** (12 serilog + 12 z 6 repo); wagi Qwen4
  pobrane 2026-12-17 (55 plików, ~57 GiB). **Stały proxy piaskownicy:**
  kontener `agent-evals-proxy` (skrypt `serving/perliczka/agent-evals-proxy.py`,
  README, `163a30e`): słucha tylko na adresie z default bridge (bez `0.0.0.0`
  i bez publikacji portu), ruch kontener→kontener przez `perliczka_net`,
  bez reguł ufw; test end-to-end Karotte passed 2/2. **Pilot §2c — Karotte
  z `serilog/serilog` (2026-12-22) wykonany** (§2f,
  `results/raw/2026-12-22_serilog_karotte/`): 12 zadań `serilog-*`, sędzia
  gold 12/12 = 1.0 / pusty 12/12 = 0.0, offline (`--network none`), 1 przebieg
  `claude-code` + DeepSeek przez proxy = 1.0 (4/4, ~32 s). Notatka upstream:
  `docs/project/upstream-propozycje.md` (`ca0629d`). **Krok 0/2 — Qwen4 w
  harnessie C# (2026-12-22):** Qwen4-35B-A3B-FP8 w vLLM
  (`vllm/vllm-openai:qwen4`) na GPU 4–7 jako DP4×TP1, routowany w LiteLLM
  jako `qwen4-35b-a3b`; Inkling zatrzymany. **Baseline 24 zadania C# ×1:**
  DeepSeek **15/24 (62,5%)**, Qwen4 **12/24 (50%)**; na 12 nowych zadaniach
  6 repo **remis 6/12** (te same zadania); Qwen4 ~4,7× input, ~3,9× output
  i ~4,1× czas (`results/raw/2026-12-22_qwen4_csharp_eval/`).
  **Rozszerzenie C# na 6 repo (2026-12-23):** suita `swe_sharp` —
  autofac, moq, messagepack, polly, restsharp, spectreconsole (12 zadań,
  Avalonia wykluczona); walidacja offline gold **12/12 = 1.0**, pusty
  **12/12 = 0.0** (`results/raw/2026-12-22_swe_sharp_6repo/`); obraz 11,5 GB
  (7 SDK, runtime 3.1/6/7/8, cache 4,7 GB). `karotte tasks list` = 24 zadania.
  **Strojenie (2026-12-23):** kontekst 200k/160k i instrukcja z
  `dotnet build`/`dotnet test` — oba bez poprawy score (2/4 na podzbiorze,
  dłuższe przebiegi), wycofane (`results/raw/2026-12-23_qwen4_tuning/`).
  **Diagnoza porażek (2026-12-23):** 12 porażek Qwen4 to głównie hidden test
  patch kodujący dokładny kontrakt API spoza issue (compile-errory 1890/1906/
  1908/1955/2055, walidacja restsharp, policy spectre) — te same testy padają
  u DeepSeeka (9/12 wspólnych); złoty sędzia OK
  (`results/raw/2026-12-23_qwen4_failure_diagnosis/NOTES.md`).
  **Filtr zadań (2026-12-23):** `agent-evals/task_filter.json` wyklucza 7
  zadań API-ambiguous (domyślnie w runnerze, `--include-excluded` przywraca);
  na 17 pozostałych oba modele mają **12/17 (70,6%)** i te same 5 porażek
  (`results/raw/2026-12-23_qwen4_failure_diagnosis/NOTES.md`).
  **Walidacja pozostałych zadań (2026-12-23):** dodano i zwalidowano offline
  **83 zadania** (z 85; 2 bez list testów w datasecie); **80/80 gold =
  1.0, 80/80 empty = 0.0**; wyłączone 3 niedziałające (`polly-1472` NU1010,
  `efcore-28261/33106` Cosmos). Suite: **104 zadania** (12 serilog + 92
  swe_sharp, 87 snapshotów), obraz 41,6 GB; `task_filter.json` (7 starych
  ambiguous) → 97 domyślnych (`results/raw/2026-12-23_swe_sharp_85/`).
  **Następny krok:** decyzja o włączeniu 80 nowych zadań do porównań i
  ewentualne powtórzenia (5×). Podsumowanie etapu (materiał do dokumentacji):
  `docs/project/2026-12-23-podsumowanie-harness-csharp-qwen4.md`.
  **Otwarte:** patch harnessu jako utrzymywany artefakt /
  upstream do `prose`; compose perliczki zsynchronizowany z hostem (`a50444f`,
  Qwen4 `e4ff89d`/`9686d67`).
- **#34 — observability/DCGM:** dashboard Phase 1 zwalidowany pod obciążeniem
  (2026-06-05, 18 paneli na realnych nazwach v0.20); prep DCGM gotowy
  2026-08-11 (exporter w compose + CSV liczników + scrape job + dashboardy
  `nanoserve-dcgm-gpu` i `nanoserve-vllm-dcgm`); deploy i walidacja pól wg
  `docs/plans/2026-08-12-dcgm-observability.md`. Caveat: nazwy metryk vLLM
  weryfikowane na v0.20, Kimi na 0.26 — inwentarz w planie (Cz. 4). Runbooki:
  `serving/runbooks/load-test-and-grafana.md` oraz
  `serving/runbooks/kimi-concurrency-ladder-swe.md` (drabinka c=1/16/32/64).
- **Runbooki demo (gotowce):** decyzja 2026-08-11 — bash `lib.sh` + `demo-*.sh`
  wg kontraktu `serving/runbooks/demo-conventions.md` (read-only wobec stacku,
  artefakty poza repo); lib przetestowany na laptopie (strict mode, fail-fasty),
  test serwerowy = opcjonalna Cz. 6 planu 08-12; pierwszy gotowiec
  `demo-kimi-grafana.sh` po sesji DCGM.
- **W1 (#37 + artykuł + T9):** write-up 8 wątków, artykuł, T9 i notatka
  decyzyjna NVLink — COMPLETE; one-pager case study dodany 2026-08-10.
  Otwarte: T2/T5/T8 nie niosą wierszy z dowodami 2026-06-10 (P0/P2).
- **Prezentacja meetupowa NVLink: DOSTARCZONA (2026-08-09/10)** — samodzielny
  `index.html`, speaker notes do druku, wykresy W0–W7;
  `docs/presentations/2026-07-31-nvlink-meetup/`.
  **v2 DOSTARCZONA (2026-09-04):** ~20 min, 11 slajdów + 4 zapasowe,
  `docs/presentations/2026-09-03-nvlink-meetup-v2/index.html` (bez notatek —
  notatki i Q&A w `tresc-slajdow-v2.md`; build: `generate_charts.py` +
  `build_index.py`). Oś: anomalia → DCGM → rozkład kroku (84% komunikacja,
  Amdahl) → 122 rundy/token → rachunek 24,10 s (runda 0,873 ms = 0,238
  osobno + 0,635 czekania; `all-8 nop2p` 238 µs) → mostki (0,452 ms; przesył
  i koszt stały bez zmian, przystanki 0,183→0,085) → efekt 2,1–6,3×.
  Otwarte: konfund Qwen TP1 1202→1710 tok/s czerwiec→sierpień bez mostków
  (tylko w Q&A); cena mostka ~4,5 tys. zł wg użytkownika.
- **Sesja serwerowa 2026-09-04 WYKONANA:** Qwen TP1, okno mocy DCGM 307 s
  pracy (`results/runs/2026-09-04_qwen_tp1_okno_mocy/`). Predykcje: P2–P5
  w paśmie (moc mediana 459 W, p5 377, maks 577; SM_ACTIVE 0,696; PCIe RX
  0,08 GB/s; 1841 tok/s), P1 nieznacznie poniżej pasma (307 s vs 330–400,
  próg falsyfikacji 300 s) — 2400 promptów w 334 s. Linia Qwena na slajdzie 3
  podmieniona, puenta 400–600 → 380–580 W. Plan sesji:
  `docs/plans/2026-09-04-qwen-tp1-okno-mocy.md` — jeden pomiar: Qwen TP1,
  okno mocy DCGM ≥ 340 s (ten sam bench SWE c=64 co 08-31, `--num-prompts`
  600 → 2400; `vllm bench serve` cyklicznie powtarza 300-liniowy zbiór).
  Cel: na slajdzie 3 prezentacji v2 zielona linia odniesienia urywa się po
  ~80 s przy 360 s okna Kimi. Po sesji podmienić ścieżkę w `w0_moc_w_czasie`
  (`generate_charts.py`) i przebudować `index.html`. ~55 min, restore Kimi
  nietykalny.
- **Sesja 2026-08-31/09-02 (latencja all-reduce + grid Qwen + profile):**
  dane w repo (`8d7ef5b`), podsumowanie z werdyktami predykcji:
  `results/summaries/2026-08-31-latencja-dostepu-summary.md`. Kluczowe:
  NVLink nie skraca rundy przy małych wiadomościach (~28–54 µs jak nop2p),
  wygrywa przepustowością od ~512 KB (14×); krzywa TP Qwen c32 po NVLinku
  2015/2467/2990/1974; kontrola narzutu profilera nie przeszła (trace'y
  jakościowe). Teza „latencja, nie przepustowość" wycofana — mechanizm do
  przepisania w #50/T9. Burn-in poza zakresem (test klimatyzacji).
- **Drafter k=4 (plan 2026-08-10):** sesja wykonana (wg właściciela, 08-11),
  ale danych nie ma w repo — najpewniej nie zebrane albo nie wrzucone. Jeśli
  artefakty leżą na serwerze, dociągnąć przy okazji sesji 08-12; inaczej wynik
  pozostaje nieudokumentowany (plan:
  `docs/plans/2026-08-10-kimi-dflash-k4-swe.md`).
- **Benchmark Ollamy po LAN (firmowy PoC 2×A6000):** samodzielny, przenośny
  tool `benchmarks/ollama_lan_bench/` (2026-08-14, na `main`) — sekwencyjne
  zapytania do OpenAI-compat `/v1` Ollamy, start o zadanej godzinie
  (`--start-at`), prompt literal lub dataset SWE (`--dataset-offset` dla
  rozłącznych wycinków per klient), metryki TTFT/TPOT/E2E/throughput;
  logika pomiarowa vendorowana z `benchmarks/scripts/`. Klienci są offline
  bez Pythona → `bench_ollama.py` przepisany na czysty stdlib (urllib,
  zero zależności), a `build_kit.py` (uruchamiany na serwerze Linux —
  jedynej maszynie z internetem) składa `dist/ollama_bench_kit.zip`:
  embeddable CPython (pin 3.12.10) + skrypt + dataset SWE + run_bench.bat
  (CRLF) + README_KIT.txt. Do zebrania: pierwsze realne runy z klientów.
- **Claude Code na klientach offline (osobny stack):**
  `benchmarks/claude_code_kit/` (2026-08-14) — `build_kit.py` składa z
  istniejącego katalogu narzędzi offline (Node.js, npm z
  @anthropic-ai/claude-code, Python 3.12, opcjonalnie uv, userdir `.claude`;
  autodetekcja kotwic + flagi override) kit dla Windows: `claude.bat`
  (ANTHROPIC_BASE_URL/TOKEN/MODEL wpisane przy budowie, env per-sesja,
  telemetria/autoupdate off) + `setup.bat`/`setup_client.py` (kopiа `.claude`
  do profilu z backupem, opcjonalny `--persist` setx, smoke test
  `claude --model <m> -p "Zaplanuj pracę"`). Bez pośredników (decyzja:
  ŻADNEGO LiteLLM): Claude Code celuje wprost w Ollamę — v0.14.0+ ma
  natywne Anthropic `/v1/messages`; token dowolny (ignorowany), zalecany
  kontekst ≥32k. Do zrobienia: build z realnego katalogu narzędzi i smoke
  na Windowsie.
- **#48 — speculative decoding methodology:** research issue otwarte; laptopowy
  follow-up przed finalnym T6.
- **#49 — pin observability images:** floating tagi (`latest`/`v3`); zrzut
  digestów wpisany do planu sesji 2026-08-12 (Cz. 5), pin po sesji.
- **#50/#51 — NVLink:** rozliczone/zamknięte; werdykty i historia:
  `results/summaries/2026-08-03-nvlink-day-summary.md`,
  `results/summaries/2026-06-11-nvlink-boundary-verdict.md`, T9, handoff log.

> Wpisy In flight skompaktowane 2026-08-11 do formatu sekcji (status, nie
> historia sesji). Pełna historia: `git show 0d5c2e0:docs/operations/agent-state.md`.

---

## Immediate next steps


Deferred items (GPU sampling in `run_bench_suite.py`, `aggregate_runs.py` Wave C)
are tracked under "Open questions / blockers" below.

---

## Standard commands

LiteLLM proxy benchmark examples:

```bash
uv run python -m benchmarks.scripts.run_bench_suite \
  --base-url http://127.0.0.1:4000 \
  --metrics-base-url http://127.0.0.1:8000 \
  --model kimi-k2.6 \
  --api-key "$LITELLM_MASTER_KEY" \
  --warmup 1 \
  --runs 3

uv run python -m benchmarks.scripts.run_bench_suite \
  --base-url http://127.0.0.1:4000 \
  --metrics-base-url http://127.0.0.1:8004 \
  --model DeepSeek-V4-Flash \
  --api-key "$LITELLM_MASTER_KEY" \
  --warmup 1 \
  --runs 3
```

Observability checks:

```bash
docker compose -f serving/compose/docker-compose.observability.yml ps
curl -fsS http://127.0.0.1:9090/-/healthy && echo "prometheus OK"
curl -fsS http://127.0.0.1:3001/api/health && echo "grafana OK"
curl -s http://127.0.0.1:9090/api/v1/targets \
  | jq '.data.activeTargets[] | {job: .labels.job, health: .health, scrapeUrl: .scrapeUrl, lastError: .lastError}'
```

---

## Current decisions

| Area | Decision |
|---|---|
| Central sync | GitHub repo |
| Laptop role | dev, docs, analysis, parser fixes, repo hygiene |
| Server role | primary GPU execution; avoid docs-only work during server slots |
| Optional cloud | backup GPU access only |
| Python workflow | `uv` on laptop and server |
| Heavy GPU deps | not in laptop base config |
| Repo layout | code under `benchmarks/scripts/`; ops under `serving/`; outputs under `results/`; docs under `docs/` |
| vLLM setup | Docker Compose using `vllm/vllm-openai:v0.20.0-cu130-ubuntu2404` |
| vLLM strategy | Kimi uses TP=8 + Eagle3 speculative decoding; single-node DEP did not work |
| Primary model | `moonshotai/Kimi-K2.6` served as `kimi-k2.6` |
| Small-model experiment | `deepseek-ai/DeepSeek-V4-Flash` served as `DeepSeek-V4-Flash`, default cap lowered to 0.20 after 2026-06-05 clean sweep (0.15 hard-fails, 0.20/0.25 OK) |
| Compose file | `serving/compose/docker-compose.kimi-k2.6.yml` is the canonical Kimi/DeepSeek/OpenWebUI/LiteLLM compose |
| Interactive UI | OpenWebUI exists in compose but was unhealthy in the 2026-05-27 start snapshot |
| Multi-model proxy | LiteLLM Proxy is in compose and smoke-tested; benchmark suite ran through it for both models |
| Observability | Prometheus/Grafana compose exists; runtime data should use explicit host paths when local control matters |
| Benchmark methodology | MLPerf-inspired lite, not official MLPerf; first modes are SingleStream-lite correctness/latency/repeated |
| Benchmark output | `results/runs/<run_id>/<benchmark_mode>/` + `results/runs/<run_id>/server_metrics/` |
| Agent memory | `docs/operations/agent-state.md` is repo-tracked shared handoff |
| Claude Code entrypoint | root `CLAUDE.md` |
| Codex entrypoint | root `AGENTS.md` |
| State updates | Codex and Claude Code must update `docs/operations/agent-state.md` after meaningful work and before commit/push handoff |
| Local papers | Stored in ignored `docs/**/papers/`; commit summaries separately if useful |
| Coding-agent benchmarks | Archived 2026-05-17 to `archive/coding-agent-tasks` branch; not part of Phase 1 DoD |
| NVLink 4-way | Zainstalowany 2026-07-31 (wyspy 4+4); GO dla batched TP≥4 potwierdzony pomiarem (2,08–2,97×); #51 zamknięte, #50 rozliczone komentarzem (zamknięcie po stronie właściciela) |
| Metodologia benchów | Od 2026-08-03 obowiązkowa wygrzewka po każdym starcie silnika; porównania konfiguracji tylko ciepłe-z-ciepłym; dekompozycje <10% wymagają A/B/A/B n≥3 |
| Rekonstrukcje "bez NVLinku" | `NCCL_P2P_DISABLE=1` nie zeruje ruchu NVL (ścieżki poza NCCL) — dawki tego typu są z definicji częściowe (T9 §14.6) |
| vLLM 0.26 dla Kimi | Od 2026-08-07 Kimi na `v0.26.0` z obowiązkowym `pass_config.fuse_allreduce_rms=false` (race przy capture grafów na TP8/4+4, klasa vllm#46253; 2×PASS potwierdzenia, 5×FAIL bez flagi); bramka wydajnościowa zaliczona: c32 warm 676 vs 594 tok/s (+13,8%). DeepSeek zostaje na 0.20 — migracja osobno |
| Plany sesji | Tagi obrazów Docker weryfikowane w rejestrze przed wpisaniem do planu (0.26.1rc0 istniał na GH, nie miał obrazu); helpery przenoszone ze sprawdzonych planów (wzorzec: `2026-08-03-nvlink-gap-fill.md`), zmienne raz w Cz. 0; checki fail-fast tylko na zweryfikowanym formacie danych (inspect escapuje cudzysłowy JSON) |
| Drafter Kimi | Eagle3 (k=3) zostaje; NVIDIA DFlash odrzucony po A/B 2026-08-07 (wolniejszy w c1 i c32, +0,05 util pamięci); hipoteza k=4 świadomie nieprzetestowana. Benche c1 Kimi ZAWSZE na SWE custom (nie random) — porównywalność z historią |

---

## Open questions / blockers

- [ ] **GPU hardware metrics (DCGM) — HIGH VALUE, elevated 2026-06-05.** vLLM
  `/metrics` has zero GPU-load signal (power, SM/Tensor/DRAM activity, VRAM).
  The 2026-06-05 load test surfaced exactly why this matters: nvidia-smi showed
  100% GPU-Util but only ~180-240 W / 600 W (memory-bound decode) — invisible on
  the current dashboard. Plan: add a `dcgm-exporter` container, a Prometheus
  scrape job for it, and a "GPU hardware" dashboard row
  (`DCGM_FI_DEV_POWER_USAGE`, `DCGM_FI_PROF_SM_ACTIVE`,
  `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE`, `DCGM_FI_PROF_DRAM_ACTIVE`,
  `DCGM_FI_DEV_FB_USED`). Config is laptop-writable prep (no GPU needed to
  author); exporter run needs a server slot. Still under #34 — was "deferred,
  don't block W1"; now the most valuable observability extension. **2026-06-07:**
  added a #34 comment scoping a follow-on study — correlate GPU-util ↔ HBM
  bandwidth and disambiguate HBM-bound vs TP-comms-bound; needs DCGM
  `DRAM_ACTIVE` / `TENSOR_ACTIVE` / `NVLINK_*` / `PCIE_*` counters; maps to W2.
  **2026-08-03:** pola NVL 1011/1012 działają host-side (`dcgmi dmon`, probe
  nagłówka obowiązkowy — ciche pominięcie przy niedostępności); topologia po
  montażu mostków w `infrastructure.md` §2.2. Exporter (kontener + scrape job
  + wiersz dashboardu) nadal do zrobienia: prep laptopowy → deploy w osobnym
  touchu.
- [ ] Should `sample_gpu_metrics` be integrated into `run_bench_suite.py`, or stay as a separate explicit tool?
- [ ] Which Kimi-K2.6 memory parameters are stable enough for long runs while DeepSeek stays up beside it?
- [ ] When to implement `benchmarks/scripts/aggregate_runs.py` (Wave C)?

---

## Last validation

2026-08-14 (remote) ollama_lan_bench stdlib-only + kit offline dla Windows:

```text
cd benchmarks/ollama_lan_bench && uv sync --extra dev && uv run pytest    36 passed
cd benchmarks/ollama_lan_bench && uv run ruff check .    OK
uv run ruff check benchmarks/ollama_lan_bench (root config)    OK
uv run pytest (root)    132 passed (regresja bez zmian)
smoke golym systemowym python3 bez zadnych paczek (port zamkniety): wiersz error=URLError, exit 0
build_kit e2e na atrapie embeddable zipa: struktura kitu + zip OK (download z python.org
  zablokowany przez proxy srodowiska CI — na serwerze z otwartym internetem dziala;
  sha256 drukowany, pin przez --expected-sha256)
zastane bledy root ruff w download_swe_bench_lite.py i results/runs/2026-07-31_*/nvlink/*.py — nietkniete
```

> Starsze bloki walidacji skompaktowane 2026-08-11 (szablon sync-state: tylko
> najnowszy blok). Pelna historia: `git show 5a2dd3c:docs/operations/agent-state.md`.

---

## Handoff log

Newest entry first.

### 2026-08-14 (3) - claude_code_kit: pakiet startowy Claude Code dla klientów offline

- Why: kolejny etap testów w sieci klientów (osobny stack) — uruchomienie Claude Code na offline'owych Windowsach przez gateway LAN; użytkownik ma gotowy katalog narzędzi offline (uv, python3.12, nodejs, npm z claude, userdir .claude), kit ma z niego składać paczkę bez pobierania czegokolwiek.
- Did: nowy `benchmarks/claude_code_kit/` — `build_kit.py` (stdlib-only; autodetekcja kotwic node.exe / cli.js / python.exe / uv.exe / .claude z flagami override, walidacja + błędy przy niejednoznaczności; generuje claude.bat z wpisaną konfiguracją gatewaya i wyłączoną telemetrią/autoupdate, setup.bat, kit_config.json, README_KIT.txt — wszystko CRLF; zip w dist/). `setup_client.py` (odpalany kitowym pythonem): kopia `.claude` do profilu z backupem timestampowanym, `--persist` przez setx (runner wstrzykiwalny), smoke test `claude --model <m> -p "Zaplanuj pracę"` z timeoutem 600 s i diagnozą. 22 testy na atrapach; własny pyproject (deps []).
- Range: branch `claude/ollama-benchmark-script-uv-z2od5s`, po FF również `main`
- Validation: kit 22 passed + ruff OK (oba configi), root pytest 132 passed.
- Next: (korekta tego samego dnia — LiteLLM wykluczony decyzją użytkownika) Ollama v0.14.0+ ma natywne Anthropic `/v1/messages`, więc `--base-url` celuje wprost w Ollamę, `--auth-token` default `ollama` (ignorowany przez serwer); zbudować kit z realnego katalogu narzędzi, smoke na Windowsie; potem pomiary agentowe (`claude -p --output-format json`).

### 2026-08-14 (2) - ollama_lan_bench: stdlib-only + offline'owy kit dla Windows

- Why: komputery-klienci okazały się offline, bez Pythona i uv — dotychczasowy zestaw (uv doinstalowuje httpx z sieci) nie mógł na nich działać; internet jest tylko na serwerze Linux.
- Did: `bench_ollama.py` przepisany z httpx na czysty stdlib (`urllib.request`; transport wstrzykiwalny — testy na fake'u zamiast MockTransport; zależności runtime = zero, działa nawet golym python3). Nowy `build_kit.py` (stdlib-only, odpalany na serwerze Linux): pobiera pinowany embeddable CPython 3.12.10 amd64 z python.org (walidacja strukturalna zipa, sha256 drukowany + pin `--expected-sha256`, `--embed-zip` dla paczki pobranej ręcznie), składa `dist/ollama_bench_kit.zip` = python/ + skrypt + dataset SWE + `run_bench.bat` (CRLF) + `README_KIT.txt` (PL). Testy 26→36; README z sekcją offline; `dist/` w .gitignore podkatalogu.
- Range: branch `claude/ollama-benchmark-script-uv-z2od5s`, po FF również `main`
- Validation: OK (blok wyżej)
- Next: na serwerze `python3 benchmarks/ollama_lan_bench/build_kit.py`, zip na pendrive, rozpakować na klientach, `run_bench.bat` wg README_KIT.txt; zebrać `results/` z klientów.

### 2026-08-14 - Samodzielny benchmark Ollamy po LAN (ollama_lan_bench)

- Why: firmowy PoC na Ollamie (2×A6000) nie ma żadnych liczb (TTFT/TPOT/throughput — patrz `docs/project/company-ai-support-h200-plan.md`); potrzebny przenośny skrypt odpalany z klientów w sieci o zadanej godzinie.
- Did: nowy samodzielny katalog `benchmarks/ollama_lan_bench/` (bench_ollama.py z nagłówkiem PEP 723 + własny pyproject/uv.lock + 26 testów na MockTransport + README z instrukcjami uv i koordynacją wielu klientów). Sekwencyjne streamingowe zapytania do OpenAI-compat `/v1/chat/completions` (normalizacja base-url łyka też `/v1`), `--start-at HH:MM|ISO` (najbliższe wystąpienie, chunki sleep 30 s), `--prompt` lub `--dataset` (SWE JSONL) + `--dataset-offset`, warmup poza statystykami, wiersz błędu zamiast przerwania runu, artefakty results.jsonl + summary.json z blokiem `client` (hostname, scheduled/actual start). Logika pomiarowa vendorowana 1:1 z `benchmarks/scripts/` (bez importów — przenośność). Odpowiedź na pytanie o `vllm bench serve` vs Ollama w README.
- Range: branch `claude/ollama-benchmark-script-uv-z2od5s`
- Validation: OK (blok wyżej)
- Next: skopiować katalog + dataset SWE na klientów, pierwszy realny run na endpoint Ollamy; potem ewentualnie agregacja wyników wielu klientów.

### 2026-08-11 - Prezentacja dostarczona + prep DCGM/runbook przed sesją 08-12

- Why: domknięcie materiałów meetupowych i laptopowe przygotowanie rozszerzenia monitoringu o DCGM przed jutrzejszym slotem serwerowym.
- Did: samodzielny deck `index.html` + speaker notes do druku + one-pager W1; plan sesji k=4 (2026-08-10) dopisany; runbook drabinki c=1/16/32/64 na SWE; prep dcgm-exporter (compose + CSV liczników + scrape job + dashboard per-GPU i korelacyjny vLLM↔DCGM) z planem sesji 2026-08-12 (bramka koegzystencji PROF, pull obrazu w tle, rollback <2 min); wieczorem: porządki repo (sync+tidy, agent-state 56→20 KB, `_cv/` w lokalnym exclude), konwencje runbooków demo + `lib.sh` + opcjonalna Cz. 6 (test lib) w planie sesji.
- Range: `3914f46..0d05227` (15 commits, w tym 2 własne sync/tidy)
- Validation: OK
- Next: sesja serwerowa wg `docs/plans/2026-08-12-dcgm-observability.md`.

### 2026-08-07/08 - A/B drafterów Kimi: DFlash odrzucony, Eagle3 zostaje

- Why: użytkownik chciał sprawdzić drafter NVIDIA DFlash jako zamiennik Eagle3 (wyjątek od scope, jawnie odblokowany).
- Did: sesja A/B na 0.26 (obie nogi util 0,65) — DFlash wolniejszy w c1 (1,07×) i c32 (0,89×), pozycje 4-7 bloku k=8 dają 15% akceptacji; bramka NIE, compose bez zmian; stack przywrócony w pełnym składzie; wykryty i odnotowany błąd metodyczny (c1-random vs historyczne c1-SWE).
- Range: `1072d48..3914f46` (4 commits)
- Validation: OK
- Next: materiał write-upowy z A/B (opcjonalnie); komentarz do vllm#46253 wciąż po stronie właściciela; migracja DeepSeeka na 0.26 — osobna decyzja.

### 2026-08-07 - Kimi na vLLM 0.26: diagnoza CUDA error i adopcja z workaroundem

- Why: podbicie vLLM 0.20→0.26 wywalało silnik Kimi CUDA errorem przy starcie; trzeba było znaleźć przyczynę i rozwiązanie optymalne wydajnościowo.
- Did: 3 iteracje (zrzuty diagnostyczne → matrix izolacyjny R1-R4 → potwierdzenie) wskazały race w passie `fuse_allreduce_rms` przy capture grafów (TP8 na 4+4, custom AR w fallbacku PYNCCL); compose Kimi na 0.26 z flagą off, bramka zaliczona (c32 warm 676 tok/s, +13,8% vs 594).
- Range: `35ca9a5..1072d48` (8 commits)
- Validation: OK
- Next: komentarz do vllm#46253 (treść gotowa w rozmowie 08-07, wkleja właściciel); migracja Qwen/DeepSeek na 0.26 i restore stacku — osobne touche.

### 2026-08-03 - NVLink zweryfikowany pomiarem: trace, dekompozycja, wygrzewka, docs domknięte

- Why: montaż mostków (07-31) wymagał weryfikacji predykcji #50 i domknięcia mechanizmu share×capture.
- Did: 5 sesji serwerowych + analiza laptopowa — trace c32 (NCCL 83,9%→61,1%), zyski 2,08×/2,97×, odkryta kara zimnego startu 10–15% (reguła wygrzewki w metodologii), T9 §14, notatka decyzyjna §9, infrastructure §2.2, para screenów Grafany przed/po, #50 rozliczone komentarzem, #51 zamknięte, errata nadpisanych artefaktów naprawiona.
- Range: `6472d06..e7986c4` (30 commits)
- Validation: OK
- Next: prezentacja meetupowa (plan `2026-07-31-nvlink-meetup-prezentacja.md`) z gotowymi materiałami; zamknięcie #50 po stronie właściciela.

### 2026-07-31 (laptop) - server session plan: NVLink 4-way install verification

- Why: user installed 4-way NVLink bridges (islands 0-3 / 4-7) and asked for a same-day server plan; the #50 verdict was built entirely on PCIe-era predictions, so the install is an opportunity to validate the model, not just the hardware.
- Did: added `docs/plans/2026-07-31-nvlink-install-verification.md` — pre-registered prediction table (P2P >100 GB/s in-island, NCCL busbw >100 GB/s vs the 7,2-7,9 GB/s PCIe transport ceiling, Qwen TP4 c64 680 -> ~1430 tok/s, Kimi TP8 c32 285 -> ~770 tok/s, both c=1 rows unchanged because floor-bound, Kimi c16 anomaly predicted to survive, PCIe RX predicted to drop), 7 parts sized to ~112 min with an explicit cut order, `topo -m` as the hard gate, a cross-island control pair inside the P2P measurement, a 2+2 NCCL control that tests ring-vs-hierarchical before Kimi runs, torch/NCCL run from the vLLM image instead of building `cuda-samples`, DCGM NVLINK_TX/RX fields probed with a fallback, error-counter delta bracketing real load, and the custom-all-reduce confound recorded up front.
- Note: the plan is written **self-contained on purpose** — all helpers inlined, no "paste from the 06-10 plan", since the 06-11 session was lost to exactly that failure mode. Kimi's engine start is scheduled as the session restore, so the production-case benchmark costs only bench time.
- Validation: `git diff --check` OK (docs-only; no `.py` touched).
- Next: run the session; then rewrite `infrastructure.md` §2.2 (still says PCIe-only), comment predicted-vs-measured on #50, add a "measurement after intervention" section to T9.

> Pre-2026-07-31 handoff entries compacted 2026-08-11. Source: `0d5c2e0`.
> Full history: `git show 0d5c2e0:docs/operations/agent-state.md`.
