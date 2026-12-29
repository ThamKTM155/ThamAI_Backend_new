# =======================================
# rule_engine.py
# BUILD-39
# =======================================

def check_local_response(message):

    text = " ".join(message.lower().strip().split())

    greetings = [
        "xin chào",
        "chào",
        "hello",
        "hi",
        "chào tham ai",
        "xin chào tham ai",
        "chào thamai",
        "xin chào thamai",
        "chào người bạn đồng hành",
        "xin chào người bạn đồng hành",
        "chào em",
        "xin chào em",
        "chào bạn",
        "xin chào bạn",
        "chào minh ai",
        "xin chào minh ai",
        "chào chú",
        "xin chào chú"
    ]

    if text in greetings:

        return (
            "Xin chào! Tôi là ThamAI. "
            "Rất vui được đồng hành và hỗ trợ chú."
        )

    return None

def memory_first(message, memory_context):

    """
    Nếu Memory đã đủ thông tin thì
    trả lời luôn, không gọi AI.
    """

    if not memory_context.strip():
        return None

    text = message.lower().strip()

    short_questions = [
        "vợ",
        "autoyoutube",
        "memoryai",
        "thamai",
        "memoryai_projectos",
        "thamai_projectos",

        "graph_rules",
        "what is graph_rules?",
        "graph_rules thuộc project nào?"
    ]

    if text in short_questions:

        return memory_context

    return None

def format_memory_reply(text):

    if not text:
        return text

    lines = []

    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        if "==========" in line:
            continue

        if line.startswith("🔍 Top"):
            continue

        if line.startswith("KẾT QUẢ"):
            continue

        lines.append(line)

    return "\n".join(lines)