# Pilot §2c — przeniesienie `serilog/serilog` (12 zadań) do Karotte

**Status:** draft (2026-12-22) — Cz. 0–3 wykonane (wyniki w
`results/raw/2026-12-22_serilog_karotte/notes.md`; manifest
`agent-evals/serilog_manifest.json`, skrypt
`agent-evals/scripts/prepare_serilog_data.py`, dane generowane do
gitignored `agent-evals/root_data/serilog/`; suita `serilog` w
`agent-evals/src/environment/tasks/serilog/` — 12 zadań, `pre_hook` z
czystym snapshotem; sędzia `scoring_script.py` + testy). Decyzja: jeden
obraz z SDK 7.0.102 + 8.0.100. Następny krok: Cz. 4 — obraz offline
(git + SDK + cache NuGet).
**Kontekst:** #52, plan nadrzędny `docs/plans/2026-12-11-qwen4-claude-code-potok.md`
§2c (Karotte jako runner) i §2e (gold 24/24). To warunek wejścia w krok 1
(zamrożony zestaw odłożony).
**Maszyna:** ubuntusrv2; praca na gałęzi/worktree tej sesji.
**Ograniczenia:** stack perliczki nietknięty (LiteLLM tylko odpytujemy);
testy mają działać offline — .NET SDK i pakiety NuGet w obrazie, agent bez
internetu (firewall Karotte), model przez `agent-evals-proxy`
(`172.17.0.2:8100`, bez `0.0.0.0`). Internet tylko podczas budowy obrazu.

## Cel i bramki

Pilot potwierdza, że zadania SWE-Sharp-Bench da się odtworzyć w Karotte jako
zadania natywne (task = instancja zbioru):

- `pre_hook` wystawia repo na `base_commit` w katalogu ucznia;
- instrukcja kroku = `problem_statement`;
- sędzia = `test_patch` + uruchomienie `FAIL_TO_PASS` i `PASS_TO_PASS` na
  kopii niedostępnej dla agenta (root-only), na podstawie patcha ucznia
  (`git diff` w /workdir);
- zależności offline w obrazie (.NET SDK w wersji z harnessu, cache NuGet);
- jeden obraz na repozytorium (serilog — 12 instancji).

| Bramka | Kryterium |
|---|---|
| A — rejestracja | `karotte tasks list` pokazuje 12 zadań `serilog-*`; `pytest` zielony |
| B — sędzia bez modelu | patch gold → wynik 1 dla 12/12; pusty patch → 0 dla 12/12; brak błędów |
| C — offline | przebieg zadania nie wymaga internetu (student odcięty przez firewall Karotte, obraz ma SDK+NuGet) |
| D (opcja) | 1 zadanie z agentem `claude-code` + DeepSeek przez proxy: wynik 0/1, `token_usage` obecne |

Kryterium wyjścia z pilota (z §2c): jeśli przeniesienie repozytorium zajmie
więcej niż ~3 dni, wracamy do decyzji o runnerze.

## Zakres

12 instancji `serilog`: `serilog-1890`, `1897`, `1903`, `1906`, `1908`, `1926`,
`1927`, `1955`, `2055`, `2083`, `2103`, `2116` (wszystkie gold-validated
2026-12-22: 12/12).

Poza zakresem: inne repozytoria, Avalonia, pełne 150 zadań, uruchamianie
Qwen4, zmiany w stacku perliczki.

## Stan startowy (co już wiemy)

- Dane zadań: `~/work/prose/misc/SWE-Sharp-Bench/harness/data/tasks/swe-sharp-bench.json`
  (150 instancji, pola SWE-bench: `repo`, `base_commit`, `patch`,
  `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS`, `problem_statement`).
- Harness gold: `~/work/prose/misc/SWE-Sharp-Bench/harness/.venv/bin/python -m
  swe_sharp_bench.cli ...` (patch `create_scripts.py` nałożony).
- Karotte 3.0.166 w `agent-evals/` (`uv.lock`); globalnie 3.0.176. Przykład
  zadania: `agent-evals/src/environment/tasks/example_task/`; szablon suity
  JSON-driven: `_template_suite/`; komendy `just create-task-suite`,
  `just gen-configs`, `just test`, `just lint`.
- `Containerfile` kopiuje do obrazu `student_data/`, `root_data/` (root,
  `0700`), `intermediate_data/` (root, `0700`), `shared_data/` (student,
  read-only). Obraz bazowy: Amazon Linux 2023 (sprawdzić, czego wymaga
  `distrust_roots`/hardening dla dotnet).
- Stary wariant kodu dla języka C#: Karotte ma `Language.CSHARP` w
  `templates/language-toolchains` (SDK 10.0.302, `NUGET_PACKAGES`,
  hardening `dotnet`) — źródło recepty na instalację SDK.
- Stały proxy: kontener `agent-evals-proxy`, skrypt
  `serving/perliczka/agent-evals-proxy.py`, instancja w README; test e2e
  Karotte passed 2/2.

## Kroki

### Cz. 0 — analiza danych i środowiska (offline, ~30 min)

Wypisać dla 12 instancji serilog: `base_commit` (ile unikalnych), wersję
.NET/SDK wymaganą przez harness (`MAP_REPO_VERSION_TO_SPECS_CS`), strukturę
repo (solution/projekty testowe), rozmiar repo i pakietów NuGet, klasy
testów/F2P/P2P (czy filtry `FullyQualifiedName~...` z harnessu działają
1:1), czasy testów w gold. Zapis do
`results/raw/<data>_serilog_karotte/notes.md`.

**Rozstrzygnięte 2026-12-22 (kontrola pobieranych danych):** repo przez
pinned snapshoty + manifest z sha256 i allowlistą pól; cache NuGet tylko przy
budowie obrazu; szczegóły w Cz. 1.

### Cz. 1 — kontrolowane dane i manifest (~1 h)

Zasada: pobierać tylko to, co wynika z manifestu; pełne repo/mirror nigdy
nie trafia do obrazu ani build contextu.

- **Allowlist pól** (skrypt generujący dane z `swe-sharp-bench.json`):
  - dla ucznia: `problem_statement`;
  - dla sędziego (root-only): `base_commit`, `test_patch`, `FAIL_TO_PASS`,
    `PASS_TO_PASS`;
  - **wykluczone:** `patch` (gold), `hints_text`, metadane PR / historia;
    skrypt ma listę dozwolonych pól i odmawia zapisu innych.
- **Pinned snapshoty:** tylko 10 unikalnych `base_commit` z manifestu; źródło
  `https://codeload.github.com/serilog/serilog/tar.gz/<sha>` (albo `git
  archive <sha>` z lokalnego mirrora) — bez branchy/tagów/`latest`, bez API
  w runtime. Manifest (w repo): `instance_id`, `repo`, `base_commit`, `sdk`,
  `tar_sha256`; build odrzuca plik niezgodny z sha256.
- Mirror `~/work/serilog.git` zostaje do analizy poza obrazem/build contextem.
- **Student repo:** snapshot tarball → `/workdir/serilog` w `pre_hook`, potem
  świeże `git init` + jeden commit bazowy (bez remote'ów i obcej historii) —
  `git diff` sędziego działa, przyszłych commitów nie ma.
- **NuGet:** cache budowany wyłącznie przy budowie obrazu (restore na 10
  snapshotach); w finalnym obrazie `NuGet.Config` z `<clear/>` (brak źródeł
  sieciowych), `-p:NuGetAudit=false`; opcjonalnie źródło przez lokalny
  `nexus-nuget`.
- **Testy kontrolne** (w `agent-evals/tests/`): student nie czyta
  `root_data/`; `git rev-list --count HEAD == 1`, brak remote'ów; brak
  plików z `test_patch`/`patch` w `/workdir` i w obrazie; test offline
  sędziego bez sieci.

### Cz. 2 — struktura zadania w `agent-evals` (~1–2 h)

- Nowa suita `serilog` (`just create-task-suite` lub ręcznie 12 task configów)
  z polami: id instancji, `base_commit`, `problem_statement`, referencja do
  `test_patch`/F2P/P2P (dane sędziego tylko w `root_data/`/`intermediate_data`).
- `pre_hook`: przygotować `/workdir/serilog` na `base_commit` (bez
  `test_patch`!), ewentualnie lekki stan (np. bez `.git`? — potrzebny do
  `git diff` w sędzim; zostawić `.git` w workdir).
- Instrukcja: `problem_statement` + informacja, że zmiany trzeba zostawić
  w repo (working tree), bez zdradzania testów.
- Sprawdzić, kiedy `pre_hook` wykonuje się i jako kto (root/student), oraz jak
  `collect_submission`/`ExecutableJudge` działają w istniejącej szablonowej
  suicie.

### Cz. 3 — sędzia (scoring_script) (~1–2 h)

- Zebrać `git diff` z `/workdir/serilog` (względem `base_commit`) jako patch
  ucznia; zapisać w `student_data`/root.
- W katalogu root-only (np. `intermediate_data`/`/tmp`): świeża kopia repo na
  `base_commit`, `git apply` patch ucznia, `git apply` `test_patch`, uruchomić
  testy `FAIL_TO_PASS` + `PASS_TO_PASS` (`dotnet test --no-restore` z filtrem
  `FullyQualifiedName~...` jak w harnessie albo `--filter` z escaped names),
  sparsować wyniki; `resolved` = 1 tylko jeśli F2P i P2P przechodzą.
- Odrzucić/policzyć pusty patch i konflikt patch+test_patch; timeout i log
  sędziego. Testy sędziego w `agent-evals/tests/` (mock/unit), zgodnie z
  konwencją repo.

### Cz. 4 — obraz i zależności offline (~1 h)

- Extension `Containerfile` (albo konstrukcja z `language-toolchains`):
  dotnet SDK w wersji wymaganej przez serilog, `DOTNET_CLI_TELEMETRY_OPTOUT=1`,
  `NUGET_PACKAGES` z cache, repo w `root_data/`; build z internetem tylko
  tutaj.
- `karotte build --runtime docker`; sprawdzić rozmiar i czas budowy; wpis w
  `agent-evals/tests/` jeśli dotyczy.

### Cz. 5 — walidacja bramek A–C (~1 h)

- `uv run karotte tasks list` (A), `uv run pytest -q`.
- B: test sędziego na patchu gold (12/12 → 1) i pustym patchu (12/12 → 0);
  najlepiej przez ten sam skrypt/`ExecutableJudge`, który pójdzie w runie.
- C: sprawdzenie offline — student nie ma trasy (firewall Karotte), testy
  przechodzą bez sieci na zewnątrz; ewentualnie `docker run --network none`
  dla samego testu sędziego; odnotować, czy `dotnet` nie próbuje NuGet/online.

### Cz. 6 (opcja) — 1 zadanie z agentem (~30 min)

`karotte run` na jednym `serilog-*` z `claude-code` + `hosted_vllm/deepseek-v4.1-flash`
i `--proxy` (stały helper), `--runtime docker`; zapis transkryptu, sprawdzić
`token_usage`, wynik; log czasu. Nie blokuje bramek A–C.

### Cz. 7 — dokumentacja i commit (~15 min)

- Wyniki do `docs/plans/2026-12-11-qwen4-claude-code-potok.md` (§2c/nowa
  sekcja) i `agent-state.md`; decyzja o czasie przenoszenia vs brama
  ≥3 dni; ewentualnie notatka do upstream (C# example dla Karotte).
- Commit wyników i kodu suity; push gałęzi.

## Ryzyka / pytania otwarte

- **NuGet offline:** `dotnet test` bez cache może próbować sieci; trzeba
  sprawdzić restore offline i wyłączyć audyt/telemetrię (`-p:NuGetAudit=false`).
- **Wersje SDK:** repo z 2020–2025 mogą wymagać różnych SDK; jeden SDK czy
  kilka? (harness ma własne per-repo env).
- **Wydobycie patcha ucznia:** student może zmieniać testy albo commity —
  `git diff base_commit` + odtworzenie od zera w sędzim to załatwia, ale
  trzeba obciąć `.git`-owe sztuczki (reset/hooki).
- **Czas testów / flaky:** sprawdzić czasy gold i P2P; ewentualne testy
  sieciowe/serwerowe.
- **Bezpieczeństwo:** `test_patch` i F2P/P2P nie mogą wyciec do `/workdir`
  ani `/workdir/shared`.
- **Izolacja pamięci:** docker runtime Karotte nie limituje pamięci agenta
  (Firecracker poza tym pilotem).
