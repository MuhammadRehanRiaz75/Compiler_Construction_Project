W++ Token Analyzer – Compiler Construction Task 1

1. Overview

This project implements a lexical analyzer (scanner) for the W++ programming language.  

It reads a W++ source file ('.wpp'), tokenizes the code according to the language specification, and produces a comprehensive statistical report displayed on a local web interface.



2\. Features

\- Tokenizes all W++ tokens: keywords, identifiers, literals, operators, separators.

\- Ignores comments (single-line '//' and multi-line '/\* \*/') and whitespace.

\- Generates a detailed HTML report containing:

&#x20; 1. Token Type Summary (category, type, quantity, percentage, line numbers)

&#x20; 2. Line-wise Token Distribution (tokens per source line)

&#x20; 3. Identifier Statistics (unique identifiers, frequency, lines)

&#x20; 4. Literal Statistics (literal value, type, frequency, lines)

&#x20; 5. Overall Summary (total tokens, unique types, most/least frequent token, average tokens per line)

&#x20; 6. Token Category Breakdown (keyword, identifier, literal, operator, separator, comment totals and percentages)

\- Web interface for file upload and instant report generation.



3\. Project Structure

WPP\_Token\_Analyzer

├── app.py                # Flask web application

├── scanner.py            # Lexer and statistics engine

├── requirements.txt      # Python dependencies

├── sample.wpp            # Sample W++ source file for testing

├─── test\_program.wpp      # Testing the .wpp program given in the task # 1 document

├── README.md             # This file

└── templates/

&#x20;   ├── index.html        # File upload page

&#x20;   └── report.html       # Statistical report template



4\. Technology

\- Python 3

\- Flask (lightweight web framework)

\- Regular expressions for token matching



5\. How to Run

\- Install Python 3 (if not already installed).

\- Open a terminal inside the project folder.

\- Install Flask:

&#x20;     bash

&#x20;  pip install flask

&#x20;  

\- Start the server:

&#x20;     bash

&#x20;  python app.py

&#x20;  

\- Open your browser and go to \*\*http://127.0.0.1:5000\*\*.

\- Upload a '.wpp' file (e.g., 'sample.wpp') and view the report.



6\. Tokenization Rules (W++ Language)

| Category   | Examples / Patterns                                                                                                  |

|------------|----------------------------------------------------------------------------------------------------------------------|

| Keywords   | `int`, `float`, `double`, `char`, `string`, `if`, `else`, `while`, `for`, `return`, `print`, `read`, `true`, `false` |

| Operators  | `=`, `+`, `-`, `\*`, `/`, `<`, `>`, `<=`, `>=`, `==`, `!=`, `\&\&`, `||`                                                |

| Separators | `;`, `,`, `(`, `)`, `{`, `}`                                                                                         |

| Literals   | Integer: `42`, `-17` \*\*Float\*\*: `3.14`, `-0.5` \*\*Char\*\*: `'A'`, `'\\n'` \*\*String\*\*: `"Hello"`, `"Line1\\nLine2"`   |

| Identifiers| Start with a letter or underscore, followed by letters/digits/underscores (not a keyword)                              |

| Comments   | `// single-line`, `/\* multi-line \*/` (ignored)                                                                       |



7\. Scanner Logic (`scanner.py`)

&#x20; 1. Token Specifications – A list of `(category, token\_type, regex)` rules ordered carefully:

&#x20;    - Comments and whitespace come first and are skipped (newlines are counted for line tracking).

&#x20;    - Keywords appear before identifiers to ensure correct recognition.

&#x20;    - Multi-character operators (`<=`, `>=`, `==`, etc.) are listed before single-character versions.

&#x20; 2. Master Regex – All rules are combined into one compiled regex using named groups.

&#x20; 3. Tokenize Function – Scans the source code from left to right:

&#x20;    - Finds the next token pattern, updates the current position.

&#x20;    - On a newline, increments the line counter.

&#x20;    - Otherwise, the token is saved with its category, type, lexeme, and line number.

&#x20; 4. Statistics Generation – Collects frequency, line distributions, identifier/literal details, and computes all required summary metrics.



8\. Report Format

The HTML report exactly matches the sample output shown in the assignment. It includes:

\- A main header with decorative lines.

\- All six statistical sections, each with its own header and decorative lines.

\- Columns: `Category`, `Token Type`, `Qty`, `%`, `Lines` (in token type summary).

\- A final “END OF REPORT” message.



9\. Sample Test File (`sample.wpp`)

A comprehensive W++ program that exercises all token types.  

Run it through the analyzer to see a complete report.



10\. Submission Checklist

\-  All source files present and runnable.

\-  `requirements.txt` contains `flask`.

\-  `sample.wpp` included for testing.

\-  Screenshots of the report captured and placed into a Word document.

\-  Assignment front page (from the provided PDF) is the first page of the Word document.

\-  Zip folder and Word file uploaded to the project link.



Author: \[Muhammad Rehan]  

Registration #: \[23-Cs-12]  





