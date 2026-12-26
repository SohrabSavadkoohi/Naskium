"""Split from features_extra.py; behavior unchanged."""
import zipfile
from ..core.common_paths import get_resources_dir


def make_backup(dest):
    res = get_resources_dir()
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("store/store.db", "store/notes.db", "store/progress.json"):
            p = res / name
            if p.exists():
                z.write(p, name)
        covers = res / "covers"
        if covers.exists():
            for p in covers.rglob("*"):
                if p.is_file():
                    z.write(p, str(p.relative_to(res)))
        for p in res.glob("*.json"):
            z.write(p, p.name)


def restore_backup(src):
    res = get_resources_dir()
    with zipfile.ZipFile(src) as z:
        for m in z.infolist():
            target = (res / m.filename).resolve()
            if not str(target).startswith(str(res.resolve())):
                raise ValueError(f"unsafe path in backup: {m.filename}")
            z.extract(m, res)
