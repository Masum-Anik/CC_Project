from dataclasses import dataclass
from typing import List
from .errors import CompilerError

KEYWORDS = {
    "int", "void", "if", "else", "while", "for", "break", "continue", "return"
}

C23_RESERVED = {
    "auto", "bool", "case", "char", "const", "default", "do", "double",
    "enum", "extern", "false", "float", "goto", "inline", "long", "nullptr",
    "register", "restrict", "short", "signed", "sizeof", "static", "struct",
    "switch", "true", "typedef", "typeof", "typeof_unqual", "union",
    "unsigned", "volatile", "_Alignas", "_Alignof", "_Atomic", "_BitInt",
    "alignas", "alignof", "constexpr", "static_assert", "thread_local"
}

UNSUPPORTED_MULTI_OPS = {
    "++", "--", "+=", "-=", "*=", "/=", "%=", "<<", ">>", "<<=", ">>=",
    "&=", "|=", "^=", "->", "?", ":", "&", "|", "^", "~"
}

@dataclass
class Token:
    kind: str
    value: str
    filepath: str
    line: int
    col: int

    def __repr__(self):
        return f"Token({self.kind}, {self.value!r}, {self.line}:{self.col})"

class Lexer:
    def __init__(self, source: str, filepath: str):
        self.source = source
        self.filepath = filepath
        self.pos = 0
        self.line = 1
        self.col = 1
        self.length = len(source)
        self.at_line_start = True

    def peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.source[idx] if idx < self.length else "\0"

    def advance(self) -> str:
        ch = self.peek()
        if ch == "\0":
            return ch
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
            self.at_line_start = True
        else:
            self.col += 1
        return ch

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []

        while self.pos < self.length:
            ch = self.peek()

            if ch in (" ", "\t", "\v", "\f", "\r", "\n"):
                if ch == "\r" and self.peek(1) == "\n":
                    self.advance()
                self.advance()
                continue

            if ch == "\\":
                nxt = self.peek(1)
                if nxt == "\n" or (nxt == "\r" and self.peek(2) == "\n"):
                    raise CompilerError(
                        "UNSUPPORTED_LINE_SPLICING",
                        "Backslash-newline line splicing is not supported in C Minor",
                        self.filepath, self.line, self.col
                    )
                raise CompilerError(
                    "LEXICAL_ERROR",
                    "Unexpected character '\\'",
                    self.filepath, self.line, self.col
                )

            if ch == "/" and self.peek(1) == "/":
                self.advance()
                self.advance()
                while self.pos < self.length and self.peek() not in ("\n", "\r"):
                    self.advance()
                continue

            if ch == "/" and self.peek(1) == "*":
                start_line, start_col = self.line, self.col
                self.advance()
                self.advance()
                closed = False
                while self.pos < self.length:
                    if self.peek() == "*" and self.peek(1) == "/":
                        self.advance()
                        self.advance()
                        closed = True
                        break
                    if self.peek() == "\r" and self.peek(1) == "\n":
                        self.advance()
                    self.advance()
                if not closed:
                    raise CompilerError(
                        "LEXICAL_ERROR",
                        "Unterminated block comment",
                        self.filepath, start_line, start_col
                    )
                continue

            if ch == "#" or (ch == "%" and self.peek(1) == ":"):
                if self.at_line_start:
                    raise CompilerError(
                        "UNSUPPORTED_PREPROCESSING_DIRECTIVE",
                        "Preprocessing directives are not supported in C Minor",
                        self.filepath, self.line, self.col
                    )
                else:
                    raise CompilerError(
                        "LEXICAL_ERROR",
                        f"Unexpected token '{ch}' outside comment",
                        self.filepath, self.line, self.col
                    )

            self.at_line_start = False
            start_line, start_col = self.line, self.col

            if ord(ch) > 127:
                raise CompilerError(
                    "LEXICAL_ERROR",
                    f"Unsupported non-ASCII character (U+{ord(ch):04X})",
                    self.filepath, start_line, start_col
                )

            if ch in ('"', "'"):
                raise CompilerError(
                    "UNSUPPORTED_FEATURE",
                    "String and character literals are not supported in C Minor",
                    self.filepath, start_line, start_col
                )

            if ch.isalpha() or ch == "_":
                ident = ""
                while self.pos < self.length and (self.peek().isalnum() or self.peek() == "_"):
                    if ord(self.peek()) > 127:
                        raise CompilerError(
                            "LEXICAL_ERROR",
                            "Non-ASCII character in identifier",
                            self.filepath, self.line, self.col
                        )
                    ident += self.advance()

                if ident in KEYWORDS:
                    tokens.append(Token(ident.upper(), ident, self.filepath, start_line, start_col))
                elif ident in C23_RESERVED:
                    raise CompilerError(
                        "UNSUPPORTED_FEATURE",
                        f"Reserved C keyword '{ident}' is not supported in C Minor",
                        self.filepath, start_line, start_col
                    )
                else:
                    tokens.append(Token("IDENT", ident, self.filepath, start_line, start_col))
                continue

            if ch.isdigit():
                num_str = ""
                while self.pos < self.length and (self.peek().isalnum() or self.peek() in ("_", ".")):
                    num_str += self.advance()

                if not num_str.isdigit():
                    raise CompilerError(
                        "UNSUPPORTED_FEATURE",
                        f"Malformed or unsupported numeric literal '{num_str}'",
                        self.filepath, start_line, start_col
                    )
                if len(num_str) > 1 and num_str.startswith("0"):
                    raise CompilerError(
                        "UNSUPPORTED_FEATURE",
                        f"Leading-zero integer literal '{num_str}' is not supported",
                        self.filepath, start_line, start_col
                    )
                val = int(num_str)
                if val > 2147483647:
                    raise CompilerError(
                        "UNSUPPORTED_FEATURE",
                        f"Integer literal '{num_str}' exceeds 32-bit signed max (2147483647)",
                        self.filepath, start_line, start_col
                    )
                tokens.append(Token("INT_LIT", num_str, self.filepath, start_line, start_col))
                continue

            three_char = self.source[self.pos:self.pos + 3]
            two_char = self.source[self.pos:self.pos + 2]

            if three_char in UNSUPPORTED_MULTI_OPS:
                raise CompilerError(
                    "UNSUPPORTED_FEATURE",
                    f"Unsupported operator '{three_char}'",
                    self.filepath, start_line, start_col
                )

            valid_two_char = {
                "<=": "LE", ">=": "GE", "==": "EQ", "!=": "NE", "&&": "AND", "||": "OR"
            }
            if two_char in valid_two_char:
                self.advance()
                self.advance()
                tokens.append(Token(valid_two_char[two_char], two_char, self.filepath, start_line, start_col))
                continue

            if two_char in UNSUPPORTED_MULTI_OPS:
                raise CompilerError(
                    "UNSUPPORTED_FEATURE",
                    f"Unsupported operator '{two_char}'",
                    self.filepath, start_line, start_col
                )

            valid_one_char = {
                "(": "LPAREN", ")": "RPAREN", "{": "LBRACE", "}": "RBRACE",
                "[": "LBRACKET", "]": "RBRACKET",
                ";": "SEMI", ",": "COMMA", "+": "PLUS", "-": "MINUS",
                "*": "STAR", "/": "SLASH", "%": "PERCENT", "<": "LT",
                ">": "GT", "!": "BANG", "=": "ASSIGN"
            }
            if ch in valid_one_char:
                self.advance()
                tokens.append(Token(valid_one_char[ch], ch, self.filepath, start_line, start_col))
                continue

            if ch in UNSUPPORTED_MULTI_OPS:
                raise CompilerError(
                    "UNSUPPORTED_FEATURE",
                    f"Unsupported operator '{ch}'",
                    self.filepath, start_line, start_col
                )

            raise CompilerError(
                "LEXICAL_ERROR",
                f"Unknown character '{ch}'",
                self.filepath, start_line, start_col
            )

        tokens.append(Token("EOF", "", self.filepath, self.line, self.col))
        return tokens