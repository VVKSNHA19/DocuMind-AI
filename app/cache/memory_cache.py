from copy import deepcopy
from time import monotonic


class MemoryCache:

    def __init__(self):
        self.data = {}

    def get(self, key):
        item = self.data.get(key)

        if item is None:
            return None

        value, expiry = item

        if monotonic() >= expiry:
            self.data.pop(key, None)
            return None

        return deepcopy(value)

    def set(self, key, value, ttl=300):
        if ttl <= 0:
            raise ValueError("TTL must be positive")

        self.data[key] = (
            deepcopy(value),
            monotonic() + ttl,
        )
        return True

    def delete(self, key):
        return self.data.pop(key, None) is not None

    def close(self):
        self.data.clear()
