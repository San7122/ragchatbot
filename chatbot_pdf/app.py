from flask import Flask, render_template, request, jsonify
import PyPDF2
import requests
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['ALLOWED_EXTENSIONS'] = {'pdf'}

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Global variable to store current PDF text
current_pdf_text = ""

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def extract_pdf_text(pdf_path, max_pages=5):
    """Extract text from first N pages of PDF"""
    text = ""
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            total_pages = min(len(pdf_reader.pages), max_pages)
            
            for page_num in range(total_pages):
                page = pdf_reader.pages[page_num]
                text += page.extract_text() + "\n"
        
        return text.strip()
    except Exception as e:
        return f"Error extracting PDF: {str(e)}"

def query_lm_studio(question, context, max_tokens=200):
    """Query LM Studio local API"""
    try:
        # LM Studio API endpoint
        url = "http://localhost:1234/v1/chat/completions"
        
        # Construct prompt with context
        prompt = f"""You are a helpful assistant that answers questions based on the provided document context.

Document Context:
{context[:3000]}

Question: {question}

Provide a concise answer (maximum 150 words) based only on the information in the document context. If the answer is not in the context, say so."""

        payload = {
            "model": "local-model",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant that answers questions about documents accurately and concisely."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
            "max_tokens": max_tokens,
            "stream": False
        }
        
        response = requests.post(url, json=payload, timeout=180)
        response.raise_for_status()
        
        result = response.json()
        answer = result['choices'][0]['message']['content'].strip()
        return answer
        
    except requests.exceptions.ConnectionError:
        return "Error: Cannot connect to LM Studio. Please ensure LM Studio is running on localhost:1234"
    except requests.exceptions.Timeout:
        return "Error: Request timed out. The model might be taking too long to respond."
    except Exception as e:
        return f"Error querying LM Studio: {str(e)}"

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_pdf():
    global current_pdf_text
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Extract text from PDF
        current_pdf_text = extract_pdf_text(filepath)
        
        # Clean up uploaded file
        os.remove(filepath)
        
        if current_pdf_text.startswith("Error"):
            return jsonify({'error': current_pdf_text}), 500
        
        word_count = len(current_pdf_text.split())
        return jsonify({
            'success': True,
            'message': f'PDF uploaded successfully. Extracted {word_count} words.',
            'preview': current_pdf_text[:200] + '...' if len(current_pdf_text) > 200 else current_pdf_text
        })
    
    return jsonify({'error': 'Invalid file type. Only PDF files are allowed.'}), 400

@app.route('/ask', methods=['POST'])
def ask_question():
    global current_pdf_text
    
    if not current_pdf_text:
        return jsonify({'error': 'Please upload a PDF first'}), 400
    
    data = request.get_json()
    question = data.get('question', '').strip()
    
    if not question:
        return jsonify({'error': 'Please provide a question'}), 400
    
    # Query LM Studio with the question and PDF context
    answer = query_lm_studio(question, current_pdf_text)
    
    return jsonify({
        'question': question,
        'answer': answer
    })

@app.route('/clear', methods=['POST'])
def clear_pdf():
    global current_pdf_text
    current_pdf_text = ""
    return jsonify({'success': True, 'message': 'PDF cleared successfully'})

if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Starting PDF QA Chatbot...")
    print("=" * 50)
    print("📍 Server will run on: http://localhost:5000")
    print("📍 Make sure LM Studio server is running on: http://localhost:1234")
    print("=" * 50)
    app.run(debug=True, port=5000, host='127.0.0.1')