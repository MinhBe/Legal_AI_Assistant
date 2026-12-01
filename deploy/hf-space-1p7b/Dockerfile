FROM docker.io/library/debian:bookworm-slim AS weights
ARG MODEL_REPO
ARG MODEL_REVISION
ARG MODEL_SHA256
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
RUN printf '%s\n' "$MODEL_REPO" | grep -Eq '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$' \
    && printf '%s\n' "$MODEL_REVISION" | grep -Eq '^[0-9a-f]{40}$' \
    && printf '%s\n' "$MODEL_SHA256" | grep -Eq '^[0-9a-fA-F]{64}$' \
    && curl -fsSL --retry 2 --connect-timeout 15 --max-time 1200 \
        "https://huggingface.co/$MODEL_REPO/resolve/$MODEL_REVISION/model-Q4_K_M.gguf" \
        -o /model.gguf \
    && printf '%s  /model.gguf\n' "$MODEL_SHA256" | sha256sum -c -

# Official CPU server image (server manifest, pinned). HF Spaces uses linux/amd64.
FROM ghcr.io/ggml-org/llama.cpp:server@sha256:11db9939fa0e13f9710791550f6f1b9601ebb9a4c70d63b6aae828d69bb82e6f
COPY --from=weights --chmod=0444 /model.gguf /models/model-Q4_K_M.gguf
USER 1000
EXPOSE 7860
# LLAMA_API_KEY is llama-server's native equivalent of --api-key, not a build arg or process argument.
ENTRYPOINT ["/bin/sh", "-ec", ": \"${LLAMA_API_KEY:?Set the LLAMA_API_KEY Space secret}\"; exec /app/llama-server \"$@\"", "llama-server"]
CMD ["--model", "/models/model-Q4_K_M.gguf", "--alias", "qwen3-vn-legal-1p7b", "--host", "0.0.0.0", "--port", "7860", "--ctx-size", "4096", "--threads", "2", "--parallel", "1", "--jinja", "--reasoning", "off"]
