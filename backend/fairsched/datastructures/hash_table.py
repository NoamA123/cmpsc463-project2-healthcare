"""Hash table with separate chaining. Owner: Noam.

Used for patient lookup (id -> Patient). Do not wrap ``dict`` here.
"""

from __future__ import annotations

from typing import Generic, Iterator, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class HashTable(Generic[K, V]):
    def __init__(self, capacity: int = 16, max_load: float = 0.75) -> None:
        self._buckets: list[list[tuple[K, V]]] = [[] for _ in range(capacity)]
        self._size = 0
        self._max_load = max_load

    def __len__(self) -> int:
        return self._size

    def put(self, key: K, value: V) -> None:
        """Insert or overwrite. Resize (double) when load factor exceeds max_load."""
        bucket = self._buckets[self._index(key)]
        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)  # overwrite; size unchanged
                return
        bucket.append((key, value))
        self._size += 1
        if self._size > len(self._buckets) * self._max_load:
            self._resize(len(self._buckets) * 2)

    def get(self, key: K) -> V:
        """Raises KeyError if missing."""
        bucket = self._buckets[self._index(key)]
        for k, v in bucket:
            if k == key:
                return v
        raise KeyError(f"Key {key} not found")

    def remove(self, key: K) -> V:
        """Remove and return the value. Raises KeyError if missing."""
        bucket = self._buckets[self._index(key)]
        for i, (k, v) in enumerate(bucket):
            if k == key:
                del bucket[i]
                self._size -= 1
                return v
        raise KeyError(f"Key {key} not found")

    def __contains__(self, key: object) -> bool:
        try:
            self.get(key)
            return True
        except KeyError:
            return False

    def keys(self) -> Iterator[K]:
        for bucket in self._buckets:
            for k, _ in bucket:
                yield k

    def _index(self, key: K) -> int:
        """Private helper to get the index of the bucket for a given key."""
        return hash(key) % len(self._buckets)

    def _resize(self, new_capacity: int) -> None:
        """Resize the hash table to a new capacity. Convention is to double the capacity."""
        new_buckets = [[] for _ in range(new_capacity)]
        for bucket in self._buckets:
            for key, value in bucket:
                new_buckets[hash(key) % new_capacity].append((key, value))
        self._buckets = new_buckets