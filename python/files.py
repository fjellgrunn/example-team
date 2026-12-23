"""Run against a private, disposable JSON store."""

from pathlib import Path
from tempfile import TemporaryDirectory

from fjell_core import Duplicate
from fjell_lib_fs import FileStore
from team import records, registration


def exercise():
    with TemporaryDirectory() as temp:
        item = next(row for row in records("team") if row.key == registration("harbor", 0))
        # [example:files]
        store = FileStore(Path(temp))
        store.create(item)
        assert store.get(item.key) == item
        # [/example]
        try:
            store.create(item.with_fields(shirt=8))
        except Duplicate:
            assert store.get(item.key) == item
        else:
            raise AssertionError("duplicate accepted")
        store.replace(item, item.with_fields(shirt=8))
        changed = store.get(item.key)
        assert changed is not None and changed.to_dict()["shirt"] == 8
        store.remove(changed)
        assert store.get(item.key) is None
        return {"key": item.key.to_dict(), "duplicate": "rejected", "shirt": 8, "removed": True}
