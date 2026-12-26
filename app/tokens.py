from functools import lru_cache

import tiktoken


@lru_cache(maxsize=1)
def encoding():
    # The wheel includes the hash-checked vocabulary, including in offline Docker.
    return tiktoken.get_encoding("cl100k_base_offline")


def count(text):
    return len(encoding().encode_ordinary(text))
