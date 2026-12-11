#!/usr/bin/env bash
# Pobranie zai-org/GLM-5.3-Flash do katalogu modelu.
#
# Model: GLM-5.3-Flash (FP8, 320B total / 18B active, MoE, 1M kontekstu).
# Recepta vLLM: vllm-project/recipes -> models/zai-org/GLM-5.3-Flash.yaml
#   - checkpoint domyslny (FP8) jest tym dla NVIDIA Hopper/H200; wariant NVFP4
#     wymaga Blackwell, BF16 potrzebuje ~2x wiecej pamieci (772 GB VRAM),
#   - walidacja recepty: 4xH200, TP4 (min. VRAM dla FP8: 386 GB),
#   - obraz: vllm/vllm-openai:glm53-flash (albo ...-cu130) — wsparcie nie jest
#     jeszcze w obrazie `latest`; wymagany FlashInfer >= 0.6.17,
#   - na Hopperze KV cache tylko BF16 (FP8 KV nie dziala dla tego modelu).
#
# Uzycie:
#   ./download-glm53-flash.sh                 # pobierz / wznow sam checkpoint
#   ./download-glm53-flash.sh --with-dflash   # + drafter DFlash2 (2,3 GB)
#   ./download-glm53-flash.sh --dflash-only   # tylko drafter (checkpoint juz jest)
#   GLM_DEST=/inna/sciezka ./download-glm53-flash.sh
#
# Drafter: incoai/GLM-5.3-Flash-DFlash2 (licencja cc-by-nc-nd-4.0 — niekomercyjna).
# To alternatywa dla wbudowanego MTP, nie dodatek: w --speculative-config wybierasz
# jedna metode. DFlash2: {"method":"dflash","model":"<sciezka>","num_speculative_tokens":7}
# (block_size=8, wiec 7 tokenow; MTP domyslnie 5).
#
# Wznowienie: `hf download --local-dir` pomija pliki kompletne i dokancza
# urwane, wiec po przerwaniu wystarczy uruchomic skrypt ponownie.
set -euo pipefail

REPO="${GLM_REPO:-zai-org/GLM-5.3-Flash}"
DEST="${GLM_DEST:-/SASRAID/models/vllm_model/GLM-5.3-Flash}"
DFLASH_REPO="${GLM_DFLASH_REPO:-incoai/GLM-5.3-Flash-DFlash2}"
DFLASH_DEST="${GLM_DFLASH_DEST:-/SASRAID/models/vllm_model/GLM-5.3-Flash-DFlash2}"
MAX_WORKERS="${GLM_MAX_WORKERS:-8}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

WITH_DFLASH="${GLM_WITH_DFLASH:-0}"
ONLY_DFLASH=0
for arg in "$@"; do
  case "$arg" in
    --with-dflash) WITH_DFLASH=1 ;;
    --dflash-only) WITH_DFLASH=1; ONLY_DFLASH=1 ;;
    *) echo "nieznany argument: $arg" >&2; exit 2 ;;
  esac
done

# Token: HF_TOKEN ze srodowiska; jesli go nie ma, bierzemy z .env obok skryptu.
# Przekazujemy go srodowiskiem, nie flaga --token: flaga trafia do `ps`
# i historii powloki.
if [[ -z "${HF_TOKEN:-}" && -f "$HERE/.env" ]]; then
  HF_TOKEN="$(grep -E '^HF_TOKEN=' "$HERE/.env" | cut -d= -f2-)"
fi
export HF_TOKEN="${HF_TOKEN:-}"

# Backend Xet (szybszy od hf_transfer, ktory jest wycofywany).
export HF_XET_HIGH_PERFORMANCE=1

mkdir -p "$DEST"

if command -v hf >/dev/null 2>&1; then
  HFC=(hf)
else
  HFC=(uvx --from "huggingface_hub[hf_xet]" hf)
fi

fetch() { # repo dest
  local repo="$1" dest="$2"
  mkdir -p "$dest"
  echo "[$(date -Is)] start: $repo -> $dest (max-workers=$MAX_WORKERS)"
  "${HFC[@]}" download "$repo" \
    --local-dir "$dest" \
    --max-workers "$MAX_WORKERS"
  echo "[$(date -Is)] done: $repo -> $(du -sh "$dest" | cut -f1)"
}

if [[ "$ONLY_DFLASH" -eq 0 ]]; then
  fetch "$REPO" "$DEST"
else
  echo "[$(date -Is)] pomijam $REPO (--dflash-only)"
fi

if [[ "$WITH_DFLASH" -eq 1 ]]; then
  fetch "$DFLASH_REPO" "$DFLASH_DEST"
fi
