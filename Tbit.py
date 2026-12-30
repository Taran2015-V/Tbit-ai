import urllib.request
import urllib.parse
import html
import json
import os
import sys
import re
import math
import hashlib
import secrets
import threading
import difflib
import webbrowser
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# ==========================================
# TBIT - OBSIDIAN SLATE EDITION (DESKTOP + MOBILE)
# ==========================================

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8080"))

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
ACCOUNT_FILE = os.path.join(DATA_DIR, "tbit_accounts.json")
CHAT_FILE = os.path.join(DATA_DIR, "tbit_chats.json")
MEMORY_FILE = os.path.join(DATA_DIR, "tbit_memory.json")

FOUNDER_ANSWER = (
    "The founder, developer, and owner of Tbit is Taran."
)

LANGUAGE_CODES = {
    "English": "en",
    "Tamil": "ta",
    "Hindi": "hi",
    "Malayalam": "ml",
    "Telugu": "te",
    "Kannada": "kn",
    "French": "fr",
    "Spanish": "es",
    "German": "de",
    "Arabic": "ar",
    "Japanese": "ja"
}

WIKI_SUGGEST_LANGS = {"en", "ta", "hi", "ml"}
LANGUAGES = list(LANGUAGE_CODES.keys())

USER_AGENT = "Tbit/2.2 (Mobile & Desktop Assistant; contact@example.com)"

COMMON_QUERY_WORDS = {
    "what", "is", "are", "was", "were", "who", "whom", "whose", "which",
    "where", "when", "why", "how", "our", "your", "their", "national",
    "bird", "animal", "flower", "tree", "fruit", "anthem", "song", "flag",
    "capital", "country", "prime", "minister", "president", "currency",
    "river", "mountain", "ocean", "planet", "language", "india", "tamil",
    "nadu", "world", "history", "science", "technology", "sports", "movies"
}

TYPO_MAP = {
    "indai": "india", "idia": "india", "inida": "india",
    "brid": "bird", "brds": "birds",
    "natinal": "national", "natoinal": "national",
    "captial": "capital", "capitol": "capital",
    "scince": "science", "sciense": "science",
    "techonology": "technology", "tecnology": "technology",
    "histroy": "history", "goverment": "government", "governement": "government",
    "temprature": "temperature", "animl": "animal", "planat": "planet",
    "tamli": "tamil", "madrass": "madras", "coimbtore": "coimbatore", "chenai": "chennai",
}

MATH_TYPO_MAP = {
    "lcm": "lcm", "l.c.m": "lcm", "lcmm": "lcm", "lcmf": "lcm",
    "gcd": "gcd", "hcf": "gcd", "h.c.f": "gcd",
    "divde": "divide", "devide": "divide", "divid": "divide",
    "divison": "divide", "divsion": "divide",
    "multipl": "multiply", "mutiply": "multiply", "multply": "multiply",
    "multiplicaton": "multiply", "multipli": "multiply",
    "additon": "add", "adition": "add",
    "substract": "subtract", "substraction": "subtract", "subtrac": "subtract",
    "factor": "factor", "factr": "factor", "factortree": "factor tree",
    "prime": "prime", "sqare": "square", "sqr": "sqrt",
    "persent": "percent", "percet": "percent", "percantage": "percent",
}

_lock = threading.Lock()
_sessions = {}


# ==========================================
# JSON STORAGE
# ==========================================

def read_json(filename):
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def write_json(filename, data):
    tmp_file = f"{filename}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp_file, filename)


# ==========================================
# PERMANENT MEMORY
# ==========================================

def load_user_memory(email):
    if not email:
        return {}
    all_mem = read_json(MEMORY_FILE)
    mem = all_mem.get(email, {})
    return mem if isinstance(mem, dict) else {}


def save_user_memory(email, memory):
    if not email:
        return
    with _lock:
        all_mem = read_json(MEMORY_FILE)
        all_mem[email] = memory
        write_json(MEMORY_FILE, all_mem)


def handle_memory_command(question, memory, email):
    q = question.strip()
    q_lower = q.lower()

    if re.search(r"\b(forget|delete|clear)\b.*\b(my name|name)\b", q_lower):
        memory.pop("name", None)
        save_user_memory(email, memory)
        return "Okay, I forgot your name."

    if re.search(r"\b(forget|delete|clear)\b.*\b(everything|all memories|my memory|memories)\b", q_lower):
        memory.clear()
        save_user_memory(email, memory)
        return "Okay, I cleared all of your saved memories."

    learned = []

    name_match = re.search(
        r"(?:my name is|call me|i am called)\s+([A-Za-z][A-Za-z0-9_.' -]{0,40}?)(?:[.!?]|,|\s+and\b|\s+i\b|$)",
        q,
        flags=re.IGNORECASE
    )
    if name_match:
        name_val = name_match.group(1).strip(" .!?")
        if name_val and name_val.lower() not in {"a", "an", "the", "here", "ready"}:
            memory["name"] = name_val
            learned.append(f"your name is {name_val}")

    age_match = re.search(r"\bi am\s+(\d{1,3})\s*(?:years?\s*old)?\b", q_lower)
    if age_match:
        age_val = age_match.group(1).strip()
        memory["age"] = age_val
        learned.append(f"you are {age_val} years old")

    location_match = re.search(
        r"\bi (?:live|stay|am from)\s+(?:in|at|from)\s+([A-Za-z][A-Za-z0-9,.' -]{0,50}?)(?:[.!?]|$)",
        q,
        flags=re.IGNORECASE
    )
    if location_match:
        loc_val = location_match.group(1).strip(" .!?")
        if loc_val:
            memory["location"] = loc_val
            learned.append(f"you live in {loc_val}")

    like_match = re.search(
        r"\b(?:my favorite|my favourite)\s+([A-Za-z0-9 _-]{1,30}?)\s+(?:is|are)\s+(.+?)(?:[.!?]|$)",
        q,
        flags=re.IGNORECASE
    )
    if like_match:
        fav_key = f"favorite {like_match.group(1).strip().lower()}"
        fav_val = like_match.group(2).strip(" .!?")
        if fav_val:
            memory[fav_key] = fav_val
            learned.append(f"{fav_key} is {fav_val}")

    rem_match = re.search(
        r"^(?:remember(?:\s+that)?|note\s+that|keep\s+in\s+mind(?:\s+that)?)\s+(.+)$",
        q,
        flags=re.IGNORECASE
    )
    if rem_match and not learned:
        note_val = rem_match.group(1).strip(" .!?")
        if note_val:
            notes = memory.get("notes", [])
            if not isinstance(notes, list):
                notes = []
            if note_val not in notes:
                notes.append(note_val)
            memory["notes"] = notes
            learned.append(note_val)

    if learned:
        save_user_memory(email, memory)
        return "Got it! I will remember forever that " + ", ".join(learned) + "."

    if re.search(r"\b(what is my name|who am i|do you know my name)\b", q_lower):
        if memory.get("name"):
            return f"Your name is {memory['name']}."
        return "You haven't told me your name yet. Tell me 'My name is ...' and I'll remember it!"

    if re.search(r"\b(what do you remember|my memories|what do you know about me)\b", q_lower):
        if not memory:
            return "I don't have any saved memories for you yet."
        parts = []
        if memory.get("name"):
            parts.append(f"Name: {memory['name']}")
        if memory.get("age"):
            parts.append(f"Age: {memory['age']}")
        if memory.get("location"):
            parts.append(f"Location: {memory['location']}")
        for k, v in memory.items():
            if k.startswith("favorite "):
                parts.append(f"{k.title()}: {v}")
        for note in memory.get("notes", []):
            parts.append(f"Note: {note}")
        return "Here is what I remember:\n• " + "\n• ".join(parts)

    return None


# ==========================================
# GLOBAL IDENTITY / FOUNDER ANSWER
# ==========================================

def handle_global_identity(question):
    q = re.sub(r"[^a-z0-9\s]", " ", question.lower())
    q = re.sub(r"\s+", " ", q).strip()
    if any(name in q for name in ("tbit", "buzz ai")) and any(
        k in q for k in ("founder", "developer", "owner", "creator", "made", "built")
    ):
        return FOUNDER_ANSWER
    return None


# ==========================================
# MATH AUTO-CORRECT & DIAGRAMMATIC ENGINE
# ==========================================

SAFE_MATH_NAMES = {
    "abs": abs, "round": round, "min": min, "max": max, "pow": pow,
    "sqrt": math.sqrt,
    "sin": lambda x: math.sin(math.radians(x)),
    "cos": lambda x: math.cos(math.radians(x)),
    "tan": lambda x: math.tan(math.radians(x)),
    "log": math.log10, "ln": math.log, "pi": math.pi, "e": math.e,
}


def autocorrect_math_question(question):
    tokens = question.split()
    out = []
    changed = False
    for tok in tokens:
        m = re.fullmatch(r"([^A-Za-z.]*)([A-Za-z.]+)([^A-Za-z.]*)", tok)
        if not m:
            out.append(tok)
            continue
        pre, core, suf = m.groups()
        low = core.lower()
        if low in MATH_TYPO_MAP and MATH_TYPO_MAP[low] != low:
            fixed = MATH_TYPO_MAP[low]
            out.append(pre + (fixed.capitalize() if core[0].isupper() else fixed) + suf)
            changed = True
        else:
            close = difflib.get_close_matches(low, list(MATH_TYPO_MAP.keys()), n=1, cutoff=0.80)
            if close and MATH_TYPO_MAP[close[0]] != low:
                fixed = MATH_TYPO_MAP[close[0]]
                out.append(pre + (fixed.capitalize() if core[0].isupper() else fixed) + suf)
                changed = True
            else:
                out.append(tok)
    return " ".join(out), changed


def _is_prime(n):
    if n < 2:
        return False
    for i in range(2, int(math.isqrt(n)) + 1):
        if n % i == 0:
            return False
    return True


def format_lcm_ladder(nums):
    nums = [int(x) for x in nums if int(x) > 0]
    if len(nums) < 2:
        return ""
    cur = list(nums)
    rows = []
    factors = []
    primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]
    guard = 0
    while any(x > 1 for x in cur) and guard < 200:
        guard += 1
        div = None
        for p in primes:
            if sum(1 for x in cur if x % p == 0) >= 2:
                div = p
                break
        if div is None:
            for p in primes:
                if any(x % p == 0 for x in cur):
                    div = p
                    break
        if div is None:
            break
        rows.append((div, list(cur)))
        factors.append(div)
        cur = [x // div if x % div == 0 else x for x in cur]
    rows.append(("", list(cur)))
    w = max(len(str(x)) for r in rows for x in r[1] + [1]) + 1
    lines = ["LCM Ladder (L-Method):"]
    for d, arr in rows:
        d_str = f"{d:>2}" if d != "" else "  "
        arr_str = "  ".join(f"{x:>{w}}" for x in arr)
        lines.append(f"{d_str} | {arr_str}")
    lcm_val = math.lcm(*nums)
    nums_str = ", ".join(str(x) for x in nums)
    fac_str = " x ".join(str(x) for x in factors)
    lines.append(f"Factors: {fac_str}")
    lines.append(f"LCM({nums_str}) = {lcm_val}")
    return "\n".join(lines)


def format_gcd_ladder(nums):
    nums = [int(x) for x in nums if int(x) > 0]
    if len(nums) < 2:
        return ""
    cur = list(nums)
    rows = []
    primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31]
    while True:
        div = None
        for p in primes:
            if all(x % p == 0 for x in cur):
                div = p
                break
        if div is None:
            break
        rows.append((div, list(cur)))
        cur = [x // div for x in cur]
    rows.append(("", list(cur)))
    w = max(len(str(x)) for r in rows for x in r[1] + [1]) + 1
    lines = ["GCD / HCF Ladder (L-Method):"]
    for d, arr in rows:
        d_str = f"{d:>2}" if d != "" else "  "
        arr_str = "  ".join(f"{x:>{w}}" for x in arr)
        lines.append(f"{d_str} | {arr_str}")
    gcd_val = math.gcd(*nums)
    nums_str = ", ".join(str(x) for x in nums)
    lines.append(f"GCD/HCF({nums_str}) = {gcd_val}")
    return "\n".join(lines)


def format_factor_tree(n):
    n = int(n)
    if n < 2:
        return f"{n}"

    def build(val, prefix=""):
        if _is_prime(val):
            return [f"{val} (prime)"]
        d = None
        for i in range(2, int(math.isqrt(val)) + 1):
            if val % i == 0:
                d = i
                break
        if d is None:
            return [f"{val} (prime)"]
        left, right = d, val // d
        out = [f"{val}"]
        left_lines = build(left, "")
        right_lines = build(right, "")
        out.append(f"{prefix}|-- {left_lines[0]}")
        for l in left_lines[1:]:
            out.append(f"{prefix}|   {l}")
        out.append(f"{prefix}`-- {right_lines[0]}")
        for r in right_lines[1:]:
            out.append(f"{prefix}    {r}")
        return out

    return "Factor Tree:\n" + "\n".join(build(n))


def format_column_add_sub(a, b, op="+"):
    a, b = int(a), int(b)
    res = a + b if op == "+" else a - b
    width = max(len(str(a)), len(str(b)), len(str(res))) + 2
    return "\n".join([
        f"Column {'Addition' if op == '+' else 'Subtraction'}:",
        f"  {a:>{width}}",
        f"{op} {b:>{width - 2}}",
        f"  {'-' * width}",
        f"  {res:>{width}}"
    ])


def format_multiplication_column(a, b):
    a, b = int(a), int(b)
    neg = (a < 0) ^ (b < 0)
    ua, ub = abs(a), abs(b)
    prod = ua * ub
    b_digits = list(reversed(str(ub)))
    width = max(len(str(prod)), len(str(ua)), len(str(ub))) + 2
    lines = [
        "Multiplication Column:",
        f"  {ua:>{width}}",
        f"x {ub:>{width - 2}}",
        f"  {'-' * width}"
    ]
    if len(b_digits) > 1:
        for i, d in enumerate(b_digits):
            part = ua * int(d)
            lines.append(f"  {part:>{width - i}}")
        lines.append(f"  {'-' * width}")
    res = -prod if neg else prod
    lines.append(f"  {res:>{width}}")
    return "\n".join(lines)


def format_long_division(a, b):
    a, b = int(a), int(b)
    if b == 0:
        return "Division by zero is undefined."
    neg = (a < 0) ^ (b < 0)
    ua, ub = abs(a), abs(b)
    q = ua // ub
    r = ua % ub
    s_a = str(ua)
    q_str = ("-" + str(q)) if (neg and q != 0) else str(q)
    pad = " " * (len(str(ub)) + 3)
    return "\n".join([
        "Long Division:",
        f"{pad}{q_str}",
        f"{ub:>3} |{s_a}",
        f"    +{'-' * (len(s_a) + 2)}",
        f"Quotient: {q_str} | Remainder: {r}"
    ])


def try_diagram_math(question):
    corrected_q, changed = autocorrect_math_question(question)
    q_low = corrected_q.strip().lower()
    prefix = f"(Auto-corrected: {corrected_q})\n\n" if changed else ""

    if "lcm" in q_low:
        nums = [int(x) for x in re.findall(r"\d+", q_low)]
        if len(nums) >= 2:
            return prefix + format_lcm_ladder(nums)

    if "gcd" in q_low or "hcf" in q_low:
        nums = [int(x) for x in re.findall(r"\d+", q_low)]
        if len(nums) >= 2:
            return prefix + format_gcd_ladder(nums)

    if "factor tree" in q_low or ("factor" in q_low and "tree" in q_low):
        nums = [int(x) for x in re.findall(r"\d+", q_low)]
        if nums:
            return prefix + format_factor_tree(nums[0])

    m_op = re.search(r"(-?\d+)\s*([+\-*/x×÷])\s*(-?\d+)", q_low)
    if m_op:
        a, op, b = int(m_op.group(1)), m_op.group(2), int(m_op.group(3))
        if op == "+":
            return prefix + format_column_add_sub(a, b, "+")
        if op == "-":
            return prefix + format_column_add_sub(a, b, "-")
        if op in {"*", "x", "×"}:
            return prefix + format_multiplication_column(a, b)
        if op in {"/", "÷"}:
            return prefix + format_long_division(a, b)

    m_word = re.search(r"(?:multiply|divide)\s+(-?\d+)\s+(?:by|and)\s+(-?\d+)", q_low)
    if m_word:
        a, b = int(m_word.group(1)), int(m_word.group(2))
        if "multiply" in q_low:
            return prefix + format_multiplication_column(a, b)
        return prefix + format_long_division(a, b)

    return None


def try_builtin_tools(question):
    diag = try_diagram_math(question)
    if diag:
        return diag

    q_lower = question.strip().lower()

    pct_match = re.fullmatch(
        r"(?:calculate\s+|what\s+is\s+)?(\d+(?:\.\d+)?)\s*%\s+of\s+(\d+(?:\.\d+)?)[?.!]?",
        q_lower
    )
    if pct_match:
        pct, base = float(pct_match.group(1)), float(pct_match.group(2))
        return f"{pct:g}% of {base:g} = {(pct / 100.0) * base:g}"

    conv_match = re.fullmatch(
        r"(?:convert\s+|what\s+is\s+)?(-?\d+(?:\.\d+)?)\s*([a-z°]+)\s+(?:to|in)\s+([a-z°]+)[?.!]?",
        q_lower
    )
    if conv_match:
        val, src, dst = float(conv_match.group(1)), conv_match.group(2).strip(), conv_match.group(3).strip()
        if src in {"c", "°c", "celsius"} and dst in {"f", "°f", "fahrenheit"}:
            return f"{val:g}°C = {(val * 9 / 5 + 32):g}°F"
        if src in {"f", "°f", "fahrenheit"} and dst in {"c", "°c", "celsius"}:
            return f"{val:g}°F = {((val - 32) * 5 / 9):g}°C"
        length_to_m = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "inch": 0.0254, "ft": 0.3048, "mile": 1609.344, "miles": 1609.344}
        weight_to_kg = {"g": 0.001, "kg": 1.0, "lb": 0.45359237, "lbs": 0.45359237, "oz": 0.028349523125}
        data_to_mb = {"kb": 1 / 1024, "mb": 1.0, "gb": 1024.0, "tb": 1024.0 * 1024.0}
        for table in (length_to_m, weight_to_kg, data_to_mb):
            if src in table and dst in table:
                return f"{val:g} {src} = {(val * table[src] / table[dst]):g} {dst}"

    expr_candidate = re.sub(r"^(?:calculate|compute|solve|what is)\s+", "", q_lower).strip(" ?!.").replace("^", "**")
    if (
        expr_candidate
        and re.fullmatch(r"[0-9+\-*/().%\s,a-z_]+", expr_candidate)
        and re.search(r"[0-9]", expr_candidate)
        and re.search(r"[+\-*/%()]|sqrt|sin|cos|tan|log|ln|pow", expr_candidate)
    ):
        try:
            result = eval(expr_candidate, {"__builtins__": {}}, SAFE_MATH_NAMES)
            if isinstance(result, (int, float)) and not isinstance(result, bool) and math.isfinite(result):
                return f"{expr_candidate} = {result:g}"
        except Exception:
            pass

    return None


# ==========================================
# CHAT CONTINUATION / TOPIC CONTEXT
# ==========================================

def extract_topic_from_text(text):
    cleaned = re.sub(r"\(Searched for:.*?\)", "", text, flags=re.IGNORECASE).strip()
    cleaned = re.sub(
        r"^(what is|what are|who is|who are|tell me about|explain|define|how does|how do|give me info on)\s+",
        "", cleaned, flags=re.IGNORECASE
    )
    cleaned = re.sub(r"[?!.]+$", "", cleaned).strip()
    if not cleaned or re.search(r"\b(my name|remember|forget|memories|hello|hi)\b", cleaned, flags=re.IGNORECASE):
        return ""
    words = cleaned.split()
    return " ".join(words[:4]) if words else ""


def get_active_topic(history):
    user_msgs = [item.get("content", "").strip() for item in history if item.get("role") == "user"]
    if len(user_msgs) <= 1:
        return ""
    for prev_msg in reversed(user_msgs[:-1]):
        if len(prev_msg.split()) >= 1 and not re.search(
            r"\b(my name|remember|forget|memories|what about|and its|and their)\b",
            prev_msg, flags=re.IGNORECASE
        ):
            topic = extract_topic_from_text(prev_msg)
            if topic:
                return topic
    return ""


def resolve_followup_question(question, history):
    q = question.strip()
    q_lower = q.lower()
    topic = get_active_topic(history)
    if not topic or topic.lower() in q_lower:
        return q
    has_pronoun = bool(re.search(r"\b(it|its|they|them|their|this|that|those|these)\b", q_lower))
    is_aspect_phrase = bool(re.fullmatch(
        r"(?:and\s+)?(?:the\s+|its\s+|their\s+)?(?:important\s+)?(?:parts|components|types|uses|history|features|benefits|advantages|disadvantages|examples|functions|working|how it works|more|more details)",
        q_lower.strip("?!.")
    ))
    starts_with_and_what = bool(re.match(r"^(?:and\s+)?(?:what about|how about|what are the|tell me more about)\b", q_lower))
    if has_pronoun or is_aspect_phrase or starts_with_and_what or len(q.split()) <= 3:
        if not re.match(r"^(what is|who is|where is|when was|define)\s+[a-z0-9]", q_lower):
            return f"{q} of {topic}"
    return q


# ==========================================
# PASSWORD SECURITY
# ==========================================

def make_password_record(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200000).hex()
    return {"salt": salt, "hash": hashed}


def check_password(password, record):
    if isinstance(record, str):
        return secrets.compare_digest(password, record)
    salt = record.get("salt", "")
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200000).hex()
    return secrets.compare_digest(hashed, record.get("hash", ""))


# ==========================================
# WEB, SPELLCHECK & WORD SUGGESTOR
# ==========================================

def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def clean_question_for_search(question):
    q = re.sub(
        r"^(what is|what are|who is|who are|tell me about|explain|define|how does|how do)\s+",
        "", question.strip(), flags=re.IGNORECASE
    )
    return re.sub(r"[?!.]+$", "", q).strip() or question.strip()


def extract_keyword_prompt(question):
    cleaned = re.sub(
        r"\b(what|is|are|who|where|when|why|how|tell|me|about|explain|define|please|give|info|on|the|a|an|of|to|for|in)\b",
        " ", question.lower()
    )
    words = [w.strip("?!.,\"'") for w in cleaned.split() if len(w.strip("?!.,\"'")) >= 2]
    return " ".join(words[:5]) if words else clean_question_for_search(question)


def autocorrect_word(word, lang_code="en"):
    match = re.fullmatch(r"([^A-Za-z]*)([A-Za-z]+)([^A-Za-z]*)", word)
    if not match:
        return word
    prefix, core, suffix = match.groups()
    if len(core) < 3:
        return word
    w_lower = core.lower()
    if w_lower in TYPO_MAP:
        fixed = TYPO_MAP[w_lower]
        return prefix + (fixed.capitalize() if core[0].isupper() else fixed) + suffix
    if w_lower in COMMON_QUERY_WORDS:
        return word
    close_common = difflib.get_close_matches(w_lower, COMMON_QUERY_WORDS, n=1, cutoff=0.72)
    if close_common and close_common[0] != w_lower:
        fixed = close_common[0]
        return prefix + (fixed.capitalize() if core[0].isupper() else fixed) + suffix
    try:
        encoded = urllib.parse.quote(w_lower)
        url = f"https://{lang_code}.wikipedia.org/w/api.php?action=opensearch&search={encoded}&limit=5&namespace=0&format=json"
        data = fetch_json(url, timeout=5)
        if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
            candidates = [html.unescape(str(item)).split()[0] for item in data[1] if str(item).strip()]
            if any(c.lower() == w_lower for c in candidates):
                return word
            alpha_candidates = [c.lower() for c in candidates if c.isalpha()]
            close_wiki = difflib.get_close_matches(w_lower, alpha_candidates, n=1, cutoff=0.70)
            if close_wiki:
                fixed = close_wiki[0]
                return prefix + (fixed.capitalize() if core[0].isupper() else fixed) + suffix
    except Exception:
        pass
    return word


def autocorrect_question(question, lang_code="en"):
    if lang_code != "en":
        return None
    tokens = question.split()
    corrected_tokens, changed = [], False
    for tok in tokens:
        fixed = autocorrect_word(tok, lang_code=lang_code)
        if fixed.lower() != tok.lower():
            changed = True
        corrected_tokens.append(fixed)
    return " ".join(corrected_tokens) if changed else None


def fetch_word_suggestions(prefix, language_name):
    word = prefix.strip()
    if len(word) < 2:
        return []
    lang_code = LANGUAGE_CODES.get(language_name, "en")
    wiki_lang = lang_code if lang_code in WIKI_SUGGEST_LANGS else "en"
    encoded = urllib.parse.quote(word)
    url = f"https://{wiki_lang}.wikipedia.org/w/api.php?action=opensearch&search={encoded}&limit=5&namespace=0&format=json"
    data = fetch_json(url, timeout=8)
    suggestions = []
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
        for item in data[1]:
            clean_item = html.unescape(str(item)).strip()
            first_token = clean_item.split()[0] if clean_item.split() else ""
            if first_token and first_token.lower() != word.lower() and first_token not in suggestions:
                suggestions.append(first_token)
            if len(suggestions) >= 5:
                break
    return suggestions


def query_wiki_search(term, lang_code="en"):
    encoded_q = urllib.parse.quote(term)
    url = f"https://{lang_code}.wikipedia.org/w/api.php?action=query&list=search&srsearch={encoded_q}&srlimit=3&srinfo=suggestion&format=json&utf8=1"
    return fetch_json(url)


def fetch_summary_for_hits(hits, lang_code="en"):
    for hit in hits:
        title = urllib.parse.quote(hit["title"])
        url = f"https://{lang_code}.wikipedia.org/api/rest_v1/page/summary/{title}"
        try:
            summary_data = fetch_json(url)
            extract = html.unescape(summary_data.get("extract", "")).strip()
            if len(extract) > 30:
                return extract
        except Exception:
            continue
    return ""


def search_wikipedia_with_correction(question, lang_code="en"):
    local_fixed_q = autocorrect_question(question, lang_code=lang_code)
    if local_fixed_q:
        fixed_cleaned = clean_question_for_search(local_fixed_q)
        fixed_hits = query_wiki_search(fixed_cleaned, lang_code=lang_code).get("query", {}).get("search", [])
        fixed_extract = fetch_summary_for_hits(fixed_hits, lang_code=lang_code)
        if fixed_extract:
            return fixed_extract, fixed_cleaned

    cleaned = clean_question_for_search(question)
    data = query_wiki_search(cleaned, lang_code=lang_code)
    wiki_suggestion = html.unescape(data.get("query", {}).get("searchinfo", {}).get("suggestion", "")).strip()
    hits = data.get("query", {}).get("search", [])

    if wiki_suggestion and wiki_suggestion.lower() != cleaned.lower():
        alt_hits = query_wiki_search(wiki_suggestion, lang_code=lang_code).get("query", {}).get("search", [])
        alt_extract = fetch_summary_for_hits(alt_hits, lang_code=lang_code)
        if alt_extract:
            return alt_extract, wiki_suggestion

    extract = fetch_summary_for_hits(hits, lang_code=lang_code)
    if extract:
        return extract, (local_fixed_q if local_fixed_q else None)
    return "", None


def search_related_from_prompt(question, lang_code="en"):
    fixed_q = autocorrect_question(question, lang_code=lang_code) or question
    cleaned = clean_question_for_search(fixed_q)
    kw_prompt = extract_keyword_prompt(fixed_q)
    candidates = [kw_prompt] if kw_prompt and kw_prompt.lower() != cleaned.lower() else []
    for word in kw_prompt.split():
        if len(word) >= 3 and word.lower() not in {c.lower() for c in candidates}:
            candidates.append(word)
    for candidate in candidates[:4]:
        encoded = urllib.parse.quote(candidate)
        open_url = f"https://{lang_code}.wikipedia.org/w/api.php?action=opensearch&search={encoded}&limit=3&namespace=0&format=json"
        try:
            open_data = fetch_json(open_url, timeout=8)
            if isinstance(open_data, list) and len(open_data) >= 2 and open_data[1]:
                hits = [{"title": str(t)} for t in open_data[1] if str(t).strip()]
                extract = fetch_summary_for_hits(hits, lang_code=lang_code)
                if extract:
                    return extract, hits[0]["title"]
        except Exception:
            pass
    return "", None


def search_duckduckgo(term):
    encoded_q = urllib.parse.quote(term)
    data = fetch_json(f"https://api.duckduckgo.com/?q={encoded_q}&format=json&no_html=1&skip_disambig=1")
    for key in ("AbstractText", "Answer"):
        val = html.unescape(data.get(key, "")).strip()
        if val:
            return val
    related = [html.unescape(t["Text"]).strip() for t in data.get("RelatedTopics", [])[:4] if isinstance(t, dict) and t.get("Text")]
    return " ".join(related).strip()


def format_short_answer(text, max_chars=500):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rsplit(" ", 1)[0] + "..."


# ==========================================
# TRANSLATION
# ==========================================

def translate_from_english(text, language_name):
    target_code = LANGUAGE_CODES.get(language_name, "en")
    if target_code == "en" or not text:
        return text
    chunks, remaining = [], text
    while remaining:
        if len(remaining) <= 450:
            chunks.append(remaining)
            break
        split_at = remaining[:450].rfind(" ")
        if split_at <= 0:
            split_at = 450
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()

    translated_chunks = []
    for chunk in chunks:
        params = urllib.parse.urlencode({"q": chunk, "langpair": f"en|{target_code}"})
        data = fetch_json(f"https://api.mymemory.translated.net/get?{params}", timeout=15)
        piece = html.unescape(data.get("responseData", {}).get("translatedText", "")).strip()
        if not piece:
            raise ValueError("Empty translation returned")
        translated_chunks.append(piece)
    return " ".join(translated_chunks).strip()


# ==========================================
# TBIT ANSWER ENGINE
# ==========================================

def get_answer(question, language, email, history, memory):
    for reply in (
        handle_global_identity(question),
        handle_memory_command(question, memory, email),
        try_builtin_tools(question),
    ):
        if reply:
            if language != "English":
                try:
                    return translate_from_english(reply, language)
                except Exception:
                    pass
            return reply

    effective_question = resolve_followup_question(question, history)
    context_used = effective_question.lower() != question.strip().lower()
    collected, corrected_term = [], None
    lang_code = LANGUAGE_CODES.get(language, "en")

    if lang_code in {"ta", "hi", "ml"}:
        try:
            native_text, corrected_term = search_wikipedia_with_correction(effective_question, lang_code=lang_code)
            if native_text:
                answer = format_short_answer(native_text)
                if corrected_term:
                    return f"(Searched for: {corrected_term})\n\n{answer}"
                if context_used:
                    return f"(Context: {effective_question})\n\n{answer}"
                return answer
        except Exception:
            pass

    try:
        wiki_text, corrected_term = search_wikipedia_with_correction(effective_question, lang_code="en")
        if wiki_text:
            collected.append(wiki_text)
    except Exception:
        pass

    if not collected:
        try:
            fixed_q = autocorrect_question(effective_question, lang_code="en")
            search_term = corrected_term or clean_question_for_search(fixed_q or effective_question)
            if fixed_q and not corrected_term:
                corrected_term = clean_question_for_search(fixed_q)
            ddg_text = search_duckduckgo(search_term)
            if ddg_text:
                collected.append(ddg_text)
        except Exception:
            pass

    if not collected:
        try:
            related_text, related_term = search_related_from_prompt(effective_question, lang_code="en")
            if related_text:
                collected.append(related_text)
                if related_term and not corrected_term:
                    corrected_term = related_term
        except Exception:
            pass

    if not collected:
        answer = "I couldn't find a direct answer for that question right now. Try rephrasing with simpler keywords or check your internet connection."
        if language != "English":
            try:
                answer = translate_from_english(answer, language)
            except Exception:
                pass
        return answer

    answer = format_short_answer(" ".join(collected))
    if corrected_term:
        answer = f"(Searched for: {corrected_term})\n\n{answer}"
    elif context_used:
        answer = f"(Context: {effective_question})\n\n{answer}"

    if language != "English":
        try:
            answer = translate_from_english(answer, language)
        except Exception:
            answer += f"\n\nNote: Could not translate to {language} right now; showing the English answer instead."
    return answer


# ==========================================
# RESPONSIVE MOBILE + DESKTOP WEB UI
# ==========================================

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>Tbit - Smart Assistant</title>
<style>
  :root {
    --bg: #0B0E14; --panel: #131822; --panel-alt: #18202E; --border: #232B3A;
    --white: #F3F6FA; --muted: #94A3B8; --cyan: #00E5FF; --ink: #06111A;
    --gg: #142923; --gg-fg: #6EE7B7; --gg-bd: #2DD4BF; --lime: #A3E635;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
  html, body { height: 100%; background: var(--bg); color: var(--white); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif; }
  .hidden { display: none !important; }

  /* Splash */
  #splash { position: fixed; inset: 0; background: var(--bg); display: flex; align-items: center; justify-content: center; z-index: 50; padding: 20px; }
  .splash-card { background: var(--panel); border: 1px solid var(--border); padding: 36px 32px; border-radius: 12px; text-align: center; width: 100%; max-width: 340px; }
  .splash-title { font-size: 42px; font-weight: 800; color: var(--cyan); margin-bottom: 10px; }
  .bar-track { height: 6px; background: var(--bg); border: 1px solid var(--border); border-radius: 99px; overflow: hidden; margin-top: 16px; }
  .bar-fill { height: 100%; width: 45%; background: var(--cyan); border-radius: 99px; animation: slide 1.1s infinite ease-in-out; }
  @keyframes slide { 0% { transform: translateX(-100%); } 100% { transform: translateX(250%); } }

  /* Auth */
  #auth { min-height: 100%; display: flex; align-items: center; justify-content: center; padding: 20px; }
  .auth-card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 28px 24px; width: 100%; max-width: 380px; text-align: center; }
  .auth-card h1 { font-size: 28px; margin-bottom: 2px; }
  .sub { color: var(--muted); font-size: 11px; font-style: italic; margin-bottom: 14px; }
  .auth-card h2 { font-size: 18px; margin-bottom: 16px; }
  .field-label { display: block; text-align: left; color: var(--muted); font-size: 12px; font-weight: 700; margin: 12px 0 6px; }
  .input { width: 100%; background: var(--panel-alt); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 15px; outline: none; }
  .input:focus { border-color: var(--cyan); }
  .btn-primary { width: 100%; background: var(--cyan); color: var(--ink); border: none; border-radius: 8px; padding: 13px; font-size: 14px; font-weight: 800; margin-top: 18px; cursor: pointer; }
  .btn-ghost { background: var(--gg); color: var(--gg-fg); border: 1px solid var(--gg-bd); border-radius: 8px; padding: 8px 14px; font-size: 13px; font-weight: 700; cursor: pointer; }
  .btn-lime { background: var(--lime); color: var(--ink); border: none; border-radius: 8px; padding: 8px 12px; font-size: 13px; font-weight: 800; cursor: pointer; }
  .auth-msg { color: #F87171; font-size: 13px; margin-top: 10px; min-height: 18px; }

  /* Dashboard */
  #app { display: flex; flex-direction: column; height: 100dvh; }
  header { background: var(--panel); border-bottom: 1px solid var(--border); height: 60px; display: flex; align-items: center; justify-content: space-between; padding: 0 14px; flex-shrink: 0; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .brand-name { font-size: 22px; font-weight: 800; }
  .brand-tag { font-size: 9px; color: var(--muted); font-weight: 700; letter-spacing: .5px; }
  .menu-btn { display: none; background: var(--panel-alt); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; font-size: 16px; cursor: pointer; }
  .logout-btn { background: var(--panel-alt); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 7px 12px; font-size: 11px; font-weight: 700; cursor: pointer; }

  .main { display: flex; flex: 1; min-height: 0; padding: 10px; gap: 12px; }
  aside { width: 205px; background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 12px; display: flex; flex-direction: column; flex-shrink: 0; overflow-y: auto; }
  aside h3 { font-size: 11px; color: var(--muted); text-align: center; margin-bottom: 10px; letter-spacing: .6px; }
  .topic-btn { width: 100%; text-align: left; background: var(--panel-alt); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-size: 13px; margin-bottom: 6px; cursor: pointer; }
  .topic-btn:active, .topic-btn:hover { background: var(--cyan); color: var(--ink); }
  .sidebar-email { margin-top: auto; padding-top: 10px; font-size: 11px; color: var(--muted); text-align: center; word-break: break-all; }

  .chat-col { flex: 1; display: flex; flex-direction: column; min-width: 0; min-height: 0; }
  .greeting { font-size: 18px; font-weight: 800; margin-bottom: 6px; }
  .toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
  .toolbar select { background: var(--panel); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 6px 8px; font-size: 13px; }
  .toolbar .spacer { flex: 1; }

  #messages { flex: 1; background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; }
  .bubble { max-width: 88%; padding: 10px 13px; border-radius: 10px; border: 1px solid var(--border); background: var(--panel); align-self: flex-start; white-space: pre-wrap; word-wrap: break-word; line-height: 1.45; font-size: 14px; }
  .bubble.user { background: var(--panel-alt); border-color: var(--cyan); align-self: flex-end; }
  .bubble .sender { font-size: 10px; font-weight: 800; color: var(--muted); margin-bottom: 4px; }
  .bubble.user .sender { color: var(--cyan); }
  .bubble.diagram { font-family: "Courier New", monospace; font-size: 13px; }

  #suggest-bar { display: flex; gap: 6px; overflow-x: auto; padding: 6px 0 2px; min-height: 4px; flex-shrink: 0; }
  .chip { background: var(--panel); color: var(--cyan); border: 1px solid var(--border); border-radius: 99px; padding: 5px 10px; font-size: 12px; font-weight: 700; white-space: nowrap; cursor: pointer; }

  .composer { display: flex; gap: 6px; padding-top: 6px; flex-shrink: 0; }
  .composer input { flex: 1; min-width: 0; background: var(--panel); color: var(--white); border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 15px; outline: none; }
  .composer input:focus { border-color: var(--cyan); }
  .btn-run { background: var(--cyan); color: var(--ink); border: none; border-radius: 8px; padding: 0 16px; font-weight: 800; font-size: 13px; cursor: pointer; }
  .btn-run:disabled { opacity: 0.6; }
  #status { font-size: 11px; color: var(--muted); padding-top: 4px; }

  /* Mobile Drawer */
  @media (max-width: 760px) {
    .brand-tag { display: none; }
    .menu-btn { display: inline-block; }
    aside { position: fixed; top: 60px; left: 0; bottom: 0; z-index: 40; border-radius: 0; transform: translateX(-100%); transition: transform .2s ease; }
    aside.open { transform: translateX(0); }
    .main { padding: 8px; }
    .bubble { max-width: 94%; }
  }
</style>
</head>
<body>

<div id="splash">
  <div class="splash-card">
    <div class="splash-title">Tbit</div>
    <div style="font-size:14px;font-weight:700;">Loading Tbit...</div>
    <div style="font-size:11px;color:var(--muted);margin-top:4px;">founded &amp; developed by Taran</div>
    <div class="bar-track"><div class="bar-fill"></div></div>
  </div>
</div>

<div id="auth" class="hidden">
  <div class="auth-card">
    <h1>Tbit</h1>
    <div class="sub">founded &amp; developed by Taran</div>
    <h2 id="auth-title">Welcome Back!</h2>
    <label class="field-label">Email Address</label>
    <input id="email" class="input" type="email" placeholder="you@example.com" autocomplete="email">
    <label class="field-label">Password</label>
    <input id="password" class="input" type="password" placeholder="At least 6 characters">
    <button id="auth-submit" class="btn-primary">LOGIN</button>
    <div id="auth-msg" class="auth-msg"></div>
    <button id="auth-toggle" class="btn-ghost" style="margin-top:10px;">New user? Create an account</button>
  </div>
</div>

<div id="app" class="hidden">
  <header>
    <div class="brand">
      <button id="menu-btn" class="menu-btn">&#9776;</button>
      <div class="brand-name">Tbit</div>
      <div class="brand-tag">SMART ASSISTANT &bull; BY TARAN</div>
    </div>
    <button id="logout-btn" class="logout-btn">LOG OUT</button>
  </header>

  <div class="main">
    <aside id="sidebar">
      <h3>EXPLORE TOPICS</h3>
      <div id="topics"></div>
      <button id="clear-btn" class="btn-lime" style="width:100%;margin-top:8px;">CLEAR CHAT</button>
      <div id="sidebar-email" class="sidebar-email"></div>
    </aside>

    <div class="chat-col">
      <div id="greeting" class="greeting">Hello! Welcome to Tbit</div>
      <div class="toolbar">
        <select id="lang-select"></select>
        <div class="spacer"></div>
        <button id="copy-btn" class="btn-ghost">Copy</button>
        <button id="export-btn" class="btn-ghost">Export</button>
        <button id="mem-btn" class="btn-lime">Memories</button>
      </div>

      <div id="messages"></div>
      <div id="suggest-bar"></div>

      <div class="composer">
        <input id="q-input" type="text" placeholder="Ask Tbit anything..." autocomplete="off">
        <button id="regen-btn" class="btn-ghost" title="Regenerate">&#8635;</button>
        <button id="send-btn" class="btn-run">RUN</button>
      </div>
      <div id="status">Ready</div>
    </div>
  </div>
</div>

<script>
const LANGUAGES = __LANGUAGES__;
const TOPICS = [
  ["Games", "Video games"], ["Technology", "Technology"], ["World", "World"],
  ["Movies", "Movies"], ["Space", "Space exploration"], ["Books", "Books"],
  ["Sports", "Sports"], ["Science", "Science"]
];
const DIAGRAM_KEYS = ["LCM Ladder","GCD / HCF Ladder","Factor Tree","Long Division","Multiplication Column","Column Addition","Column Subtraction"];

let token = localStorage.getItem("tbit_token") || "";
let currentEmail = "";
let isRegister = false;
let busy = false;
let suggestTimer = null;

const $ = id => document.getElementById(id);

LANGUAGES.forEach(l => { const o = document.createElement("option"); o.value = o.textContent = l; $("lang-select").appendChild(o); });
TOPICS.forEach(([label, topic]) => {
  const b = document.createElement("button");
  b.className = "topic-btn"; b.textContent = label;
  b.onclick = () => { $("sidebar").classList.remove("open"); sendQuestion("Tell me about " + topic); };
  $("topics").appendChild(b);
});

$("menu-btn").onclick = () => $("sidebar").classList.toggle("open");

function addMessage(sender, text, isUser=false) {
  const div = document.createElement("div");
  const isDiag = !isUser && DIAGRAM_KEYS.some(k => text.includes(k));
  div.className = "bubble" + (isUser ? " user" : "") + (isDiag ? " diagram" : "");
  const s = document.createElement("div"); s.className = "sender"; s.textContent = sender;
  const body = document.createElement("div"); body.textContent = text;
  div.append(s, body);
  $("messages").appendChild(div);
  $("messages").scrollTop = $("messages").scrollHeight;
}

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": token ? "Bearer " + token : "" },
    body: JSON.stringify(body || {})
  });
  return res.json();
}

function showAuth() {
  $("splash").classList.add("hidden");
  $("app").classList.add("hidden");
  $("auth").classList.remove("hidden");
}

function showApp(data) {
  currentEmail = data.email;
  $("sidebar-email").textContent = "Logged in:\n" + currentEmail;
  $("greeting").textContent = data.name ? `Hello, ${data.name}!` : "Hello! Welcome to Tbit";
  $("messages").innerHTML = "";
  if (data.history && data.history.length) {
    data.history.forEach(m => addMessage(m.role === "user" ? "YOU" : "TBIT", m.content, m.role === "user"));
  } else {
    addMessage("TBIT", "Welcome! Try 'lcm of 12, 18, 24', 'factor tree of 36', '125 / 5', '24 * 15', or ask who founded Tbit.");
  }
  $("splash").classList.add("hidden");
  $("auth").classList.add("hidden");
  $("app").classList.remove("hidden");
}

$("auth-toggle").onclick = () => {
  isRegister = !isRegister;
  $("auth-title").textContent = isRegister ? "Create your account" : "Welcome Back!";
  $("auth-submit").textContent = isRegister ? "CREATE ACCOUNT" : "LOGIN";
  $("auth-toggle").textContent = isRegister ? "Already registered? Login" : "New user? Create an account";
  $("auth-msg").textContent = "";
};

$("auth-submit").onclick = async () => {
  const email = $("email").value.trim(), password = $("password").value;
  const res = await api(isRegister ? "/api/register" : "/api/login", { email, password });
  if (!res.ok) { $("auth-msg").style.color = "#F87171"; $("auth-msg").textContent = res.error; return; }
  if (isRegister) {
    $("auth-msg").style.color = "#6EE7B7"; $("auth-msg").textContent = "Account created! Please login.";
    $("auth-toggle").click();
  } else {
    token = res.token; localStorage.setItem("tbit_token", token);
    showApp(res);
  }
};

async function sendQuestion(customQ=null, regen=false) {
  if (busy) return;
  const q = customQ !== null ? customQ : $("q-input").value.trim();
  if (!q && !regen) return;
  $("suggest-bar").innerHTML = "";
  if (!regen) { $("q-input").value = ""; addMessage("YOU", q, true); }
  busy = true; $("send-btn").disabled = true; $("send-btn").textContent = "...";
  $("status").textContent = regen ? "Regenerating..." : "Thinking..."; $("status").style.color = "var(--cyan)";
  try {
    const res = await api(regen ? "/api/regen" : "/api/ask", { question: q, language: $("lang-select").value });
    if (res.ok) { addMessage("TBIT", res.answer, false); if (res.name) $("greeting").textContent = `Hello, ${res.name}!`; }
    else addMessage("TBIT", res.error || "Something went wrong.", false);
  } catch (e) {
    addMessage("TBIT", "Connection error. Please try again.", false);
  } finally {
    busy = false; $("send-btn").disabled = false; $("send-btn").textContent = "RUN";
    $("status").textContent = "Ready"; $("status").style.color = "var(--muted)";
  }
}

$("send-btn").onclick = () => sendQuestion();
$("regen-btn").onclick = () => sendQuestion("", true);
$("q-input").addEventListener("keydown", e => { if (e.key === "Enter") sendQuestion(); });

$("q-input").addEventListener("input", () => {
  clearTimeout(suggestTimer);
  const val = $("q-input").value;
  if (!val || val.endsWith(" ")) { $("suggest-bar").innerHTML = ""; return; }
  const last = val.split(" ").pop().trim();
  if (last.length < 2) { $("suggest-bar").innerHTML = ""; return; }
  suggestTimer = setTimeout(async () => {
    const res = await api("/api/suggest", { prefix: last, language: $("lang-select").value });
    $("suggest-bar").innerHTML = "";
    (res.words || []).forEach(w => {
      const c = document.createElement("button"); c.className = "chip"; c.textContent = w;
      c.onclick = () => {
        const parts = $("q-input").value.split(" "); parts[parts.length - 1] = w;
        $("q-input").value = parts.join(" ") + " "; $("suggest-bar").innerHTML = ""; $("q-input").focus();
      };
      $("suggest-bar").appendChild(c);
    });
  }, 220);
});

$("copy-btn").onclick = async () => {
  const res = await api("/api/last_reply");
  if (res.reply) { await navigator.clipboard.writeText(res.reply); $("status").textContent = "Copied last answer."; }
};

$("mem-btn").onclick = async () => {
  const res = await api("/api/memories");
  alert(res.summary || "No saved memories yet.");
};

$("export-btn").onclick = async () => {
  const res = await api("/api/export");
  if (!res.text) return;
  const blob = new Blob([res.text], { type: "text/plain" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = res.filename; a.click();
};

$("clear-btn").onclick = async () => {
  if (busy) return;
  await api("/api/clear");
  $("messages").innerHTML = "";
  addMessage("TBIT", "Chat cleared! Your saved memories are still intact.");
  $("sidebar").classList.remove("open");
};

$("logout-btn").onclick = async () => {
  await api("/api/logout");
  token = ""; localStorage.removeItem("tbit_token");
  showAuth();
};

setTimeout(async () => {
  if (token) {
    const res = await api("/api/me");
    if (res.ok) { showApp(res); return; }
  }
  showAuth();
}, 1200);
</script>
</body>
</html>
""".replace("__LANGUAGES__", json.dumps(LANGUAGES))


# ==========================================
# HTTP SERVER
# ==========================================

class TbitHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    def _get_email(self):
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            tok = auth[7:].strip()
            return _sessions.get(tok, "")
        return ""

    def do_GET(self):
        data = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self._read_body()
        path = self.path

        if path == "/api/register":
            email = str(body.get("email", "")).strip().lower()
            password = str(body.get("password", ""))
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                return self._send_json({"ok": False, "error": "Please enter a valid email address."})
            if len(password) < 6:
                return self._send_json({"ok": False, "error": "Password must have at least 6 characters."})
            with _lock:
                accounts = read_json(ACCOUNT_FILE)
                if email in accounts:
                    return self._send_json({"ok": False, "error": "This email is already registered."})
                accounts[email] = make_password_record(password)
                write_json(ACCOUNT_FILE, accounts)
            return self._send_json({"ok": True})

        if path == "/api/login":
            email = str(body.get("email", "")).strip().lower()
            password = str(body.get("password", ""))
            with _lock:
                accounts = read_json(ACCOUNT_FILE)
                if email not in accounts or not check_password(password, accounts[email]):
                    return self._send_json({"ok": False, "error": "Incorrect email or password."})
                if isinstance(accounts[email], str):
                    accounts[email] = make_password_record(password)
                    write_json(ACCOUNT_FILE, accounts)
            tok = secrets.token_hex(24)
            _sessions[tok] = email
            chats = read_json(CHAT_FILE).get(email, [])
            mem = load_user_memory(email)
            return self._send_json({"ok": True, "token": tok, "email": email, "name": mem.get("name", ""), "history": chats})

        email = self._get_email()
        if not email:
            return self._send_json({"ok": False, "error": "Not logged in."}, 401)

        if path == "/api/me":
            return self._send_json({
                "ok": True, "email": email,
                "name": load_user_memory(email).get("name", ""),
                "history": read_json(CHAT_FILE).get(email, [])
            })

        if path == "/api/logout":
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                _sessions.pop(auth[7:].strip(), None)
            return self._send_json({"ok": True})

        if path == "/api/suggest":
            try:
                words = fetch_word_suggestions(str(body.get("prefix", "")), str(body.get("language", "English")))
            except Exception:
                words = []
            return self._send_json({"ok": True, "words": words})

        if path == "/api/memories":
            mem = load_user_memory(email)
            summary = handle_memory_command("what do you remember", mem, email) or "No saved memories yet."
            return self._send_json({"ok": True, "summary": summary})

        if path == "/api/last_reply":
            history = read_json(CHAT_FILE).get(email, [])
            reply = next((m["content"] for m in reversed(history) if m.get("role") == "assistant" and m.get("content")), "")
            return self._send_json({"ok": True, "reply": reply})

        if path == "/api/export":
            history = read_json(CHAT_FILE).get(email, [])
            lines = [f"Tbit Chat Export ({email})", "=" * 42, ""]
            for m in history:
                lines.append(f"{'YOU' if m.get('role') == 'user' else 'TBIT'}:\n{m.get('content', '')}\n")
            return self._send_json({"ok": True, "filename": f"tbit_chat_{datetime.now().strftime('%Y%m%d_%H%M')}.txt", "text": "\n".join(lines)})

        if path == "/api/clear":
            with _lock:
                chats = read_json(CHAT_FILE)
                chats[email] = []
                write_json(CHAT_FILE, chats)
            return self._send_json({"ok": True})

        if path in {"/api/ask", "/api/regen"}:
            lang = str(body.get("language", "English"))
            with _lock:
                all_chats = read_json(CHAT_FILE)
                history = list(all_chats.get(email, []))
            mem = load_user_memory(email)

            if path == "/api/regen":
                q = next((m["content"] for m in reversed(history) if m.get("role") == "user" and m.get("content")), "")
                if not q:
                    return self._send_json({"ok": False, "error": "Ask a question first to regenerate an answer."})
            else:
                q = str(body.get("question", "")).strip()
                if not q:
                    return self._send_json({"ok": False, "error": "Empty question."})
                history.append({"role": "user", "content": q})

            answer = get_answer(q, lang, email, history, mem)
            history.append({"role": "assistant", "content": answer})

            with _lock:
                all_chats = read_json(CHAT_FILE)
                all_chats[email] = history
                write_json(CHAT_FILE, all_chats)
            return self._send_json({"ok": True, "answer": answer, "name": mem.get("name", "")})

        return self._send_json({"ok": False, "error": "Not found"}, 404)


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), TbitHandler)
    url = f"http://localhost:{PORT}"
    print(f"Tbit running at {url}")
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
