"""Multilingual E5 using the published ONNX weights and mask-aware mean pooling."""

import asyncio

import numpy as np
import onnxruntime as ort
from llama_index.core.base.embeddings.base import BaseEmbedding
from pydantic import PrivateAttr
from tokenizers import Tokenizer

from model_files import MODEL_DIR


class LocalE5(BaseEmbedding):
    model_name: str = "multilingual-e5-small"
    _session: ort.InferenceSession = PrivateAttr()
    _tokenizer: Tokenizer = PrivateAttr()

    def __init__(self):
        super().__init__(embed_batch_size=12)
        if not (MODEL_DIR / "model_quantized.onnx").is_file():
            raise FileNotFoundError("Сначала скачайте модель: python model_files.py")
        self._tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=256)
        self._tokenizer.enable_padding(
            pad_id=self._tokenizer.token_to_id("<pad>"), pad_token="<pad>"
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self._session = ort.InferenceSession(
            str(MODEL_DIR / "model_quantized.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def _encode(self, texts):
        batch = self._tokenizer.encode_batch(texts)
        ids = np.asarray([row.ids for row in batch], dtype=np.int64)
        mask = np.asarray([row.attention_mask for row in batch], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask}
        if any(item.name == "token_type_ids" for item in self._session.get_inputs()):
            inputs["token_type_ids"] = np.zeros_like(ids)
        hidden = self._session.run(["last_hidden_state"], inputs)[0]
        vectors = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(
            axis=1, keepdims=True
        )
        return (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).tolist()

    def _get_query_embedding(self, query):
        return self._encode(["query: " + query])[0]

    async def _aget_query_embedding(self, query):
        return await asyncio.to_thread(self._get_query_embedding, query)

    def _get_text_embedding(self, text):
        return self._get_text_embeddings([text])[0]

    def _get_text_embeddings(self, texts):
        return self._encode(["passage: " + text for text in texts])
