class CoreError(Exception):
    """Safe machine code only; never wrap arbitrary exception strings."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
