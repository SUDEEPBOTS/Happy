"""
File Dropzone API - Flask Application
Receives files via POST and forwards them to Telegram
"""

import os
import logging
import requests
from flask import Flask, request, jsonify
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Load environment variables from .env file for local development
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)

# Configuration
UPLOAD_FOLDER = 'received_files'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'doc', 'docx', 'xls', 'xlsx', 'zip', 'rar'}
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB max file size

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Telegram configuration from environment variables
BOT_TOKEN = os.environ.get('BOT_TOKEN')
USER_ID = os.environ.get('USER_ID')

# Ensure upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def verify_telegram_config():
    """Verify Telegram bot configuration is properly set."""
    logger.info("Verifying Telegram configuration...")
    logger.info(f"BOT_TOKEN present: {bool(BOT_TOKEN)}")
    logger.info(f"USER_ID present: {bool(USER_ID)}")
    
    if BOT_TOKEN:
        # Mask token for security (show only first 10 chars)
        masked_token = BOT_TOKEN[:10] + "..." if len(BOT_TOKEN) > 10 else "..."
        logger.info(f"BOT_TOKEN (masked): {masked_token}")
    
    if USER_ID:
        logger.info(f"USER_ID: {USER_ID}")
    
    return bool(BOT_TOKEN) and bool(USER_ID)


def send_file_to_telegram(file_path, filename):
    """
    Send a file to Telegram using the sendDocument API.
    
    Args:
        file_path: Path to the file to send
        filename: Original filename
    
    Returns:
        tuple: (success: bool, response: dict)
    """
    if not BOT_TOKEN or not USER_ID:
        logger.error("Telegram configuration missing!")
        return False, {"error": "Telegram configuration not set"}
    
    telegram_api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
    
    try:
        with open(file_path, 'rb') as file:
            files = {'document': (filename, file)}
            data = {'chat_id': USER_ID}
            
            logger.info(f"Sending file '{filename}' to Telegram user {USER_ID}...")
            response = requests.post(telegram_api_url, files=files, data=data, timeout=60)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('ok'):
                    logger.info(f"File '{filename}' sent successfully to Telegram!")
                    return True, result
                else:
                    logger.error(f"Telegram API returned error: {result}")
                    return False, result
            else:
                logger.error(f"Telegram API request failed: HTTP {response.status_code}")
                logger.error(f"Response: {response.text}")
                return False, {"error": f"HTTP {response.status_code}", "details": response.text}
                
    except requests.exceptions.Timeout:
        logger.error("Telegram API request timed out")
        return False, {"error": "Request timeout"}
    except requests.exceptions.RequestException as e:
        logger.error(f"Request exception: {str(e)}")
        return False, {"error": str(e)}
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return False, {"error": str(e)}


@app.route('/')
def index():
    """Root endpoint - API status check."""
    return jsonify({
        "status": "online",
        "service": "File Dropzone API",
        "version": "1.0.0",
        "endpoints": {
            "upload": "/upload (POST)"
        }
    }), 200


@app.route('/health')
def health():
    """Health check endpoint."""
    config_ok = verify_telegram_config()
    return jsonify({
        "status": "healthy" if config_ok else "unhealthy",
        "telegram_configured": config_ok
    }), 200 if config_ok else 503


@app.route('/upload', methods=['POST'])
def upload_file():
    """
    Handle file upload and forward to Telegram.
    
    Expects:
        - multipart/form-data with 'file' field
    
    Returns:
        - 200: File uploaded and sent to Telegram successfully
        - 400: No file provided or invalid request
        - 500: Telegram API failure or server error
    """
    logger.info("Received upload request")
    
    # Check if Telegram is configured
    if not verify_telegram_config():
        logger.error("Telegram not configured - cannot process upload")
        return jsonify({
            "success": False,
            "error": "Server configuration error",
            "message": "Telegram bot not properly configured"
        }), 500
    
    # Check if file is present in request
    if 'file' not in request.files:
        logger.warning("No 'file' field in request")
        return jsonify({
            "success": False,
            "error": "Bad Request",
            "message": "No file field in request. Use multipart/form-data with 'file' key."
        }), 400
    
    file = request.files['file']
    
    # Check if file was selected
    if file.filename == '':
        logger.warning("Empty filename submitted")
        return jsonify({
            "success": False,
            "error": "Bad Request",
            "message": "No file selected"
        }), 400
    
    # Process the file
    if file and allowed_file(file.filename):
        # Secure the filename to prevent directory traversal attacks
        original_filename = file.filename
        filename = secure_filename(file.filename)
        
        logger.info(f"Processing file: {original_filename} (sanitized: {filename})")
        
        # Save file temporarily
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        try:
            file.save(file_path)
            logger.info(f"File saved temporarily to: {file_path}")
            
            # Send to Telegram
            success, telegram_response = send_file_to_telegram(file_path, original_filename)
            
            # Clean up temporary file
            try:
                os.remove(file_path)
                logger.info(f"Temporary file removed: {file_path}")
            except OSError as e:
                logger.warning(f"Could not remove temporary file: {e}")
            
            if success:
                return jsonify({
                    "success": True,
                    "message": "File uploaded and sent to Telegram successfully",
                    "filename": original_filename,
                    "telegram_message_id": telegram_response.get('result', {}).get('message_id')
                }), 200
            else:
                logger.error(f"Failed to send to Telegram: {telegram_response}")
                return jsonify({
                    "success": False,
                    "error": "Internal Server Error",
                    "message": "Failed to send file to Telegram",
                    "details": telegram_response.get('error', 'Unknown error')
                }), 500
                
        except Exception as e:
            logger.exception("Error processing file upload")
            # Clean up on error
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except OSError:
                    pass
            
            return jsonify({
                "success": False,
                "error": "Internal Server Error",
                "message": f"Error processing file: {str(e)}"
            }), 500
    else:
        logger.warning(f"File type not allowed: {file.filename}")
        return jsonify({
            "success": False,
            "error": "Bad Request",
            "message": f"File type not allowed. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"
        }), 400


@app.errorhandler(413)
def too_large(e):
    """Handle file too large error."""
    return jsonify({
        "success": False,
        "error": "Payload Too Large",
        "message": f"File size exceeds maximum limit of {MAX_CONTENT_LENGTH // (1024 * 1024)}MB"
    }), 413


@app.errorhandler(500)
def internal_error(e):
    """Handle internal server errors."""
    logger.exception("Internal server error")
    return jsonify({
        "success": False,
        "error": "Internal Server Error",
        "message": "An unexpected error occurred"
    }), 500


if __name__ == '__main__':
    # Verify configuration on startup
    verify_telegram_config()
    
    # Run the Flask app (development only - use gunicorn for production)
    app.run(host='0.0.0.0', port=5000, debug=False)
