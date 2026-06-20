#!/usr/bin/env python3
"""
Ouro — a minimal scripting language with a Von Neumann memory model.

Architecture:
  - Unified memory array: source code characters (ASCII) occupy memory[0..N-1],
    program variables are auto-allocated from memory[N] onward.
  - mem[i] provides direct read/write access to the entire memory array.
  - __code_len__ is a built-in constant equal to N (source code length).

Language features:
  - let x = expr          Variable declaration (auto-allocated in memory)
  - x = expr              Assignment
  - while cond { ... }    Loop
  - if cond { ... }       Conditional
  - print(expr)           Output integer or string, appends newline
  - putchar(expr)         Output single ASCII character, no newline
  - repr(s)               Double-quote-style escaped string representation
  - len(s)                String length (to sentinel 0)
  - s[i]                  String/mem indexing (returns ASCII int)
  - mem[i]                Direct memory access (read/write)
  - __code_len__          Built-in constant: source code character count
  - Arithmetic: + - * / %
  - Comparison: < > == != <= >=
  - String concatenation: +
"""

import sys
import io

# ===================================================================
# Lexer
# ===================================================================

# Token types
TK_NUM    = "NUM"
TK_STR    = "STR"
TK_IDENT  = "IDENT"
TK_OP     = "OP"       # + - * / % < > == != <= >=
TK_ASSIGN = "ASSIGN"   # =
TK_LBRACE = "LBRACE"   # {
TK_RBRACE = "RBRACE"   # }
TK_LBRACK = "LBRACK"   # [
TK_RBRACK = "RBRACK"   # ]
TK_LPAREN = "LPAREN"   # (
TK_RPAREN = "RPAREN"   # )
TK_NL     = "NL"       # newline (statement separator)
TK_EOF    = "EOF"

KEYWORDS = {"let", "while", "if", "print", "putchar", "repr", "len", "mem"}


class Token:
    __slots__ = ("ty", "val", "line")

    def __init__(self, ty, val, line):
        self.ty = ty
        self.val = val
        self.line = line

    def __repr__(self):
        return f"Token({self.ty}, {self.val!r}, L{self.line})"


def lex(source: str) -> list:
    """Tokenize Ouro source code."""
    tokens = []
    i = 0
    n = len(source)
    line = 1

    while i < n:
        ch = source[i]

        # Skip spaces and tabs (not newlines)
        if ch in " \t\r":
            i += 1
            continue

        # Comments
        if ch == "#":
            while i < n and source[i] != "\n":
                i += 1
            continue

        # Newline — statement separator
        if ch == "\n":
            # Collapse consecutive newlines / avoid leading NL
            if tokens and tokens[-1].ty != TK_NL:
                tokens.append(Token(TK_NL, "\\n", line))
            line += 1
            i += 1
            continue

        # Numbers
        if ch.isdigit() or (ch == "-" and i + 1 < n and source[i + 1].isdigit()
                            and (not tokens or tokens[-1].ty in (TK_NL, TK_LBRACE, TK_LPAREN, TK_OP, TK_ASSIGN, TK_LBRACK))):
            j = i
            if ch == "-":
                j += 1
            while j < n and source[j].isdigit():
                j += 1
            tokens.append(Token(TK_NUM, int(source[i:j]), line))
            i = j
            continue

        # Strings
        if ch == '"':
            j = i + 1
            chars = []
            while j < n and source[j] != '"':
                if source[j] == "\\":
                    j += 1
                    if j >= n:
                        raise SyntaxError(f"Line {line}: unterminated string escape")
                    esc = source[j]
                    if esc == "n":
                        chars.append("\n")
                    elif esc == "t":
                        chars.append("\t")
                    elif esc == "\\":
                        chars.append("\\")
                    elif esc == '"':
                        chars.append('"')
                    else:
                        raise SyntaxError(f"Line {line}: unknown escape \\{esc}")
                else:
                    chars.append(source[j])
                j += 1
            if j >= n:
                raise SyntaxError(f"Line {line}: unterminated string")
            tokens.append(Token(TK_STR, "".join(chars), line))
            i = j + 1
            continue

        # Two-character operators
        if i + 1 < n and source[i:i + 2] in ("==", "!=", "<=", ">="):
            tokens.append(Token(TK_OP, source[i:i + 2], line))
            i += 2
            continue

        # Single-character tokens
        if ch in "+-*/%":
            tokens.append(Token(TK_OP, ch, line))
            i += 1
            continue
        if ch in "<>":
            tokens.append(Token(TK_OP, ch, line))
            i += 1
            continue
        if ch == "=":
            tokens.append(Token(TK_ASSIGN, "=", line))
            i += 1
            continue
        if ch == "{":
            tokens.append(Token(TK_LBRACE, "{", line))
            i += 1
            continue
        if ch == "}":
            tokens.append(Token(TK_RBRACE, "}", line))
            i += 1
            continue
        if ch == "[":
            tokens.append(Token(TK_LBRACK, "[", line))
            i += 1
            continue
        if ch == "]":
            tokens.append(Token(TK_RBRACK, "]", line))
            i += 1
            continue
        if ch == "(":
            tokens.append(Token(TK_LPAREN, "(", line))
            i += 1
            continue
        if ch == ")":
            tokens.append(Token(TK_RPAREN, ")", line))
            i += 1
            continue

        # Identifiers and keywords
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            tokens.append(Token(TK_IDENT, word, line))
            i = j
            continue

        raise SyntaxError(f"Line {line}: unexpected character {ch!r}")

    # Ensure trailing NL is stripped
    while tokens and tokens[-1].ty == TK_NL:
        tokens.pop()
    tokens.append(Token(TK_EOF, None, line))
    return tokens


# ===================================================================
# AST Nodes
# ===================================================================

class Num:
    __slots__ = ("val",)
    def __init__(self, val): self.val = val

class Str:
    __slots__ = ("val",)
    def __init__(self, val): self.val = val

class Var:
    __slots__ = ("name",)
    def __init__(self, name): self.name = name

class CodeLen:
    pass

class BinOp:
    __slots__ = ("op", "left", "right")
    def __init__(self, op, left, right): self.op = op; self.left = left; self.right = right

class Index:
    """obj[index] — obj is a Var (variable name or 'mem')."""
    __slots__ = ("obj", "index")
    def __init__(self, obj, index): self.obj = obj; self.index = index

class CallExpr:
    """repr(expr), len(expr)."""
    __slots__ = ("func", "arg")
    def __init__(self, func, arg): self.func = func; self.arg = arg

class LetStmt:
    __slots__ = ("name", "expr")
    def __init__(self, name, expr): self.name = name; self.expr = expr

class AssignStmt:
    __slots__ = ("name", "expr")
    def __init__(self, name, expr): self.name = name; self.expr = expr

class IndexAssignStmt:
    """mem[i] = expr  or  s[i] = expr."""
    __slots__ = ("obj", "index", "expr")
    def __init__(self, obj, index, expr): self.obj = obj; self.index = index; self.expr = expr

class WhileStmt:
    __slots__ = ("cond", "body")
    def __init__(self, cond, body): self.cond = cond; self.body = body

class IfStmt:
    __slots__ = ("cond", "body")
    def __init__(self, cond, body): self.cond = cond; self.body = body

class PrintStmt:
    __slots__ = ("expr",)
    def __init__(self, expr): self.expr = expr

class PutcharStmt:
    __slots__ = ("expr",)
    def __init__(self, expr): self.expr = expr

class Program:
    __slots__ = ("stmts",)
    def __init__(self, stmts): self.stmts = stmts


# ===================================================================
# Parser (recursive descent)
# ===================================================================

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos]

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def expect(self, ty, val=None):
        tok = self.advance()
        if tok.ty != ty or (val is not None and tok.val != val):
            raise SyntaxError(
                f"Line {tok.line}: expected {ty}"
                + (f" {val!r}" if val else "")
                + f", got {tok.ty} {tok.val!r}"
            )
        return tok

    def skip_nl(self):
        while self.peek().ty == TK_NL:
            self.advance()

    def parse(self) -> Program:
        self.skip_nl()
        stmts = []
        while self.peek().ty != TK_EOF:
            stmts.append(self.parse_stmt())
            # Expect newline or EOF after statement
            if self.peek().ty == TK_NL:
                self.skip_nl()
            elif self.peek().ty == TK_RBRACE:
                pass  # closing brace handled by caller
            elif self.peek().ty != TK_EOF:
                raise SyntaxError(
                    f"Line {self.peek().line}: expected newline or EOF, "
                    f"got {self.peek().ty} {self.peek().val!r}"
                )
        return Program(stmts)

    def parse_block(self) -> list:
        """Parse { stmt; stmt; ... }"""
        self.expect(TK_LBRACE)
        self.skip_nl()
        stmts = []
        while self.peek().ty != TK_RBRACE:
            stmts.append(self.parse_stmt())
            if self.peek().ty == TK_NL:
                self.skip_nl()
            elif self.peek().ty == TK_RBRACE:
                break
            else:
                raise SyntaxError(
                    f"Line {self.peek().line}: expected newline or '}}', "
                    f"got {self.peek().ty} {self.peek().val!r}"
                )
        self.expect(TK_RBRACE)
        return stmts

    def parse_stmt(self):
        tok = self.peek()

        # let x = expr
        if tok.ty == TK_IDENT and tok.val == "let":
            self.advance()
            name_tok = self.expect(TK_IDENT)
            self.expect(TK_ASSIGN)
            expr = self.parse_expr()
            return LetStmt(name_tok.val, expr)

        # while cond { ... }
        if tok.ty == TK_IDENT and tok.val == "while":
            self.advance()
            cond = self.parse_expr()
            body = self.parse_block()
            return WhileStmt(cond, body)

        # if cond { ... }
        if tok.ty == TK_IDENT and tok.val == "if":
            self.advance()
            cond = self.parse_expr()
            body = self.parse_block()
            return IfStmt(cond, body)

        # print(expr)
        if tok.ty == TK_IDENT and tok.val == "print":
            self.advance()
            self.expect(TK_LPAREN)
            expr = self.parse_expr()
            self.expect(TK_RPAREN)
            return PrintStmt(expr)

        # putchar(expr)
        if tok.ty == TK_IDENT and tok.val == "putchar":
            self.advance()
            self.expect(TK_LPAREN)
            expr = self.parse_expr()
            self.expect(TK_RPAREN)
            return PutcharStmt(expr)

        # Assignment: x = expr  or  mem[i] = expr  or  x[i] = expr
        if tok.ty == TK_IDENT:
            name = tok.val
            # Look ahead for = or [
            if self.pos + 1 < len(self.tokens):
                next_tok = self.tokens[self.pos + 1]
                # x = expr
                if next_tok.ty == TK_ASSIGN:
                    self.advance()  # consume name
                    self.advance()  # consume =
                    expr = self.parse_expr()
                    return AssignStmt(name, expr)
                # x[i] = expr  or  mem[i] = expr
                if next_tok.ty == TK_LBRACK:
                    self.advance()  # consume name
                    self.advance()  # consume [
                    idx = self.parse_expr()
                    self.expect(TK_RBRACK)
                    self.expect(TK_ASSIGN)
                    expr = self.parse_expr()
                    return IndexAssignStmt(name, idx, expr)

        raise SyntaxError(
            f"Line {tok.line}: unexpected {tok.ty} {tok.val!r}"
        )

    # ---- Expression parsing (precedence climbing) ----

    def parse_expr(self):
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_additive()
        while self.peek().ty == TK_OP and self.peek().val in ("<", ">", "==", "!=", "<=", ">="):
            op = self.advance().val
            right = self.parse_additive()
            left = BinOp(op, left, right)
        return left

    def parse_additive(self):
        left = self.parse_multiplicative()
        while self.peek().ty == TK_OP and self.peek().val in ("+", "-"):
            op = self.advance().val
            right = self.parse_multiplicative()
            left = BinOp(op, left, right)
        return left

    def parse_multiplicative(self):
        left = self.parse_unary()
        while self.peek().ty == TK_OP and self.peek().val in ("*", "/", "%"):
            op = self.advance().val
            right = self.parse_unary()
            left = BinOp(op, left, right)
        return left

    def parse_unary(self):
        return self.parse_postfix()

    def parse_postfix(self):
        """Handle x[i], mem[i] indexing as postfix."""
        node = self.parse_primary()
        while self.peek().ty == TK_LBRACK:
            self.advance()  # consume [
            idx = self.parse_expr()
            self.expect(TK_RBRACK)
            # node must be a Var for indexing
            if isinstance(node, Var):
                node = Index(node.name, idx)
            else:
                raise SyntaxError(f"Cannot index non-variable")
        return node

    def parse_primary(self):
        tok = self.peek()

        # Number literal
        if tok.ty == TK_NUM:
            self.advance()
            return Num(tok.val)

        # String literal
        if tok.ty == TK_STR:
            self.advance()
            return Str(tok.val)

        # Parenthesized expression
        if tok.ty == TK_LPAREN:
            self.advance()
            expr = self.parse_expr()
            self.expect(TK_RPAREN)
            return expr

        # Built-in functions: repr(expr), len(expr)
        if tok.ty == TK_IDENT and tok.val in ("repr", "len"):
            func = tok.val
            self.advance()
            self.expect(TK_LPAREN)
            arg = self.parse_expr()
            self.expect(TK_RPAREN)
            return CallExpr(func, arg)

        # __code_len__
        if tok.ty == TK_IDENT and tok.val == "__code_len__":
            self.advance()
            return CodeLen()

        # mem — will be followed by [i] in parse_postfix
        if tok.ty == TK_IDENT and tok.val == "mem":
            self.advance()
            return Var("mem")

        # Variable reference
        if tok.ty == TK_IDENT and tok.val not in KEYWORDS:
            self.advance()
            return Var(tok.val)

        raise SyntaxError(
            f"Line {tok.line}: unexpected {tok.ty} {tok.val!r} in expression"
        )


# ===================================================================
# Interpreter
# ===================================================================

# Internal value types
VAL_INT = 0
VAL_STR = 1  # stored as memory address (pointer to first char, sentinel 0)


class OuroInterp:
    """Tree-walking interpreter with unified Von Neumann memory."""

    def __init__(self, source: str, output_stream=None):
        self.source = source
        self.code_len = len(source)
        self.output = output_stream or sys.stdout

        # Unified memory: source chars in [0..code_len-1], vars from code_len onward
        self.memory = [ord(c) for c in source]
        self.next_addr = self.code_len  # next free address for variable allocation

        # Variable table: name -> (addr, type)
        # type: VAL_INT or VAL_STR
        self.vars: dict[str, tuple[int, int]] = {}

    def alloc(self, count: int = 1) -> int:
        """Allocate `count` consecutive memory slots, return start address."""
        addr = self.next_addr
        self.next_addr += count
        # Extend memory if needed
        while len(self.memory) < self.next_addr:
            self.memory.append(0)
        return addr

    def read_string(self, addr: int) -> str:
        """Read a null-terminated string from memory starting at addr."""
        chars = []
        while addr < len(self.memory) and self.memory[addr] != 0:
            chars.append(chr(self.memory[addr]))
            addr += 1
        return "".join(chars)

    def write_string(self, addr: int, s: str):
        """Write a string to memory at addr, with null terminator."""
        for i, c in enumerate(s):
            idx = addr + i
            while idx >= len(self.memory):
                self.memory.append(0)
            self.memory[idx] = ord(c)
        # Null terminator
        idx = addr + len(s)
        while idx >= len(self.memory):
            self.memory.append(0)
        self.memory[idx] = 0

    def string_len(self, addr: int) -> int:
        """Compute length of null-terminated string at addr."""
        length = 0
        while addr + length < len(self.memory) and self.memory[addr + length] != 0:
            length += 1
        return length

    def ouro_repr(self, s: str) -> str:
        """Double-quote-style repr: inverse of string literal parsing."""
        out = ['"']
        for c in s:
            if c == '"':
                out.append('\\"')
            elif c == '\\':
                out.append('\\\\')
            elif c == '\n':
                out.append('\\n')
            elif c == '\t':
                out.append('\\t')
            else:
                out.append(c)
        out.append('"')
        return "".join(out)

    # ---- Evaluation ----

    def eval_expr(self, node):
        """Evaluate an expression node. Returns (value, type)."""

        if isinstance(node, Num):
            return (node.val, VAL_INT)

        if isinstance(node, Str):
            # Allocate string in memory
            addr = self.alloc(len(node.val) + 1)
            self.write_string(addr, node.val)
            return (addr, VAL_STR)

        if isinstance(node, CodeLen):
            return (self.code_len, VAL_INT)

        if isinstance(node, Var):
            name = node.name
            if name == "mem":
                # 'mem' alone is not a value; it's used with indexing
                raise RuntimeError("'mem' must be used with indexing: mem[i]")
            if name not in self.vars:
                raise RuntimeError(f"Undefined variable: {name}")
            addr, ty = self.vars[name]
            if ty == VAL_INT:
                return (self.memory[addr], VAL_INT)
            else:  # VAL_STR
                return (self.memory[addr], VAL_STR)  # return the pointer

        if isinstance(node, Index):
            idx_val, _ = self.eval_expr(node.index)
            if node.obj == "mem":
                # mem[i] — direct memory access, returns int
                if idx_val < 0 or idx_val >= len(self.memory):
                    # Auto-extend
                    while len(self.memory) <= idx_val:
                        self.memory.append(0)
                return (self.memory[idx_val], VAL_INT)
            else:
                # s[i] — string indexing, returns ASCII int
                if node.obj not in self.vars:
                    raise RuntimeError(f"Undefined variable: {node.obj}")
                base_addr, ty = self.vars[node.obj]
                if ty == VAL_STR:
                    ptr = self.memory[base_addr]  # pointer to string data
                    return (self.memory[ptr + idx_val], VAL_INT)
                else:
                    raise RuntimeError(f"Cannot index integer variable: {node.obj}")

        if isinstance(node, BinOp):
            lv, lt = self.eval_expr(node.left)
            rv, rt = self.eval_expr(node.right)

            # String concatenation
            if lt == VAL_STR and rt == VAL_STR and node.op == "+":
                ls = self.read_string(lv)
                rs = self.read_string(rv)
                result = ls + rs
                addr = self.alloc(len(result) + 1)
                self.write_string(addr, result)
                return (addr, VAL_STR)

            # Integer arithmetic and comparison
            if node.op == "+":  return (lv + rv, VAL_INT)
            if node.op == "-":  return (lv - rv, VAL_INT)
            if node.op == "*":  return (lv * rv, VAL_INT)
            if node.op == "/":  return (lv // rv if rv != 0 else 0, VAL_INT)
            if node.op == "%":  return (lv % rv if rv != 0 else 0, VAL_INT)
            if node.op == "<":  return (1 if lv < rv else 0, VAL_INT)
            if node.op == ">":  return (1 if lv > rv else 0, VAL_INT)
            if node.op == "==": return (1 if lv == rv else 0, VAL_INT)
            if node.op == "!=": return (1 if lv != rv else 0, VAL_INT)
            if node.op == "<=": return (1 if lv <= rv else 0, VAL_INT)
            if node.op == ">=": return (1 if lv >= rv else 0, VAL_INT)
            raise RuntimeError(f"Unknown operator: {node.op}")

        if isinstance(node, CallExpr):
            if node.func == "repr":
                val, ty = self.eval_expr(node.arg)
                if ty != VAL_STR:
                    raise RuntimeError("repr() requires a string argument")
                s = self.read_string(val)
                result = self.ouro_repr(s)
                addr = self.alloc(len(result) + 1)
                self.write_string(addr, result)
                return (addr, VAL_STR)

            if node.func == "len":
                val, ty = self.eval_expr(node.arg)
                if ty != VAL_STR:
                    raise RuntimeError("len() requires a string argument")
                return (self.string_len(val), VAL_INT)

            raise RuntimeError(f"Unknown function: {node.func}")

        raise RuntimeError(f"Unknown AST node: {type(node).__name__}")

    # ---- Statement execution ----

    def exec_stmt(self, stmt):
        if isinstance(stmt, LetStmt):
            val, ty = self.eval_expr(stmt.expr)
            addr = self.alloc(1)
            self.memory[addr] = val
            self.vars[stmt.name] = (addr, ty)

        elif isinstance(stmt, AssignStmt):
            val, ty = self.eval_expr(stmt.expr)
            if stmt.name not in self.vars:
                raise RuntimeError(f"Undefined variable: {stmt.name}")
            addr, old_ty = self.vars[stmt.name]
            self.memory[addr] = val
            self.vars[stmt.name] = (addr, ty)

        elif isinstance(stmt, IndexAssignStmt):
            val, _ = self.eval_expr(stmt.expr)
            idx_val, _ = self.eval_expr(stmt.index)
            if stmt.obj == "mem":
                while idx_val >= len(self.memory):
                    self.memory.append(0)
                self.memory[idx_val] = val
            else:
                if stmt.obj not in self.vars:
                    raise RuntimeError(f"Undefined variable: {stmt.obj}")
                base_addr, ty = self.vars[stmt.obj]
                if ty == VAL_STR:
                    ptr = self.memory[base_addr]
                    self.memory[ptr + idx_val] = val
                else:
                    raise RuntimeError(f"Cannot index integer variable: {stmt.obj}")

        elif isinstance(stmt, WhileStmt):
            while True:
                cond_val, _ = self.eval_expr(stmt.cond)
                if not cond_val:
                    break
                for s in stmt.body:
                    self.exec_stmt(s)

        elif isinstance(stmt, IfStmt):
            cond_val, _ = self.eval_expr(stmt.cond)
            if cond_val:
                for s in stmt.body:
                    self.exec_stmt(s)

        elif isinstance(stmt, PrintStmt):
            val, ty = self.eval_expr(stmt.expr)
            if ty == VAL_STR:
                s = self.read_string(val)
                self.output.write(s)
            else:
                self.output.write(str(val))
            self.output.write("\n")

        elif isinstance(stmt, PutcharStmt):
            val, _ = self.eval_expr(stmt.expr)
            self.output.write(chr(val))

        else:
            raise RuntimeError(f"Unknown statement: {type(stmt).__name__}")

    def run(self, program: Program):
        for stmt in program.stmts:
            self.exec_stmt(stmt)


# ===================================================================
# Main
# ===================================================================

def main():
    import argparse

    ap = argparse.ArgumentParser(
        prog="ouro",
        description="Ouro language interpreter — a minimal scripting language "
                    "with Von Neumann memory model.",
    )
    ap.add_argument("file", help="Ouro source file (.ouro)")
    ap.add_argument(
        "--verify", action="store_true",
        help="Quine verification mode: check that output == source code",
    )
    args = ap.parse_args()

    # Read source
    with open(args.file, "r") as f:
        source = f.read()

    # Lex
    tokens = lex(source)

    # Parse
    parser = Parser(tokens)
    program = parser.parse()

    if args.verify:
        # Capture output
        buf = io.StringIO()
        interp = OuroInterp(source, output_stream=buf)
        interp.run(program)
        output = buf.getvalue()

        if output == source:
            print("Quine verification: PASS", file=sys.stderr)
            sys.stdout.write(output)
            sys.exit(0)
        else:
            print("Quine verification: FAIL", file=sys.stderr)
            # Show diff info
            print(f"  Source length: {len(source)}", file=sys.stderr)
            print(f"  Output length: {len(output)}", file=sys.stderr)
            # Find first difference
            for i in range(min(len(source), len(output))):
                if source[i] != output[i]:
                    print(f"  First diff at position {i}: "
                          f"source={source[i]!r} output={output[i]!r}",
                          file=sys.stderr)
                    break
            else:
                if len(source) != len(output):
                    print(f"  Strings match up to position {min(len(source), len(output))}, "
                          f"then {'source' if len(source) > len(output) else 'output'} "
                          f"has extra characters", file=sys.stderr)
            sys.stdout.write(output)
            sys.exit(1)
    else:
        interp = OuroInterp(source)
        interp.run(program)


if __name__ == "__main__":
    main()
