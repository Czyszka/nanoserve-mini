# Potok poprawy Qwen4 w Claude Code (ewaluacja → harness → destylacja → pakiet offline)

**Status:** draft (do akceptacji; issue jeszcze nie założone)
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
- Harness: Claude Code; runner ewaluacji: Karotte (`agent-evals/`, agent
  `claude-code`, provider `hosted_vllm`, `--proxy` na LiteLLM :8100).

**Miara sukcesu:** odsetek rozwiązanych zadań odłożonych, mierzony na
artefakcie w docelowej kwantyzacji. Wartość „X %" ustalamy po kroku 2 (baza).

## 2. Kroki potoku

| # | Krok | Wynik | Zależne od modelu |
|---|---|---|---|
| 0 | Weryfikacja modelu: rozmiar wag, kwantyzacja mieszcząca się w 96 GB z kontekstem ≥ 64k, parser tool-calli w vLLM, `/v1/messages` | Notatka „jak serwować na H200 i na A6000" | tak |
| 1 | Zestaw ewaluacyjny: zadania C#/Python z testami, podział trening/odłożone od pierwszego dnia | Zamrożony zestaw odłożony | nie |
| 2 | Baza: model standardowy w docelowej kwantyzacji, 5 powtórzeń na zadanie | Wynik bazowy + rozrzut (próg istotności) | nazwa modelu |
| 3 | Strojenie harnessu: parser, okno i próg kompakcji, thinking, limit wyjścia, mapowanie ról | Najlepsza konfiguracja bez treningu | tak |
| 4 | Fabryka danych: zadania generowane → przebiegi nauczycieli → filtr udanych | Zbiór trajektorii w formacie Claude Code | nie |
| 5 | Trening: LoRA sparametryzowana modelem bazowym | Adapter + wynik na zestawie odłożonym | nazwa, hiperparametry |
| 6 | Pakiet offline: scalenie, kwantyzacja, compose dla 2×A6000, ustawienia Claude Code | Paczka do przeniesienia | format kwantyzacji |
| 7 | Raport: baza vs harness vs dotrenowany | Write-up w `docs/` | nie |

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

- Założyć issue („co i dlaczego") i podpiąć tu numer.
- Skąd zadania C#: własne generowane czy adaptacja publicznych zbiorów.
- Runtime Karotte na serwerze: docker czy Firecracker.
