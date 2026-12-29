#!/usr/bin/env bash
set -e

# Default to GPU 7 (CUDA_VISIBLE_DEVICES=6) unless already specified
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-6}"

# Activate Conda environment
source /mnt/storage/abhishek/miniconda3/etc/profile.d/conda.sh
conda activate imd

# Load .env file if present
if [ -f .env ]; then
    set -a
    source .env
    set +a
fi

# Check for Hugging Face token
if [ -z "$HF_TOKEN" ]; then
    echo "⚠️ Note: HF_TOKEN is not set in .env or environment."
    echo "   If 'coild-aikosh/coild-mul-mt' requires gated access, add HF_TOKEN=\"hf_...\" to .env."
fi

# Run Streamlit
streamlit run app.py \
    --server.port "${STREAMLIT_PORT:-8501}" \
    --server.address "${STREAMLIT_ADDR:-0.0.0.0}" \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false
