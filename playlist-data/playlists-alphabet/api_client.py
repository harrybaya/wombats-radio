import requests
import json
import time
import sys

# Import configuration
import config

def get_gemini_api_key():
    """Returns the globally loaded Gemini API key from config."""
    return config.GEMINI_API_KEY

def call_gemini_api(prompt_text, max_retries=3, backoff_factor=1.0):
    """Makes a call to the Gemini API with retry logic."""
    gemini_api_key = get_gemini_api_key()
    if gemini_api_key is None:
        print("Error: Gemini API Key not loaded in config.")
        return None

    headers = {
        'Content-Type': 'application/json',
    }
    url = f"{config.GEMINI_API_BASE_ENDPOINT}{config.GEMINI_API_MODEL_PATH}?key={gemini_api_key}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt_text}]}]
    })

    for attempt in range(max_retries):
        try:
            print(f"DEBUG: Calling Gemini API (Attempt {attempt+1}/{max_retries})...")
            response = requests.post(url, headers=headers, data=payload, timeout=90)
            response.raise_for_status() # Raises HTTPError for bad responses (4xx or 5xx)
            
            parsed_response = response.json()
            if 'candidates' in parsed_response and parsed_response['candidates']:
                if 'text' in parsed_response['candidates'][0]['content']['parts'][0]:
                    print(f"DEBUG: Gemini API call successful (Attempt {attempt+1}).")
                    return parsed_response['candidates'][0]['content']['parts'][0]['text']
                else:
                    print(f"Gemini API: 'text' part not found in candidate response for attempt {attempt+1}. Response: {parsed_response}")
                    if attempt < max_retries - 1:
                        time.sleep(backoff_factor * (2 ** attempt))
                    continue
            else:
                print(f"Gemini API: No candidates found in response for attempt {attempt+1}. Response: {parsed_response}")
                if attempt < max_retries - 1:
                    time.sleep(backoff_factor * (2 ** attempt))
                continue
        except requests.exceptions.HTTPError as http_err:
            print(f"HTTP error occurred: {http_err} for attempt {attempt+1}")
            print(f"Response body: {response.text}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.ConnectionError as conn_err:
            print(f"Connection error occurred: {conn_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.Timeout as timeout_err:
            print(f"Timeout error occurred: {timeout_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.RequestException as req_err:
            print(f"An unknown request error occurred: {req_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except json.JSONDecodeError as json_err:
            print(f"JSON decode error: {json_err}. Response was: {response.text} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except Exception as e:
            print(f"An unexpected error occurred during API call: {e} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
    print("Max retries reached. Failing API call.")
    return None

def parse_gemini_output(gemini_output_text):
    """Parses Gemini's key-value output into a dictionary."""
    result = {}
    if not gemini_output_text:
        return result
    
    # Use regex to robustly parse key-value pairs
    pattern = re.compile(r'([A-Z_]+):\s*(.*?)(?=\n[A-Z_]+:|\Z)', re.DOTALL)
    
    for match in pattern.finditer(gemini_output_text):
        key = match.group(1).strip()
        value = match.group(2).strip()
        result[key] = value
    
    return result

def call_gemini_for_validation(prompt_content, original_artist, original_song):
    """Constructs and sends the primary validation request to Gemini."""
    validation_request_text = f"""
{prompt_content}

ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}
"""
    raw_output = call_gemini_api(validation_request_text)
    if not raw_output:
        return None
    return parse_gemini_output(raw_output)

def call_gemini_for_prompt_update(current_prompt, original_artist, original_song, validation_result, user_explanation):
    """Constructs and sends the prompt update request to Gemini."""
    prompt_correction_request_text = f"""
You are an AI prompt engineer specializing in Python scripts that call APIs.
I am providing you with the current version of a prompt designed for an AI music data validator.
This validator recently made an incorrect correction, and the user has provided feedback.

Your task is to analyze the user's feedback, the original prompt, and the problematic validation result, then propose an improved version of the prompt that prevents similar mistakes in the future.
The goal is to make the validator more accurate and reliable based on the user's specific complaint.

---
Current Prompt:
\"\"\"
{current_prompt}
\"\"\"

---
Problematic Validation Input:
ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}

---
Problematic Validation Output (from previous Gemini run):
ORIGINAL_ARTIST: {validation_result.get('ORIGINAL_ARTIST', original_artist)}
CORRECTED_ARTIST: {validation_result.get('CORRECTED_ARTIST', original_artist)}
ORIGINAL_SONG: {validation_result.get('ORIGINAL_SONG', original_song)}
CORRECTED_SONG: {validation_result.get('CORRECTED_SONG', original_song)}
VERIFIED: {validation_result.get('VERIFIED', 'NO')}
NOTE: {validation_result.get('NOTE', 'No note from previous validation.')}
VERIFICATION_URL: {validation_result.get('VERIFICATION_URL', 'N/A')}

---
User's Explanation for Rejection:
{user_explanation}

---
Based on this, provide ONLY the full, corrected version of the prompt. Do not include any other text or explanation.
"""
    raw_output = call_gemini_api(prompt_correction_request_text)
    return raw_output # This function returns raw text, not parsed dict

def call_gemini_for_self_verification(prompt_content, original_artist, original_song, validation_result):
    """Constructs and sends the self-verification request to Gemini."""
    self_verification_request_text = f"""
You are an AI validator for music data. Your task is to verify the accuracy of a previously generated correction for an artist and song.
You must rigorously check the provided VERIFICATION_URL to ensure it explicitly and unequivocally supports the corrected artist and song combination.
If the URL is invalid, broken, or does not contain the claimed information, the verification fails.

---
Current Validation Rules (for context, do not modify these directly):
\"\"\"
{prompt_content}
\"\"\"

---
Original Input:
ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}

---
Proposed Correction (from primary validator):
ORIGINAL_ARTIST: {validation_result.get('ORIGINAL_ARTIST', original_artist)}
CORRECTED_ARTIST: {validation_result.get('CORRECTED_ARTIST', original_artist)}
ORIGINAL_SONG: {validation_result.get('ORIGINAL_SONG', original_song)}
CORRECTED_SONG: {validation_result.get('CORRECTED_SONG', original_song)}
VERIFIED: {validation_result.get('VERIFIED', 'NO')}
NOTE: {validation_result.get('NOTE', 'No note from primary validation.')}
VERIFICATION_URL: {validation_result.get('VERIFICATION_URL', 'N/A')}

---
Based on the provided Proposed Correction, especially critically examining the VERIFICATION_URL and its content, determine if the proposed correction is valid and truly verified.
You MUST return your decision in the following key-value format. Do not add any other text.

VERIFIED: [YES or NO]
NOTE: [A brief note explaining your verification decision. If NO, state why the verification failed (e.g., URL invalid, URL content does not match claim, information is ambiguous, original artist/song was correct and should not have been changed).]
"""
    raw_output = call_gemini_api(self_verification_request_text)
    if not raw_output:
        return None
    return parse_gemini_output(raw_output)
