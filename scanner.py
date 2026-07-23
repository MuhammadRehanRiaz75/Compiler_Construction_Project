import re
from collections import defaultdict, OrderedDict

# 1. TOKEN DEFINITIONS
#    Each rule has: (category, token_type_name, regex_pattern)
#    Order matters: keywords before identifiers, longer operators first,
#    comments and whitespace (skipped).
TOKEN_RULES = [
    # Comments – removed completely but we keep newline counting
    ('COMMENT', 'COMMENT_SINGLE', r'//[^\n]*'),
    ('COMMENT', 'COMMENT_MULTI',  r'/\*[\s\S]*?\*/'),

    # Whitespace (except newline)
    ('WHITESPACE', 'SPACE', r'[ \t]+'),

    # Newline – only used for line tracking
    ('NEWLINE', 'NEWLINE', r'\n'),

    #  Keywords 
    ('KEYWORD', 'KEYWORD_INT',     r'\bint\b'),
    ('KEYWORD', 'KEYWORD_FLOAT',   r'\bfloat\b'),
    ('KEYWORD', 'KEYWORD_DOUBLE',  r'\bdouble\b'),
    ('KEYWORD', 'KEYWORD_CHAR',    r'\bchar\b'),
    ('KEYWORD', 'KEYWORD_STRING',  r'\bstring\b'),
    ('KEYWORD', 'KEYWORD_IF',      r'\bif\b'),
    ('KEYWORD', 'KEYWORD_ELSE',    r'\belse\b'),
    ('KEYWORD', 'KEYWORD_WHILE',   r'\bwhile\b'),
    ('KEYWORD', 'KEYWORD_FOR',     r'\bfor\b'),
    ('KEYWORD', 'KEYWORD_RETURN',  r'\breturn\b'),
    ('KEYWORD', 'KEYWORD_PRINT',   r'\bprint\b'),
    ('KEYWORD', 'KEYWORD_READ',    r'\bread\b'),
    ('KEYWORD', 'KEYWORD_TRUE',    r'\btrue\b'),
    ('KEYWORD', 'KEYWORD_FALSE',   r'\bfalse\b'),

    #Operators (longer multi-char first to avoid partial matches)
    ('OPERATOR', 'OPERATOR_LE',           r'<='),
    ('OPERATOR', 'OPERATOR_GE',           r'>='),
    ('OPERATOR', 'OPERATOR_EQ',           r'=='),
    ('OPERATOR', 'OPERATOR_NE',           r'!='),
    ('OPERATOR', 'OPERATOR_AND',          r'&&'),
    ('OPERATOR', 'OPERATOR_OR',           r'\|\|'),
    ('OPERATOR', 'OPERATOR_INC',          r'\+\+'),
    ('OPERATOR', 'OPERATOR_DEC',          r'--'),
    # Shift operators (must come before < and >)
    ('OPERATOR', 'OPERATOR_LSHIFT',       r'<<'),
    ('OPERATOR', 'OPERATOR_RSHIFT',       r'>>'),
    # Compound assignments (must come before single = and arithmetic ops)
    ('OPERATOR', 'OPERATOR_PLUS_ASSIGN',  r'\+='),
    ('OPERATOR', 'OPERATOR_MINUS_ASSIGN', r'-='),
    ('OPERATOR', 'OPERATOR_MULT_ASSIGN',  r'\*='),
    ('OPERATOR', 'OPERATOR_DIV_ASSIGN',   r'/='),
    ('OPERATOR', 'OPERATOR_MOD_ASSIGN',   r'%='),
    ('OPERATOR', 'OPERATOR_ASSIGN',       r'='),
    ('OPERATOR', 'OPERATOR_PLUS',         r'\+'),
    ('OPERATOR', 'OPERATOR_MINUS',        r'-'),
    ('OPERATOR', 'OPERATOR_MULT',         r'\*'),
    ('OPERATOR', 'OPERATOR_DIV',          r'/'),
    ('OPERATOR', 'OPERATOR_MOD',          r'%'),
    ('OPERATOR', 'OPERATOR_LT',           r'<'),
    ('OPERATOR', 'OPERATOR_GT',           r'>'),
    # Logical / bitwise NOT (! must come after != to avoid conflict)
    ('OPERATOR', 'OPERATOR_NOT',          r'!'),
    # Bitwise operators (& after && , | after ||)
    ('OPERATOR', 'OPERATOR_BITAND',       r'&'),
    ('OPERATOR', 'OPERATOR_BITOR',        r'\|'),
    ('OPERATOR', 'OPERATOR_BITXOR',       r'\^'),
    ('OPERATOR', 'OPERATOR_BITNOT',       r'~'),

    #  Separators 
    ('SEPARATOR', 'SEPARATOR_SEMICOLON', r';'),
    ('SEPARATOR', 'SEPARATOR_COMMA',     r','),
    ('SEPARATOR', 'SEPARATOR_LPAREN',    r'\('),
    ('SEPARATOR', 'SEPARATOR_RPAREN',    r'\)'),
    ('SEPARATOR', 'SEPARATOR_LBRACE',    r'\{'),
    ('SEPARATOR', 'SEPARATOR_RBRACE',    r'\}'),

    #  Literals  (NO leading minus — minus is always OPERATOR_MINUS)
    ('LITERAL', 'LITERAL_FLOAT',  r'\d+\.\d+'),           # e.g. 3.14
    ('LITERAL', 'LITERAL_INTEGER',    r'\d+'),             # e.g. 42
    ('LITERAL', 'LITERAL_STRING', r'"[^"\\]*(?:\\.[^"\\]*)*"'), # "hello"
    ('ERROR', 'UNTERMINATED_STRING', r'"(?:[^"\n\r\\]|\\.)*'),
    ('LITERAL', 'LITERAL_CHAR',   r"'([^'\\]|\\.)'"), # 'A', '\n'
    ('ERROR', 'UNTERMINATED_CHAR', r"'(?:[^'\n\r\\]|\\.)*"),

    #  Identifiers (must be last, after all keywords) 
    ('IDENTIFIER', 'IDENTIFIER', r'[a-zA-Z_][a-zA-Z0-9_]*'),
]

# ── Non-W++ operator lexical error messages ──────────────────────────────────
# These tokens ARE recognised by the scanner (so parsing can continue), but
# they are NOT valid in W++ and must be reported as lexical errors too.
NON_WPP_OPERATORS = {
    # ++ and -- are NOT listed here: the scanner still produces OPERATOR_INC /
    # OPERATOR_DEC tokens (so the parser can flag them as syntax errors), but
    # they are NOT lexical errors because + and - are valid W++ operators.
    'OPERATOR_MOD':          "Operator '%' is not defined in the W++ Language",
    'OPERATOR_NOT':          "Operator '!' is not defined in the W++ Language",
    'OPERATOR_BITNOT':       "Operator '~' is not defined in the W++ Language",
    'OPERATOR_BITAND':       "Operator '&' (bitwise AND) is not defined in the W++ Language",
    'OPERATOR_BITOR':        "Operator '|' (bitwise OR) is not defined in the W++ Language",
    'OPERATOR_BITXOR':       "Operator '^' (bitwise XOR) is not defined in the W++ Language",
    'OPERATOR_LSHIFT':       "Operator '<<' (left shift) is not defined in the W++ Language",
    'OPERATOR_RSHIFT':       "Operator '>>' (right shift) is not defined in the W++ Language",
    'OPERATOR_PLUS_ASSIGN':  "Operator '+=' (compound assignment) is not defined in the W++ Language",
    'OPERATOR_MINUS_ASSIGN': "Operator '-=' (compound assignment) is not defined in the W++ Language",
    'OPERATOR_MULT_ASSIGN':  "Operator '*=' (compound assignment) is not defined in the W++ Language",
    'OPERATOR_DIV_ASSIGN':   "Operator '/=' (compound assignment) is not defined in the W++ Language",
    'OPERATOR_MOD_ASSIGN':   "Operator '%=' (compound assignment) is not defined in the W++ Language",
}

# Build one master regex from all rules
master_regex = '|'.join(f'(?P<{name}>{pattern})' for _, name, pattern in TOKEN_RULES)
token_pattern = re.compile(master_regex)

# 2. TOKENIZE FUNCTION – scans source code character by character

def tokenize(source_code):
    tokens = []
    errors = []
    line_number = 1
    col_number = 1      # ← ADD COLUMN TRACKING
    pos = 0
    length = len(source_code)

    while pos < length:
        match = token_pattern.match(source_code, pos)
        if not match:
            char = source_code[pos]
            errors.append({
                'line': line_number,
                'col': col_number,      # ← ADD COLUMN
                'char': char,
                'message': f"Illegal character '{char}'"
            })
            pos += 1
            col_number += 1             # ← UPDATE COLUMN
            continue

        kind = match.lastgroup
        lexeme = match.group()
        start_pos = pos
        pos = match.end()

        if kind == 'NEWLINE':
            line_number += 1
            col_number = 1              # ← RESET COLUMN ON NEWLINE
            continue
        elif kind in ('SPACE', 'COMMENT_SINGLE', 'COMMENT_MULTI'):
            if kind == 'COMMENT_MULTI':
                newlines = lexeme.count('\n')
                line_number += newlines
                if newlines > 0:
                    col_number = len(lexeme) - lexeme.rfind('\n')  # ← UPDATE COLUMN
                else:
                    col_number += len(lexeme)
            else:
                col_number += len(lexeme)  # ← UPDATE COLUMN
            continue
        elif kind == 'UNTERMINATED_STRING':
            errors.append({
                'line': line_number,
                'col': col_number,
                'char': lexeme,
                'message': f"Unterminated string literal: {lexeme}"
            })
            tokens.append({
                'category': 'LITERAL',
                'type': 'LITERAL_STRING',
                'value': lexeme,
                'line': line_number,
                'col': col_number
            })
            col_number += len(lexeme)
            continue
        elif kind == 'UNTERMINATED_CHAR':
            errors.append({
                'line': line_number,
                'col': col_number,
                'char': lexeme,
                'message': f"Unterminated character literal: {lexeme}"
            })
            tokens.append({
                'category': 'LITERAL',
                'type': 'LITERAL_CHAR',
                'value': lexeme,
                'line': line_number,
                'col': col_number
            })
            col_number += len(lexeme)
            continue


        category = None
        for cat, name, _ in TOKEN_RULES:
            if name == kind:
                category = cat
                break

        # Calculate column of this token
        token_col = col_number
        col_number += len(lexeme)       # ← UPDATE COLUMN

        tokens.append({
            'category': category,
            'type': kind,
            'value': lexeme,
            'line': line_number,
            'col': token_col            # ← ADD COLUMN
        })

        # ── Lexical error for non-W++ operators ───────────────────────────────
        # Token is kept so parsing can continue, but we also flag it here so
        # the error appears in the lexical-errors section of the report.
        if kind in NON_WPP_OPERATORS:
            errors.append({
                'line': line_number,
                'col': token_col,
                'char': lexeme,
                'message': NON_WPP_OPERATORS[kind]
            })

    return tokens, errors

# 3. STATISTICS GENERATION – creates all required report data
def generate_statistics(tokens, total_lines_in_file, errors=None):
    """
    Given a list of tokens, the total number of lines in the source file,
    and optional error list, returns a dictionary containing everything 
    needed for the report.
    """
    if errors is None:
        errors = []
    
    # --- 3a. Token Type Summary ---
    type_info = OrderedDict()
    for tok in tokens:
        t = tok['type']
        if t not in type_info:
            type_info[t] = {
                'category': tok['category'],
                'count': 0,
                'lines': set()
            }
        type_info[t]['count'] += 1
        type_info[t]['lines'].add(tok['line'])

    total_tokens = len(tokens)

    # Sort: first by category order, then by descending count
    category_order = ['KEYWORD', 'IDENTIFIER', 'LITERAL', 'OPERATOR', 'SEPARATOR']
    sorted_types = sorted(
        type_info.items(),
        key=lambda item: (
            category_order.index(item[1]['category'])
                if item[1]['category'] in category_order else 99,
            -item[1]['count']
        )
    )

    # --- 3b. Line‑wise Token Distribution ---
    line_counts = defaultdict(int)
    for tok in tokens:
        line_counts[tok['line']] += 1
    
    # Include all lines (even empty ones) for complete distribution
    all_line_counts = OrderedDict()
    for line_num in range(1, total_lines_in_file + 1):
        all_line_counts[line_num] = line_counts.get(line_num, 0)
    
    lines_with_code = [ln for ln, count in all_line_counts.items() if count > 0]

    # --- 3c. Identifier Statistics ---
    identifiers = OrderedDict()
    for tok in tokens:
        if tok['type'] == 'IDENTIFIER':
            name = tok['value']
            if name not in identifiers:
                identifiers[name] = {'freq': 0, 'lines': set()}
            identifiers[name]['freq'] += 1
            identifiers[name]['lines'].add(tok['line'])

    # Sort identifiers by frequency (descending)
    identifiers = OrderedDict(
        sorted(identifiers.items(), key=lambda x: (-x[1]['freq'], x[0]))
    )

    # --- 3d. Literal Statistics ---
    literals = OrderedDict()
    for tok in tokens:
        if tok['category'] == 'LITERAL':
            # Map internal type to user‑friendly literal type
            if tok['type'] == 'LITERAL_INTEGER':
                lit_type = 'INTEGER'
            elif tok['type'] == 'LITERAL_FLOAT':
                lit_type = 'FLOAT'
            elif tok['type'] == 'LITERAL_CHAR':
                lit_type = 'CHAR'
            elif tok['type'] == 'LITERAL_STRING':
                lit_type = 'STRING'
            else:
                lit_type = 'UNKNOWN'
            
            key = (tok['value'], lit_type)
            if key not in literals:
                literals[key] = {'freq': 0, 'lines': set()}
            literals[key]['freq'] += 1
            literals[key]['lines'].add(tok['line'])

    # Sort literals by type then by frequency
    type_priority = {'INTEGER': 1, 'FLOAT': 2, 'CHAR': 3, 'STRING': 4}
    literals = OrderedDict(
        sorted(literals.items(), 
               key=lambda x: (type_priority.get(x[0][1], 99), -x[1]['freq']))
    )

    # --- 3e. Overall Summary ---
    unique_types = len(type_info)
    code_lines = len(lines_with_code)
    empty_or_comment_lines = total_lines_in_file - code_lines

    # Find most / least frequent token types
    if type_info:
        most_freq_type = max(type_info.items(), key=lambda x: x[1]['count'])
        least_freq_type = min(type_info.items(), key=lambda x: x[1]['count'])
    else:
        most_freq_type = (None, {'count': 0})
        least_freq_type = (None, {'count': 0})

    # Tokens per line stats
    if lines_with_code:
        tokens_per_line = [line_counts[ln] for ln in lines_with_code]
        avg_tokens = sum(tokens_per_line) / len(tokens_per_line)
        max_line = max(lines_with_code, key=lambda ln: line_counts[ln])
        min_line = min(lines_with_code, key=lambda ln: line_counts[ln])
        max_tokens = line_counts[max_line]
        min_tokens = line_counts[min_line]
    else:
        avg_tokens = 0
        max_line = None
        min_line = None
        max_tokens = 0
        min_tokens = 0

    # --- 3f. Token Category Breakdown ---
    cat_counts = {'KEYWORD': 0, 'IDENTIFIER': 0, 'LITERAL': 0,
                  'OPERATOR': 0, 'SEPARATOR': 0, 'COMMENT': 0}
    for tok in tokens:
        cat_counts[tok['category']] += 1

    cat_percent = {
        cat: (count / total_tokens * 100) if total_tokens > 0 else 0
        for cat, count in cat_counts.items()
    }

    # --- 3g. Most Frequent Identifier ---
    most_freq_identifier = None
    most_freq_identifier_count = 0
    if identifiers:
        first_id = next(iter(identifiers.items()))
        most_freq_identifier = first_id[0]
        most_freq_identifier_count = first_id[1]['freq']

    # --- 3h. Most Frequent Literal ---
    most_freq_literal = None
    most_freq_literal_count = 0
    if literals:
        first_lit = next(iter(literals.items()))
        most_freq_literal = first_lit[0][0]
        most_freq_literal_count = first_lit[1]['freq']

    # Pack everything into one dictionary
    return {
        'total_tokens': total_tokens,
        'type_summary': sorted_types,
        'line_counts': all_line_counts,  # Now includes all lines
        'lines_with_code': lines_with_code,
        'identifiers': identifiers,
        'literals': literals,
        'unique_types': unique_types,
        'code_lines': code_lines,
        'empty_lines': empty_or_comment_lines,
        'most_frequent': most_freq_type,
        'least_frequent': least_freq_type,
        'avg_tokens': avg_tokens,
        'max_line': max_line,
        'max_tokens': max_tokens,
        'min_line': min_line,
        'min_tokens': min_tokens,
        'cat_counts': cat_counts,
        'cat_percent': cat_percent,
        'errors': errors,  # Lexical errors list
        'error_count': len(errors),
        'most_freq_identifier': most_freq_identifier,
        'most_freq_identifier_count': most_freq_identifier_count,
        'most_freq_literal': most_freq_literal,
        'most_freq_literal_count': most_freq_literal_count
    }