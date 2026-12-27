"""Recursive-descent parser and AST nodes for Cake."""

from dataclasses import dataclass, field

from cake_lexer import CakeSyntaxError, tokenize


@dataclass
class Node:
    line: int


@dataclass
class Program(Node):
    body: list


@dataclass
class Literal(Node):
    value: object


@dataclass
class Name(Node):
    value: str


@dataclass
class ListExpr(Node):
    values: list


@dataclass
class DictExpr(Node):
    values: list


@dataclass
class Unary(Node):
    operator: str
    value: Node


@dataclass
class Binary(Node):
    left: Node
    operator: str
    right: Node


@dataclass
class Attribute(Node):
    value: Node
    name: str


@dataclass
class Call(Node):
    function: Node
    arguments: list


@dataclass
class Index(Node):
    value: Node
    index: Node


@dataclass
class Assign(Node):
    target: Node
    value: Node
    declare: bool = False


@dataclass
class ExprStmt(Node):
    value: Node


@dataclass
class Serve(Node):
    value: Node | None


@dataclass
class If(Node):
    branches: list
    otherwise: list


@dataclass
class While(Node):
    condition: Node
    body: list


@dataclass
class Repeat(Node):
    count: Node
    body: list


@dataclass
class Function(Node):
    name: str
    parameters: list
    body: list


@dataclass
class Hook(Node):
    name: str
    parameters: list
    body: list


@dataclass
class Break(Node):
    pass


_PRECEDENCE = {
    "or": 1, "and": 2,
    "==": 3, "!=": 3, "<": 3, "<=": 3, ">": 3, ">=": 3, "in": 3,
    "+": 4, "-": 4,
    "*": 5, "/": 5, "//": 5, "%": 5,
    "**": 6,
}


class Parser:
    def __init__(self, source):
        self.tokens = tokenize(source)
        self.position = 0

    @property
    def current(self):
        return self.tokens[self.position]

    def advance(self):
        token = self.current
        if token.kind != "EOF":
            self.position += 1
        return token

    def at(self, value):
        return self.current.value == value

    def match(self, value):
        if self.at(value):
            return self.advance()
        return None

    def expect(self, value, message=None):
        token = self.match(value)
        if token:
            return token
        self.error(message or f"Expected {value!r}")

    def error(self, message, token=None):
        token = token or self.current
        raise CakeSyntaxError(message, token.line, token.column)

    def newlines(self):
        while self.current.kind == "NEWLINE":
            self.advance()

    def parse(self):
        self.newlines()
        body = self.block(set())
        self.expect_eof()
        return Program(1, body)

    def expect_eof(self):
        if self.current.kind != "EOF":
            self.error("Unexpected token after program")

    def block(self, terminators):
        body = []
        self.newlines()
        while self.current.kind != "EOF" and self.current.value not in terminators:
            before = self.position
            body.append(self.statement())
            if self.current.kind == "NEWLINE":
                self.newlines()
            elif self.current.kind != "EOF" and self.current.value not in terminators:
                self.error("Expected a newline between statements")
            if before == self.position:
                self.error("Parser made no progress")
        return body

    def statement(self):
        token = self.current
        keyword = token.value if token.kind == "IDENT" else None
        if keyword == "slice":
            self.advance()
            name = self.current
            if name.kind != "IDENT":
                self.error("Expected a variable name after 'slice'")
            self.advance()
            self.expect("=", "Expected '=' after variable name")
            return Assign(token.line, Name(name.line, name.value), self.expression(), True)
        if keyword == "recipe":
            return self.function(False)
        if keyword in ("on_prep", "on_bake", "on_plate", "on_input"):
            return self.function(True)
        if keyword == "if":
            return self.if_statement()
        if keyword == "while":
            self.advance()
            condition = self.expression()
            self.expect_line_end()
            body = self.block({"end"})
            self.expect_end("while")
            return While(token.line, condition, body)
        if keyword == "repeat":
            self.advance()
            count = self.expression()
            self.expect("times", "Expected 'times' after repeat count")
            self.expect_line_end()
            body = self.block({"end"})
            self.expect_end("repeat")
            return Repeat(token.line, count, body)
        if keyword == "serve":
            self.advance()
            value = None if self.current.kind in ("NEWLINE", "EOF") or self.at("end") else self.expression()
            return Serve(token.line, value)
        if keyword == "break":
            self.advance()
            return Break(token.line)
        expression = self.expression()
        if self.match("="):
            if not isinstance(expression, (Name, Attribute, Index)):
                self.error("Invalid assignment target", token)
            return Assign(token.line, expression, self.expression())
        return ExprStmt(token.line, expression)

    def function(self, hook):
        start = self.advance()
        name = start.value
        if not hook:
            function_name = self.current
            if function_name.kind != "IDENT":
                self.error("Expected a recipe name")
            name = function_name.value
            self.advance()
        parameters = []
        if self.match("("):
            if not self.at(")"):
                while True:
                    parameter = self.current
                    if parameter.kind != "IDENT":
                        self.error("Expected a parameter name")
                    parameters.append(self.advance().value)
                    if not self.match(","):
                        break
            self.expect(")")
        elif not hook:
            self.error("Expected '(' after recipe name")
        self.expect_line_end()
        body = self.block({"end"})
        if self.current.kind == "EOF":
            message = f"Missing 'end' for {start.value} '{name}'" if not hook else f"Missing 'end' for {name}"
            self.error(message, start)
        self.expect("end")
        return Hook(start.line, name, parameters, body) if hook else Function(start.line, name, parameters, body)

    def if_statement(self):
        start = self.advance()
        branches = []
        condition = self.expression()
        self.expect("then", "Expected 'then' after if condition")
        self.expect_line_end()
        branches.append((condition, self.block({"elif", "else", "end"})))
        while self.match("elif"):
            condition = self.expression()
            self.expect("then", "Expected 'then' after elif condition")
            self.expect_line_end()
            branches.append((condition, self.block({"elif", "else", "end"})))
        otherwise = []
        if self.match("else"):
            self.expect_line_end()
            otherwise = self.block({"end"})
        self.expect_end("if")
        return If(start.line, branches, otherwise)

    def expect_line_end(self):
        if self.current.kind == "NEWLINE":
            self.newlines()
        elif self.current.kind != "EOF" and self.current.value != "end":
            self.error("Expected a newline")

    def expect_end(self, block_name):
        if self.current.kind == "EOF":
            self.error(f"Missing 'end' for {block_name}")
        self.expect("end")

    def expression(self, minimum=0):
        token = self.advance()
        if token.value in ("-", "not"):
            left = Unary(token.line, token.value, self.expression(6))
        elif token.value == "(":
            left = self.expression()
            self.expect(")")
        elif token.value == "[":
            items = []
            self.newlines()
            if not self.at("]"):
                while True:
                    items.append(self.expression())
                    self.newlines()
                    if not self.match(","):
                        break
                    self.newlines()
            self.expect("]")
            left = ListExpr(token.line, items)
        elif token.value == "{":
            items = []
            self.newlines()
            if not self.at("}"):
                while True:
                    key = self.expression()
                    self.expect(":")
                    items.append((key, self.expression()))
                    self.newlines()
                    if not self.match(","):
                        break
                    self.newlines()
            self.expect("}")
            left = DictExpr(token.line, items)
        elif token.kind == "NUMBER" or token.kind == "STRING":
            left = Literal(token.line, token.value)
        elif token.kind == "IDENT":
            constants = {"true": True, "false": False, "none": None}
            left = Literal(token.line, constants[token.value]) if token.value in constants else Name(token.line, token.value)
        else:
            self.error(f"Expected an expression, got {token.value!r}", token)

        while True:
            if self.at("."):
                self.advance()
                name = self.current
                if name.kind != "IDENT":
                    self.error("Expected a property name")
                self.advance()
                left = Attribute(name.line, left, name.value)
                continue
            if self.at("("):
                self.advance()
                arguments = []
                self.newlines()
                if not self.at(")"):
                    while True:
                        arguments.append(self.expression())
                        self.newlines()
                        if not self.match(","):
                            break
                        self.newlines()
                self.expect(")")
                left = Call(left.line, left, arguments)
                continue
            if self.at("["):
                self.advance()
                index = self.expression()
                self.expect("]")
                left = Index(left.line, left, index)
                continue
            operator = self.current.value
            precedence = _PRECEDENCE.get(operator, -1)
            if precedence < minimum:
                break
            self.advance()
            right = self.expression(precedence + (0 if operator == "**" else 1))
            left = Binary(left.line, left, operator, right)
        return left


def parse(source):
    return Parser(source).parse()
