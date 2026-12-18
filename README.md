```markdown
# C Minor Compiler (`cminorcc`)

A Python 3 compiler for **C Minor (SRS v1.0)** that lowers `.cm` source files to **LLVM IR** and builds **Linux x86-64 (System V AMD64 ABI, ELF)** executables using `llc` and `gcc`. Developed and verified in **WSL2 Ubuntu** (Python 3.14.4, LLVM 21.1.8, GCC 15.2.0, `libc6-dev`).

---

## Architecture & File Breakdown

### Frontend
- **`src/lexer.py`** — Tokenizes keywords (`int`, `void`, `if`, `else`, `while`, `for`, `break`, `continue`, `return`), identifiers, signed 32-bit `int` literals, operators, and punctuators; tracks line/column numbers; handles LF/CRLF whitespace and `//` / `/* */` comments; supports `[` / `]` for proper unsupported-feature diagnostics.
- **`src/parser.py` & `src/ast_nodes.py`** — Builds the Abstract Syntax Tree (AST) for functions, blocks, local declarations, control flow (`if/else`, `while`, `for`, `break`, `continue`, `return`), and expressions; rejects unsupported constructs (pointers, arrays, multiple declarations in one statement) with clear error codes.
- **Symbol & IR Layer (`src/ir.py` & semantic/symbol modules)** — Manages scopes/symbols (`--dump-symbols`) and lowers AST nodes into linear IR (`--dump-ir`).

### Backend
- **`src/codegen_llvm.py`** — Emits LLVM IR (`.ll`), allocating `alloca i32` slots in `entry` for temporaries and locals to avoid SSA naming collisions and dominance errors across loops, `continue`, and short-circuit branches.
- **Toolchain Pipeline** — `llc` lowers `.ll` to x86-64 assembly (`.s`); `gcc -c` and `gcc -no-pie` (with `libc6-dev`) assemble and link the final ELF binary.

### Driver & Tests
- **`cminorcc`** — CLI entrypoint (`--capabilities`, `--dump-tokens`, `--dump-ast`, `--dump-symbols`, `--dump-ir`, `-o`).
- **`tests/run_tests.py`** — Positive, negative, error-code, and mutation test runner.

---

## Prerequisites (WSL2 Ubuntu)

- Python 3 (`python3`)
- LLVM (`llc`)
- GCC & Binutils (`gcc`, `libc6-dev`)

---

## Usage

### 1. Inspect Capabilities & Dumps
```bash
cd /mnt/d/cminor-compiler
./cminorcc --capabilities
./cminorcc --dump-tokens demo.cm
./cminorcc --dump-ast demo.cm
./cminorcc --dump-symbols demo.cm
./cminorcc --dump-ir demo.cm

```

### 2. Compile, Link & Run

```bash
./cminorcc demo.cm -o demo.s
gcc -c demo.s -o demo.o
gcc -no-pie demo.o -o demo
./demo
echo "Exit status: $?"

```

### 3. Run Test Suite

```bash
python3 tests/run_tests.py

```

Verified status: **59 passed, 0 failed** (+ **100 mutation inputs** verified without crash/timeout).

### 4. Clean Build Artifacts

```bash
rm -f demo.cm demo.s demo.o demo

```

---

## Notes & Limitations

* C Minor subset only: no pointers, arrays, multi-variable declarations per statement, or full C standard I/O in-language (verify behavior via exit codes `$?` and dump flags).
* Keep line endings as LF (`\n`) when editing scripts/entrypoints from WSL2.

```

```
