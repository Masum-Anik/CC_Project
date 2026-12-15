from dataclasses import dataclass
from typing import Dict, List, Optional
from .ast_nodes import *
from .errors import CompilerError

@dataclass
class SymbolRecord:
    sym_id: str
    name: str
    kind: str  # "function", "param", "local"
    type_sig: str
    scope_name: str
    span: Span
    defined: bool = True

class SemanticAnalyzer:
    def __init__(self):
        self.functions: Dict[str, SymbolRecord] = {}
        self.func_param_counts: Dict[str, int] = {}
        self.func_ret_types: Dict[str, str] = {}
        self.scopes: List[Dict[str, SymbolRecord]] = []
        self.all_symbols: List[SymbolRecord] = []
        self.id_counter = 0
        self.current_func_name: str = ""
        self.current_func_ret: str = ""
        self.loop_depth: int = 0
        self.block_depth: int = 0
        self.expr_depth: int = 0

    def next_id(self, base: str) -> str:
        self.id_counter += 1
        return f"{base}_{self.id_counter}"

    def enter_scope(self):
        self.scopes.append({})

    def exit_scope(self):
        self.scopes.pop()

    def declare_var(self, name: str, kind: str, scope_name: str, span: Span) -> SymbolRecord:
        cur_scope = self.scopes[-1]
        if name in cur_scope:
            prev = cur_scope[name]
            raise CompilerError(
                "NAME_ERROR",
                f"Redeclaration of '{name}' in the same scope",
                span.filepath, span.line, span.col,
                f"Previous declaration at {prev.span.filepath}:{prev.span.line}:{prev.span.col}"
            )
        if len(cur_scope) >= 64:
            raise CompilerError(
                "LIMIT_ERROR",
                "Exceeded maximum 64 local declarations in a single block",
                span.filepath, span.line, span.col
            )
        sym = SymbolRecord(self.next_id(name), name, kind, "int", scope_name, span, True)
        cur_scope[name] = sym
        self.all_symbols.append(sym)
        return sym

    def lookup_var(self, name: str, span: Span) -> SymbolRecord:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.functions:
            raise CompilerError(
                "TYPE_ERROR",
                f"Function '{name}' used as a variable",
                span.filepath, span.line, span.col
            )
        raise CompilerError(
            "NAME_ERROR",
            f"Undeclared identifier '{name}'",
            span.filepath, span.line, span.col
        )

    def analyze(self, program: Program):
        if len(program.externals) > 64:
            raise CompilerError("LIMIT_ERROR", "Exceeded maximum top-level declarations", program.span.filepath, 1, 1)

        def_count = 0
        for ext in program.externals:
            if isinstance(ext, FunctionDecl):
                self.handle_func_decl(ext, is_def=False)
            elif isinstance(ext, FunctionDef):
                def_count += 1
                if def_count > 32:
                    raise CompilerError(
                        "LIMIT_ERROR",
                        "Exceeded maximum 32 user-defined functions",
                        ext.span.filepath, ext.span.line, ext.span.col
                    )
                self.handle_func_decl(ext, is_def=True)
                self.analyze_func_def(ext)

        # Verify all declared functions are defined (CM-LANG-002)
        for fname, sym in self.functions.items():
            if not sym.defined:
                raise CompilerError(
                    "NAME_ERROR",
                    f"Function '{fname}' is declared but never defined",
                    sym.span.filepath, sym.span.line, sym.span.col
                )

        # Verify exact int main(void) (CM-LANG-002, CM-SEM-004)
        if "main" not in self.functions:
            raise CompilerError(
                "NAME_ERROR",
                "Missing required entry point 'int main(void)'",
                program.span.filepath, 1, 1
            )
        main_sym = self.functions["main"]
        if self.func_ret_types["main"] != "int" or self.func_param_counts["main"] != 0:
            raise CompilerError(
                "TYPE_ERROR",
                "Entry point 'main' must have signature 'int main(void)'",
                main_sym.span.filepath, main_sym.span.line, main_sym.span.col
            )

    def handle_func_decl(self, node, is_def: bool):
        if len(node.params) > 6:
            raise CompilerError(
                "CALL_ERROR",
                f"Function '{node.name}' has {len(node.params)} parameters; maximum allowed is 6",
                node.span.filepath, node.span.line, node.span.col
            )

        sig = f"{node.return_type}({', '.join(['int'] * len(node.params)) if node.params else 'void'})"

        if node.name in self.functions:
            existing = self.functions[node.name]
            if existing.type_sig != sig:
                raise CompilerError(
                    "TYPE_ERROR",
                    f"Conflicting signature for function '{node.name}': expected '{existing.type_sig}', got '{sig}'",
                    node.span.filepath, node.span.line, node.span.col,
                    f"Previous declaration at {existing.span.filepath}:{existing.span.line}:{existing.span.col}"
                )
            if is_def and existing.defined:
                raise CompilerError(
                    "NAME_ERROR",
                    f"Redefinition of function '{node.name}'",
                    node.span.filepath, node.span.line, node.span.col,
                    f"Previous definition at {existing.span.filepath}:{existing.span.line}:{existing.span.col}"
                )
            if is_def:
                existing.defined = True
                existing.span = node.span
        else:
            sym = SymbolRecord(node.name, node.name, "function", sig, "global", node.span, defined=is_def)
            self.functions[node.name] = sym
            self.func_param_counts[node.name] = len(node.params)
            self.func_ret_types[node.name] = node.return_type
            self.all_symbols.append(sym)

    def analyze_func_def(self, fn: FunctionDef):
        self.current_func_name = fn.name
        self.current_func_ret = fn.return_type
        self.block_depth = 0
        self.enter_scope()

        for p in fn.params:
            sym = self.declare_var(p.name, "param", f"func:{fn.name}", p.span)
            p.name = sym.sym_id  # bind unique internal name

        self.analyze_block(fn.body, is_func_top=True)

        # CM-SEM-006: Every int function must end with a top-level return <expr>;
        if fn.return_type == "int":
            if not fn.body.items or not isinstance(fn.body.items[-1], ReturnStmt) or fn.body.items[-1].value is None:
                raise CompilerError(
                    "RETURN_ERROR",
                    f"Function '{fn.name}' returning 'int' must end with a top-level 'return <expr>;' statement",
                    fn.body.span.filepath, fn.body.span.line, fn.body.span.col
                )

        self.exit_scope()

    def analyze_block(self, blk: Block, is_func_top: bool = False):
        self.block_depth += 1
        if self.block_depth > 16:
            raise CompilerError(
                "LIMIT_ERROR",
                "Exceeded maximum block nesting depth of 16",
                blk.span.filepath, blk.span.line, blk.span.col
            )
        if not is_func_top:
            self.enter_scope()

        for item in blk.items:
            if isinstance(item, LocalDecl):
                self.analyze_local_decl(item)
            else:
                self.analyze_stmt(item)

        if not is_func_top:
            self.exit_scope()
        self.block_depth -= 1

    def analyze_local_decl(self, decl: LocalDecl):
        if decl.init is not None:
            self.analyze_expr(decl.init)
            if decl.init.inferred_type != "int":
                raise CompilerError(
                    "TYPE_ERROR",
                    "Initializer expression must evaluate to 'int'",
                    decl.init.span.filepath, decl.init.span.line, decl.init.span.col
                )
        sym = self.declare_var(decl.name, "local", f"func:{self.current_func_name}:depth{self.block_depth}", decl.span)
        decl.sym_id = sym.sym_id

    def analyze_stmt(self, stmt: ASTNode):
        if isinstance(stmt, Block):
            self.analyze_block(stmt)
        elif isinstance(stmt, ExprStmt):
            if stmt.expr is not None:
                self.analyze_expr(stmt.expr)
        elif isinstance(stmt, IfStmt):
            self.analyze_expr(stmt.cond)
            if stmt.cond.inferred_type != "int":
                raise CompilerError("TYPE_ERROR", "'if' condition must evaluate to 'int'", stmt.cond.span.filepath, stmt.cond.span.line, stmt.cond.span.col)
            self.analyze_stmt(stmt.then_branch)
            if stmt.else_branch is not None:
                self.analyze_stmt(stmt.else_branch)
        elif isinstance(stmt, WhileStmt):
            self.analyze_expr(stmt.cond)
            if stmt.cond.inferred_type != "int":
                raise CompilerError("TYPE_ERROR", "'while' condition must evaluate to 'int'", stmt.cond.span.filepath, stmt.cond.span.line, stmt.cond.span.col)
            self.loop_depth += 1
            self.analyze_stmt(stmt.body)
            self.loop_depth -= 1
        elif isinstance(stmt, ForStmt):
            self.enter_scope()
            if isinstance(stmt.init, LocalDecl):
                self.analyze_local_decl(stmt.init)
            elif isinstance(stmt.init, ExprStmt) and stmt.init.expr is not None:
                self.analyze_expr(stmt.init.expr)

            if stmt.cond is not None:
                self.analyze_expr(stmt.cond)
                if stmt.cond.inferred_type != "int":
                    raise CompilerError("TYPE_ERROR", "'for' condition must evaluate to 'int'", stmt.cond.span.filepath, stmt.cond.span.line, stmt.cond.span.col)

            if stmt.update is not None:
                self.analyze_expr(stmt.update)

            self.loop_depth += 1
            self.analyze_stmt(stmt.body)
            self.loop_depth -= 1
            self.exit_scope()
        elif isinstance(stmt, BreakStmt):
            if self.loop_depth <= 0:
                raise CompilerError("CONTROL_FLOW_ERROR", "'break' statement not within a loop", stmt.span.filepath, stmt.span.line, stmt.span.col)
        elif isinstance(stmt, ContinueStmt):
            if self.loop_depth <= 0:
                raise CompilerError("CONTROL_FLOW_ERROR", "'continue' statement not within a loop", stmt.span.filepath, stmt.span.line, stmt.span.col)
        elif isinstance(stmt, ReturnStmt):
            if self.current_func_ret == "void":
                if stmt.value is not None:
                    raise CompilerError("RETURN_ERROR", "Void function cannot return a value", stmt.span.filepath, stmt.span.line, stmt.span.col)
            else:
                if stmt.value is None:
                    raise CompilerError("RETURN_ERROR", "Non-void function must return an 'int' value", stmt.span.filepath, stmt.span.line, stmt.span.col)
                self.analyze_expr(stmt.value)
                if stmt.value.inferred_type != "int":
                    raise CompilerError("RETURN_ERROR", "Return expression must evaluate to 'int'", stmt.value.span.filepath, stmt.value.span.line, stmt.value.span.col)

    def analyze_expr(self, expr: Expr):
        self.expr_depth += 1
        if self.expr_depth > 16:
            raise CompilerError(
                "LIMIT_ERROR",
                "Exceeded maximum expression nesting depth of 16",
                expr.span.filepath, expr.span.line, expr.span.col
            )

        if isinstance(expr, IntLiteral):
            expr.inferred_type = "int"
            expr.is_lvalue = False
        elif isinstance(expr, IdentExpr):
            sym = self.lookup_var(expr.name, expr.span)
            expr.sym_id = sym.sym_id
            expr.inferred_type = "int"
            expr.is_lvalue = True
        elif isinstance(expr, ParenExpr):
            self.analyze_expr(expr.inner)
            expr.inferred_type = expr.inner.inferred_type
            expr.is_lvalue = expr.inner.is_lvalue
        elif isinstance(expr, UnaryExpr):
            self.analyze_expr(expr.operand)
            if expr.operand.inferred_type != "int":
                raise CompilerError("TYPE_ERROR", f"Unary '{expr.op}' requires an 'int' operand", expr.span.filepath, expr.span.line, expr.span.col)
            expr.inferred_type = "int"
            expr.is_lvalue = False
        elif isinstance(expr, BinaryExpr):
            self.analyze_expr(expr.left)
            self.analyze_expr(expr.right)
            if expr.left.inferred_type != "int" or expr.right.inferred_type != "int":
                raise CompilerError("TYPE_ERROR", f"Binary '{expr.op}' requires 'int' operands", expr.span.filepath, expr.span.line, expr.span.col)
            expr.inferred_type = "int"
            expr.is_lvalue = False
        elif isinstance(expr, AssignExpr):
            self.analyze_expr(expr.target)
            self.analyze_expr(expr.value)
            if not expr.target.is_lvalue:
                raise CompilerError("TYPE_ERROR", "Left-hand side of assignment must be a modifiable variable", expr.target.span.filepath, expr.target.span.line, expr.target.span.col)
            if expr.value.inferred_type != "int":
                raise CompilerError("TYPE_ERROR", "Assigned value must be of type 'int'", expr.value.span.filepath, expr.value.span.line, expr.value.span.col)
            expr.inferred_type = "int"
            expr.is_lvalue = False
        elif isinstance(expr, CallExpr):
            if expr.callee not in self.functions:
                raise CompilerError("NAME_ERROR", f"Call to undeclared function '{expr.callee}'", expr.span.filepath, expr.span.line, expr.span.col)
            expected_count = self.func_param_counts[expr.callee]
            if len(expr.args) != expected_count:
                raise CompilerError(
                    "CALL_ERROR",
                    f"Function '{expr.callee}' expects {expected_count} arguments, got {len(expr.args)}",
                    expr.span.filepath, expr.span.line, expr.span.col
                )
            for arg in expr.args:
                self.analyze_expr(arg)
                if arg.inferred_type != "int":
                    raise CompilerError("TYPE_ERROR", "Function argument must evaluate to 'int'", arg.span.filepath, arg.span.line, arg.span.col)
            expr.inferred_type = self.func_ret_types[expr.callee]
            expr.is_lvalue = False

        self.expr_depth -= 1