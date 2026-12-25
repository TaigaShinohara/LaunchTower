"""Modules imported on first use, so that a command which does not need them starts sooner."""
import importlib


class LazyModule:
    """A module imported on first use. Most commands need only a few of the modules, and importing all of them made
    every call wait. Reading, setting or deleting an attribute acts on the real module, as with a plain import."""
    __slots__ = ("_name", "_mod")

    def __init__(self, name):
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_mod", None)

    def _load(self):
        mod = object.__getattribute__(self, "_mod")
        if mod is None:
            mod = importlib.import_module(object.__getattribute__(self, "_name"))
            object.__setattr__(self, "_mod", mod)
        return mod

    def __getattr__(self, attr):
        return getattr(self._load(), attr)

    def __setattr__(self, attr, value):
        setattr(self._load(), attr, value)

    def __delattr__(self, attr):
        delattr(self._load(), attr)

    def __dir__(self):
        return dir(self._load())

    def __repr__(self):
        return f"<lazy module {object.__getattribute__(self, '_name')!r}>"
