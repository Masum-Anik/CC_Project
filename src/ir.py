from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from .ast_nodes import *

@dataclass
class IRInstr:
    op: str
    dst: Optional[str] = None
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    label: Optional[str] = None
    args: List[str] = field(default_factory=list)

    def format(self) -> str:
        if self.op == "LABEL":
            return f"{self.label}:"
        if self.op == "ALLOC":
            return f"  alloc {self.dst}"
        if self.op == "CONST":
            return f"  {self.dst} = const {self.arg1}"
        if self.op == "LOAD":
            return f"  {self.dst} = load {self.arg1}"
        if self.op == "STORE":
            return f"  store {self.dst}, {self.arg1}"
        if self.op in ("ADD", "SUB", "MUL", "DIV", "MOD", "LT", "LE", "GT", "GE", "EQ", "NE"):
            return f"  {self.dst} = {self.op.lower()} {self.arg1}, {self.arg2}"
        if self.op in ("NEG", "NOT"):
            return f"  {self.dst} = {self.op.lower()} {self.arg1}"
        if self.op == "JMP":
            return f"  jmp {self.label}"
        if self.op == "JZ":
            return f"  jz {self.arg1}, {self.label}"
        if self.op == "JNZ":
            return f"  jnz {self.arg1}, {self.label}"
        if self.op == "CALL":
            arg_str = ", ".join(self.args)
            if self.dst:
                return f"  {self.dst} = call {self.arg1}({arg_str})"
            return f"  call {self.arg1}({arg_str})"
        if self.op == "RET":
            if self.arg1:
                return f"  ret {self.arg1}"
            return "  ret"
        return f"  ; unknown {self.op}"

@dataclass
class IRFunction:
    name: str
    return_type: str
    params: List[str]
    locals: List[str]
    instrs: List[IRInstr]

class IRGenerator:
    def __init__(self):
        self.temp_counter = 0
        self.label_counter = 0
        self.instrs: List[IRInstr] = []
        self.locals: List[str] = []
        self.loop_stack: List[Tuple[str, str]] = []  # (continue_label, break_label)

    def new_temp(self) -> str:
        self.temp_counter += 1
        return f"%t{self.temp_counter}"

    def new_label(self, prefix: str = "L") -> str:
        self.label_counter += 1
        return f"{prefix}_{self.label_counter}"

    def emit(self, instr: IRInstr):
        self.instrs.append(instr)

    def generate(self, program: Program) -> List[IRFunction]:
        ir_funcs: List[IRFunction] = []
        for ext in program.externals:
            if isinstance(ext, FunctionDef):
                ir_funcs.append(self.gen_func(ext))
        return ir_funcs

    def gen_func(self, fn: FunctionDef) -> IRFunction:
        self.temp_counter = 0
        self.label_counter = 0
        self.instrs = []
        self.locals = []
        self.loop_stack = []

        params = [p.name for p in fn.params]
        for p_name in params:
            self.locals.append(p_name)
            self.emit(IRInstr("ALLOC", dst=p_name))

        self.gen_block(fn.body)

        if fn.return_type == "void":
            if not self.instrs or self.instrs[-1].op != "RET":
                self.emit(IRInstr("RET"))

        return IRFunction(fn.name, fn.return_type, params, self.locals, self.instrs)

    def gen_block(self, blk: Block):
        for item in blk.items:
            if isinstance(item, LocalDecl):
                self.gen_local_decl(item)
            else:
                self.gen_stmt(item)

    def gen_local_decl(self, decl: LocalDecl):
        self.locals.append(decl.sym_id)
        self.emit(IRInstr("ALLOC", dst=decl.sym_id))
        if decl.init is not None:
            val_tmp = self.gen_expr(decl.init)
            self.emit(IRInstr("STORE", dst=decl.sym_id, arg1=val_tmp))

    def gen_stmt(self, stmt: ASTNode):
        if isinstance(stmt, Block):
            self.gen_block(stmt)
        elif isinstance(stmt, ExprStmt):
            if stmt.expr is not None:
                self.gen_expr(stmt.expr)
        elif isinstance(stmt, IfStmt):
            else_lbl = self.new_label("if_else")
            end_lbl = self.new_label("if_end")
            cond_tmp = self.gen_expr(stmt.cond)
            if stmt.else_branch is not None:
                self.emit(IRInstr("JZ", arg1=cond_tmp, label=else_lbl))
                self.gen_stmt(stmt.then_branch)
                self.emit(IRInstr("JMP", label=end_lbl))
                self.emit(IRInstr("LABEL", label=else_lbl))
                self.gen_stmt(stmt.else_branch)
                self.emit(IRInstr("LABEL", label=end_lbl))
            else:
                self.emit(IRInstr("JZ", arg1=cond_tmp, label=end_lbl))
                self.gen_stmt(stmt.then_branch)
                self.emit(IRInstr("LABEL", label=end_lbl))
        elif isinstance(stmt, WhileStmt):
            cond_lbl = self.new_label("while_cond")
            end_lbl = self.new_label("while_end")
            self.emit(IRInstr("LABEL", label=cond_lbl))
            cond_tmp = self.gen_expr(stmt.cond)
            self.emit(IRInstr("JZ", arg1=cond_tmp, label=end_lbl))
            self.loop_stack.append((cond_lbl, end_lbl))
            self.gen_stmt(stmt.body)
            self.loop_stack.pop()
            self.emit(IRInstr("JMP", label=cond_lbl))
            self.emit(IRInstr("LABEL", label=end_lbl))
        elif isinstance(stmt, ForStmt):
            if isinstance(stmt.init, LocalDecl):
                self.gen_local_decl(stmt.init)
            elif isinstance(stmt.init, ExprStmt) and stmt.init.expr is not None:
                self.gen_expr(stmt.init.expr)

            cond_lbl = self.new_label("for_cond")
            upd_lbl = self.new_label("for_upd")
            end_lbl = self.new_label("for_end")

            self.emit(IRInstr("LABEL", label=cond_lbl))
            if stmt.cond is not None:
                cond_tmp = self.gen_expr(stmt.cond)
                self.emit(IRInstr("JZ", arg1=cond_tmp, label=end_lbl))

            self.loop_stack.append((upd_lbl, end_lbl))
            self.gen_stmt(stmt.body)
            self.loop_stack.pop()

            self.emit(IRInstr("LABEL", label=upd_lbl))
            if stmt.update is not None:
                self.gen_expr(stmt.update)
            self.emit(IRInstr("JMP", label=cond_lbl))
            self.emit(IRInstr("LABEL", label=end_lbl))
        elif isinstance(stmt, BreakStmt):
            _, break_lbl = self.loop_stack[-1]
            self.emit(IRInstr("JMP", label=break_lbl))
        elif isinstance(stmt, ContinueStmt):
            cont_lbl, _ = self.loop_stack[-1]
            self.emit(IRInstr("JMP", label=cont_lbl))
        elif isinstance(stmt, ReturnStmt):
            if stmt.value is not None:
                val_tmp = self.gen_expr(stmt.value)
                self.emit(IRInstr("RET", arg1=val_tmp))
            else:
                self.emit(IRInstr("RET"))

    def extract_lvalue_id(self, expr: Expr) -> str:
        while isinstance(expr, ParenExpr):
            expr = expr.inner
        assert isinstance(expr, IdentExpr)
        return expr.sym_id

    def gen_expr(self, expr: Expr) -> Optional[str]:
        if isinstance(expr, IntLiteral):
            t = self.new_temp()
            self.emit(IRInstr("CONST", dst=t, arg1=str(expr.value)))
            return t

        if isinstance(expr, IdentExpr):
            t = self.new_temp()
            self.emit(IRInstr("LOAD", dst=t, arg1=expr.sym_id))
            return t

        if isinstance(expr, ParenExpr):
            return self.gen_expr(expr.inner)

        if isinstance(expr, UnaryExpr):
            val = self.gen_expr(expr.operand)
            if expr.op == "+":
                return val
            t = self.new_temp()
            if expr.op == "-":
                self.emit(IRInstr("NEG", dst=t, arg1=val))
            elif expr.op == "!":
                self.emit(IRInstr("NOT", dst=t, arg1=val))
            return t

        if isinstance(expr, AssignExpr):
            # CM-EXP-006: evaluate RHS before storing to target
            rhs = self.gen_expr(expr.value)
            target_id = self.extract_lvalue_id(expr.target)
            self.emit(IRInstr("STORE", dst=target_id, arg1=rhs))
            return rhs

        if isinstance(expr, BinaryExpr):
            # CM-EXP-005: Short-circuit && and ||
            if expr.op == "&&":
                res_var = self.new_temp()
                false_lbl = self.new_label("and_false")
                end_lbl = self.new_label("and_end")

                lhs = self.gen_expr(expr.left)
                self.emit(IRInstr("JZ", arg1=lhs, label=false_lbl))

                rhs = self.gen_expr(expr.right)
                self.emit(IRInstr("JZ", arg1=rhs, label=false_lbl))

                self.emit(IRInstr("CONST", dst=res_var, arg1="1"))
                self.emit(IRInstr("JMP", label=end_lbl))
                self.emit(IRInstr("LABEL", label=false_lbl))
                self.emit(IRInstr("CONST", dst=res_var, arg1="0"))
                self.emit(IRInstr("LABEL", label=end_lbl))
                return res_var

            if expr.op == "||":
                res_var = self.new_temp()
                true_lbl = self.new_label("or_true")
                end_lbl = self.new_label("or_end")

                lhs = self.gen_expr(expr.left)
                self.emit(IRInstr("JNZ", arg1=lhs, label=true_lbl))

                rhs = self.gen_expr(expr.right)
                self.emit(IRInstr("JNZ", arg1=rhs, label=true_lbl))

                self.emit(IRInstr("CONST", dst=res_var, arg1="0"))
                self.emit(IRInstr("JMP", label=end_lbl))
                self.emit(IRInstr("LABEL", label=true_lbl))
                self.emit(IRInstr("CONST", dst=res_var, arg1="1"))
                self.emit(IRInstr("LABEL", label=end_lbl))
                return res_var

            # CM-EXP-006: Left-to-right operand evaluation
            lhs = self.gen_expr(expr.left)
            rhs = self.gen_expr(expr.right)
            t = self.new_temp()
            op_map = {
                "+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "%": "MOD",
                "<": "LT", "<=": "LE", ">": "GT", ">=": "GE", "==": "EQ", "!=": "NE"
            }
            self.emit(IRInstr(op_map[expr.op], dst=t, arg1=lhs, arg2=rhs))
            return t

        if isinstance(expr, CallExpr):
            # CM-EXP-006: Left-to-right argument evaluation
            arg_tmps = [self.gen_expr(a) for a in expr.args]
            dst = self.new_temp() if expr.inferred_type == "int" else None
            self.emit(IRInstr("CALL", dst=dst, arg1=expr.callee, args=arg_tmps))
            return dst

        return None