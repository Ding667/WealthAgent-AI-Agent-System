"""Embedding 服务：使用 sentence-transformers 生成文本向量。

模型: BAAI/bge-small-zh-v1.5 (512 维)
存储: PostgreSQL double precision[] 数组
"""
import os
import threading
from typing import Optional

# HF 端点：优先使用环境变量，如果未设置则留空让 huggingface_hub 使用默认值
# 注意：hf-mirror.com 镜像对 huggingface_hub >= 1.0 不完全兼容，
# 如果 huggingface.co 直连可用，不要强制覆盖为镜像站
_HF_ENDPOINT = os.environ.get("HF_ENDPOINT", "")
if "hf-mirror.com" in _HF_ENDPOINT:
    # 镜像站对最新 huggingface_hub 不兼容 → 清除，回退直连
    del os.environ["HF_ENDPOINT"]
    logger = __import__('app.core.logger', fromlist=['get_logger']).get_logger(__name__)
    logger.warning("[embedding] disabled hf-mirror.com (incompatible with huggingface_hub), using default endpoint")

import numpy as np
try:
    from sentence_transformers import SentenceTransformer
except ImportError:  # optional for chat-only deployments without local RAG
    SentenceTransformer = None  # type: ignore[assignment,misc]

from app.core.logger import get_logger

logger = get_logger(__name__)

# ---- 模型配置 ----
_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
_EMBEDDING_DIM = 512  # bge-small-zh-v1.5 输出维度

# ---- 懒加载 + 线程安全 ----
_model: Optional[SentenceTransformer] = None
_model_lock = threading.Lock()
_model_unavailable = False


def _model_is_cached() -> bool:
    """Only attempt local model loading unless the caller explicitly preloads it.

    A chat request must not block on Hugging Face retries. The deployment image
    may mount the model cache; when it does not, vector search can safely use
    the zero-vector fallback until an administrator prepares the cache.
    """
    try:
        from huggingface_hub import try_to_load_from_cache
        cached = try_to_load_from_cache(_MODEL_NAME, "modules.json")
        return bool(cached)
    except Exception:
        return False


def _get_model() -> SentenceTransformer:
    """懒加载 sentence-transformers 模型（线程安全）。"""
    global _model, _model_unavailable
    if _model_unavailable or SentenceTransformer is None:
        if SentenceTransformer is None and not _model_unavailable:
            logger.warning("[embedding] sentence-transformers is not installed; using zero-vector fallback")
            _model_unavailable = True
        return None  # type: ignore[return-value]
    if _model is None:
        with _model_lock:
            if _model is None:
                try:
                    logger.info("[embedding] loading model: %s", _MODEL_NAME)
                    if not _model_is_cached():
                        _model_unavailable = True
                        logger.warning("[embedding] model is not cached; using zero-vector fallback")
                        return None  # type: ignore[return-value]
                    _model = SentenceTransformer(_MODEL_NAME, local_files_only=True)
                    # sentence-transformers 5.x renamed this accessor.
                    dim_getter = getattr(_model, "get_sentence_embedding_dimension", None)
                    model_dim = dim_getter() if dim_getter else _EMBEDDING_DIM
                    logger.info("[embedding] model loaded, dim=%d", model_dim)
                except Exception as exc:
                    _model_unavailable = True
                    logger.warning("[embedding] model unavailable; using zero-vector fallback: %s", exc)
                    return None  # type: ignore[return-value]
    return _model


def create_embedding(text: str) -> list[float]:
    """为单段文本生成 embedding 向量。

    Args:
        text: 输入文本

    Returns:
        512 维 float 列表，可直接存入 PostgreSQL double precision[]
    """
    model = _get_model()
    if model is None:
        return [0.0] * _EMBEDDING_DIM
    # normalize_embeddings=True 保证余弦相似度计算有效
    vec: np.ndarray = model.encode(text, normalize_embeddings=True)
    return vec.tolist()


def batch_embedding(texts: list[str]) -> list[list[float]]:
    """批量生成 embedding 向量。

    Args:
        texts: 输入文本列表

    Returns:
        与 texts 等长的 embedding 列表，每个元素为 512 维 float 列表
    """
    if not texts:
        return []
    model = _get_model()
    if model is None:
        return [[0.0] * _EMBEDDING_DIM for _ in texts]
    vecs: np.ndarray = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vecs.tolist()


def get_embedding_dim() -> int:
    """返回当前模型的 embedding 维度（512）。"""
    return _EMBEDDING_DIM
