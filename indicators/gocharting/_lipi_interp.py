#!/usr/bin/env python3
# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Minimal Lipi v2 subset interpreter used ONLY to execute the math core of the
GoCharting .lipi file for parity verification (no chart runtime available)."""
from __future__ import annotations
import math, re

class NAType:
    def __repr__(self): return "na"
    def __bool__(self): return False
NA = NAType()

def is_na(x): return isinstance(x, NAType)

class LipiArray(list):
    pass

class BreakSignal(Exception): pass
class ContinueSignal(Exception): pass
class ReturnSignal(Exception):
    def __init__(self, v): self.v = v

# ───────────────────────── tokenizer ─────────────────────────
TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<num>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
  | (?P<hex>\#[0-9A-Fa-f]{6,8})
  | (?P<str>"(?:\\.|[^"\\])*")
  | (?P<name>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)
  | (?P<op>:=|\+=|-=|\*=|/=|==|!=|<=|>=|[-+*/%<>=?:.,()\[\]])
""", re.X)

def tokenize(s):
    toks, i = [], 0
    while i < len(s):
        m = TOKEN_RE.match(s, i)
        if not m:
            raise SyntaxError(f"bad char {s[i]!r} in {s!r}")
        i = m.end()
        k = m.lastgroup
        if k == "ws":
            continue
        toks.append((k, m.group()))
    return toks

def strip_comment(line):
    out, q = [], False
    i = 0
    while i < len(line):
        c = line[i]
        if c == '"':
            q = not q
        if not q and line.startswith("//", i):
            break
        out.append(c)
        i += 1
    return "".join(out).rstrip()

# ───────────────────────── expression parser ─────────────────────────
class P:
    def __init__(self, toks):
        self.t, self.i = toks, 0
    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)
    def take(self, val=None):
        k, v = self.peek()
        if val is not None and v != val:
            raise SyntaxError(f"expected {val} got {v} in {self.t}")
        self.i += 1
        return v
    def parse(self):
        e = self.ternary()
        if self.i != len(self.t):
            raise SyntaxError(f"trailing tokens {self.t[self.i:]} in {self.t}")
        return e
    def ternary(self):
        c = self.or_()
        if self.peek()[1] == "?":
            self.take()
            a = self.ternary()
            self.take(":")
            b = self.ternary()
            return ("?:", c, a, b)
        return c
    def or_(self):
        a = self.and_()
        while self.peek()[1] == "or":
            self.take(); a = ("or", a, self.and_())
        return a
    def and_(self):
        a = self.not_()
        while self.peek()[1] == "and":
            self.take(); a = ("and", a, self.not_())
        return a
    def not_(self):
        if self.peek()[1] == "not":
            self.take(); return ("not", self.not_())
        return self.cmp()
    def cmp(self):
        a = self.add()
        while self.peek()[1] in ("==", "!=", "<", ">", "<=", ">="):
            op = self.take(); a = (op, a, self.add())
        return a
    def add(self):
        a = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.take(); a = (op, a, self.mul())
        return a
    def mul(self):
        a = self.unary()
        while self.peek()[1] in ("*", "/", "%"):
            op = self.take(); a = (op, a, self.unary())
        return a
    def unary(self):
        if self.peek()[1] == "-":
            self.take(); return ("neg", self.unary())
        if self.peek()[1] == "+":
            self.take(); return self.unary()
        return self.postfix()
    def postfix(self):
        a = self.atom()
        while self.peek()[1] == "[":
            self.take(); idx = self.ternary(); self.take("]")
            a = ("hist", a, idx)
        return a
    def atom(self):
        k, v = self.peek()
        if v == "(":
            self.take(); e = self.ternary(); self.take(")"); return e
        if v == "[":
            self.take(); items = []
            if self.peek()[1] != "]":
                items.append(self.ternary())
                while self.peek()[1] == ",":
                    self.take(); items.append(self.ternary())
            self.take("]")
            return ("tuple", items)
        if k == "num":
            self.take()
            return ("lit", float(v) if re.search(r"[.eE]", v) else int(v))
        if k == "str":
            self.take(); return ("lit", v[1:-1])
        if k == "hex":
            self.take(); return ("lit", v)
        if k == "name":
            self.take()
            if self.peek()[1] == "(":
                self.take()
                args, kwargs = [], {}
                if self.peek()[1] != ")":
                    while True:
                        # named argument?
                        if self.peek()[0] == "name" and self.i + 1 < len(self.t) and self.t[self.i + 1][1] == "=":
                            nm = self.take(); self.take("=")
                            kwargs[nm] = self.ternary()
                        else:
                            args.append(self.ternary())
                        if self.peek()[1] == ",":
                            self.take(); continue
                        break
                self.take(")")
                return ("call", v, args, kwargs)
            return ("var", v)
        raise SyntaxError(f"unexpected {v} in {self.t}")

def parse_expr(s):
    return P(tokenize(s)).parse()

# ───────────────────────── statements ─────────────────────────
DECL_RE = re.compile(r"^(static\s+)?(?:(array<\w+>|int|float|bool|string|color|table|line)\s+)?([A-Za-z_]\w*)\s*=(?!=)\s*(.*)$")
TUPLE_DECL_RE = re.compile(r"^\[([^\]]+)\]\s*(:?=)\s*(.*)$")
ASSIGN_RE = re.compile(r"^([A-Za-z_]\w*)\s*(:=|\+=|-=|\*=)\s*(.*)$")

def parse_block(lines, i, top=False):
    """Parse statements from lines[i:] until a line that is '}' (not consumed)."""
    stmts = []
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        if s == "" or s.startswith("//"):
            i += 1; continue
        code = strip_comment(s).strip()
        if code == "":
            i += 1; continue
        if code.startswith("}"):
            return stmts, i
        if code.startswith("func "):
            m = re.match(r"^func\s+(\w+)\s*\((.*)\)\s*\{$", code)
            params = []
            for p in [x.strip() for x in m.group(2).split(",") if x.strip()]:
                parts = p.split()
                params.append(parts[-1])
            body, j = parse_block(lines, i + 1)
            assert lines[j].strip() == "}"
            stmts.append(("func", m.group(1), params, body))
            i = j + 1; continue
        if code.startswith("if "):
            branches = []
            cond = code[3:].strip()
            assert cond.endswith("{"), code
            cond = cond[:-1].strip()
            body, j = parse_block(lines, i + 1)
            branches.append((parse_expr(cond), body))
            j += 1  # skip '}' or '} else ...'
            close = strip_comment(lines[j - 1]).strip()
            while True:
                if close == "} else {":
                    body, j2 = parse_block(lines, j)
                    branches.append((None, body))
                    j = j2 + 1
                    close = strip_comment(lines[j - 1]).strip()
                elif close.startswith("} else if "):
                    c = close[len("} else if "):].strip()
                    assert c.endswith("{")
                    body, j2 = parse_block(lines, j)
                    branches.append((parse_expr(c[:-1].strip()), body))
                    j = j2 + 1
                    close = strip_comment(lines[j - 1]).strip()
                else:
                    break
            stmts.append(("if", branches))
            i = j; continue
        if code.startswith("while "):
            cond = code[6:].strip(); assert cond.endswith("{"), code
            body, j = parse_block(lines, i + 1)
            stmts.append(("while", parse_expr(cond[:-1].strip()), body))
            i = j + 1; continue
        if code.startswith("for "):
            m = re.match(r"^for\s+(\w+)\s+in\s+(\w+)\s*\{$", code)
            body, j = parse_block(lines, i + 1)
            stmts.append(("forin", m.group(1), m.group(2), body))
            i = j + 1; continue
        if code.startswith("return"):
            rest = code[6:].strip()
            stmts.append(("return", parse_expr(rest) if rest else None))
            i += 1; continue
        if code == "break":
            stmts.append(("break",)); i += 1; continue
        m = TUPLE_DECL_RE.match(code)
        if m:
            names = [x.strip() for x in m.group(1).split(",")]
            stmts.append(("tuple", names, m.group(2), parse_expr(m.group(3))))
            i += 1; continue
        m = ASSIGN_RE.match(code)
        if m:
            stmts.append(("assign", m.group(1), m.group(2), parse_expr(m.group(3))))
            i += 1; continue
        m = DECL_RE.match(code)
        if m:
            stmts.append(("decl", bool(m.group(1)), m.group(2), m.group(3), parse_expr(m.group(4))))
            i += 1; continue
        stmts.append(("expr", parse_expr(code)))
        i += 1
    return stmts, i

# ───────────────────────── runtime ─────────────────────────
class Env(dict):
    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent
    def has(self, k):
        e = self
        while e is not None:
            if k in e:
                return True
            e = e.parent
        return False
    def get_chain(self, k):
        e = self
        while e is not None:
            if k in e:
                return e[k]
            e = e.parent
        raise KeyError(k)
    def owner(self, k):
        e = self
        while e is not None:
            if k in e:
                return e
            e = e.parent
        return None

class Interp:
    def __init__(self, source):
        lines = source.split("\n")
        self.stmts, _ = parse_block(lines, 0, top=True)
        self.funcs = {}
        self.glob = {}
        self.static_done = set()
        self.series = {}   # name -> list of values per bar (index = bar)
        self.bar = 0
        self.inputs = {}

    # series history support for builtins like close, time
    def set_bar(self, i, **vals):
        self.bar = i
        for k, v in vals.items():
            self.series.setdefault(k, []).append(v)

    def hist(self, name, n):
        arr = self.series.get(name)
        idx = self.bar - n
        if arr is None or idx < 0:
            return NA
        return arr[idx]

    def lookup(self, name, env):
        if isinstance(env, Env) and env.has(name):
            return env.get_chain(name)
        if not isinstance(env, Env) and name in env:
            return env[name]
        if name in self.glob:
            return self.glob[name]
        if name in self.series:
            return self.hist(name, 0)
        if name == "na":
            return NA
        if name in CONSTS:
            return CONSTS[name]
        if "." in name:
            return name
        if name == "bar_index":
            return self.bar
        raise NameError(name)

    def ev(self, e, env):
        t = e[0]
        if t == "lit":
            return e[1]
        if t == "var":
            return self.lookup(e[1], env)
        if t == "hist":
            base = e[1]
            n = self.ev(e[2], env)
            if base[0] == "var":
                nm = base[1]
                if nm in self.series:
                    return self.hist(nm, int(n))
            raise NotImplementedError("history on expression")
        if t == "neg":
            v = self.ev(e[1], env)
            return NA if is_na(v) else -v
        if t == "not":
            v = self.ev(e[1], env)
            return NA if is_na(v) else (not truth(v))
        if t in ("and", "or"):
            a = self.ev(e[1], env); b = self.ev(e[2], env)  # no short-circuit
            if t == "and":
                if (not is_na(a) and not truth(a)) or (not is_na(b) and not truth(b)):
                    return False
                if is_na(a) or is_na(b):
                    return NA
                return True
            if (not is_na(a) and truth(a)) or (not is_na(b) and truth(b)):
                return True
            if is_na(a) or is_na(b):
                return NA
            return False
        if t == "?:":
            c = self.ev(e[1], env)
            return self.ev(e[2], env) if (not is_na(c) and truth(c)) else self.ev(e[3], env)
        if t == "tuple":
            return tuple(self.ev(x, env) for x in e[1])
        if t in ("+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">="):
            a = self.ev(e[1], env); b = self.ev(e[2], env)
            if t == "+":
                if isinstance(a, str) or isinstance(b, str):
                    return ("NA" if is_na(a) else str(a)) + ("NA" if is_na(b) else str(b)) if not (is_na(a) and is_na(b)) else NA
            if is_na(a) or is_na(b):
                return NA if t not in ("==", "!=") else (t == "!=" and (is_na(a) != is_na(b)))
            if t == "+": return a + b
            if t == "-": return a - b
            if t == "*": return a * b
            if t == "/": return NA if b == 0 else a / b
            if t == "%": return a % b
            if t == "==": return a == b
            if t == "!=": return a != b
            if t == "<": return a < b
            if t == ">": return a > b
            if t == "<=": return a <= b
            if t == ">=": return a >= b
        if t == "call":
            return self.call(e[1], e[2], e[3], env)
        raise NotImplementedError(e)

    def call(self, name, args, kwargs, env):
        a = [self.ev(x, env) for x in args]
        kw = {k: self.ev(v, env) for k, v in kwargs.items()}
        if name in self.funcs:
            params, body = self.funcs[name]
            local = {}
            for p, v in zip(params, a):
                local[p] = v
            for k, v in kw.items():
                local[k] = v
            sc = Env(None); sc.update(local)
            try:
                self.exec_block(body, sc)
            except ReturnSignal as r:
                return r.v
            return None
        return builtin(self, name, a, kw)

    def exec_block(self, stmts, env):
        for st in stmts:
            self.exec(st, env)

    def assign_target(self, name, env):
        if isinstance(env, Env):
            o = env.owner(name)
            if o is not None:
                return o
        elif name in env:
            return env
        return self.glob

    def exec(self, st, env):
        k = st[0]
        if k == "func":
            self.funcs[st[1]] = (st[2], st[3]); return
        if k == "decl":
            _, static, typ, name, expr = st
            if static:
                key = (id(env) if env is not self.glob else 0, name, id(st))
                if name in self.glob and ("static", name) in self.static_done:
                    return
                self.glob[name] = self.ev(expr, env)
                self.static_done.add(("static", name))
                return
            val = self.ev(expr, env)
            env[name] = val
            return
        if k == "assign":
            _, name, op, expr = st
            tgt = self.assign_target(name, env)
            v = self.ev(expr, env)
            if op == ":=":
                tgt[name] = v
            elif op == "+=":
                tgt[name] = tgt[name] + v
            elif op == "-=":
                tgt[name] = tgt[name] - v
            elif op == "*=":
                tgt[name] = tgt[name] * v
            return
        if k == "tuple":
            _, names, op, expr = st
            vals = self.ev(expr, env)
            for n, v in zip(names, vals):
                if op == "=":
                    env[n] = v
                else:
                    self.assign_target(n, env)[n] = v
            return
        if k == "if":
            for cond, body in st[1]:
                if cond is None:
                    self.exec_block(body, Env(env)); return
                c = self.ev(cond, env)
                if not is_na(c) and truth(c):
                    self.exec_block(body, Env(env)); return
            return
        if k == "while":
            guard = 0
            while True:
                c = self.ev(st[1], env)
                if is_na(c) or not truth(c):
                    break
                try:
                    self.exec_block(st[2], Env(env))
                except BreakSignal:
                    break
                except ContinueSignal:
                    pass
                guard += 1
                if guard > 5_000_000:
                    raise RuntimeError("infinite loop")
            return
        if k == "forin":
            arr = self.lookup(st[2], env)
            for v in list(arr):
                try:
                    sc = Env(env); sc[st[1]] = v
                    self.exec_block(st[3], sc)
                except BreakSignal:
                    break
            return
        if k == "return":
            raise ReturnSignal(self.ev(st[1], env) if st[1] is not None else None)
        if k == "break":
            raise BreakSignal()
        if k == "expr":
            self.ev(st[1], env); return
        raise NotImplementedError(st)

    def run_bar(self):
        self.exec_block(self.stmts, Env(None))

def truth(v):
    if is_na(v): return False
    if isinstance(v, bool): return v
    return v != 0

CONSTS = {"true": True, "false": False}

def _num(x):
    return x

BUILTINS_LOG = []

def builtin(ip, name, a, kw):
    # inputs
    if name.startswith("input"):
        return a[0]
    if name == "indicator":
        return None
    if name in ("na",):
        return is_na(a[0])
    if name == "nz":
        return (a[1] if len(a) > 1 else 0) if is_na(a[0]) else a[0]
    if name == "int":
        return NA if is_na(a[0]) else int(a[0])
    if name == "float":
        return NA if is_na(a[0]) else float(a[0])
    if name == "bool":
        return False if is_na(a[0]) else bool(a[0])
    if name.startswith("math."):
        f = name[5:]
        if any(is_na(x) for x in a):
            return NA
        if f == "floor": return math.floor(a[0])
        if f == "log": return math.log(a[0])
        if f == "exp": return math.exp(a[0])
        if f == "sqrt": return math.sqrt(a[0])
        if f == "abs": return abs(a[0])
        if f == "max": return max(a)
        if f == "min": return min(a)
        if f == "pow": return math.pow(a[0], a[1])
        if f == "round": return round(a[0])
    if name.startswith("array."):
        f = name[6:]
        if f in ("new_float", "new_int", "new_bool", "new_line", "new"):
            size = a[0] if a else 0
            init = a[1] if len(a) > 1 else (False if f == "new_bool" else NA)
            return LipiArray([init] * int(size))
        if f == "from":
            return LipiArray(a)
        arr = a[0]
        if f == "length": return len(arr)
        if f == "get":
            i = a[1]
            if is_na(i) or i < 0 or i >= len(arr):
                raise IndexError(f"array.get out of range {i} len {len(arr)}")
            return arr[int(i)]
        if f == "set":
            i = a[1]
            if i < 0 or i >= len(arr):
                raise IndexError(f"array.set out of range {i}")
            arr[int(i)] = a[2]; return None
        if f == "push":
            arr.append(a[1]); return None
        if f == "clear":
            del arr[:]; return None
        if f == "copy":
            return LipiArray(arr)
        vals = [x for x in arr if not is_na(x)]
        if f in ("median", "avg", "stdev", "percentile_linear_interpolation") and not vals:
            return NA
        if f == "median":
            s = sorted(vals); n = len(s); mid = n // 2
            return s[mid] if n % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])
        if f == "avg":
            return sum(vals) / len(vals)
        if f == "stdev":
            biased = kw.get("biased", True)
            mu = sum(vals) / len(vals)
            d = len(vals) if biased else len(vals) - 1
            return math.sqrt(sum((v - mu) ** 2 for v in vals) / d)
        if f == "percentile_linear_interpolation":
            s = sorted(vals); n = len(s)
            if n == 1: return s[0]
            pos = (a[1] / 100.0) * (n - 1)
            lo = int(math.floor(pos)); hi = min(lo + 1, n - 1)
            fr = pos - lo
            return s[lo] * (1.0 - fr) + s[hi] * fr
    # drawing / plotting stubs
    if name in ("plot", "fill", "alertcondition", "line.delete", "table.cell"):
        return None
    if name == "line.new":
        return object()
    if name == "table.new":
        return object()
    if name == "color.new":
        return a[0]
    if name.startswith("str.tostring"):
        return str(a[0])
    if name in ("year", "month", "dayofmonth"):
        import datetime as _dt
        t = a[0]
        d = _dt.datetime.fromtimestamp(t / 1000.0, _dt.timezone.utc)
        return {"year": d.year, "month": d.month, "dayofmonth": d.day}[name]
    if name in ("ta.crossunder", "ta.crossover"):
        return False
    if name == "interval.change":
        return False
    if name == "timestamp":
        return 0
    raise NotImplementedError(f"builtin {name} {a} {kw}")
