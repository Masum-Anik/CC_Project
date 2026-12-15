from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class Span:
    filepath: str
    line: int
    col: int

@dataclass
class ASTNode:
    span: Span

@dataclass
class Program(ASTNode):
    externals: List[ASTNode]  # FunctionDecl or FunctionDef

@dataclass
class Param(ASTNode):
    name: Optional[str]  # None allowed in prototypes

@dataclass
class FunctionDecl(ASTNode):
    return_type: str  # "int" or "void"
    name: str
    params: List[Param]

@dataclass
class FunctionDef(ASTNode):
    return_type: str  # "int" or "void"
    name: str
    params: List[Param]
    body: 'Block'

@dataclass
class Block(ASTNode):
    items: List[ASTNode]  # LocalDecl or Stmt

@dataclass
class LocalDecl(ASTNode):
    name: str
    init: Optional['Expr']
    sym_id: Optional[str] = None

@dataclass
class ExprStmt(ASTNode):
    expr: Optional['Expr']

@dataclass
class IfStmt(ASTNode):
    cond: 'Expr'
    then_branch: ASTNode
    else_branch: Optional[ASTNode]

@dataclass
class WhileStmt(ASTNode):
    cond: 'Expr'
    body: ASTNode

@dataclass
class ForStmt(ASTNode):
    init: Optional[ASTNode]  # LocalDecl, ExprStmt, or None
    cond: Optional['Expr']
    update: Optional['Expr']
    body: ASTNode

@dataclass
class BreakStmt(ASTNode):
    pass

@dataclass
class ContinueStmt(ASTNode):
    pass

@dataclass
class ReturnStmt(ASTNode):
    value: Optional['Expr']

@dataclass
class Expr(ASTNode):
    inferred_type: Optional[str] = field(default=None, init=False)
    is_lvalue: bool = field(default=False, init=False)

@dataclass
class IntLiteral(Expr):
    value: int

@dataclass
class IdentExpr(Expr):
    name: str
    sym_id: Optional[str] = field(default=None, init=False)

@dataclass
class ParenExpr(Expr):
    inner: Expr

@dataclass
class UnaryExpr(Expr):
    op: str
    operand: Expr

@dataclass
class BinaryExpr(Expr):
    op: str
    left: Expr
    right: Expr

@dataclass
class AssignExpr(Expr):
    target: Expr
    value: Expr

@dataclass
class CallExpr(Expr):
    callee: str
    args: List[Expr]