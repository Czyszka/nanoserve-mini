# Potok poprawy Qwen4 w Claude Code (ewaluacja → harness → destylacja → pakiet offline)

**Status:** aktywny (zaakceptowany 2026-12-11; issue: #52)
**Data:** 2026-12-11
**Zakres względem roadmapy:** nowy tor poza `docs/project/roadmap.md`. Roadmapy
nie zmieniamy; w jej zakresie mieści się tylko pomiar serwera pod ruchem
agentowym (workload + KV/prefix cache).

---

## 1. Cel

Powtarzalny potok, który dla wskazanego modelu bazowego:

1. mierzy jego skuteczność w programowaniu przez Claude Code,
2. poprawia ją konfiguracją harnessu, a potem dotrenowaniem (LoRA),
3. pakuje wynik do uruchomienia offline na **2× RTX A6000 (2×48 GB)**,
4. raportuje „standardowy vs dostrojony" na tym samym, odłożonym zestawie.

Wymiana modelu (nowy Qwen) = zmiana identyfikatora i ponowne uruchomienie
potoku. Zestaw ewaluacyjny i zbiór trajektorii zostają.

**Ustalenia (2026-12-11):**

- Model startowy: **Qwen4-35B-A3B** (Apache 2.0, wydany 2026-12-04).
- Domena: **.NET/C# i Python** (praca małych zespołów).
- Sprzęt docelowy: 2× RTX A6000 (Ampere, bez natywnego FP8).
- Nauczyciele: tylko modele o otwartych wagach z perliczki
  (`deepseek-v4.1-flash`, `inkling-2-small`).
- Harness: Claude Code przez LiteLLM :8100. **Runner: Karotte**
  (`agent-evals/`, agent `claude-code`, provider `hosted_vllm`) — decyzja
  2026-12-12; jeden runner dla ewaluacji i dla rolloutów treningowych (§2c).
- Zadania: prawdziwe zgłoszenia z GitHuba (§2a), nie zadania generowane.

**Miara sukcesu:** odsetek rozwiązanych zadań odłożonych, mierzony na
artefakcie w docelowej kwantyzacji. Wartość „X %" ustalamy po kroku 2 (baza).

## 2. Kroki potoku

| # | Krok | Wynik | Zależne od modelu |
|---|---|---|---|
| 0 | Weryfikacja modelu: rozmiar wag, kwantyzacja mieszcząca się w 96 GB z kontekstem ≥ 64k, parser tool-calli w vLLM, `/v1/messages` | Notatka „jak serwować na H200 i na A6000" | tak |
| 1 | Zestaw ewaluacyjny z gotowych zbiorów (§2a); podział trening/odłożone **po repozytoriach** od pierwszego dnia | Zamrożony zestaw odłożony | nie |
| 2 | Baza: model standardowy w docelowej kwantyzacji, 5 powtórzeń na zadanie | Wynik bazowy + rozrzut (próg istotności) | nazwa modelu |
| 3 | Strojenie harnessu: parser, okno i próg kompakcji, thinking, limit wyjścia, mapowanie ról | Najlepsza konfiguracja bez treningu | tak |
| 4 | Fabryka danych: zadania treningowe (§2a) → przebiegi nauczycieli → zapis surowych żądań z LiteLLM → filtr udanych → render szablonem ucznia | Zbiór trajektorii w formacie Claude Code | nie |
| 5 | Trening: LoRA sparametryzowana modelem bazowym | Adapter + wynik na zestawie odłożonym | nazwa, hiperparametry |
| 6 | Pakiet offline: scalenie, kwantyzacja, compose dla 2×A6000, ustawienia Claude Code | Paczka do przeniesienia | format kwantyzacji |
| 7 | Raport: baza vs harness vs dotrenowany | Write-up w `docs/` | nie |

## 2a. Źródła zadań

| Rola | C# | Python |
|---|---|---|
| Zestaw odłożony | **SWE-Sharp-Bench** (150 zadań, 17 repozytoriów) | podzbiór SWE-bench Verified |
| Trening | zgłoszenia wydobyte potokiem SWE-Sharp-Bench z **innych** repozytoriów (licencje MIT/Apache) | SWE-Gym |

Zadania generowane tylko jako uzupełnienie, gdy trajektorii C# będzie za mało.
Wydobywanie własnych zgłoszeń C# zaczyna się dopiero w etapie II.

## 2b. Krok 0 — ustalenia z 2026-12-11 (źródła publiczne, bez serwera)

**SWE-Sharp-Bench** (`microsoft/prose`, `misc/SWE-Sharp-Bench`; kod MIT, dane
CDLA-Permissive-2.0):

- Format SWE-bench: `base_commit`, `patch`, `test_patch`, `FAIL_TO_PASS`,
  `PASS_TO_PASS`. Harness ocenia **patch** w obrazie dockera per zadanie
  (`python -m swe_sharp_bench.cli --predictions_path ...`); sam agenta nie
  uruchamia.
- W repo są też skrypty potoku: `get_top_repos.py`, `scrape_instances.py`,
  `run_instances.py` (filtr wykonaniem) — do wydobycia zadań treningowych.
- Rozkład jest skośny: Avalonia 41 zadań (27 %), MessagePack-CSharp 18,
  Polly 14, serilog 12, spectre.console 10, efcore 9. Wynik raportować także
  per repozytorium. Zgłoszenia z lat 2020–2025 (kontaminacja prawdopodobna;
  dla porównania „przed/po" na tym samym modelu nieistotna).
- Punkt odniesienia z tablicy autorów (2025-08): 8–47 % rozwiązanych,
  zależnie od modelu i agenta.

**Qwen4-35B-A3B** (fakty z bloga vLLM i poradników; karta modelu na HF
niedostępna z sesji roboczej — **do potwierdzenia**):

- Serwowanie: obraz `vllm/vllm-openai:qwen4` (wydanie 0.34.0 jest starsze niż
  model), `--tool-call-parser qwen4 --reasoning-parser qwen4
  --enable-auto-tool-choice`; istnieje checkpoint `Qwen/Qwen4-35B-A3B-FP8`.
- Rozmiar FP8 wg poradnika: ~39,7 GB na GPU + ~20,5 GB RAM hosta na tablicę
  osadzeń n-gramowych. W 2×48 GB mieści się z zapasem na KV.
- **RTX A6000 (Ampere) nie ma na liście sprzętu w przepisie vLLM.** Otwarte:
  czy jądra nowej architektury (GDN + sparse attention) i FP8 działają na
  Ampere; alternatywa to GGUF (llama.cpp).
- Dotrenowanie: README Qwen4 wskazuje Unsloth, Swift i LLaMA-Factory;
  obsługa LoRA dla tej architektury i `--lora-modules` w vLLM — niepotwierdzone.

**Wniosek dla runnera:** zadania przychodzą jako obrazy per zadanie
(Ubuntu 22.04, repo w `/testbed`), a ocena to porównanie patcha z testami.
Karotte buduje jeden obraz na środowisko (Amazon Linux 2023), więc zadań nie
da się podpiąć wprost — trzeba je przenieść (§2c).

## 2c. Karotte jako runner (decyzja 2026-12-12)

Zgłoszenia SWE-Sharp-Bench stają się zadaniami Karotte:

- **Zadanie = instancja zbioru.** `pre_hook` wystawia repo na `base_commit`
  w katalogu ucznia; instrukcja kroku = `problem_statement`.
- **Sędzia = testy z `test_patch`.** Ocena na kopii niedostępnej dla agenta:
  nałożenie `test_patch`, uruchomienie `FAIL_TO_PASS` i `PASS_TO_PASS`.
- **Zależności offline.** SDK .NET i pakiety NuGet w obrazie (uczeń nie ma
  sieci); punkt wyjścia: skrypty `setup_env.sh` / `setup_repo.sh` harnessu
  zbioru oraz toolchain `csharp` z szablonu `language-toolchains`.
- **Jeden obraz na repozytorium**, nie na cały zbiór (17 repozytoriów z różnymi
  wersjami SDK nie zmieści się rozsądnie w jednym obrazie).

Koszt i skutki:

- Przeniesienie jest droższe niż uruchomienie agenta w gotowych obrazach.
- Wyniki nie będą ściśle porównywalne z tablicą autorów (inny obraz bazowy,
  inny sędzia). Dla porównania „przed/po" na tym samym modelu to bez znaczenia.
- Zysk: ten sam runner, transkrypt i księgowanie tokenów w ewaluacji i w
  treningu oraz ocena odporna na podmianę testów — istotne w rundach, w
  których uczeń uczy się na własnych przebiegach.

**Pilot (warunek wejścia w krok 1):** jedno małe repozytorium (kandydat:
`serilog/serilog`, 12 zadań) przeniesione do Karotte i zwalidowane: patch
wzorcowy daje wynik 1, pusty patch daje 0. Jeśli przeniesienie jednego
repozytorium zajmie więcej niż ~3 dni, wracamy do decyzji o runnerze.

## 2d. Wyniki sesji 2026-12-16 (przygotowanie środowiska)

Źródło: `results/raw/2026-12-16_agent_evals_env/` (zweryfikowane na plikach
surowych, nie tylko na NOTES).

| Bramka | Wynik |
|---|---|
| A — obraz Karotte (docker) | OK, 1,19 GB, Claude Code 2.1.332 w obrazie |
| B — fałszywy model | OK, 2/2 kroki |
| C — `builtin` | OK na obu modelach, 2/2 kroki |
| D — `claude-code` | OK na obu modelach, 2/2 kroki, tool-calling działa |
| E — SWE-Sharp-Bench, poprawka wzorcowa `serilog__serilog-2116` | najpierw nierozwiązane; **po poprawce harnessu zaliczone** (`449a4e9`: FAIL_TO_PASS 1/1, PASS_TO_PASS 3/3, 1 min 55 s) |
| F — Inkling | `max_model_len` 1 048 576, `GPU_MEM_UTIL` 0,95, `KV_DTYPE` auto |
| G — wagi Qwen4 | pominięte: katalog modeli jest własnością roota |

Obserwacje:

- **Narzut Claude Code:** ~19,2 tys. tokenów wejścia na wywołanie na DeepSeek
  i ~22,0 tys. na Inkling (prompt systemowy + narzędzia), wobec ~1 tys. dla
  `builtin`. Zadanie próbne: 4–5 wywołań, czyli 77–111 tys. tokenów wejścia
  łącznie. Transkrypt raportuje `cache_read_tokens: 0` — trafienia prefix
  cache trzeba czytać z metryk vLLM, nie z transkryptu.
- **Sieć:** kontener na domyślnym bridge nie osiąga `host:8100` (timeout).
  Obejście z sesji (`agent-evals-proxy`, adres `172.17.0.2:8100`) jest
  nietrwałe i nieopisane w repo — do zastąpienia stałym rozwiązaniem.
- **Dysk:** `/` zajęty w 96 % (71 GB wolne). Za mało na obrazy 17 repozytoriów
  i wagi Qwen4 — obrazy i dane tego toru muszą trafić na `/SASRAID`.
- **Karotte:** narzędzie globalne 3.0.176, środowisko przypięte do 3.0.166
  (`uv.lock`) — przebiegi szły na przypiętej wersji.

Otwarte po sesji (blokują krok 1):

1. ~~Diagnoza E~~ — zrobiona na serwerze (`449a4e9`). Przyczyna: błąd w
   publicznym harnessie (`create_scripts.py`: warunek `'dotnet' in instance`
   nigdy nie jest prawdziwy, więc po `--filter` trafiały ścieżki plików `.cs`
   zamiast filtra testów → MSB1008). Poprawka:
   `results/raw/2026-12-16_agent_evals_env/swe-sharp-bench-harness-fix.patch`.
   Zwalidowana na **jednym** zadaniu; walidacja szersza w sesji
   `docs/plans/2026-12-16-agent-evals-walidacja-gold-i-porzadki.md`.
2. Stałe połączenie piaskownicy z LiteLLM zamiast kontenera pomocniczego.
3. Miejsce na dysku dla obrazów i wag; prawo zapisu do katalogu modeli.

## 2e. Wyniki sesji 2026-12-22 (walidacja gold SWE-Sharp-Bench)

Źródło: `results/raw/2026-12-22_agent_evals_gold/`.

| Obszar | Wynik |
|---|---|
| A — gold `serilog` ×12 | **12/12 resolved**, 0 unresolved/error/empty, 7 min 22 s |
| B — gold 6 innych repo ×12 | **12/12 resolved** (Polly, Spectre.Console, RestSharp, Autofac, MessagePack-CSharp, Moq), 0 unresolved/error/empty, ~10 min |
| C — dysk | `/` 951 GB wolne (44 %); przybyło 6 obrazów `sweb.env` (~3 GB każdy); razem 7 env + base + karotte, Docker 135,2 GB |
| D — sieć | `agent-evals-proxy` nie istnieje; `sudo -n ufw` odmawia (hasło); LiteLLM tylko w `perliczka_net` (172.22.0.4:4000), port 8100 na 0.0.0.0; docker0 172.17.0.1/16 |
| E — Qwen4 | wagi pobrane 2026-12-17 kontenerem (55 plików, 33 shardy safetensors, 0 `.incomplete`, ~57 GiB) do `/SASRAID/models/vllm_models/hub/models--Qwen--Qwen4-35B-A3B-FP8` |

Obserwacje:

- Patch harnessu działa na wszystkich 24 sprawdzonych zadaniach; zestaw
  odłożony może startować od tych 24 (serilog + 6 repo). Do podjęcia decyzja
  o pozostałych ~126 zadaniach i Avalonii (41 ciężkich budów).
- Otwarte: stałe połączenie piaskownicy z LiteLLM, patch harnessu do repo
  jako utrzymywany artefakt, wpis zestawu odłożonego do planu.

## 2f. Wyniki pilota serilog → Karotte (2026-12-22)

Źródła: `results/raw/2026-12-22_serilog_karotte/` (`validation.md`,
`validation_gold.json`, `validation_empty.json`, `agent_run_summary.txt`,
`build.log`, `notes.md`); kod: `agent-evals/serilog_manifest.json`,
`agent-evals/scripts/prepare_serilog_data.py`,
`agent-evals/src/environment/tasks/serilog/`, `agent-evals/Containerfile`.
Plan: `docs/plans/2026-12-22-serilog-karotte-pilot.md` (zamknięty).

| Bramka | Wynik |
|---|---|
| A — rejestracja | 12 zadań `serilog-1890…2116` w `karotte tasks list`; `pre_hook` tworzy `/workdir/serilog` z jednym commitem bazowym (bez historii/remote) |
| B — sędzia bez modelu | gold 12/12 → **1.0**; pusty patch 12/12 → **0.0** |
| C — offline | odtworzenie i testy w `docker run --network none`; `NuGet.Config <clear/>`, cache NuGet 1,4 GB w `/opt/nuget/packages`; tutaj też: obraz `karotte:latest` 3,81 GB, SDK 7.0.102 + 8.0.100, git, dane w `/root_data/serilog` (2 MB) |
| D (Cz. 6, opcja) | `serilog-2116` + `claude-code` + `hosted_vllm/deepseek-v4.1-flash` przez `agent-evals-proxy`: score **1.0** (4/4), 13 wywołań narzędzi, 9 zdarzeń `token_usage` (in 324 112, out 2 367), ~32 s |

Obserwacje:

- Dane kontrolowane: manifest z pinami 12 zadań/10 `base_commit` (SDK
  7.0.102 / 8.0.100), snapshoty `git archive` z sha256, allowlist pól
  (`problem_statement` dla ucznia; `base_commit`/`test_patch`/F2P/P2P tylko
  root); `patch` (gold) i `hints_text` nie trafiają do obrazu.
- `dotnet_returncode=1` także przy gold — szum z multi-target `net6.0`
  (brak runtime 6.0); sędzia ocenia komplet oczekiwanych testów z TRX.
- Pilot §2c spełniony (gold = 1, pusty = 0) w ~1 dzień; **następny krok:**
  zamrożenie zestawu odłożonego i decyzja o pozostałych ~126 zadaniach /
  Avalonii; potem krok 0/2 (Qwen4 na H200, ewaluacja bazowa).

## 3. Etapy

- **Etap I (kroki 0–3, ~1–2 tyg.):** pierwsza liczba i odpowiedź, ile daje sama
  konfiguracja. Slot GPU: jedna wyspa H200 dla Qwen4 (zamiennie z Inkling).
- **Etap II (kroki 4–5, ~2–4 tyg.):** tylko jeśli po etapie I zostaje luka
  warta treningu. Slot GPU: wyspa na trening, druga serwuje nauczyciela.
- **Etap III (kroki 6–7):** pakiet i raport.

Decyzja o przejściu I → II zapada na danych z kroku 3.

## 4. Ryzyka

- **Kwantyzacja zjada zysk** — ewaluacja zawsze na artefakcie docelowym.
- **Wyciek zadań** między treningiem a zestawem odłożonym unieważnia wynik.
- **Mały zysk ogólny:** realna przewaga to specjalizacja (format Claude Code +
  C#/Python), nie „ogólnie lepszy model".
- **Thinking:** Karotte dla modeli spoza Anthropic wymusza
  `MAX_THINKING_TOKENS=0`; o rozumowaniu decyduje szablon czatu modelu.
- **Izolacja:** na dockerze Karotte nie egzekwuje limitu pamięci agenta.
- **Niepewny rozmiar modelu:** źródła podają 35B albo ~56B łącznie z
  osadzeniami n-gramowymi — rozstrzyga krok 0.
- **Nowy model bazowy może przebić dotrenowany stary** — stąd wymienność.

## 5. Poza zakresem

RL online, trenowany weryfikator (best-of-N), harnessy inne niż Claude Code,
publiczne tablice wyników.

## 6. Otwarte

- Potwierdzić na karcie modelu: rozmiary wag, minimalna wersja vLLM, LoRA.
- Sprawdzić Qwen4 na realnej karcie RTX A6000 (H200 nie odtworzy ograniczeń
  Ampere).
- ~~Pilot Karotte wg §2c~~ — zrobiony 2026-12-22 (§2f): serilog 12 zadań,
  gold 1 / pusty 0, offline, 1 przebieg Claude Code + DeepSeek (1.0);
  następne: zestaw odłożony i pierwsze przebiegi ewaluacyjne.
- Runtime Karotte na serwerze: docker czy Firecracker.
