import os
import sys
import subprocess
import tempfile
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMINORCC = os.path.join(ROOT, "cminorcc")

POSITIVE_CASES = [
    ("b1_precedence_comments", """
    int main(void) {
        // A directive-looking #include is just a comment.
        int a = 10; /* a non-nested block comment */
        int/**/b = 2;
        int total = a + b * 3;
        if (total != 16) return 1;
        return 0;
    }
    """, 0),

    ("b2_prototypes_recursion", """
    int fact(int n);
    int main(void) {
        if (fact(5) != 120) return 1;
        return 0;
    }
    int fact(int n) {
        if (n <= 1) return 1;
        return n * fact(n - 1);
    }
    """, 0),

    ("b3_loops_continue_shadow_shortcircuit", """
    int main(void) {
        int sum = 0;
        int touched = 0;
        for (int i = 1; i <= 5; i = i + 1) {
            if (i == 3) continue;
            { int sum = 9; sum = sum + 1; }
            sum = sum + i;
        }
        if (0 && (touched = 1)) return 1;
        if (1 || (touched = 2)) { ; }
        if (sum != 12) return 1;
        if (touched != 0) return 1;
        return 0;
    }
    """, 0),

    ("b4_void_and_args", """
    void noop(void) { return; }
    int add(int a, int b) { return a + b; }
    int main(void) {
        noop();
        if (add(19, 23) != 42) return 1;
        return 0;
    }
    """, 0),

    ("mutual_recursion", """
    int is_even(int n);
    int is_odd(int n);
    int is_even(int n) {
        if (n == 0) return 1;
        return is_odd(n - 1);
    }
    int is_odd(int n) {
        if (n == 0) return 0;
        return is_even(n - 1);
    }
    int main(void) {
        if (!is_even(6)) return 1;
        if (!is_odd(7)) return 2;
        return 0;
    }
    """, 0),

    ("six_params", """
    int sum6(int a, int b, int c, int d, int e, int f) {
        return a + b + c + d + e + f;
    }
    int main(void) {
        if (sum6(1, 2, 3, 4, 5, 6) != 21) return 1;
        return 0;
    }
    """, 0),

    ("while_break_continue", """
    int main(void) {
        int i = 0;
        int acc = 0;
        while (i < 10) {
            i = i + 1;
            if (i == 2) continue;
            if (i == 6) break;
            acc = acc + i;
        }
        // 1 + 3 + 4 + 5 = 13
        if (acc != 13) return 1;
        return 0;
    }
    """, 0),

    ("for_omitted_clauses", """
    int main(void) {
        int x = 0;
        for (;;) {
            x = x + 1;
            if (x == 4) break;
        }
        if (x != 4) return 1;
        return 0;
    }
    """, 0),

    ("unary_and_div_mod", """
    int main(void) {
        int a = -17;
        int b = 5;
        int q = a / b; // -3
        int r = a % b; // -2
        if (q != -3) return 1;
        if (r != -2) return 2;
        if (+b != 5) return 3;
        if (!!b != 1) return 4;
        return 0;
    }
    """, 0),

    ("right_assoc_assign_paren_lvalue", """
    int main(void) {
        int a = 1;
        int b = 2;
        (a) = b = 9;
        if (a != 9 || b != 9) return 1;
        return 0;
    }
    """, 0),
]

NEGATIVE_CASES = [
    ("pp_hash_start", "#include <stdio.h>\nint main(void){return 0;}", "UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
    ("pp_digraph_start", "%:define X 5\nint main(void){return 0;}", "UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
    ("pp_hash_midline", "int main(void){ int x = 1 # 2; return 0; }", "LEXICAL_ERROR"),
    ("line_splice", "int main(void){\\\nreturn 0;}", "UNSUPPORTED_LINE_SPLICING"),
    ("unterminated_comment", "int main(void){ /* unterminated \n return 0; }", "LEXICAL_ERROR"),
    ("hex_literal", "int main(void){ int x = 0x10; return 0; }", "UNSUPPORTED_FEATURE"),
    ("octal_literal", "int main(void){ int x = 012; return 0; }", "UNSUPPORTED_FEATURE"),
    ("binary_literal", "int main(void){ int x = 0b10; return 0; }", "UNSUPPORTED_FEATURE"),
    ("overflow_literal", "int main(void){ int x = 2147483648; return 0; }", "UNSUPPORTED_FEATURE"),
    ("float_literal", "int main(void){ int x = 1.0; return 0; }", "UNSUPPORTED_FEATURE"),
    ("string_literal", 'int main(void){ "hi"; return 0; }', "UNSUPPORTED_FEATURE"),
    ("char_literal", "int main(void){ 'a'; return 0; }", "UNSUPPORTED_FEATURE"),
    ("non_ascii", "int main(void){ int café = 1; return 0; }", "LEXICAL_ERROR"),
    ("c23_keyword_float", "int main(void){ float x; return 0; }", "UNSUPPORTED_FEATURE"),
    ("c23_keyword_char", "int main(void){ char x; return 0; }", "UNSUPPORTED_FEATURE"),
    ("c23_keyword_bool", "int main(void){ bool x; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_plusplus", "int main(void){ int x = 2; x++; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_minusminus", "int main(void){ int x = 2; --x; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_pluseq", "int main(void){ int x = 2; x += 1; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_ternary", "int main(void){ int x = 1 ? 2 : 3; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_bitwise", "int main(void){ int x = 1 & 2; return 0; }", "UNSUPPORTED_FEATURE"),
    ("op_shift", "int main(void){ int x = 1 << 2; return 0; }", "UNSUPPORTED_FEATURE"),
    ("array_decl", "int main(void){ int x[2]; return 0; }", "UNSUPPORTED_FEATURE"),
    ("pointer_decl", "int main(void){ int *p; return 0; }", "UNSUPPORTED_FEATURE"),
    ("global_var", "int g = 5;\nint main(void){ return g; }", "UNSUPPORTED_FEATURE"),
    ("multi_decl", "int main(void){ int a = 1, b = 2; return 0; }", "UNSUPPORTED_FEATURE"),
    ("empty_param_def", "int main(){ return 0; }", "SYNTAX_ERROR"),
    ("bare_decl_in_if", "int main(void){ if (1) int x = 2; return 0; }", "SYNTAX_ERROR"),
    ("do_while", "int main(void){ do {} while(0); return 0; }", "UNSUPPORTED_FEATURE"),
    ("switch_stmt", "int main(void){ switch(1){} return 0; }", "UNSUPPORTED_FEATURE"),
    ("goto_stmt", "int main(void){ goto L; L: return 0; }", "UNSUPPORTED_FEATURE"),
    ("redecl_same_scope", "int main(void){ int x = 5; int x = 6; return 0; }", "NAME_ERROR"),
    ("redecl_param_local", "int f(int x){ int x = 2; return x; }\nint main(void){ return 0; }", "NAME_ERROR"),
    ("undeclared_var", "int main(void){ return x; }", "NAME_ERROR"),
    ("undeclared_func", "int main(void){ return foo(); }", "NAME_ERROR"),
    ("undefined_proto", "int f(void);\nint main(void){ return 0; }", "NAME_ERROR"),
    ("proto_mismatch", "int f(int a);\nint f(void){ return 0; }\nint main(void){ return 0; }", "TYPE_ERROR"),
    ("duplicate_func", "int f(void){ return 1; }\nint f(void){ return 2; }\nint main(void){ return 0; }", "NAME_ERROR"),
    ("missing_main", "int f(void){ return 0; }", "NAME_ERROR"),
    ("wrong_main_sig", "int main(int argc){ return 0; }", "TYPE_ERROR"),
    ("too_many_params", "int f(int a,int b,int c,int d,int e,int f,int g){return 0;}\nint main(void){return 0;}", "CALL_ERROR"),
    ("arg_count_mismatch", "int f(int a){return a;}\nint main(void){return f(1, 2);}", "CALL_ERROR"),
    ("non_lvalue_assign", "int main(void){ 5 = 3; return 0; }", "TYPE_ERROR"),
    ("void_in_expr", "void f(void){}\nint main(void){ int x = f(); return 0; }", "TYPE_ERROR"),
    ("break_outside_loop", "int main(void){ break; return 0; }", "CONTROL_FLOW_ERROR"),
    ("continue_outside_loop", "int main(void){ continue; return 0; }", "CONTROL_FLOW_ERROR"),
    ("missing_top_return", "int main(void){ if (1) return 0; }", "RETURN_ERROR"),
    ("empty_return_in_int", "int main(void){ return; }", "RETURN_ERROR"),
    ("value_return_in_void", "void f(void){ return 1; }\nint main(void){ return 0; }", "RETURN_ERROR"),
]

def run_all():
    has_llc = shutil.which("llc") is not None
    has_gcc = shutil.which("gcc") is not None
    passed = 0
    failed = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        # 1. Positive tests
        for name, src, expected_rc in POSITIVE_CASES:
            cm_path = os.path.join(tmpdir, f"{name}.cm")
            s_path = os.path.join(tmpdir, f"{name}.s")
            o_path = os.path.join(tmpdir, f"{name}.o")
            exe_path = os.path.join(tmpdir, name)

            with open(cm_path, "w") as f:
                f.write(src)

            if has_llc and has_gcc:
                res = subprocess.run([CMINORCC, cm_path, "-o", s_path], capture_output=True, text=True)
                if res.returncode != 0:
                    print(f"[FAIL] {name}: compile failed: {res.stderr}")
                    failed += 1
                    continue
                subprocess.run(["gcc", "-c", s_path, "-o", o_path], check=True)
                subprocess.run(["gcc", "-no-pie", o_path, "-o", exe_path], check=True)
                run_res = subprocess.run([exe_path])
                if run_res.returncode == expected_rc:
                    passed += 1
                else:
                    print(f"[FAIL] {name}: expected exit {expected_rc}, got {run_res.returncode}")
                    failed += 1
            else:
                res = subprocess.run([CMINORCC, "--check", cm_path], capture_output=True, text=True)
                if res.returncode == 0:
                    passed += 1
                else:
                    print(f"[FAIL] {name}: {res.stderr}")
                    failed += 1

        # 2. Negative tests
        for name, src, expected_code in NEGATIVE_CASES:
            cm_path = os.path.join(tmpdir, f"{name}.cm")
            with open(cm_path, "w") as f:
                f.write(src)
            res = subprocess.run([CMINORCC, "--check", cm_path], capture_output=True, text=True)
            if res.returncode != 0 and expected_code in res.stderr:
                passed += 1
            else:
                print(f"[FAIL] {name}: expected {expected_code}, got rc={res.returncode}, stderr={res.stderr.strip()}")
                failed += 1

        # 3. 100 Fuzz/Mutation robustness checks (CM-NFR-003)
        base_prog = "int f(int x){ return x + 1; } int main(void){ for(int i=0;i<5;i=i+1){ if(i==2) continue; } return f(0); }"
        for i in range(100):
            mut = base_prog[:i % len(base_prog)] + "@$~" + base_prog[i % len(base_prog):]
            cm_path = os.path.join(tmpdir, f"fuzz_{i}.cm")
            with open(cm_path, "w") as f:
                f.write(mut)
            res = subprocess.run([CMINORCC, "--check", cm_path], capture_output=True, text=True, timeout=5)
            assert res.returncode in (0, 1)

    print(f"Summary: {passed} passed, {failed} failed (+ 100 mutation inputs verified without crash/timeout).")
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(run_all())