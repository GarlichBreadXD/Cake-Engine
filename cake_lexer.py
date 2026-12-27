"""Tokenizer for the Cake game scripting language."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    kind: str
    value: object
    line: int
    column: int


class CakeSyntaxError(SyntaxError):
    """A Cake source error with a useful source location."""

    def __init__(self, message, line, column=1):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"[Cake Syntax Error on Line {line}, Column {column}]: {message}")


_TWO_CHAR = {"==", "!=", "<=", ">=", "//", "**"}
_SINGLE = set("+-*/%=<>(),.[]{}:")


def tokenize(source):
    """Convert Cake source into tokens. Newlines separate statements."""
    tokens = []
    line = 1
    column = 1
    i = 0
    while i < len(source):
        char = source[i]
        if char in " \t\r":
            i += 1
            column += 1
            continue
        if char == "\n":
            tokens.append(Token("NEWLINE", "\n", line, column))
            i += 1
            line += 1
            column = 1
            continue
        if source.startswith("--", i):
            while i < len(source) and source[i] != "\n":
                i += 1
                column += 1
            continue
        start_line, start_column = line, column
        if char in "'\"":
            quote = char
            i += 1
            column += 1
            value = []
            while i < len(source) and source[i] != quote:
                if source[i] == "\n":
                    raise CakeSyntaxError("Unterminated string literal", start_line, start_column)
                if source[i] == "\\":
                    i += 1
                    column += 1
                    if i >= len(source):
                        break
                    escaped = {"n": "\n", "t": "\t", "r": "\r"}.get(source[i], source[i])
                    value.append(escaped)
                else:
                    value.append(source[i])
                i += 1
                column += 1
            if i >= len(source):
                raise CakeSyntaxError("Unterminated string literal", start_line, start_column)
            i += 1
            column += 1
            tokens.append(Token("STRING", "".join(value), start_line, start_column))
            continue
        if char.isdigit():
            start = i
            while i < len(source) and source[i].isdigit():
                i += 1
                column += 1
            if i < len(source) and source[i] == "." and i + 1 < len(source) and source[i + 1].isdigit():
                i += 1
                column += 1
                while i < len(source) and source[i].isdigit():
                    i += 1
                    column += 1
            raw = source[start:i]
            tokens.append(Token("NUMBER", float(raw) if "." in raw else int(raw), start_line, start_column))
            continue
        if char.isalpha() or char == "_":
            start = i
            while i < len(source) and (source[i].isalnum() or source[i] == "_"):
                i += 1
                column += 1
            tokens.append(Token("IDENT", source[start:i], start_line, start_column))
            continue
        pair = source[i:i + 2]
        if pair in _TWO_CHAR:
            tokens.append(Token("OP", pair, line, column))
            i += 2
            column += 2
            continue
        if char in _SINGLE:
            tokens.append(Token("OP", char, line, column))
            i += 1
            column += 1
            continue
        raise CakeSyntaxError(f"Unexpected character {char!r}", line, column)
    tokens.append(Token("EOF", None, line, column))
    return tokens


lex = tokenize
