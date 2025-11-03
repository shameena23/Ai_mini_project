from flask import Flask, render_template, request, jsonify, session
import random
import string

app = Flask(__name__)
# IMPORTANT: Set a secret key for session management
app.secret_key = 'your_super_secret_key_here'

# FIX 1: Expose the 'chr' function to Jinja2 templates
app.jinja_env.globals.update(chr=chr)

# --- AI and Dictionary Setup ---
DICTIONARY = [
    "APPLE", "BANANA", "ORANGE", "GRAPE", "MANGO", 
    "LEMON", "CHERRY", "PEAR", "PLUM", "KIWI", "COMPUTER", 
    "PYTHON", "FLASK", "JAVASCRIPT", "JINJA", "ZEPHYR",
    "JAZZY", "WALTZ", "QUICKLY", "VOXEL", "KAYAK"
]
MAX_MISTAKES = 7

# Global English Letter Frequency for less "perfect" AI early guesses
GLOBAL_FREQUENCY = [
    'E', 'T', 'A', 'O', 'I', 'N', 'S', 'H', 'R', 'D', 'L', 'C', 'U', 'M', 
    'W', 'F', 'G', 'Y', 'P', 'B', 'V', 'K', 'J', 'X', 'Q', 'Z'
]

# --- Game State Initialization ---

def init_game():
    """Initializes or resets the game state in the session."""
    target_word = random.choice(DICTIONARY).upper()
    session['target_word'] = target_word
    # ROBUST FIX: Initialize as a list, which is JSON serializable
    session['guessed_letters'] = [] 
    session['mistakes'] = 0
    session['word_pattern'] = ["_"] * len(target_word)
    session['status'] = 'playing'
    session['possible_words'] = DICTIONARY[:]
    session.modified = True

# --- Core Game Functions ---

def update_word_pattern(word, pattern, letter):
    """Updates the visible word pattern with a correctly guessed letter."""
    new_pattern = list(pattern)
    for i, char in enumerate(word):
        if char == letter:
            new_pattern[i] = letter
    return new_pattern

def get_game_status(word, mistakes, pattern):
    """Determines the current status of the game."""
    if mistakes >= MAX_MISTAKES:
        return 'lost'
    if "_" not in pattern:
        return 'won'
    return 'playing'

# --- AI Heuristic Search Function ---

def calculate_ai_guess(possible_words, guessed_letters_set, current_pattern):
    """
    Filters the dictionary and calculates the frequency of unguessed letters.
    The function now accepts a guessed_letters_set for internal efficiency but does not modify the session.
    """
    word_length = len(current_pattern)
    filtered_words = []
    
    # 1. Filter the word list
    for word in possible_words:
        if len(word) != word_length:
            continue
        
        pattern_match = True
        for i in range(word_length):
            if current_pattern[i] != '_' and current_pattern[i] != word[i]:
                pattern_match = False
                break
            if word[i] in guessed_letters_set and word[i] not in current_pattern:
                pattern_match = False
                break
        
        if pattern_match:
            filtered_words.append(word)

    session['possible_words'] = filtered_words

    # 2. Heuristic Choice: Use global frequency when the pattern is mostly blank
    revealed_count = sum(1 for char in current_pattern if char != '_')
    
    if revealed_count < 2 or len(filtered_words) > 5:
        top_guesses = []
        for letter in GLOBAL_FREQUENCY:
            if letter not in guessed_letters_set:
                top_guesses.append(letter) 
                if len(top_guesses) >= 3:
                    break
        
        if len(top_guesses) == 3:
            return [(top_guesses[0], 35), (top_guesses[1], 30), (top_guesses[2], 25)]
        elif len(top_guesses) == 2:
            return [(top_guesses[0], 50), (top_guesses[1], 40)]
        elif len(top_guesses) == 1:
            return [(top_guesses[0], 90)]
    
    # 3. Word-Specific Frequency (Used for advanced game state)
    letter_counts = {letter: 0 for letter in string.ascii_uppercase}
    for word in filtered_words:
        for letter in set(word): 
            if letter not in guessed_letters_set:
                letter_counts[letter] += 1
    
    sorted_guesses = sorted(letter_counts.items(), key=lambda item: item[1], reverse=True)
    
    top_guesses = [
        (letter, count) for letter, count in sorted_guesses 
        if count > 0 and letter not in guessed_letters_set
    ][:3]
    
    total_count = sum(count for _, count in top_guesses)

    if total_count == 0:
        return []

    return [
        (letter, round((count / total_count) * 100))
        for letter, count in top_guesses
    ]


# --- Flask Routes (Using lists for stability) ---

@app.route('/')
def index():
    """Initial route: Initializes the game and renders the main page."""
    
    if 'target_word' not in session or session.get('status') in ['won', 'lost']:
        init_game()
    
    # Use a set temporarily for AI calculation efficiency
    guessed_set = set(session['guessed_letters']) 

    ai_guesses = calculate_ai_guess(
        session['possible_words'], 
        guessed_set, 
        session['word_pattern']
    )
    
    # The session variable is already a list, so no explicit conversion is strictly necessary, 
    # but we ensure it is clean and sorted.
    session['guessed_letters'] = sorted(list(session['guessed_letters']))
    session.modified = True

    return render_template('index.html', 
        pattern=" ".join(session['word_pattern']),
        mistakes=session['mistakes'],
        max_mistakes=MAX_MISTAKES,
        guessed_letters=session['guessed_letters'], 
        ai_guesses=ai_guesses,
        target_word=session['target_word'] if session['status'] != 'playing' else None 
    )

@app.route('/guess', methods=['POST'])
def guess():
    """Handles a user's letter guess."""
    if session.get('status') != 'playing':
        return jsonify({'error': 'Game over. Start a new game.'}), 400

    letter = request.json.get('letter', '').upper()
    
    # Use a set for efficient check/add logic
    guessed_set = set(session.get('guessed_letters', [])) 

    if not letter or letter in guessed_set:
        return jsonify({'error': 'Invalid or already guessed letter.'}), 400
    
    guessed_set.add(letter) # Add to the temporary set
    target_word = session['target_word']
    
    if letter in target_word:
        session['word_pattern'] = update_word_pattern(
            target_word, 
            session['word_pattern'], 
            letter
        )
    else:
        session['mistakes'] += 1

    session['status'] = get_game_status(
        target_word, 
        session['mistakes'], 
        session['word_pattern']
    )
    
    ai_guesses = calculate_ai_guess(
        session['possible_words'], 
        guessed_set, 
        session['word_pattern']
    )
    
    # ROBUST FIX: Convert the temporary set back to the list and save it.
    session['guessed_letters'] = sorted(list(guessed_set)) 

    response_data = {
        'pattern': " ".join(session['word_pattern']),
        'mistakes': session['mistakes'],
        'status': session['status'],
        'guessed_letters': session['guessed_letters'],
        'ai_guesses': ai_guesses,
        'target_word': target_word if session['status'] != 'playing' else None
    }
    
    session.modified = True
    
    return jsonify(response_data)

@app.route('/new_game', methods=['POST'])
def new_game():
    """Resets the game state."""
    init_game()
    return jsonify({'status': 'new game started'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)