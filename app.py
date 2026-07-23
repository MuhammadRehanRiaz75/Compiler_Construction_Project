from flask import Flask, request, render_template, jsonify, redirect, url_for, session
import scanner
import parser as parser_module   # parser.py file
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'change-me-to-a-random-string-123'
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ------------------ Disable caching ------------------
@app.after_request
def add_no_cache_headers(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ------------------ Scanner helper ------------------
def get_stats():
    filepath = session.get('current_file')
    if not filepath or not os.path.exists(filepath):
        raise RuntimeError("No file found")
    with open(filepath, 'r', encoding='utf-8') as f:
        source = f.read()
    tokens = scanner.tokenize(source)
    total_lines = source.count('\n')
    if not source.endswith('\n'):
        total_lines += 1
    stats = scanner.generate_statistics(tokens, total_lines)
    return stats, session.get('filename', 'unknown.wpp')

# ================== HOME PAGE ==================
@app.route('/')
def home():
    return render_template('home.html')

# ================== SCANNER ROUTES ==================
@app.route('/upload')
def upload_page():
    return render_template('upload.html')

@app.route('/analyze', methods=['POST'])
def analyze():
    if 'file' not in request.files:
        return "No file part", 400
    file = request.files['file']
    if file.filename == '':
        return "No selected file", 400
    if not file.filename.endswith('.wpp'):
        return "Only .wpp files allowed", 400

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(filepath)
    session['current_file'] = filepath
    session['filename'] = file.filename
    return redirect(url_for('report', _t=datetime.now().timestamp()))

@app.route('/report')
def report():
    try:
        filepath = session.get('current_file')
        if not filepath or not os.path.exists(filepath):
            return redirect(url_for('upload_page'))
        
        with open(filepath, 'r', encoding='utf-8') as f:
            source = f.read()
        
        tokens, errors = scanner.tokenize(source)
        total_lines = source.count('\n')
        if not source.endswith('\n'):
            total_lines += 1
        stats = scanner.generate_statistics(tokens, total_lines, errors)
        
        return render_template('result.html',
                               stats=stats,
                               filename=session.get('filename', 'unknown.wpp'),
                               filepath=filepath,
                               now=datetime.now().timestamp())
    except Exception as e:
        return redirect(url_for('upload_page'))


@app.route('/refresh')
def refresh():
    return redirect(url_for('report', _t=datetime.now().timestamp()))

# Individual section refreshes (AJAX)
@app.route('/section/token')
def section_token():
    stats, _ = get_stats()
    return render_template('_token_summary.html', stats=stats, now=datetime.now().timestamp())

@app.route('/section/line')
def section_line():
    stats, _ = get_stats()
    return render_template('_line_distribution.html', stats=stats, now=datetime.now().timestamp())

@app.route('/section/ident')
def section_ident():
    stats, _ = get_stats()
    return render_template('_identifier_stats.html', stats=stats, now=datetime.now().timestamp())

@app.route('/section/lit')
def section_lit():
    stats, _ = get_stats()
    return render_template('_literal_stats.html', stats=stats, now=datetime.now().timestamp())

@app.route('/section/summary')
def section_summary():
    stats, _ = get_stats()
    return render_template('_summary_stats.html', stats=stats, now=datetime.now().timestamp())

@app.route('/section/cat')
def section_cat():
    stats, _ = get_stats()
    return render_template('_category_breakdown.html', stats=stats, now=datetime.now().timestamp())

# ================== PARSER ROUTES ==================
@app.route('/parser')
def parser_page():
    return redirect(url_for('scanner_page'))

@app.route('/parse', methods=['POST'])
def parse_file():
    if 'file' not in request.files:
        return "No file part", 400
    file = request.files['file']
    if file.filename == '':
        return "No selected file", 400
    if not file.filename.endswith('.wpp'):
        return "Only .wpp files allowed", 400

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'parser_' + file.filename)
    file.save(filepath)
    session['parser_file'] = filepath
    session['parser_filename'] = file.filename

    with open(filepath, 'r', encoding='utf-8') as f:
        source = f.read()

    p = parser_module.Parser(source)
    errors = p.parse()
    try:
        tokens, _ = scanner.tokenize(source)  # ← UNPACK TUPLE
    except:
        tokens = []

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        report_url = url_for('parser_report', _t=datetime.now().timestamp())
        return {'redirect': report_url}

    return render_template('parser_result.html',
                           errors=errors,
                           filename=file.filename,
                           tokens=tokens,
                           main_found=p.main_found,
                           main_return_type=p.main_return_type,
                           symbol_table=p.symbol_table)


@app.route('/parser_report')
def parser_report():
    filepath = session.get('parser_file')
    if not filepath or not os.path.exists(filepath):
        return redirect(url_for('parser_page'))
    with open(filepath, 'r', encoding='utf-8') as f:
        source = f.read()
    p = parser_module.Parser(source)
    errors = p.parse()
    try:
        tokens, _ = scanner.tokenize(source)  # ← UNPACK TUPLE
    except:
        tokens = []
    return render_template('parser_result.html',
                           errors=errors,
                           filename=session.get('parser_filename',''),
                           tokens=tokens,
                           main_found=p.main_found,
                           main_return_type=p.main_return_type,
                           symbol_table=p.symbol_table)

@app.route('/scanner/analyze', methods=['POST'])
def scanner_analyze_ajax():
    """API endpoint for live scanner analysis"""
    data = request.get_json()
    source_code = data.get('code', '')
    
    try:
        tokens, errors = scanner.tokenize(source_code)  # Must unpack tuple
        total_lines = source_code.count('\n')
        if not source_code.endswith('\n'):
            total_lines += 1
        stats = scanner.generate_statistics(tokens, total_lines, errors)
        
        stats_html = render_template('scanner_stats_partial.html', stats=stats)
        
        return jsonify({
            'success': True,
            'html': stats_html,
            'error_count': len(errors)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'html': f'<div class="error-box">Error: {str(e)}</div>'
        })


@app.route('/scanner')
def scanner_page():
    return render_template('scanner_editor.html')


# ================== SCANNER TO PARSER BRIDGE ==================
@app.route('/scanner/save-for-parser', methods=['POST'])
def save_for_parser():
    """Save code from scanner editor for parsing"""
    data = request.get_json()
    code = data.get('code', '')
    
    if not code.strip():
        return jsonify({'success': False, 'message': 'No code provided'})
    
    # Save to a temporary file
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'scanner_to_parser.wpp')
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(code)
    
    session['parser_file'] = filepath
    session['parser_filename'] = 'scanner_code.wpp'
    
    return jsonify({'success': True})

@app.route('/scanner/parser-report')
def scanner_parser_report():
    """Show parser report for code from scanner editor"""
    filepath = session.get('parser_file')
    if not filepath or not os.path.exists(filepath):
        return redirect(url_for('scanner_page'))
    
    with open(filepath, 'r', encoding='utf-8') as f:
        source = f.read()
    
    p = parser_module.Parser(source)
    errors = p.parse()
    
    try:
        tokens, _ = scanner.tokenize(source)  # ← UNPACK TUPLE
    except:
        tokens = []
    
    return render_template('parser_result.html',
                           errors=errors,
                           filename=session.get('parser_filename', 'scanner_code.wpp'),
                           tokens=tokens,
                           main_found=p.main_found,
                           main_return_type=p.main_return_type,
                           symbol_table=p.symbol_table)


# ================== EXIT APP ROUTE ==================
@app.route('/exit')
def exit_app():
    import os
    import subprocess
    try:
        # Terminate chrome.exe processes on Windows to close browser
        subprocess.Popen('taskkill /F /IM chrome.exe', shell=True)
    except:
        pass
    # Exit Python Flask server
    os._exit(0)


# ================== START SERVER ==================
if __name__ == '__main__':
    app.run(debug=True)

