import os
import sys
import shutil
import tempfile
import subprocess
from dataclasses import is_dataclass, fields
from .errors import CompilerError, report_error
from .lexer import Lexer
from .parser import Parser
from .semantics import SemanticAnalyzer
from .ir import IRGenerator
from .codegen_llvm import LLVMGenerator
from .codegen_qbe import QBEGenerator

VERSION = "1.0.0"

def detect_tool_version(cmd: list) -> str:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        out = (res.stdout or res.stderr).strip().splitlines()
        return out[0] if out else "available (version unknown)"
    except Exception:
        return "not installed"

def print_capabilities():
    llc_ver = detect_tool_version(["llc", "--version"])
    qbe_ver = detect_tool_version(["qbe", "-h"])
    print(f"cminorcc version: {VERSION}")
    print("Language specification: C Minor SRS v1.0")
    print("Target architecture: Linux x86-64 (System V AMD64 ABI, ELF)")
    print(f"Default backend: llvm (llc: {llc_ver})")
    print(f"Optional backend: qbe (qbe: {'installed' if qbe_ver != 'not installed' else 'not installed'})")
    print("Supported types: signed 32-bit int, void (return / empty param marker only)")
    print("Excluded features: preprocessing (#/ %:), line-splicing, floats, pointers, arrays, globals, char/bool, ++/--, ternary, switch/do-while")
    print("Resource limits: 32KiB source, 4000 tokens, 2048 chars/line, 16 block depth, 16 expr depth, 32 functions, 6 params/func, 64 locals/block")

def print_help():
    print("""Usage: cminorcc [options] <input.cm|input.c>

Options:
  -o <file>             Write output to <file> (default: <input>.s)
  --backend=llvm|qbe    Select native backend (default: llvm)
  --check               Run lexer, parser, and semantic analysis only
  --dump-tokens         Print token stream to stdout
  --dump-ast            Print abstract syntax tree to stdout
  --dump-symbols        Print symbol table and resolution records to stdout
  --dump-ir             Print student three-address IR to stdout
  --emit-backend-ir     Emit backend textual IL (.ll or .ssa) without invoking backend
  --capabilities        Display compiler profile, limits, and installed backends
  --version             Display compiler version
  --help                Display this help message""")

def format_ast(node, indent: int = 0) -> str:
    pad = "  " * indent
    if isinstance(node, list):
        if not node:
            return "[]"
        lines = ["["]
        for item in node:
            lines.append(format_ast(item, indent + 1))
        lines.append(f"{pad}]")
        return "\n".join(lines)
    if is_dataclass(node):
        name = type(node).__name__
        span_info = f" @{node.span.line}:{node.span.col}" if hasattr(node, "span") else ""
        lines = [f"{pad}{name}{span_info}"]
        for f in fields(node):
            if f.name in ("span", "inferred_type", "is_lvalue"):
                continue
            val = getattr(node, f.name)
            if is_dataclass(val) or isinstance(val, list):
                lines.append(f"{pad}  {f.name}:")
                lines.append(format_ast(val, indent + 2))
            else:
                lines.append(f"{pad}  {f.name}: {val!r}")
        return "\n".join(lines)
    return f"{pad}{node!r}"

def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        report_error(CompilerError("COMMAND_ERROR", "No input file or option specified. Use --help."))
        return 2

    action = "compile"
    exclusive_actions = {
        "--check", "--dump-tokens", "--dump-ast", "--dump-symbols",
        "--dump-ir", "--emit-backend-ir", "--capabilities", "--help", "--version"
    }
    backend = "llvm"
    output_path = None
    input_file = None

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in exclusive_actions:
            if action != "compile":
                report_error(CompilerError("COMMAND_ERROR", f"Conflicting options: '{action}' and '{arg}'"))
                return 2
            action = arg
        elif arg.startswith("--backend="):
            backend = arg.split("=", 1)[1]
            if backend not in ("llvm", "qbe"):
                report_error(CompilerError("COMMAND_ERROR", f"Unsupported backend '{backend}'; expected 'llvm' or 'qbe'"))
                return 2
        elif arg == "-o":
            if i + 1 >= len(argv):
                report_error(CompilerError("COMMAND_ERROR", "Missing file path after '-o'"))
                return 2
            output_path = argv[i + 1]
            i += 1
        elif arg.startswith("-"):
            report_error(CompilerError("COMMAND_ERROR", f"Unknown option '{arg}'"))
            return 2
        else:
            if input_file is not None:
                report_error(CompilerError("COMMAND_ERROR", "Exactly one source file is allowed"))
                return 2
            input_file = arg
        i += 1

    if action == "--help":
        print_help()
        return 0
    if action == "--version":
        print(f"cminorcc {VERSION}")
        return 0
    if action == "--capabilities":
        print_capabilities()
        return 0

    if input_file is None:
        report_error(CompilerError("COMMAND_ERROR", "Missing source input file"))
        return 2

    if not (input_file.endswith(".cm") or input_file.endswith(".c")):
        report_error(CompilerError("COMMAND_ERROR", "Input file must have a '.cm' or '.c' extension", input_file))
        return 2

    try:
        # Read source & check quality limits (CM-NFR-002)
        try:
            with open(input_file, "rb") as f:
                raw_bytes = f.read()
        except OSError as e:
            raise CompilerError("IO_ERROR", f"Cannot read input file: {e}", input_file)

        if len(raw_bytes) > 32 * 1024:
            raise CompilerError("LIMIT_ERROR", "Input file exceeds 32 KiB baseline limit", input_file)

        try:
            source = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise CompilerError("LEXICAL_ERROR", "Source file contains non-ASCII / invalid UTF-8 bytes", input_file, 1, 1)

        for idx, line in enumerate(source.splitlines(), start=1):
            if len(line) > 2048:
                raise CompilerError("LIMIT_ERROR", "Source line exceeds 2,048 characters", input_file, idx, 1)

        # Stage 1: Lexical Analysis
        lexer = Lexer(source, input_file)
        tokens = lexer.tokenize()
        if len(tokens) > 4000:
            raise CompilerError("LIMIT_ERROR", "Token count exceeds 4,000 baseline limit", input_file)

        if action == "--dump-tokens":
            for t in tokens:
                print(f"{t.line}:{t.col}\t{t.kind}\t{t.value!r}")
            return 0

        # Stage 2: Syntax Analysis & AST
        parser = Parser(tokens, input_file)
        ast = parser.parse_program()

        if action == "--dump-ast":
            print(format_ast(ast))
            return 0

        # Stage 3: Semantic Analysis
        sem = SemanticAnalyzer()
        sem.analyze(ast)

        if action == "--dump-symbols":
            for s in sem.all_symbols:
                print(f"{s.sym_id}\t{s.kind}\tname={s.name}\ttype={s.type_sig}\tscope={s.scope_name}\t@{s.span.line}:{s.span.col}")
            return 0

        if action == "--check":
            return 0

        # Stage 4: Student IR Generation
        ir_gen = IRGenerator()
        ir_funcs = ir_gen.generate(ast)

        if action == "--dump-ir":
            for fn in ir_funcs:
                print(f"func {fn.return_type} @{fn.name}({', '.join(fn.params)}) {{")
                for ins in fn.instrs:
                    print(ins.format())
                print("}\n")
            return 0

        # Stage 5: Student Lowering to Backend IL
        if backend == "llvm":
            backend_il = LLVMGenerator().generate(ir_funcs)
        else:
            backend_il = QBEGenerator().generate(ir_funcs)

        if action == "--emit-backend-ir":
            if output_path:
                atomic_write_text(output_path, backend_il)
            else:
                sys.stdout.write(backend_il)
            return 0

        # Stage 6: Native Backend Invocation (CM-CG-006, CM-CG-007)
        if output_path is None:
            base, _ = os.path.splitext(input_file)
            output_path = base + ".s"

        invoke_backend_and_write_asm(backend, backend_il, output_path)
        return 0

    except CompilerError as ce:
        report_error(ce)
        return 1

def atomic_write_text(dest_path: str, content: str):
    dest_dir = os.path.dirname(os.path.abspath(dest_path)) or "."
    if not os.path.isdir(dest_dir) or not os.access(dest_dir, os.W_OK):
        raise CompilerError("IO_ERROR", f"Destination directory is not writable: '{dest_dir}'")
    fd, tmp_path = tempfile.mkstemp(dir=dest_dir, prefix=".cminor_tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, dest_path)
    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise CompilerError("IO_ERROR", f"Failed writing output '{dest_path}': {e}")

def invoke_backend_and_write_asm(backend: str, backend_il: str, dest_asm_path: str):
    dest_dir = os.path.dirname(os.path.abspath(dest_asm_path)) or "."
    if not os.path.isdir(dest_dir) or not os.access(dest_dir, os.W_OK):
        raise CompilerError("IO_ERROR", f"Output directory is unwritable: '{dest_dir}'")

    tool = "llc" if backend == "llvm" else "qbe"
    if shutil.which(tool) is None:
        raise CompilerError("BACKEND_ERROR", f"Required backend executable '{tool}' not found in PATH")

    il_ext = ".ll" if backend == "llvm" else ".ssa"
    tmp_il = None
    tmp_asm = None

    try:
        fd_il, tmp_il = tempfile.mkstemp(dir=dest_dir, prefix=".cminor_il_", suffix=il_ext)
        with os.fdopen(fd_il, "w", encoding="utf-8") as f:
            f.write(backend_il)

        fd_asm, tmp_asm = tempfile.mkstemp(dir=dest_dir, prefix=".cminor_asm_", suffix=".s")
        os.close(fd_asm)

        if backend == "llvm":
            cmd = ["llc", "-O0", "-mtriple=x86_64-pc-linux-gnu", "-filetype=asm", tmp_il, "-o", tmp_asm]
        else:
            cmd = ["qbe", "-t", "amd64_sysv", "-o", tmp_asm, tmp_il]

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if res.returncode != 0:
            raise CompilerError(
                "BACKEND_ERROR",
                f"Backend command {' '.join(cmd)} failed with exit code {res.returncode}: {res.stderr.strip()}"
            )

        # Atomic replacement preserves existing destination .s if backend failed
        os.replace(tmp_asm, dest_asm_path)
        tmp_asm = None
    except CompilerError:
        raise
    except Exception as e:
        raise CompilerError("BACKEND_ERROR", f"Backend execution error: {e}")
    finally:
        if tmp_il and os.path.exists(tmp_il):
            os.remove(tmp_il)
        if tmp_asm and os.path.exists(tmp_asm):
            os.remove(tmp_asm)

if __name__ == "__main__":
    sys.exit(main())