"""Errors carry a locale key, so the UI can translate them instead of showing fixed English text."""


class AppError(Exception):
    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key = key
        self.params = params
