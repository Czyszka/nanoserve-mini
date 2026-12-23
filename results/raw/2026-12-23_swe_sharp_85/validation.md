# Walidacja rozszerzonego zestawu C# (SWE-Sharp-Bench, offline)

Data: 2026-12-23. Zakres: 85 zadań pozostałych po 24 już w Karotte (109 bez
Avalonii − 24). Walidacja w obrazie `karotte:latest` (41,6 GB) z
`--network none`, tryb gold (patch złoty z datasetu) i empty (brak patcha).

## Wynik

- Dodane do manifestu i zwalidowane: **83 zadania**; z tego **80/80 gold = 1.0
  i 80/80 empty = 0.0**.
- Wyłączone z manifestu jako niedziałające (3): `polly-1472`, `efcore-28261`,
  `efcore-33106` — szczegóły niżej.
- Nie dodane (2): `dotnet__efcore-34832`, `dotnet__efcore-34052` — w datasecie
  puste `FAIL_TO_PASS` i `PASS_TO_PASS` (nie da się ocenić).
- Stan końcowy suite: **104 zadania** (12 serilog + 92 swe_sharp; 95 w
  `swe_sharp_manifest.json` po odjęciu 3), 87 snapshotów swe_sharp; razem z
  wcześniej zwalidowanymi 24 → wszystkie 104 mają zwalidowany sędziego
  offline. Domyślny runner z `task_filter.json` (7 starych zadań
  API-ambiguous) uruchamia 97 zadań.

| repo (slug) | zadania | gold 1.0 | empty 0.0 | średni czas gold |
|---|---:|---:|---:|---:|
| autofac | 4 | 4/4 | 4/4 | 26,3 s |
| benchmarkdotnet | 8 | 8/8 | 8/8 | 20,9 s |
| cleanarchitecture | 3 | 3/3 | 3/3 | 18,8 s |
| csvhelper | 1 | 1/1 | 1/1 | 9,0 s |
| efcore | 5 | 5/5 | 5/5 | 38,5 s |
| imagesharp | 8 | 8/8 | 8/8 | 35,3 s |
| jellyfin | 3 | 3/3 | 3/3 | 18,1 s |
| messagepack | 16 | 16/16 | 16/16 | 22,8 s |
| moq | 2 | 2/2 | 2/2 | 12,8 s |
| ocelot | 4 | 4/4 | 4/4 | 17,3 s |
| polly | 11 | 11/11 | 11/11 | 36,0 s |
| restsharp | 3 | 3/3 | 3/3 | 12,5 s |
| spectreconsole | 8 | 8/8 | 8/8 | 19,8 s |
| stackexchangeredis | 3 | 3/3 | 3/3 | 13,6 s |
| terminalgui | 1 | 1/1 | 1/1 | 28,0 s |

Pełne wyniki: `validation_gold.json`, `validation_empty.json`,
`validation_summary.json`; grupy i walidator: `groups.json`, `task_ids.txt`,
`validate_judge.py` (uruchamiane w kontenerze offline — `--network none`).

## Zadania wyłączone / nieużyteczne

| zadanie | powód |
|---|---|
| `polly-1472` | gold usuwa `PackageVersion Moq`, zostawia `PackageReference Moq` (test\_patch pusty) → restore NU1010; gold=0.0, a empty=1.0 (niedyskryminujące) |
| `efcore-28261` | testy `Cosmos` nie przechodzą offline (brak emulatora Cosmos) → gold=0.0 |
| `efcore-33106` | test `Cosmos` pomijany (Skipped 2) bez emulatora → gold=0.0 |
| `dotnet__efcore-34832` | puste `FAIL_TO_PASS`/`PASS_TO_PASS` w datasecie — nie dodany |
| `dotnet__efcore-34052` | puste `FAIL_TO_PASS`/`PASS_TO_PASS` w datasecie — nie dodany |

## Co zmieniono w harnessie / danych

- `swe_sharp_manifest.json`: +83 zadania, +81 snapshotów codeload (pinned po
  `base_commit`, sha256/size), +92 paczki w `extra_packages` z gold/test
  patchy (głównie Ocelot, FluentAssertions, Shouldly, Xunit.SkippableFact).
- `task_configs.json` / `calibration_configs.json`: 92 wpisy `swe_sharp`.
- ImageSharp: do 8 snapshotów dołączono `shared-infrastructure` z pinned
  commita submodułu (sha256 w manifeście); źródło `~/work/swe_sharp_submodules`.
- `Containerfile`: SDK 7.0.200, 8.0.300 w `/usr/share/dotnet`; SDK 9.0.100 w
  `/usr/share/dotnet9` + wrapper `scripts/dotnet-wrapper.sh` wybierający go
  tylko dla `global.json` z wersją 9.x (CleanArchitecture-918).
- `scoring_script.py`: `git apply --ignore-whitespace` (CsvHelper ma CRLF).
- `restore_swe_sharp_cache.py`: restauruje wszystkie kombinacje
  (snapshot, solution, flagi) — Jellyfin ma 2 projekty na jednym snapshocie.
- `warm_extra_packages.py`: batche dla wielu wersji tej samej paczki
  (NU1605 wyciszone w Warm.csproj).
- `imagesharp-2066`: `--framework=netcoreapp3.1` (projekt nie targetuje net6;
  runtime 3.1 jest w obrazie).
- Testy `agent-evals`: `pytest` 100 passed; `ruff` OK.

## Uwagi

- Obraz urósł z 11,5 GB do **41,6 GB** (więcej SDK, snapshotów i cache NuGet —
  głównie duże repo: EFCore, Jellyfin, ImageSharp, Ocelot).
- Wszystkie czasy gold są z offline `--network none`; testy wymagające
  zewnętrznych usług (Cosmos) odpadły.
- Dalszy krok: aktualizacja planu/agent-state, decyzja czy 80 nowych zadań
  wchodzi do domyślnego zestawu porównań (filtr API-ambiguous dotyczył tylko
  starych 24) i ewentualne powtórzenia.
