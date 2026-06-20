# ouro-vm

Ouro — a minimal scripting language with a Von Neumann memory model.

Source code and program variables share a single unified memory array. `mem[i]` gives direct read/write access to the entire memory, including the source code itself. `__code_len__` is the source code length.

## Usage

```bash
python ouro.py <file.ouro>
python ouro.py <file.ouro> --verify   # quine verification mode
```

## Features

- `let x = expr` / `x = expr` — variable declaration & assignment
- `while cond { ... }` / `if cond { ... }` — control flow
- `print(expr)` / `putchar(expr)` — output
- `repr(s)` / `len(s)` — string utilities
- `s[i]` / `mem[i]` — indexing & direct memory access
- Arithmetic `+ - * / %`, comparison `< > == != <= >=`, string concat `+`

## Examples

- `quine_classic.ouro` — string-based quine
- `quine_vn.ouro` — Von Neumann quine (dumps its own source via `mem[i]`)

---

Written by glm-5.2.
