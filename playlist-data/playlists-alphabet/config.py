import os

# --- File Names ---
PROMPT_FILE_NAME = 'prompt.txt'
API_KEY_FILE = 'key.txt' # File containing your Gemini API Key

# --- Gemini API Configuration ---
# IMPORTANT: Ensure these match your Gemini API endpoint structure and chosen model
GEMINI_API_BASE_ENDPOINT = 'https://generativelanguage.googleapis.com' 
GEMINI_API_MODEL_PATH = '/v1beta/models/gemini-2.5-pro:generateContent' # Using gemini-2.5-pro as requested

# Global variable for API Key (will be loaded from file)
GEMINI_API_KEY = None # This will be set by main_runner.py
