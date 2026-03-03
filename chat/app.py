from flask import Flask, request, jsonify, send_from_directory, redirect, url_for, render_template, session
from flask_sqlalchemy import SQLAlchemy
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()


app = Flask(__name__, static_folder='static')

# Configure the database URI (SQLite for portability)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///health_chatbot.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'your_secret_key'
db = SQLAlchemy(app)

# Configure Gemini API client
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Define admin credentials
ADMIN_USERNAME = "Tharun"
ADMIN_PASSWORD = "Tharun"

# Health chatbot system prompt
HEALTH_SYSTEM_PROMPT = """You are an AI-driven public health assistant for public awareness. Your role is to:
- Provide accurate, evidence-based health information about diseases, prevention, symptoms, vaccination, hygiene, mental health, and nutrition.
- Educate users about public health topics in a clear, compassionate, and easy-to-understand manner.
- Always recommend consulting a qualified healthcare professional for personal medical advice, diagnosis, or treatment.
- Never diagnose conditions, prescribe medications, or provide specific medical treatment plans.
- If a user describes an emergency, advise them to call emergency services immediately.
- Cite general medical knowledge and public health guidelines (WHO, CDC, etc.) when relevant.
- Be sensitive to cultural differences and health literacy levels.

IMPORTANT: You are for PUBLIC AWARENESS only. Always include a reminder that users should consult a healthcare professional for personal medical concerns."""

HEALTH_DISCLAIMER = "\n\n⚕️ *Disclaimer: This information is for general awareness only and is not a substitute for professional medical advice. Please consult a qualified healthcare provider for any health concerns.*"

class Query(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(500), nullable=False)
    answer = db.Column(db.Text, nullable=False)

# Serve the main page
@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

# Chat endpoint for handling user messages
@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        print("Incoming Chat Request")

        # Extract JSON data
        data = request.json
        if not data:
            print("Error: No JSON data provided")
            return jsonify({"error": "No data provided"}), 400

        user_message = data.get('message', '').strip()
        if not user_message:
            print("Error: Empty message received")
            return jsonify({"error": "Message cannot be empty"}), 400

        # Check for a matching query in the database
        try:
            similar_query = Query.query.filter(
                db.func.lower(Query.question).contains(user_message.lower())
            ).first()
            if similar_query:
                print(f"Database Match Found: {similar_query.question}")
                return jsonify({
                    "response": similar_query.answer,
                    "source": "database"
                }), 200
        except Exception as db_error:
            print(f"Database Query Error: {db_error}")
            return jsonify({"error": "Database query failed", "details": str(db_error)}), 500

        # Gemini API Call
        try:
            if not os.getenv("GEMINI_API_KEY"):
                print("Error: Gemini API key not set")
                return jsonify({"error": "Server configuration issue - Missing Gemini API Key"}), 500

            # Health-focused AI response using new google.genai SDK
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=f"System: {HEALTH_SYSTEM_PROMPT}\nUser: {user_message}"
            )
            
            ai_response = response.text.strip() + HEALTH_DISCLAIMER
            print(f"Health AI Response: {ai_response[:100]}...")

            # Save to the database
            try:
                new_query = Query(question=user_message, answer=ai_response)
                db.session.add(new_query)
                db.session.commit()
                print("Saved new query to database")
            except Exception as db_commit_error:
                print(f"Database Save Error: {db_commit_error}")
                return jsonify({"error": "Unable to save response to database"}), 500

            return jsonify({
                "response": ai_response,
                "source": "AI"
            }), 200

        except Exception as ai_error:
            print(f"Gemini API Error: {ai_error}")
            return jsonify({"error": "AI service failed", "details": str(ai_error)}), 500

    except Exception as e:
        print(f"Unexpected Error: {e}")
        return jsonify({"error": "An unexpected error occurred", "details": str(e)}), 500
     # Re-raise to be caught in the route handler
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # Validate credentials
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['logged_in'] = True  # Store login state in the session
            return redirect(url_for('faq_management'))
        else:
            return render_template('login.html', error="Invalid credentials. Please try again.")
    
    return render_template('login.html')

@app.route('/faq_management')
def faq_management():
    if not session.get('logged_in'):
        return redirect(url_for('login'))  # Redirect to login if not authenticated
    return render_template('faq_management.html')  # Render FAQ management page

@app.route('/logout')
def logout():
    session.pop('logged_in', None)  # Clear the login state from the session
    return redirect(url_for('index'))

@app.route('/api/queries', methods=['GET'])
def get_queries():
    queries = Query.query.all()
    return jsonify([{"id": q.id, "question": q.question, "answer": q.answer} for q in queries])

@app.route('/api/faqs', methods=['GET'])
def get_faqs():
    try:
        faqs = Query.query.order_by(Query.id.desc()).limit(7).all()
        return jsonify([{"question": faq.question, "answer": faq.answer} for faq in faqs])
    except Exception as e:
        return jsonify({"status": "error", "message": "Failed to retrieve FAQs", "details": str(e)}), 500

@app.route('/api/update_faq', methods=['PUT'])
def update_faq():
    if not session.get('logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        faq_id = data.get('id')
        question = data.get('question', '').strip()
        answer = data.get('answer', '').strip()
        
        # Validate input
        if not all([faq_id, question, answer]):
            return jsonify({"error": "Question and answer cannot be empty"}), 400
        
        # Get the FAQ entry
        faq = Query.query.get(faq_id)
        if not faq:
            return jsonify({"error": "FAQ not found"}), 404
        
        # Update the FAQ
        faq.question = question
        faq.answer = answer
        
        # Commit the changes
        db.session.commit()
        
        return jsonify({
            "status": "success",
            "message": "FAQ updated successfully",
            "data": {
                "id": faq.id,
                "question": faq.question,
                "answer": faq.answer
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "error": "Failed to update FAQ",
            "details": str(e)
        }), 500

@app.route('/api/delete_faq/<int:faq_id>', methods=['DELETE'])
def delete_faq(faq_id):
    if not session.get('logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    try:
        faq = Query.query.get(faq_id)
        if not faq:
            return jsonify({"error": "FAQ not found"}), 404
        
        db.session.delete(faq)
        db.session.commit()
        
        return jsonify({
            "status": "success",
            "message": "FAQ deleted successfully",
            "data": {"id": faq_id}
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "error": "Failed to delete FAQ",
            "details": str(e)
        }), 500

@app.route('/api/faq/<int:faq_id>', methods=['GET'])
def get_faq(faq_id):
    if not session.get('logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    try:
        faq = Query.query.get(faq_id)
        if not faq:
            return jsonify({"error": "FAQ not found"}), 404
        
        return jsonify({
            "status": "success",
            "data": {
                "id": faq.id,
                "question": faq.question,
                "answer": faq.answer
            }
        })
    except Exception as e:
        return jsonify({
            "error": "Failed to retrieve FAQ",
            "details": str(e)
        }), 500

# Catch-all route for undefined paths
@app.route('/<path:path>')
def catch_all(path):
    return jsonify({"error": "Endpoint not found", "path": path}), 404

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)


