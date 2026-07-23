# parser.py  –  W++ Syntax Analyser
# Implements the grammar defined in Project Task #2 (Compiler Construction CS-310)
#
# Grammar (summary):
#   program        → top_item*
#   top_item       → func_def | statement
#   func_def       → type IDENT '(' params ')' block
#   params         → ε | param (',' param)*
#   param          → type IDENT
#   block          → '{' statement* '}'
#   statement      → decl_stmt | assign_stmt | if_stmt | while_stmt
#                  | for_stmt | do_while_stmt | return_stmt
#                  | print_stmt | read_stmt | block | ';'
#                  | func_call_stmt | expr_stmt
#   decl_stmt      → type declarator (',' declarator)* ';'
#   declarator     → IDENT ('=' expr)?
#   assign_stmt    → IDENT ('=' expr | '++' | '--') ';'
#   func_call_stmt → IDENT '(' arg_list ')' ';'
#   print_stmt     → 'print' expr ';'
#                  | 'print' '(' expr (',' expr)* ')' ';'
#   read_stmt      → 'read' '(' (STRING ',')? IDENT ')' ';'
#   expr           → assignment_expr
#   ... (full precedence hierarchy below)

import re
from scanner import tokenize


# ──────────────────────────────────────────────────────────────────────────────
# Data classes
# ──────────────────────────────────────────────────────────────────────────────

class ParseError:
    def __init__(self, message, line, col, lexeme=''):
        self.message = message
        self.line    = line
        self.col     = col
        self.lexeme  = lexeme

    def __repr__(self):
        return f"ParseError({self.line}:{self.col}  {self.message!r})"


class Symbol:
    def __init__(self, name, sym_type, line, col):
        self.name = name
        self.type = sym_type
        self.line = line
        self.col  = col
        self.used = False
        self.used_lines = []


# ──────────────────────────────────────────────────────────────────────────────
# Parser
# ──────────────────────────────────────────────────────────────────────────────

class Parser:

    # All W++ type keywords
    TYPE_KEYWORDS = {
        'KEYWORD_INT', 'KEYWORD_FLOAT', 'KEYWORD_DOUBLE',
        'KEYWORD_CHAR', 'KEYWORD_STRING',
    }

    # W++ reserved words (for naming-rule checks)
    RESERVED_WORDS = {
        'int', 'float', 'double', 'char', 'string',
        'if', 'else', 'while', 'for', 'return',
        'print', 'read', 'true', 'false',
    }

    # Tokens that signal the start of a new statement (used for recovery)
    SYNC_TYPES = {
        'SEPARATOR_SEMICOLON', 'SEPARATOR_RBRACE',
        'KEYWORD_INT', 'KEYWORD_FLOAT', 'KEYWORD_DOUBLE', 'KEYWORD_CHAR',
        'KEYWORD_STRING',
        'KEYWORD_IF', 'KEYWORD_WHILE', 'KEYWORD_FOR',
        'KEYWORD_RETURN', 'KEYWORD_PRINT', 'KEYWORD_READ',
    }

    def __init__(self, source_code, source_lines=None):
        tokens, scan_errors = tokenize(source_code)
        self.tokens       = tokens
        self.scan_errors  = scan_errors          # lexical errors from scanner
        self.source_lines = (source_code.split('\n')
                             if source_lines is None else source_lines)
        self.pos          = 0
        self.errors       = []
        self.symbol_table = {}
        self.main_found   = False
        self.main_return_type = None
        self.last_tok     = tokens[-1] if tokens else None

        # Add scanner errors as ParseError objects so they show in report
        for err in self.scan_errors:
            self.errors.append(ParseError(
                err['message'],
                err['line'],
                err['col'],
                err.get('char', '')
            ))

    # ── Token navigation ────────────────────────────────────────────────────

    def current(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def peek(self, offset=1):
        i = self.pos + offset
        return self.tokens[i] if i < len(self.tokens) else None

    def peek_type(self, offset=0):
        tok = self.tokens[self.pos + offset] if self.pos + offset < len(self.tokens) else None
        return tok['type'] if tok else None

    def advance(self):
        if self.pos < len(self.tokens):
            self.last_tok = self.tokens[self.pos]
        self.pos += 1

    def match(self, *token_types):
        tok = self.current()
        if tok and tok['type'] in token_types:
            self.advance()
            return True
        return False

    def get_and_advance(self):
        tok = self.current()
        self.advance()
        return tok

    def _can_start_expression(self):
        tok = self.current()
        if not tok:
            return False
        t = tok['type']
        return (
            t == 'IDENTIFIER' or
            t in ('LITERAL_INTEGER', 'LITERAL_FLOAT', 'LITERAL_CHAR', 'LITERAL_STRING') or
            t in ('KEYWORD_TRUE', 'KEYWORD_FALSE') or
            t == 'SEPARATOR_LPAREN' or
            t in ('OPERATOR_PLUS', 'OPERATOR_MINUS') or
            t in ('OPERATOR_INC', 'OPERATOR_DEC') or
            t in ('OPERATOR_NOT', 'OPERATOR_BITNOT') or   # unsupported unary — caught with specific error
            t in self.TYPE_KEYWORDS
        )

    # ── Error helpers ────────────────────────────────────────────────────────

    def _pos_of(self, tok):
        """Return (line, col) for a token, or use last_tok if None."""
        if tok:
            return tok['line'], tok.get('col', 1)
        if self.last_tok:
            return self.last_tok['line'], self.last_tok.get('col', 1)
        return 'EOF', 1

    def _add_error(self, msg, tok=None, lexeme=''):
        line, col = self._pos_of(tok if tok is not None else self.current())
        self.errors.append(ParseError(msg, line, col, lexeme))

    def consume(self, token_type, error_msg):
        """Consume expected token type; record error if absent."""
        tok = self.current()
        if tok and tok['type'] == token_type:
            self.advance()
            return tok
        # Build a helpful "found X" suffix
        if tok:
            found = f"found '{tok['value']}'"
            self.errors.append(ParseError(
                f"{error_msg} ({found})",
                tok['line'], tok.get('col', 1), tok.get('value', '')
            ))
        else:
            ref = self.last_tok
            ln  = ref['line'] if ref else 'EOF'
            col = ref.get('col', 1) if ref else 1
            self.errors.append(ParseError(
                f"{error_msg} (reached end of file)",
                ln, col, ''
            ))
        return None

    def skip_to_sync(self):
        """Discard tokens until a safe recovery point."""
        while self.current():
            if self.current()['type'] in self.SYNC_TYPES:
                return
            self.advance()

    def expect_semicolon(self, context='statement'):
        """Consume ';'; give a clear error if absent but DON'T cascade."""
        tok = self.current()
        if tok and tok['type'] == 'SEPARATOR_SEMICOLON':
            self.advance()
            return True
        # Missing semicolon — report at current position
        line, col = self._pos_of(tok)
        if tok:
            self.errors.append(ParseError(
                f"Missing ';' after {context} (found '{tok['value']}')",
                line, col, tok.get('value', '')
            ))
        else:
            self.errors.append(ParseError(
                f"Missing ';' after {context} (reached end of file)",
                line, col, ''
            ))
        return False

    # ── Main parse entry ─────────────────────────────────────────────────────

    def parse(self):
        """Parse the whole program and return list of unique ParseErrors."""
        iterations = 0
        while self.current() is not None:
            iterations += 1
            if iterations > 10000:
                self._add_error("Parser halted: too many iterations (possible infinite loop)")
                break
            self._top_item()
        if not self.main_found:
            line, col = self._pos_of(None)
            if line == 'EOF':
                line, col = 1, 1
            self.errors.append(ParseError("No main function detected", line, col))

        # ── Deduplicate errors ────────────────────────────────────────────────
        # The scanner may already report a generic error (e.g. "Operator '%'
        # is not defined") and the parser independently emits a more specific
        # one (e.g. "Modulo operator '%' is not defined/supported") for the
        # same position.  Keep only the most descriptive message per
        # (line, col, lexeme) triple so the error table has no duplicates.
        seen = {}        # (line, col, lexeme) → index in deduplicated list
        deduped = []
        for err in self.errors:
            key = (err.line, err.col, err.lexeme.strip())
            if key in seen:
                idx = seen[key]
                # Replace with the longer (more descriptive) message
                if len(err.message) > len(deduped[idx].message):
                    deduped[idx] = err
            else:
                seen[key] = len(deduped)
                deduped.append(err)

        return deduped

    def _top_item(self):
        """Parse one top-level item: function definition or statement."""
        ct = self.peek_type(0)

        # ── Function definition: type IDENT ( ──
        if (ct in self.TYPE_KEYWORDS) \
                and self.peek_type(1) == 'IDENTIFIER' \
                and self.peek_type(2) == 'SEPARATOR_LPAREN':
            self._function_def()

        # ── Malformed function: type IDENT ) — missing '(' ──
        elif (ct in self.TYPE_KEYWORDS) \
                and self.peek_type(1) == 'IDENTIFIER' \
                and self.peek_type(2) == 'SEPARATOR_RPAREN':
            type_tok  = self.current()
            name_tok  = self.peek(1)
            rparen    = self.peek(2)
            self.errors.append(ParseError(
                f"Missing '(' — unexpected ')' after '{name_tok['value']}'. "
                f"Did you mean '{type_tok['value']} {name_tok['value']}()'?",
                rparen['line'], rparen.get('col', 1), ')'
            ))
            self.advance(); self.advance(); self.advance()   # skip type, name, )

        else:
            self._statement()

    # ── Function definition ───────────────────────────────────────────────────

    def _function_def(self):
        ret_type = self._type_spec()

        tok = self.current()
        if not tok:
            self._add_error("Expected function name after type")
            self.skip_to_sync(); return

        is_keyword = tok['type'].startswith('KEYWORD_') or tok['value'] in self.RESERVED_WORDS
        if tok['type'] != 'IDENTIFIER' and not is_keyword:
            self._add_error("Expected function name after type", tok)
            self.skip_to_sync(); return

        if is_keyword:
            self.errors.append(ParseError(
                f"Cannot use reserved keyword '{tok['value']}' as function name",
                tok['line'], tok.get('col', 1), tok['value']
            ))
            func_name = f"__dummy_func_{tok['value']}"
            fn_line, fn_col = tok['line'], tok.get('col', 1)
            self.advance()
        else:
            func_name = tok['value']
            fn_line, fn_col = tok['line'], tok.get('col', 1)
            self.advance()
            self._validate_name(func_name, fn_line, fn_col)
            
            if func_name in self.symbol_table:
                prev = self.symbol_table[func_name]
                self.errors.append(ParseError(
                    f"Redeclaration of function '{func_name}' (previously declared at line {prev.line}:{prev.col})",
                    fn_line, fn_col, func_name
                ))
            else:
                self._add_symbol(func_name, ret_type, fn_line, fn_col)

        self.consume('SEPARATOR_LPAREN', "Expected '(' after function name")
        self._params()
        self.consume('SEPARATOR_RPAREN', "Expected ')' to close parameter list")
        self._block()

        is_main = False
        if func_name == 'main':
            is_main = True
        elif func_name in ('man', 'mian', 'maim', 'min', 'mn', 'mainn', 'mai', 'maing') or (self._edit_distance(func_name, 'main') <= 2 and func_name.startswith('m')):
            is_main = True
            self.errors.append(ParseError(
                f"Did you mean 'main' instead of '{func_name}'?",
                fn_line, fn_col, func_name
            ))

        if is_main:
            self.main_found      = True
            self.main_return_type = ret_type

    def _params(self):
        """Parse zero or more comma-separated typed parameters."""
        if self.peek_type(0) == 'SEPARATOR_RPAREN':
            return

        def parse_one_param():
            if self.peek_type(0) in self.TYPE_KEYWORDS:
                p_type = self._type_spec()
                tok = self.current()
                if not tok:
                    self._add_error("Expected parameter name", tok)
                    return False
                
                is_keyword = tok['type'].startswith('KEYWORD_') or tok['value'] in self.RESERVED_WORDS
                if tok['type'] != 'IDENTIFIER' and not is_keyword:
                    self._add_error("Expected parameter name", tok)
                    return False
                
                if is_keyword:
                    self.errors.append(ParseError(
                        f"Cannot use reserved keyword '{tok['value']}' as parameter name",
                        tok['line'], tok.get('col', 1), tok['value']
                    ))
                    self.advance()
                else:
                    self._validate_name(tok['value'], tok['line'], tok.get('col', 1))
                    if tok['value'] in self.symbol_table:
                        prev = self.symbol_table[tok['value']]
                        self.errors.append(ParseError(
                            f"Redeclaration of parameter '{tok['value']}'",
                            tok['line'], tok.get('col', 1), tok['value']
                        ))
                    else:
                        self._add_symbol(tok['value'], p_type, tok['line'], tok.get('col', 1))
                    self.advance()
                return True
            else:
                self._add_error("Expected type specifier for parameter", self.current())
                return False

        if not parse_one_param():
            return

        # Subsequent params
        while self.current() and self.current()['type'] == 'SEPARATOR_COMMA':
            self.advance()   # skip ','
            if not parse_one_param():
                break

    # ── Block ─────────────────────────────────────────────────────────────────

    def _block(self):
        tok = self.consume('SEPARATOR_LBRACE', "Expected '{' to open block")
        if tok is None:
            self.skip_to_sync(); return
        while self.current() and self.current()['type'] != 'SEPARATOR_RBRACE':
            self._statement()
        if not self.consume('SEPARATOR_RBRACE', "Expected '}' to close block"):
            pass   # error already recorded; don't cascade

    # ── Statement dispatcher ──────────────────────────────────────────────────

    def _statement(self):
        tok = self.current()
        if not tok:
            return
        t = tok['type']

        if t in self.TYPE_KEYWORDS:
            self._decl_stmt()
        elif t == 'IDENTIFIER':
            self._identifier_stmt()
        elif t == 'KEYWORD_IF':
            self._if_stmt()
        elif t == 'KEYWORD_WHILE':
            self._while_stmt()
        elif t == 'KEYWORD_FOR':
            self._for_stmt()
        elif t == 'KEYWORD_RETURN':
            self._return_stmt()
        elif t == 'KEYWORD_PRINT':
            self._print_stmt()
        elif t == 'KEYWORD_READ':
            self._read_stmt()
        elif t == 'SEPARATOR_LBRACE':
            self._block()
        elif t == 'SEPARATOR_SEMICOLON':
            self.advance()   # empty statement — OK
        elif t == 'SEPARATOR_RBRACE':
            # stray closing brace at top-level or outside block
            self._add_error("Stray closing brace '}'", tok, '}')
            self.advance()
        elif t in ('OPERATOR_INC', 'OPERATOR_DEC'):
            op_tok = tok
            op = '++' if t == 'OPERATOR_INC' else '--'
            inc_name = 'increment' if op == '++' else 'decrement'
            self._add_error(
                f"Pre-{inc_name} operator '{op}' is not defined/supported in the W++ Language",
                op_tok, op)
            self.advance()   # consume ++ / --
            next_tok = self.current()
            if next_tok and next_tok['type'] == 'IDENTIFIER':
                self._validate_name(next_tok['value'], next_tok['line'], next_tok.get('col', 1))
                self._check_variable_defined(next_tok['value'], next_tok['line'], next_tok.get('col', 1))
                self._mark_symbol_used(next_tok['value'], next_tok['line'])
                self.advance()   # consume identifier
            else:
                self._add_error("Expected variable identifier after prefix operator", next_tok)
            self.expect_semicolon('prefix expression')
        elif t == 'OPERATOR_NOT':
            self._add_error(
                "Logical NOT operator '!' is not defined/supported in the W++ Language",
                tok, '!')
            self.advance()
            if self._can_start_expression():
                self._expression()
            self.expect_semicolon('expression')
        elif t == 'OPERATOR_BITNOT':
            self._add_error(
                "Bitwise NOT operator '~' is not defined/supported in the W++ Language",
                tok, '~')
            self.advance()
            if self._can_start_expression():
                self._expression()
            self.expect_semicolon('expression')
        else:
            self._add_error(
                f"Unexpected token '{tok['value']}' — not a valid statement start",
                tok, tok['value']
            )
            self.advance()   # skip bad token

    # ── Variable declaration  (int x; / int x = 5; / int x = 1, y = 2;) ─────

    def _decl_stmt(self):
        type_name = self._type_spec()
        tok = self.current()

        if not tok:
            self._add_error(f"Expected variable name after '{type_name}'", tok)
            self.skip_to_sync(); return

        is_keyword = tok['type'].startswith('KEYWORD_') or tok['value'] in self.RESERVED_WORDS
        if tok['type'] != 'IDENTIFIER' and not is_keyword:
            self._add_error(f"Expected variable name after '{type_name}'", tok)
            self.skip_to_sync(); return

        # First declarator
        self._declarator(type_name)

        # Optional additional declarators:  , y = 2, z = 3
        while self.current() and self.current()['type'] == 'SEPARATOR_COMMA':
            self.advance()   # skip ','
            tok2 = self.current()
            if tok2:
                is_keyword2 = tok2['type'].startswith('KEYWORD_') or tok2['value'] in self.RESERVED_WORDS
                if tok2['type'] == 'IDENTIFIER' or is_keyword2:
                    self._declarator(type_name)
                    continue
            self._add_error(
                f"Expected variable name after ',' in '{type_name}' declaration", tok2)
            break

        self.expect_semicolon(f"'{type_name}' declaration")

    def _declarator(self, type_name):
        """Parse: IDENT ('=' expr)?"""
        tok = self.current()
        if not tok:
            self._add_error(f"Expected identifier in '{type_name}' declaration", tok)
            return

        is_keyword = tok['type'].startswith('KEYWORD_') or tok['value'] in self.RESERVED_WORDS
        if tok['type'] != 'IDENTIFIER' and not is_keyword:
            self._add_error(f"Expected identifier in '{type_name}' declaration", tok)
            return

        if is_keyword:
            self.errors.append(ParseError(
                f"Cannot use reserved keyword '{tok['value']}' as variable name",
                tok['line'], tok.get('col', 1), tok['value']
            ))
            var_name = f"__dummy_{tok['value']}_{tok['line']}_{tok.get('col',1)}"
            self.advance()
        else:
            var_name = tok['value']
            line, col = tok['line'], tok.get('col', 1)
            self.advance()
            self._validate_name(var_name, line, col)
            
            if var_name in self.symbol_table:
                prev = self.symbol_table[var_name]
                self.errors.append(ParseError(
                    f"Redeclaration of variable '{var_name}' (previously declared at line {prev.line}:{prev.col})",
                    line, col, var_name
                ))
            else:
                self._add_symbol(var_name, type_name, line, col)

        if self.current() and self.current()['type'] == 'OPERATOR_ASSIGN':
            self.advance()   # skip '='
            self._expression()

    # ── Identifier-led statements ─────────────────────────────────────────────

    def _identifier_stmt(self):
        tok  = self.current()
        name = tok['value']
        line, col = tok['line'], tok.get('col', 1)
        next_type = self.peek_type(1)

        # Non-W++ compound assignment operators: +=  -=  *=  /=  %=
        _COMPOUND_OPS = {
            'OPERATOR_PLUS_ASSIGN':  '+=',
            'OPERATOR_MINUS_ASSIGN': '-=',
            'OPERATOR_MULT_ASSIGN':  '*=',
            'OPERATOR_DIV_ASSIGN':   '/=',
            'OPERATOR_MOD_ASSIGN':   '%=',
        }

        # Detect postfix ++ or -- (now single tokens)
        if next_type in ('OPERATOR_INC', 'OPERATOR_DEC'):
            op_tok = self.peek(1)
            op = '++' if next_type == 'OPERATOR_INC' else '--'
            name_op = 'increment' if op == '++' else 'decrement'
            self._add_error(
                f"Post-{name_op} operator '{op}' is not defined/supported in the W++ Language",
                op_tok, op)
            self._validate_name(name, line, col)
            self._check_variable_defined(name, line, col)
            self._mark_symbol_used(name, line)
            self.advance()   # identifier
            self.advance()   # ++ or --
            self.expect_semicolon('expression')

        elif next_type in _COMPOUND_OPS:
            op_tok = self.peek(1)
            op_val = _COMPOUND_OPS[next_type]
            base_op = op_val[0]   # e.g. '+' from '+='
            self._add_error(
                f"Compound assignment operator '{op_val}' is not defined/supported in the W++ Language. "
                f"Use '{name} = {name} {base_op} <expr>' instead",
                op_tok, op_val)
            self.advance()   # identifier
            self._validate_name(name, line, col)
            self._check_variable_defined(name, line, col)
            self._mark_symbol_used(name, line)
            self.advance()   # operator
            self._expression()
            self.expect_semicolon('assignment')

        elif next_type == 'OPERATOR_ASSIGN':
            # assignment:  x = expr;
            self.advance()            # identifier
            self._validate_name(name, line, col)
            self._check_variable_defined(name, line, col)
            self._mark_symbol_used(name, line)
            self.advance()            # '='
            self._expression()
            self.expect_semicolon('assignment')

        elif next_type == 'SEPARATOR_LPAREN':
            # function call statement:  name(args);
            self.advance()            # identifier
            self._mark_symbol_used(name, line)
            self.advance()            # '('
            self._arg_list()
            self.consume('SEPARATOR_RPAREN', "Expected ')' to close function call")

            # Semantic: function must be declared
            if name not in self.symbol_table:
                suggestion = self._suggest_builtin(name)
                hint = f" — did you mean '{suggestion}'?" if suggestion else ""
                self.errors.append(ParseError(
                    f"Undefined function '{name}'{hint}", line, col, name))

            self.expect_semicolon(f"call to '{name}'")

        else:
            # Generic expression statement (rare in W++; report clearly)
            suggestion = self._suggest_builtin(name) if len(name) > 2 else None
            hint = ""
            if suggestion:
                # Collect tokens for this statement up to semicolon or right brace
                stmt_vals = []
                curr_pos = self.pos
                while curr_pos < len(self.tokens):
                    t_tok = self.tokens[curr_pos]
                    if t_tok['type'] in ('SEPARATOR_RBRACE', 'SEPARATOR_SEMICOLON'):
                        if t_tok['type'] == 'SEPARATOR_SEMICOLON':
                            stmt_vals.append(t_tok['value'])
                        break
                    stmt_vals.append(t_tok['value'])
                    curr_pos += 1

                # Reconstruct suggestion
                parts = []
                for i, val in enumerate(stmt_vals):
                    if i == 0:
                        parts.append(suggestion)
                    else:
                        prev_val = stmt_vals[i-1]
                        if val in (';', ',', ')'):
                            parts.append(val)
                        elif prev_val == '(':
                            parts.append(val)
                        else:
                            parts.append(' ' + val)
                suggested_stmt = "".join(parts)
                hint = f" — did you mean '{suggested_stmt}'?"

            self._add_error(
                f"Unexpected identifier '{name}' — expected assignment, call, or declaration{hint}",
                tok, name)
            self.advance()
            # Skip until semicolon or next statement
            while self.current() and self.current()['type'] not in (
                    'SEPARATOR_SEMICOLON', 'SEPARATOR_RBRACE'):
                self.advance()
            if self.current() and self.current()['type'] == 'SEPARATOR_SEMICOLON':
                self.advance()

    # ── Control flow ─────────────────────────────────────────────────────────

    def _if_stmt(self):
        self.advance()   # 'if'
        self.consume('SEPARATOR_LPAREN', "Expected '(' after 'if'")
        self._expression()
        self.consume('SEPARATOR_RPAREN', "Expected ')' after if-condition")
        self._statement()

        if self.current() and self.current()['type'] == 'KEYWORD_ELSE':
            self.advance()   # 'else'
            self._statement()

    def _while_stmt(self):
        self.advance()   # 'while'
        self.consume('SEPARATOR_LPAREN', "Expected '(' after 'while'")
        self._expression()
        self.consume('SEPARATOR_RPAREN', "Expected ')' after while-condition")
        self._statement()

    def _for_stmt(self):
        self.advance()   # 'for'
        self.consume('SEPARATOR_LPAREN', "Expected '(' after 'for'")

        # Init clause
        if self.peek_type(0) in self.TYPE_KEYWORDS:
            type_name = self._type_spec()
            tok = self.current()
            if tok and tok['type'] == 'IDENTIFIER':
                var_name = tok['value']
                vl, vc = tok['line'], tok.get('col', 1)
                self.advance()
                self._validate_name(var_name, vl, vc)
                if var_name in self.symbol_table:
                    prev = self.symbol_table[var_name]
                    self.errors.append(ParseError(
                        f"Redeclaration of variable '{var_name}' in for-loop init (previously declared at line {prev.line}:{prev.col})",
                        vl, vc, var_name
                    ))
                else:
                    self._add_symbol(var_name, type_name, vl, vc)
                if self.current() and self.current()['type'] == 'OPERATOR_ASSIGN':
                    self.advance()
                    self._expression()
        elif self.peek_type(0) == 'IDENTIFIER' \
                and self.peek_type(1) == 'OPERATOR_ASSIGN':
            tok = self.current()
            self._check_variable_defined(tok['value'], tok['line'], tok.get('col', 1))
            self.advance()   # identifier
            self.advance()   # '='
            self._expression()
        elif self.peek_type(0) != 'SEPARATOR_SEMICOLON' and self._can_start_expression():
            self._expression()

        self.consume('SEPARATOR_SEMICOLON', "Expected ';' after for-initialiser")

        # Condition clause
        if self.peek_type(0) != 'SEPARATOR_SEMICOLON' and self._can_start_expression():
            self._expression()
        self.consume('SEPARATOR_SEMICOLON', "Expected ';' after for-condition")

        # Update clause
        if self.peek_type(0) != 'SEPARATOR_RPAREN' and self._can_start_expression():
            self._expression()
        self.consume('SEPARATOR_RPAREN', "Expected ')' after for-clauses")

        self._statement()

    def _return_stmt(self):
        self.advance()   # 'return'
        if self._can_start_expression():
            self._expression()
        self.expect_semicolon('return statement')

    # ── Print statement (with AND without parentheses per W++ spec) ───────────

    def _print_stmt(self):
        self.advance()   # 'print'
        tok = self.current()

        if tok and tok['type'] == 'SEPARATOR_LPAREN':
            # print(expr, expr, ...)
            self.advance()   # '('
            if self.current() and self.current()['type'] != 'SEPARATOR_RPAREN':
                self._expression()
                while self.current() and self.current()['type'] == 'SEPARATOR_COMMA':
                    self.advance()
                    self._expression()
            self.consume('SEPARATOR_RPAREN', "Expected ')' to close print arguments")
        else:
            # print expr   (no parentheses — allowed by W++ spec)
            if tok and tok['type'] == 'SEPARATOR_SEMICOLON':
                self._add_error("Expected expression after 'print'", tok)
                self.advance(); return
            if self._can_start_expression():
                self._expression()
            else:
                self._add_error("Expected expression after 'print'", tok)

        self.expect_semicolon('print statement')

    # ── Read statement ────────────────────────────────────────────────────────

    def _read_stmt(self):
        self.advance()   # 'read'
        self.consume('SEPARATOR_LPAREN', "Expected '(' after 'read'")

        # Optional string prompt: read("prompt", var)
        if self.current() and self.current()['type'] == 'LITERAL_STRING':
            self.advance()
            if self.current() and self.current()['type'] == 'SEPARATOR_COMMA':
                self.advance()

        tok = self.current()
        if tok and tok['type'] == 'IDENTIFIER':
            self._validate_name(tok['value'], tok['line'], tok.get('col', 1))
            self._check_variable_defined(tok['value'], tok['line'], tok.get('col', 1))
            self._mark_symbol_used(tok['value'], tok['line'])
            self.advance()
        else:
            self._add_error("Expected variable name in 'read' statement", tok)

        self.consume('SEPARATOR_RPAREN', "Expected ')' to close read statement")
        self.expect_semicolon('read statement')

    # ── Expression hierarchy ──────────────────────────────────────────────────
    # Precedence (low → high):
    #   assignment → logical_or → logical_and → equality
    #   → relational → additive → multiplicative → unary → postfix → primary

    def _expression(self):
        self._assignment_expr()

    # Compound assignment token set (re-used in expression context)
    _COMPOUND_ASSIGN_TYPES = {
        'OPERATOR_PLUS_ASSIGN':  '+=',
        'OPERATOR_MINUS_ASSIGN': '-=',
        'OPERATOR_MULT_ASSIGN':  '*=',
        'OPERATOR_DIV_ASSIGN':   '/=',
        'OPERATOR_MOD_ASSIGN':   '%=',
    }

    def _assignment_expr(self):
        self._logical_or()
        if self.current() and self.current()['type'] == 'OPERATOR_ASSIGN':
            self.advance()
            self._assignment_expr()
        elif self.current() and self.current()['type'] in self._COMPOUND_ASSIGN_TYPES:
            tok = self.current()
            op_val = self._COMPOUND_ASSIGN_TYPES[tok['type']]
            base_op = op_val[0]
            self._add_error(
                f"Compound assignment operator '{op_val}' is not defined/supported in the W++ Language. "
                f"Use '<var> = <var> {base_op} <expr>' instead",
                tok, op_val)
            self.advance()
            self._assignment_expr()

    def _logical_or(self):
        self._logical_and()
        while self.current() and self.current()['type'] == 'OPERATOR_OR':
            self.advance(); self._logical_and()

    def _logical_and(self):
        self._equality()
        while self.current() and self.current()['type'] == 'OPERATOR_AND':
            self.advance(); self._equality()

    def _equality(self):
        self._relational()
        while self.current() and self.current()['type'] in ('OPERATOR_EQ', 'OPERATOR_NE'):
            self.advance(); self._relational()

    def _relational(self):
        self._additive()
        while self.current() and self.current()['type'] in (
                'OPERATOR_LT', 'OPERATOR_GT', 'OPERATOR_LE', 'OPERATOR_GE'):
            self.advance(); self._additive()

    # Map of non-W++ binary operators to their human-readable error labels
    _UNSUPPORTED_BINARY = {
        'OPERATOR_BITAND': ("Bitwise AND",  "'&'"),
        'OPERATOR_BITOR':  ("Bitwise OR",   "'|'"),
        'OPERATOR_BITXOR': ("Bitwise XOR",  "'^'"),
        'OPERATOR_LSHIFT': ("Left shift",   "'<<'"),
        'OPERATOR_RSHIFT': ("Right shift",  "'>>'" ),
    }

    def _additive(self):
        self._multiplicative()
        while self.current() and self.current()['type'] in (
                'OPERATOR_PLUS', 'OPERATOR_MINUS',
                'OPERATOR_BITAND', 'OPERATOR_BITOR', 'OPERATOR_BITXOR',
                'OPERATOR_LSHIFT', 'OPERATOR_RSHIFT'):
            tok = self.current()
            if tok['type'] in self._UNSUPPORTED_BINARY:
                label, sym = self._UNSUPPORTED_BINARY[tok['type']]
                self._add_error(
                    f"{label} operator {sym} is not defined/supported in the W++ Language",
                    tok, tok['value'])
            self.advance()
            self._multiplicative()

    def _multiplicative(self):
        self._unary()
        while self.current() and self.current()['type'] in (
                'OPERATOR_MULT', 'OPERATOR_DIV', 'OPERATOR_MOD'):
            tok = self.current()
            if tok['type'] == 'OPERATOR_MOD':
                self._add_error(
                    "Modulo operator '%' is not defined/supported in the W++ Language",
                    tok, '%')
            self.advance()
            self._unary()

    def _unary(self):
        tok = self.current()
        if tok and tok['type'] in ('OPERATOR_INC', 'OPERATOR_DEC'):
            op = '++' if tok['type'] == 'OPERATOR_INC' else '--'
            inc_name = 'increment' if op == '++' else 'decrement'
            self._add_error(
                f"Pre-{inc_name} operator '{op}' is not defined/supported in the W++ Language",
                tok, op)
            self.advance()
            self._unary()
        elif tok and tok['type'] == 'OPERATOR_NOT':
            self._add_error(
                "Logical NOT operator '!' is not defined/supported in the W++ Language",
                tok, '!')
            self.advance()
            self._unary()
        elif tok and tok['type'] == 'OPERATOR_BITNOT':
            self._add_error(
                "Bitwise NOT operator '~' is not defined/supported in the W++ Language",
                tok, '~')
            self.advance()
            self._unary()
        elif tok and tok['type'] in ('OPERATOR_PLUS', 'OPERATOR_MINUS'):
            self.advance()
            self._unary()
        else:
            self._postfix()

    def _postfix(self):
        self._primary()
        tok = self.current()
        if tok and tok['type'] == 'SEPARATOR_LPAREN':
            # Function call inside expression: e.g.  x = compute(a, b)
            self.advance()   # '('
            self._arg_list()
            self.consume('SEPARATOR_RPAREN', "Expected ')' after function call arguments")
        elif tok and tok['type'] in ('OPERATOR_INC', 'OPERATOR_DEC'):
            op = '++' if tok['type'] == 'OPERATOR_INC' else '--'
            name = 'increment' if op == '++' else 'decrement'
            self._add_error(f"Post-{name} operator '{op}' is not defined/supported in the W++ Language", tok, op)
            self.advance()

    def _primary(self):
        tok = self.current()
        if not tok:
            self._add_error("Unexpected end of expression")
            return

        t = tok['type']

        if t == 'IDENTIFIER':
            ident_name = tok['value']
            is_func_call = (self.peek_type(1) == 'SEPARATOR_LPAREN')
            self._validate_name(ident_name, tok['line'], tok.get('col', 1))
            
            if is_func_call:
                if ident_name not in self.symbol_table:
                    suggestion = self._suggest_builtin(ident_name)
                    hint = f" — did you mean '{suggestion}'?" if suggestion else ""
                    self.errors.append(ParseError(
                        f"Undefined function '{ident_name}'{hint}", tok['line'], tok.get('col', 1), ident_name))
                    self.symbol_table[ident_name] = Symbol(ident_name, 'function', tok['line'], tok.get('col', 1))
            else:
                self._check_variable_defined(ident_name, tok['line'], tok.get('col', 1))
                
            self._mark_symbol_used(ident_name, tok['line'])
            self.advance()

        elif t in ('LITERAL_INTEGER', 'LITERAL_FLOAT',
                   'LITERAL_CHAR', 'LITERAL_STRING'):
            self.advance()

        elif t in ('KEYWORD_TRUE', 'KEYWORD_FALSE'):
            self.advance()

        elif t == 'SEPARATOR_LPAREN':
            self.advance()
            self._expression()
            self.consume('SEPARATOR_RPAREN', "Expected ')' to close expression")

        elif t in self.TYPE_KEYWORDS:
            # Type keyword appearing where a value was expected
            self._add_error(
                f"'{tok['value']}' is a reserved type keyword; "
                f"cannot be used as a value in an expression",
                tok, tok['value'])
            self.advance()

        else:
            self._add_error(
                f"Unexpected token '{tok['value']}' in expression",
                tok, tok['value'])
            self.advance()

    def _arg_list(self):
        """Parse zero or more comma-separated expressions."""
        if self.current() and self.current()['type'] == 'SEPARATOR_RPAREN':
            return
        self._expression()
        while self.current() and self.current()['type'] == 'SEPARATOR_COMMA':
            self.advance()
            self._expression()

    # ── Type specifier ────────────────────────────────────────────────────────

    def _type_spec(self):
        tok = self.current()
        if not tok:
            self._add_error("Expected type specifier")
            return 'unknown'

        if tok['type'] == 'KEYWORD_LONG':
            self.advance()
            if self.current() and self.current()['type'] == 'KEYWORD_DOUBLE':
                self.advance()
                return 'long double'
            return 'long'

        if tok['type'] in self.TYPE_KEYWORDS:
            type_name = tok['value']
            self.advance()
            return type_name

        self._add_error(
            f"Expected a type keyword (int, float, char …), found '{tok['value']}'",
            tok, tok['value'])
        return 'unknown'

    # ── Naming / symbol helpers ───────────────────────────────────────────────

    def _validate_name(self, name, line, col):
        """Enforce W++ variable-naming rules."""
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', name):
            self.errors.append(ParseError(
                f"Invalid identifier '{name}': must start with a letter or '_' "
                f"and contain only letters, digits, and '_'",
                line, col, name))
            return
        if name in self.RESERVED_WORDS:
            self.errors.append(ParseError(
                f"'{name}' is a reserved keyword and cannot be used as a name",
                line, col, name))

    def _add_symbol(self, name, sym_type, line, col):
        if name not in self.symbol_table:
            self.symbol_table[name] = Symbol(name, sym_type, line, col)

    def _mark_symbol_used(self, name, line):
        if name in self.symbol_table:
            sym = self.symbol_table[name]
            sym.used = True
            if line not in sym.used_lines:
                sym.used_lines.append(line)

    def _check_variable_defined(self, name, line, col):
        if name not in self.symbol_table:
            suggestion = self._suggest_variable(name)
            hint = f" — did you mean '{suggestion}'?" if suggestion else ""
            self.errors.append(ParseError(
                f"Undefined variable '{name}'{hint}", line, col, name
            ))
            self.symbol_table[name] = Symbol(name, 'unknown', line, col)
            return False
        return True

    def _suggest_variable(self, name):
        best, best_d = None, 3
        for c in self.symbol_table.keys():
            if self.symbol_table[c].type != 'unknown' and self.symbol_table[c].type != 'function':
                d = self._edit_distance(name, c)
                if d < best_d:
                    best, best_d = c, d
        return best

    # ── Suggestion helpers ────────────────────────────────────────────────────

    def _suggest_builtin(self, name):
        """Return the closest W++ keyword within edit-distance 2, or None."""
        candidates = ['print', 'read', 'return', 'int', 'float', 'double',
                      'char', 'string', 'while', 'for', 'if', 'else',
                      'true', 'false', 'main']
        best, best_d = None, 3    # only suggest if ≤ 2 edits away
        for c in candidates:
            d = self._edit_distance(name, c)
            if d < best_d:
                best, best_d = c, d
        return best

    @staticmethod
    def _edit_distance(s1, s2):
        m, n = len(s1), len(s2)
        dp = list(range(n + 1))
        for i in range(1, m + 1):
            prev = dp[:]
            dp[0] = i
            for j in range(1, n + 1):
                dp[j] = (prev[j - 1] if s1[i - 1] == s2[j - 1]
                         else 1 + min(prev[j], dp[j - 1], prev[j - 1]))
        return dp[n]