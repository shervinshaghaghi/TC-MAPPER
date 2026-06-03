from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class LLMConfig:
    """Configuration for supported LLM backends.

    Supported:
    - backend="ollama": local Ollama server
    - backend="gemini": Gemini API
    - backend="llama_cpp": local GGUF model through llama-cpp-python
    """

    # Which backend to use
    backend: str = "ollama"

    # Shared settings
    temperature: float = 0.0
    seed: int = 0
    timeout_sec: int = 900

    # Ollama settings
    url: str = "http://127.0.0.1:11434"
    model: str = "llama3.1:latest"

    # Gemini settings
    api_key: Optional[str] = None

    # llama-cpp-python settings
    model_path: Optional[str] = None
    n_ctx: int = 4096
    n_gpu_layers: int = 0
    n_threads: int = 4
    use_mlock: bool = False
