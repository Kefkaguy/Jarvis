"""Large libraries that are only loaded when something in them is used."""
from importlib import import_module


class Lazy:
    def __init__(self, name):
        self.__dict__["_name"] = name

    def __getattr__(self, key):
        return getattr(import_module(self._name), key)
