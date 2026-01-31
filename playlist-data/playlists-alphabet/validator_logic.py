# Import necessary modules
import api_client
import file_manager
import config # For global constants like PROMPT_FILE_NAME

def run_single_validation(prompt_content, original_artist, original_song):
    """
    Runs the primary AI validation for a single artist-song pair.
    Returns a dictionary of the validation result (parsed Gemini output).
    """
    validation_result = {} # Initialize to ensure it's always defined
    
    raw_validation_output = api_client.call_gemini_for_validation(prompt_content, original_artist, original_song)
    
    if not raw_validation_output:
        print(f"API call failed for initial validation for: {original_artist} - {original_song}")
        # Return default unverified state on API call failure
        validation_result = {
            'ORIGINAL_ARTIST': original_artist, 'CORRECTED_ARTIST': original_artist,
            'ORIGINAL_SONG': original_song, 'CORRECTED_SONG': original_song,
            'VERIFIED': 'NO', 'NOTE': 'API call failed during primary validation. No verification.', 'VERIFICATION_URL': ''
        }
    else:
        validation_result = api_client.parse_gemini_output(raw_validation_output)
        
        # Ensure all expected keys are present with defaults
        validation_result.setdefault('ORIGINAL_ARTIST', original_artist)
        validation_result.setdefault('CORRECTED_ARTIST', original_artist)
        validation_result.setdefault('ORIGINAL_SONG', original_song)
        validation_result.setdefault('CORRECTED_SONG', original_song)
        validation_result.setdefault('VERIFIED', 'NO')
        validation_result.setdefault('NOTE', 'Validation process issue or missing data.')
        validation_result.setdefault('VERIFICATION_URL', '')

        print(f"Initial AI Suggestion:\n{json.dumps(validation_result, indent=2)}")
    
    return validation_result

def run_ai_self_verification(prompt_content, original_artist, original_song, primary_validation_result):
    """
    Runs the secondary AI self-verification for a primary validation result.
    Returns a dictionary with 'VERIFIED' (YES/NO) and 'NOTE' from the secondary AI.
    """
    raw_self_verification_output = api_client.call_gemini_for_self_verification(
        prompt_content, original_artist, original_song, primary_validation_result
    )
    
    if not raw_self_verification_output:
        print("API call failed for AI self-verification. Defaulting to NO verification.")
        return {'VERIFIED': 'NO', 'NOTE': 'AI self-verification API call failed.'}
    
    ai_verification_result = api_client.parse_gemini_output(raw_self_verification_output)
    
    ai_verification_result.setdefault('VERIFIED', 'NO')
    ai_verification_result.setdefault('NOTE', 'Could not parse verification note.')

    print(f"AI Self-Verification Result: {ai_verification_result.get('VERIFIED')}")
    print(f"AI Self-Verification Note: {ai_verification_result.get('NOTE')}")

    return ai_verification_result

def update_prompt_with_feedback(current_prompt, original_artist, original_song, validation_result, user_explanation):
    """
    Calls Gemini to generate a new prompt based on user feedback and saves it.
    Returns True if the prompt was successfully updated on disk, False otherwise.
    """
    new_prompt_text = api_client.call_gemini_for_prompt_update(
        current_prompt, original_artist, original_song, validation_result, user_explanation
    )
    
    if new_prompt_text:
        if file_manager.archive_file(config.PROMPT_FILE_NAME, current_prompt) and \
           file_manager.write_file_content(config.PROMPT_FILE_NAME, new_prompt_text):
            print("Prompt.txt successfully updated based on user feedback.")
            return new_prompt_text # Return the new prompt content
        else:
            print("Failed to save new prompt. The prompt will not be updated for subsequent entries.")
            return None
    else:
        print("Gemini API failed to generate a new prompt. Prompt will not be updated.")
        return None
