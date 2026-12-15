from typing import List, Optional
from .lexer import Token
from .errors import CompilerError
from .ast_nodes import *

class Parser:
    def __init__(self, tokens: List[Token], filepath: str):
        self.tokens = tokens
        self.filepath = filepath
        self.pos = 0

    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else self.tokens[-1]

    def span(self, tok: Optional[Token] = None) -> Span:
        t = tok or self.cur()
        return Span(t.filepath, t.line, t.col)

    def match(self, *kinds: str) -> Optional[Token]:
        if self.cur().kind in kinds:
            tok = self.cur()
            self.pos += 1
            return tok
        return None

    def expect(self, kind: str, desc: str) -> Token:
        if self.cur().kind == kind:
            tok = self.cur()
            self.pos += 1
            return tok
        t = self.cur()
        raise CompilerError(
            "SYNTAX_ERROR",
            f"Expected {desc}, found '{t.value or t.kind}'",
            t.filepath, t.line, t.col
        )

    def parse_program(self) -> Program:
        start = self.span()
        externals = []
        while self.cur().kind != "EOF":
            externals.append(self.parse_external())
        if not externals:
            raise CompilerError(
                "SYNTAX_ERROR",
                "Empty translation unit; expected at least 'int main(void)'",
                self.filepath, 1, 1
            )
        return Program(start, externals)

    def parse_external(self) -> ASTNode:
        start = self.span()
        if self.cur().kind not in ("INT", "VOID"):
            t = self.cur()
            raise CompilerError(
                "SYNTAX_ERROR",
                f"Expected function return type ('int' or 'void'), found '{t.value or t.kind}'",
                t.filepath, t.line, t.col
            )
        ret_tok = self.cur()
        self.pos += 1
        ret_type = ret_tok.value

        name_tok = self.expect("IDENT", "function identifier")

        if self.cur().kind != "LPAREN":
            raise CompilerError(
                "UNSUPPORTED_FEATURE",
                "Global variable declarations or arrays are not supported in C Minor",
                self.cur().filepath, self.cur().line, self.cur().col
            )

        self.expect("LPAREN", "'('")
        params = self.parse_param_list()
        self.expect("RPAREN", "')'")

        if self.match("SEMI"):
            return FunctionDecl(start, ret_type, name_tok.value, params)
        elif self.cur().kind == "LBRACE":
            for p in params:
                if p.name is None:
                    raise CompilerError(
                        "SYNTAX_ERROR",
                        "Parameter name required in function definition",
                        p.span.filepath, p.span.line, p.span.col
                    )
            body = self.parse_block()
            return FunctionDef(start, ret_type, name_tok.value, params, body)
        else:
            t = self.cur()
            raise CompilerError(
                "SYNTAX_ERROR",
                f"Expected ';' or '{{' after function header, found '{t.value or t.kind}'",
                t.filepath, t.line, t.col
            )

    def parse_param_list(self) -> List[Param]:
        params: List[Param] = []
        if self.cur().kind == "VOID":
            self.pos += 1
            if self.cur().kind != "RPAREN":
                raise CompilerError(
                    "SYNTAX_ERROR",
                    "'void' must be the sole parameter marker",
                    self.cur().filepath, self.cur().line, self.cur().col
                )
            return params

        if self.cur().kind == "RPAREN":
            raise CompilerError(
                "SYNTAX_ERROR",
                "Empty parameter list '()' is invalid in declarations/definitions; use '(void)'",
                self.cur().filepath, self.cur().line, self.cur().col
            )

        while True:
            p_span = self.span()
            if self.cur().kind != "INT":
                raise CompilerError(
                    "UNSUPPORTED_FEATURE",
                    f"Only 'int' parameters are supported, found '{self.cur().value}'",
                    self.cur().filepath, self.cur().line, self.cur().col
                )
            self.pos += 1
            p_name = None
            if self.cur().kind == "IDENT":
                p_name = self.cur().value
                self.pos += 1
            params.append(Param(p_span, p_name))
            if not self.match("COMMA"):
                break
        return params

    def parse_block(self) -> Block:
        start = self.span()
        self.expect("LBRACE", "'{'")
        items = []
        while self.cur().kind not in ("RBRACE", "EOF"):
            if self.cur().kind == "INT":
                items.append(self.parse_local_decl())
            else:
                items.append(self.parse_statement())
        self.expect("RBRACE", "'}'")
        return Block(start, items)

    def parse_local_decl(self) -> LocalDecl:
        start = self.span()
        self.expect("INT", "'int'")
        if self.cur().kind == "STAR":
            raise CompilerError(
                "UNSUPPORTED_FEATURE",
                "Pointers are not supported in C Minor",
                self.cur().filepath, self.cur().line, self.cur().col
            )
        name_tok = self.expect("IDENT", "variable identifier")

        if self.cur().kind == "LBRACKET":
            raise CompilerError(
                "UNSUPPORTED_FEATURE",
                "Arrays are not supported in C Minor",
                self.cur().filepath, self.cur().line, self.cur().col
            )

        init = None
        if self.match("ASSIGN"):
            init = self.parse_assignment_expr()

        if self.cur().kind == "COMMA":
            raise CompilerError(
                "UNSUPPORTED_FEATURE",
                "Multiple variable declarations in a single statement are not supported",
                self.cur().filepath, self.cur().line, self.cur().col
            )

        self.expect("SEMI", "';'")
        return LocalDecl(start, name_tok.value, init)

    def parse_statement(self) -> ASTNode:
        t = self.cur()
        start = self.span()

        if t.kind == "INT":
            raise CompilerError(
                "SYNTAX_ERROR",
                "Declarations are only allowed inside blocks or 'for' initializers",
                t.filepath, t.line, t.col
            )

        if t.kind == "LBRACE":
            return self.parse_block()

        if t.kind == "IF":
            self.pos += 1
            self.expect("LPAREN", "'(' after 'if'")
            cond = self.parse_assignment_expr()
            self.expect("RPAREN", "')' after 'if' condition")
            then_branch = self.parse_statement()
            else_branch = None
            if self.match("ELSE"):
                else_branch = self.parse_statement()
            return IfStmt(start, cond, then_branch, else_branch)

        if t.kind == "WHILE":
            self.pos += 1
            self.expect("LPAREN", "'(' after 'while'")
            cond = self.parse_assignment_expr()
            self.expect("RPAREN", "')' after 'while' condition")
            body = self.parse_statement()
            return WhileStmt(start, cond, body)

        if t.kind == "FOR":
            self.pos += 1
            self.expect("LPAREN", "'(' after 'for'")
            if self.cur().kind == "INT":
                init = self.parse_local_decl()
            else:
                init = self.parse_expr_stmt()

            cond = None
            if self.cur().kind != "SEMI":
                cond = self.parse_assignment_expr()
            self.expect("SEMI", "';' in 'for' header")

            update = None
            if self.cur().kind != "RPAREN":
                update = self.parse_assignment_expr()
            self.expect("RPAREN", "')' after 'for' header")
            body = self.parse_statement()
            return ForStmt(start, init, cond, update, body)

        if t.kind == "BREAK":
            self.pos += 1
            self.expect("SEMI", "';' after 'break'")
            return BreakStmt(start)

        if t.kind == "CONTINUE":
            self.pos += 1
            self.expect("SEMI", "';' after 'continue'")
            return ContinueStmt(start)

        if t.kind == "RETURN":
            self.pos += 1
            val = None
            if self.cur().kind != "SEMI":
                val = self.parse_assignment_expr()
            self.expect("SEMI", "';' after 'return'")
            return ReturnStmt(start, val)

        return self.parse_expr_stmt()

    def parse_expr_stmt(self) -> ExprStmt:
        start = self.span()
        if self.match("SEMI"):
            return ExprStmt(start, None)
        expr = self.parse_assignment_expr()
        self.expect("SEMI", "';'")
        return ExprStmt(start, expr)

    def parse_assignment_expr(self) -> Expr:
        start = self.span()
        left = self.parse_logical_or()
        if self.match("ASSIGN"):
            right = self.parse_assignment_expr()
            return AssignExpr(start, left, right)
        return left

    def parse_logical_or(self) -> Expr:
        expr = self.parse_logical_and()
        while self.cur().kind == "OR":
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_logical_and()
            expr = BinaryExpr(self.span(op_tok), "||", expr, right)
        return expr

    def parse_logical_and(self) -> Expr:
        expr = self.parse_equality()
        while self.cur().kind == "AND":
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_equality()
            expr = BinaryExpr(self.span(op_tok), "&&", expr, right)
        return expr

    def parse_equality(self) -> Expr:
        expr = self.parse_relational()
        while self.cur().kind in ("EQ", "NE"):
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_relational()
            expr = BinaryExpr(self.span(op_tok), op_tok.value, expr, right)
        return expr

    def parse_relational(self) -> Expr:
        expr = self.parse_additive()
        while self.cur().kind in ("LT", "LE", "GT", "GE"):
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_additive()
            expr = BinaryExpr(self.span(op_tok), op_tok.value, expr, right)
        return expr

    def parse_additive(self) -> Expr:
        expr = self.parse_multiplicative()
        while self.cur().kind in ("PLUS", "MINUS"):
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_multiplicative()
            expr = BinaryExpr(self.span(op_tok), op_tok.value, expr, right)
        return expr

    def parse_multiplicative(self) -> Expr:
        expr = self.parse_unary()
        while self.cur().kind in ("STAR", "SLASH", "PERCENT"):
            op_tok = self.cur()
            self.pos += 1
            right = self.parse_unary()
            expr = BinaryExpr(self.span(op_tok), op_tok.value, expr, right)
        return expr

    def parse_unary(self) -> Expr:
        if self.cur().kind in ("PLUS", "MINUS", "BANG"):
            op_tok = self.cur()
            self.pos += 1
            operand = self.parse_unary()
            return UnaryExpr(self.span(op_tok), op_tok.value, operand)
        return self.parse_primary()

    def parse_primary(self) -> Expr:
        t = self.cur()
        start = self.span(t)

        if t.kind == "INT_LIT":
            self.pos += 1
            return IntLiteral(start, int(t.value))

        if t.kind == "IDENT":
            self.pos += 1
            if self.match("LPAREN"):
                args: List[Expr] = []
                if self.cur().kind != "RPAREN":
                    while True:
                        args.append(self.parse_assignment_expr())
                        if not self.match("COMMA"):
                            break
                self.expect("RPAREN", "')' after function arguments")
                return CallExpr(start, t.value, args)
            return IdentExpr(start, t.value)

        if self.match("LPAREN"):
            inner = self.parse_assignment_expr()
            self.expect("RPAREN", "')'")
            return ParenExpr(start, inner)

        raise CompilerError(
            "SYNTAX_ERROR",
            f"Unexpected token '{t.value or t.kind}' in expression",
            t.filepath, t.line, t.col
        )