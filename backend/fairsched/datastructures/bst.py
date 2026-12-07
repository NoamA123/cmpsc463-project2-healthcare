"""Binary search tree of open appointment slots. Owner: Noam.

Each provider keeps a ``SlotTree`` of free slots keyed on start time. Used for
cancellations and rebooking: when a visit is cancelled its slot is inserted,
and a rebooked patient takes the earliest open slot >= some time t.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Slot:
    start: int
    end: int
    provider_id: str

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass
class _Node:
    slot: Slot
    left: _Node | None = None
    right: _Node | None = None


class SlotTree:
    """Ordered by ``slot.start`` (start times must be unique per provider)."""

    def __init__(self) -> None:
        self._root: _Node | None = None
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def insert(self, slot: Slot) -> None:
        """Insert a slot into the tree. Raises ValueError if the slot already exists."""
        if self._root is None:
            self._root = _Node(slot)
            self._size += 1
            return
        
        current = self._root
        while current is not None:
            if slot.start < current.slot.start:
                if current.left is None:
                    current.left = _Node(slot)
                    self._size += 1
                    return
                current = current.left
            elif slot.start > current.slot.start:
                if current.right is None:
                    current.right = _Node(slot)
                    self._size += 1
                    return
                current = current.right
            else:
                raise ValueError(f"Slot {slot} already in tree") # Two slots can't have the same start time
        
        return

    def delete(self, slot: Slot) -> None:
        """Remove an exact slot. Raises KeyError if absent."""
        parent = None
        current = self._root
        while current is not None and current.slot.start != slot.start:
            parent = current
            current = current.left if slot.start < current.slot.start else current.right

        if current is None or current.slot != slot:
            raise KeyError(f"Slot {slot} not found in tree")

        if current.left is not None and current.right is not None:
            # Two children: copy in the in-order successor, then remove the successor node instead
            succ_parent = current
            succ = current.right
            while succ.left is not None:
                succ_parent = succ
                succ = succ.left
            current.slot = succ.slot
            parent, current = succ_parent, succ

        # current now has at most one child; splice it out
        child = current.left if current.left is not None else current.right
        if parent is None:
            self._root = child
        elif parent.left is current:
            parent.left = child
        else:
            parent.right = child
        self._size -= 1

    def earliest_at_or_after(self, t: int, min_length: int = 0) -> Slot | None:
        """Earliest slot with start >= t and length >= min_length, or None."""
        # In-order walk that skips every node starting before t (and its left subtree)
        stack: list[_Node] = []
        node = self._root
        while stack or node is not None:
            if node is not None:
                if node.slot.start < t:
                    node = node.right
                else:
                    stack.append(node)
                    node = node.left
            else:
                node = stack.pop()
                if node.slot.length >= min_length:
                    return node.slot
                node = node.right
        return None

    def latest_before(self, t: int) -> Slot | None:
        """Slot with the largest start < t, or None."""
        best = None
        node = self._root
        while node is not None:
            if node.slot.start < t:
                best = node.slot
                node = node.right
            else:
                node = node.left
        return best

    def in_order(self) -> list[Slot]:
        """Return a list of slots in order of start time."""
        result: list[Slot] = []
        stack: list[_Node] = []
        node = self._root
        while stack or node is not None:
            while node is not None:
                stack.append(node)
                node = node.left
            node = stack.pop()
            result.append(node.slot)
            node = node.right
        return result
