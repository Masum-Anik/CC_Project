import sys

class CompilerError(Exception):
    def __init__(self, code: str, message: str, filepath: str = "", line: int = 0, col: int = 0, related: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.filepath = filepath
        self.line = line
        self.col = col
        self.related = related

    def format(self) -> str:
        loc = ""
        if self.filepath:
            loc = f"{self.filepath}"
            if self.line > 0:
                loc += f":{self.line}:{self.col}"
            loc += ": "
        out = f"{loc}error [{self.code}]: {self.message}"
        if self.related:
            out += f"\n  note: {self.related}"
        return out

def report_error(err: CompilerError):
    print(err.format(), file=sys.stderr)