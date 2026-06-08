from flask import Flask, render_template, request
import json
import unicodedata

app = Flask(__name__)

# Configuration
JSON_FILE_PATH = "/Users/varun/greekvocab.json"

# COMPREHENSIVE SUFFIX RULE MATRIX (1st, 2nd, and 3rd Declensions - Singular & Plural)
# Stripped of ALL accents and iota subscripts. Ordered longest-to-shortest.
# Note: "ων" and "ου" have been removed from here and moved to Phase 1 for safety.
GREEK_CASE_ENDINGS = [
    # --- 3rd Declension Plurals & Complex Stem Mutations ---
    ("ατοις", "α"), ("ατων", "α"), ("ατας", "α"), ("ατα", "α"),  # Neuter plurals (e.g., ονοματα -> ονομα)
    ("οτος", "ας"), ("δος", "ς"), ("τος", "ς"), ("σι", "ς"), ("σιν", "ς"),
    ("ες", "ς"),  # Masc/Fem Nom Plural

    # --- 2nd & 1st Declension Definite Matches ---
    ("οις", "ος"), ("ους", "ος"), ("οι", "ος"), ("ῳ", "ος"), ("ον", "ος"), ("ω", "ος"),
    ("αις", "α"), ("αν", "α"), ("ην", "η")
]


def strip_accents(text):
    """
    Removes all accents, breathing marks, macrons, and iota subscripts.
    Converts both 'ἀνθρώπῳ' and 'ανθρωπω' into exactly 'ανθρωπω'.
    """
    # 1. Manually flatten precomposed dative vowels with native iota subscripts
    replacements = {
        'ᾳ': 'α', 'ῃ': 'η', 'ῳ': 'ω',
        'ᾴ': 'α', 'ῄ': 'η', 'ῴ': 'ω',
        'ᾷ': 'α', 'ῇ': 'η', 'ῷ': 'ω'
    }
    for complex_char, clean_char in replacements.items():
        text = text.replace(complex_char, clean_char)

    # 2. Decompose text to strip remaining hidden combining diacritical marks (Mn)
    normalized = unicodedata.normalize('NFD', text)
    return "".join(c for c in normalized if unicodedata.category(c) != 'Mn')


def lemmatize_greek(word, vocab_data):
    """
    Three-Phase Predictive Lemmatiser.
    Strips case endings and resolves complex grammatical ambiguities (like 1st declension
    eta/alpha mutations, genitive plurals, and neuter plurals) via look-ahead dictionary testing.
    """
    # --- PHASE 1: Dynamic Ambiguous Short & Overlapping Endings ---
    # Intercepts suffixes that cross-pollinate across multiple declensions (α, η, ας, αι, ων, ου)
    if word.endswith(("α", "η", "ας", "αι", "ων", "ου")):
        # Calculate root stem based on suffix character length
        if word.endswith(("ας", "αι", "ων", "ου")):
            root = word[:-2]
        else:
            root = word[:-1]

        # Test A: Is it a 2nd declension masculine/neuter noun?
        # Example: ανθρωπων / ανθρωπου -> ανθρωπος | δωρα -> δωρον
        if (root + "ος") in vocab_data: return root + "ος"
        if (root + "ον") in vocab_data: return root + "ον"

        # Test B: Is it a 1st declension pure/mixed alpha noun?
        # Example: χωρας / χωραι / χωρων -> χωρα
        if (root + "α") in vocab_data: return root + "α"

        # Test C: Is it a 1st declension pure eta noun?
        # Example: φωνης / φωναι / φωνων -> φωνη
        if (root + "η") in vocab_data: return root + "η"

        # Test D: Is it a 1st declension masculine agent noun?
        # Example: πολιται / πολιτων / πολιτου -> πολιτης
        if (root + "ης") in vocab_data: return root + "ης"

        # Baseline safety: If the raw form as-is matches a dictionary entry perfectly
        if word in vocab_data: return word

    # --- PHASE 2: Static Suffix Rule Map Fallback (Longer / Unambiguous Suffixes) ---
    for suffix, replacement in GREEK_CASE_ENDINGS:
        if word.endswith(suffix):
            root = word[:-len(suffix)]
            return root + replacement

    # --- PHASE 3: Fallback Return ---
    return word


def translate(input_word):
    try:
        with open(JSON_FILE_PATH, "r", encoding="utf-8") as file:
            vocab_data = json.load(file)
    except FileNotFoundError:
        return "Error: Vocabulary file not found.", "Unknown"
    except json.JSONDecodeError:
        return "Error: Invalid JSON format in vocabulary file.", "Unknown"

    # Standardise text transformations
    raw_clean = input_word.strip().lower()
    clean_word = strip_accents(raw_clean)

    # 1. Direct Lookup Pass (Exact lemma search or English-to-Greek search)
    if clean_word in vocab_data:
        entry = vocab_data[clean_word]
        if isinstance(entry, dict):
            return entry["meaning"], f"Greek ({entry['display']})"
        return entry, "English"

    # 2. Algorithmic Predictive Lookup Pass
    lemmatized_word = lemmatize_greek(clean_word, vocab_data)
    if lemmatized_word in vocab_data:
        entry = vocab_data[lemmatized_word]
        if isinstance(entry, dict):
            return entry["meaning"], f"Greek Inflected ({entry['display']})"

    # 3. Dynamic Dictionary Reversing (English Word Lookup Parsing)
    reverse_vocab = {}
    for greek_key, data in vocab_data.items():
        meanings_raw = data["meaning"] if isinstance(data, dict) else data
        meanings_list = [m.strip().lower() for m in meanings_raw.split(",")]

        for meaning in meanings_list:
            if meaning not in reverse_vocab:
                reverse_vocab[meaning] = []

            display_name = data["display"] if isinstance(data, dict) else greek_key
            if display_name not in reverse_vocab[meaning]:
                reverse_vocab[meaning].append(display_name)

    # 4. English Search Verification
    if clean_word in reverse_vocab:
        matches = reverse_vocab[clean_word]
        return ", ".join(matches), "English to Greek"

    return "No such word. Try again", "Unknown"


@app.route("/")
def hello():
    return render_template("index.html")


@app.route('/pizza', methods=['POST'])
def pizza():
    raw_word = request.form.get('output_field', '').strip()

    if not raw_word:
        return render_template("index.html", final_result="Please enter a word to translate.")

    translation, lang = translate(raw_word)
    primary_meaning = translation.split(",")[0].strip()

    if primary_meaning != "No such word. Try again" and not primary_meaning.startswith("Error:"):
        output_translated_word = f"You submitted '{raw_word}'. Detected as: {lang}. Result: {primary_meaning}"
    else:
        output_translated_word = f"No such word found for '{raw_word}'"

    return render_template("index.html", final_result=output_translated_word)


if __name__ == "__main__":
    app.run(debug=True, port=5002)
