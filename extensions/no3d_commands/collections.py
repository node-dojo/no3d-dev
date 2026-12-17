"""User-owned collections. Observe real differences between inventory refreshes."""

import json

from .catalog import code

SECTIONS = {"operators": "New operators", "bindings": "New key bindings", "modified": "Recently modified"}
HISTORY = 40


def toggle(items, ref):
    if ref in items:
        items.remove(ref)
    else:
        items.insert(0, ref)


class Shelf:
    def __init__(self, prefs):
        doc = json.loads(prefs.library or "{}")
        self.favorites = doc.get("favorites", [])
        self.saved = doc.get("saved", [])
        self.recent = doc.get("recent", {name: [] for name in SECTIONS})
        self.labels = doc.get("labels", {})
        self.previous = json.loads(prefs.inventory or "{}")
        self.pins = []
        self.closed = set(list(self.recent)[1:])
        self.target = 0

    def sections(self, tab):
        if tab == "RECENT":
            return [(k, SECTIONS[k], v) for k, v in self.recent.items()]
        return [(str(i), group["name"], group["refs"]) for i, group in enumerate(self.saved)]

    def reorder(self, tab, n, step):
        items = list(self.recent) if tab == "RECENT" else self.saved
        new = n + step
        if not (0 <= new < len(items)):
            return
        if tab == "SAVED":
            target = self.saved[self.target]
        items.insert(new, items.pop(n))
        if tab == "RECENT":
            self.recent = {k: self.recent[k] for k in items}
        else:
            self.target = next(i for i, g in enumerate(self.saved) if g is target)
            self.swap_fold(str(n), str(new))

    def swap_fold(self, a, b):
        if (a in self.closed) != (b in self.closed):
            self.closed.symmetric_difference_update({a, b})

    def create(self, name):
        self.saved.append(
            {"name": name.strip() or f"Collection {len(self.saved) + 1}", "refs": self.pins.copy()}
        )
        self.target = len(self.saved) - 1
        self.closed.discard(str(self.target))

    def delete(self, n):
        self.saved.pop(n)
        for i in range(n, len(self.saved)):
            self.swap_fold(str(i), str(i + 1))
        self.closed.discard(str(len(self.saved)))
        self.target = max(0, min(self.target - int(n < self.target), len(self.saved) - 1))

    def remap(self, old, new):
        for refs in [self.pins, self.favorites, *[g["refs"] for g in self.saved]]:
            if old in refs:
                refs[:] = dict.fromkeys(new if ref == old else ref for ref in refs)

    def save(self, prefs, index):
        refs = set(self.favorites)
        for group in self.saved:
            refs.update(group["refs"])
        for history in self.recent.values():
            refs.update(history)
        self.labels = {
            ref: index.rows[ref].title if ref in index.rows else self.labels.get(ref, "Unavailable")
            for ref in refs
        }
        text = json.dumps(
            {
                "favorites": self.favorites,
                "saved": self.saved,
                "recent": self.recent,
                "labels": self.labels,
            },
            separators=(",", ":"),
            ensure_ascii=False,
        )
        if prefs.library != text:
            prefs.library = text

    def normalize(self, index):
        # A later modification supersedes "new". Section reordering never changes precedence.
        seen = set()
        for key in ("modified", "bindings", "operators"):
            normalized = []
            for ref in self.recent[key]:
                primary = index.canonical.get(ref)
                if primary and primary not in seen:
                    normalized.append(primary)
                    seen.add(primary)
            self.recent[key] = normalized[:HISTORY]

    def observe(self, prefs, index):
        bindings = {
            r.ref: code((r.stroke, r.active, r.repeat))
            for r in index.rows.values()
            if r.stroke and index.canonical[r.ref] == r.ref
        }
        current = {"operators": sorted(index.names), "bindings": bindings}
        if current == self.previous:
            self.normalize(index)
            self.save(prefs, index)
            return
        if self.previous:
            old = self.previous["bindings"]
            added = set(index.names).difference(self.previous["operators"])
            updates = {
                "operators": [index.by_op[op][0].ref for op in sorted(added)],
                "bindings": [k for k in bindings if k not in old],
                "modified": [k for k in bindings if k in old and bindings[k] != old[k]],
            }
            for key, refs in updates.items():
                existing = self.recent[key]
                self.recent[key] = list(dict.fromkeys(r for r in refs + existing if r in index.rows))[
                    :HISTORY
                ]
        self.normalize(index)
        prefs.inventory = json.dumps(current, separators=(",", ":"))
        self.previous = current
        self.save(prefs, index)
