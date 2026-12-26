"""Stub PyQt6/fitz so pure-logic tests run without a GUI stack."""
import sys, types

class _Dummy:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Dummy()
    def __getattr__(self, name): return _Dummy()

class _Module(types.ModuleType):
    def __getattr__(self, name):
        cls = type(name, (_Dummy,), {})
        setattr(self, name, cls)
        return cls

def install():
    if "PyQt6" in sys.modules:
        return
    import importlib.util
    try:
        if importlib.util.find_spec("PyQt6.QtWidgets") is not None:
            return  # real PyQt6 present (PC): never stub over it
    except Exception:
        pass
    pkg = _Module("PyQt6"); pkg.__path__ = []
    sys.modules["PyQt6"] = pkg
    for sub in ("QtCore", "QtGui", "QtWidgets", "QtWebEngineWidgets",
                "QtWebEngineCore", "QtWebChannel"):
        m = _Module(f"PyQt6.{sub}")
        sys.modules[f"PyQt6.{sub}"] = m
        setattr(pkg, sub, m)
    sys.modules["PyQt6.QtCore"].pyqtSignal = lambda *a, **k: _Dummy()
    sys.modules.setdefault("fitz", _Module("fitz"))
