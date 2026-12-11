# Qwen3.8-Flash-Next — pomiary, konfiguracja i decyzja

Data: 2026-11-17. Status: **profil testowy `qwen`, NIE jest modelem domyślnym**.
Decyzja: na ten moment zostajemy przy GLM-5.3-Flash na wyspie 4–7; Qwen
zostaje w compose jako zamiennik do testów i przyszłego head-to-head.

Przepis: https://recipes.vllm.ai/Qwen/Qwen3.8-Flash-Next?hardware=h200&variant=bf16

## Model

- 125B parametrów głównych + 51B N-gram embeddings, **6B aktywnych na token**.
- BF16 checkpoint: **335,28 GiB** (131 shardów; pobrane do HF cache na `/SASRAID`).
- Kontekst: **262 144 natywnie**, do 1 000 000 przez YaRN (`factor 4.0`, statyczny).
- Architektura: `Qwen4ExpForConditionalGeneration` (48 warstw, 512 ekspertów,
  10/token, 2 KV heads, MTP 1 warstwa). MTP = wbudowany draft do spekulacji.
- Licencja: Qwen Community License 1.0; drafter DFlash2 Apache-2.0.
- vLLM 0.33.0 (`latest`) wspiera architekturę, MTP, parsery `qwen3_coder`/`qwen3`,
  `--enable-expert-parallel`, `moe-backend triton`, FP8 indexer KV.

## Nasza konfiguracja (`docker-compose.yml`, serwis `vllm-qwen`, profil `qwen`)

Wyspa 4–7 (zamiennie z GLM), port 8108, **TP4** — przepis zakłada TEP8 na 8×H200;
TP4 na jednej wyspie NVLink unika ruchu cross-island (0–3 ↔ 4–7 to `SYS`/PCIe),
ale **nie jest zwalidowane przez przepis**.

```
--tensor-parallel-size 4 --enable-expert-parallel --moe-backend triton
--enable-prefix-caching --max-num-seqs 128
--kv-cache-dtype fp8 --attention-config '{"indexer_kv_dtype":"fp8"}'
--enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3
--speculative-config '{"method":"mtp","num_speculative_tokens":3}'
```

- Bez `--max-model-len` (natywne 262 144) i bez `--gpu-memory-utilization`.
- `VLLM_USE_RUST_FRONTEND=0` — **Rust frontend nie obsługuje `/v1/messages`**
  (501), a Claude Code wymaga Anthropic API. Python frontend nie miał
  mierzalnego kosztu wydajności względem Rusta (patrz niżej).
- MTP tokeny parametryzowane: `QWEN_SPEC_TOKENS` (domyślnie 3).
- `QWEN_MAX_NUM_SEQS` domyślnie 128 (przepis 256 dla TEP8).

## Pomiary 2026-11-17 (TP4, BF16, Python frontend)

| metryka | wartość |
|---|---|
| start | ~350–370 s |
| GPU KV cache | **8 204 136 tokenów** |
| współbieżność przy 262 144 | **31,30×** |
| chat 256 tokenów | 0,94–0,99 s (~260–272 tok/s z prefilem) |
| `/v1/messages` (ścieżka CC) | 200 w 0,26 s, `stop_reason=end_turn`, bloki thinking+text |
| tool calling przez `/v1/messages` | 200, `stop_reason=tool_use`, `get_time({"zone":"UTC"})` |
| MTP acceptance | **~44,6%** (292/654 draftów, 2×256 tokenów) |
| reasoning | ~174 tokeny myślenia na 256 tokenów odpowiedzi |

Rust vs Python frontend: 256 tokenów w 0,96 s (Rust) vs 0,94–0,99 s (Python) —
różnica w szumie przy naszym QPS.

Ostrzeżenia przy starcie (nieblokujące):
- brak NVSwitch multicast → FlashInfer allreduce fallback na `trtllm` (oczekiwane:
  dwie wyspy NVLink po 4 GPU),
- domyślny config MoE („performance might be sub-optimal”),
- draft decode metadata przebudowywane eagerly,
- MTP draft nie dostaje external multimodal embeddings (model tekstowy — OK).

## Draft model do spekulacji

- Wbudowany **MTP** jest jedyną wspieraną drogą w vLLM 0.33 dla `Qwen4Exp`
  (warstwa w checkpointcie; config `mtp_num_hidden_layers: 1`).
- `incoai/Qwen3.8-Flash-Next-DFlash2` istnieje (Apache-2.0, block 8), ale jest
  przygotowany pod **SGLang**: wymaga patcha na target (`patches/qwen38-dflash2-capture.patch`),
  walidowany TP1 na GB300. vLLM ma loader `DFlash2DraftModel`, ale target
  `Qwen4ExpForCausalLM` **nie implementuje `SupportsEagle3`** → `method=dflash`
  zakończyłby się jak na starym GLM: „Model does not support EAGLE3 interface”.
- Pozostałe znalezione draftery to GGUF/MLX (llama.cpp/MLX) albo inne modele
  bazowe (Qwen3.8-27B, Qwen3-Next-80B EAGLE3) — niepasujące.

## Kontekst 1M (gdyby był potrzebny)

Model card podaje dla vLLM:

```bash
VLLM_ALLOW_LONG_MAX_MODEL_LEN=1 vllm serve Qwen/Qwen3.8-Flash-Next \
  --hf-overrides '{"text_config":{"rope_parameters":{
      "mrope_interleaved":true,"mrope_section":[11,11,10],
      "rope_type":"yarn","rope_theta":10000000,
      "partial_rotary_factor":0.25,
      "factor":4.0,"original_max_position_embeddings":262144}}}' \
  --max-model-len 1000000
```

- YaRN jest statyczny — stały `factor` może pogarszać krótkie konteksty; Qwen
  radzi `factor 2.0` przy typowych 512k i włączać tylko gdy naprawdę potrzebne.
- Pamięć: przy obecnych 8,2 mln tokenów KV 8×1M zajmuje 97,5% puli — zbyt ciasno.
  `--gpu-memory-utilization 0.94–0.95` daje ~9,1 mln tokenów (~88% przy 8×1M).
- Realnie 8 równoległych pełnych 1M jest pamięciowo możliwe, ale prefill/decode
  8 mln tokenów to skrajne obciążenie; planować raczej 6–7 pełnych sesji.

## Dlaczego zostajemy przy GLM (na teraz)

| | GLM-5.3-Flash | Qwen3.8-Flash-Next |
|---|---|---|
| kontekst natywny | **1 048 576** | 262 144 (1M tylko YaRN) |
| KV GPU + offload | 2,9 mln + tier CPU 200 GiB (4,5 mln) | **8,2 mln** (bez offloadu) |
| współbieżność przy 1M | 2,78× | 8,2× (z YaRN) |
| parametry aktywne | 18B | **6B** |
| licencja | **MIT** | Qwen Community 1.0 |
| dojrzałość | 8 dni stabilnie, konfiguracja zwalidowana | start 2026-11-17, TP4 niezwalidowane |
| spec decode | DFlash2 7 tok. | MTP 3, acceptance ~45% |

Brakuje **porównania jakości** head-to-head — to powinno zdecydować o ewentualnej
zamianie, a nie same tok/s. Qwen ma przewagę w puli KV i koszcie na token
(6B active), ale jego 1M to YaRN z jakościowym zastrzeżeniem, a TP4 jest poza
konfiguracją walidowaną przez przepis.

## Przełączanie

```bash
# GLM -> Qwen (GLM musi być zatrzymany, ta sama wyspa 4-7)
docker compose stop vllm-glm53
docker compose up -d vllm-qwen

# Qwen -> GLM
docker compose stop vllm-qwen
docker compose start vllm-glm53
```

LiteLLM **nie ma** wpisu dla Qwena (świadomie — nie był testowany end-to-end
przez proxy). Przy dodawaniu: `qwen3.8-flash-next` -> `http://vllm-qwen:8108/v1`,
`supported_endpoints: /v1/messages, /v1/chat/completions`; dla sesji CC z 262k
ustawić per-model `autoCompactWindow` (~240k), bo klient globalnie zakłada 1M.

## Następne kroki, jeśli wrócimy do Qwena

1. Head-to-head z GLM na tych samych promptach (code review, bug fix, tool use,
   30k/100k kontekstu) — jakość + TTFT/decode + acceptance.
2. Strojenie: `QWEN_SPEC_TOKENS` 3→4/5, `max-num-seqs` 128→256, config MoE.
3. Opcjonalnie profil `vllm-qwen-long` (YaRN, 1M, util 0.95) na osobnym porcie.
