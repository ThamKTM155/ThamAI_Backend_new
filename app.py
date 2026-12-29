from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

from utils.governance import load_governance_policy
from utils.internal_auth import (
    InternalAuthConfigurationError,
    verify_internal_authorization,
)

from utils.memory_segments_client import (
    fetch_memory_segments,
    MemorySegmentsClientError,
)

from utils.logger import logger
from config.settings import OPENROUTER_API_KEY


from utils.rule_engine import (
    check_local_response,
    memory_first,
    format_memory_reply
)
from utils.cache_engine import (
    get_cache,
    save_cache
)

MEMORY_URL = "http://127.0.0.1:5005/memory"
# =========================
# APP
# =========================

app = Flask(__name__)
CORS(app)
@app.route("/favicon.ico")
def favicon():
    return app.send_static_file("favicon.ico")
logger.info("THAMAI SERVER STARTED")

# =========================
# HOME
# =========================

@app.route("/")
def home():

    return jsonify({
        "message": "ThamAI Backend hoạt động tốt!"
    })

# =========================
# TEST
# =========================

@app.route("/test")
def test():

    return jsonify({
        "message": "Backend đang online"
    })

# =========================
# HEALTH
# =========================

@app.route("/health")
def health():

    return jsonify({
        "status": "ok",
        "ai": "online",
        "version": "v1"
    })
@app.route("/memory_test")
def memory_test():

    try:

        r = requests.get(
            MEMORY_URL,
            params={"q": "vợ"},
            timeout=15
        )

        return r.json()

    except Exception as e:

        return {
            "error": str(e)
        }

# =========================
# CHAT
# =========================

@app.route("/chat", methods=["POST"])
def chat():

    try:

        # ===== BUILD-THAMAI-GOV-001.4B =====
        governance = load_governance_policy()

        if governance.get("status") != "READY":

            logger.error(
                "THAMAI-GOV-001 BLOCK: %s",
                governance.get("reason", "Unknown governance error")
            )

            return jsonify({
                "reply": "ThamAI tạm dừng xử lý vì không xác minh được quy chế hoạt động.",
                "error_code": "GOVERNANCE_BLOCK"
            }), 503

        governance_policy = governance["policy"]

        # ===== END BUILD-THAMAI-GOV-001.4B =====

        # Lấy dữ liệu frontend gửi lên
        data = request.get_json(silent=True) or {}

        raw_message = data.get("message", "")
        if not isinstance(raw_message, str) or not raw_message.strip():
            return jsonify({
                "reply": "Anh chưa nhập nội dung."
            }), 400

        message = raw_message.strip()
        # ===== BUILD-40A =====
        #identity_reply = answer_identity(message)

        #if identity_reply is not None:

        #    return jsonify({
        #        "reply": identity_reply
        #})

        # ===== Hết BUILD-40A =====
        # ===== BUILD-39D =====

        cache_reply = get_cache(message)

        if cache_reply is not None:

            return jsonify({
                "reply": cache_reply
            })

        # ===== Hết BUILD-39D =====

        # ===== BUILD-39A =====

        local_reply = check_local_response(message)

        if local_reply is not None:

            return jsonify({
                "reply": local_reply
            })

        # ===== Hết BUILD-39A =====

        # ===== BUILD-SEG-005: MEMORYAI SEGMENT INTEGRATION =====
        # MemoryAI content is kept inside the local ThamAI stack.
        # Never place Segment content in the OpenRouter request payload.
        memory_envelope = None
        candidate_segments = []

        try:
            memory_envelope = fetch_memory_segments(
                message,
                timeout=15,
            )
        except MemorySegmentsClientError as exc:
            logger.warning(
                "BUILD-SEG-005 MemoryAI client unavailable: %s",
                exc.code,
            )
        except Exception:
            # Fail closed for memory content; do not log question or payload.
            logger.error("BUILD-SEG-005 unexpected MemoryAI client failure")

        if isinstance(memory_envelope, dict):
            raw_segments = memory_envelope.get("segments", [])
            if isinstance(raw_segments, list):
                candidate_segments = [
                    segment for segment in raw_segments
                    if isinstance(segment, dict)
                ]

        # D4 is credential material: never display or forward any part of a
        # mixed envelope containing D4, even if other segments look harmless.
        if any(
            segment.get("declared_data_class") == "D4"
            for segment in candidate_segments
        ):
            logger.warning("BUILD-SEG-005 blocked D4 MemoryAI envelope")
            return jsonify({
                "reply": "MemoryAI phát hiện dữ liệu thuộc nhóm thông tin xác thực; nội dung này không được hiển thị trong cuộc trò chuyện."
            })

        memory_segments = [
            segment
            for segment in candidate_segments
            if segment.get("kind") != "user_input"
            and isinstance(segment.get("content"), str)
            and segment.get("content").strip()
        ]

        if memory_segments:
            formatted_memory_parts = [
                format_memory_reply(segment["content"]).strip()
                for segment in memory_segments
            ]
            memory_reply = "\n\n".join(
                part for part in formatted_memory_parts if part
            )

            if memory_reply.strip():
                logger.info(
                    "BUILD-SEG-005 MemoryAI local reply: segments=%d",
                    len(memory_segments),
                )

                return jsonify({
                    "reply": memory_reply
                })

        # Strict egress gate: only one explicit D0 user_input segment may
        # authorize sending the original question to an external AI provider.
        # UNKNOWN, D1-D4, missing, duplicated, or unavailable classification
        # fails closed. No MemoryAI segment content is sent externally.
        user_input_segments = [
            segment for segment in candidate_segments
            if segment.get("kind") == "user_input"
        ]
        user_input_is_public = (
            len(user_input_segments) == 1
            and user_input_segments[0].get("declared_data_class") == "D0"
        )

        if not user_input_is_public:
            logger.warning(
                "BUILD-SEG-005 external egress blocked: user input is not explicitly D0"
            )
            return jsonify({
                "reply": "Câu hỏi chưa được phân loại là dữ liệu công khai. Vì vậy, ThamAI giữ câu hỏi trong hệ thống nội bộ và không gửi sang AI bên ngoài."
            })

        # Public D0 question only may continue to the existing OpenRouter path.
        # Memory context is deliberately absent from the external payload.
        memory_context = ""
        # ===== END BUILD-SEG-005 =====
        # Kiểm tra API KEY
        if not OPENROUTER_API_KEY:

            return jsonify({
                "reply": "Thiếu OPENAI_API_KEY trong file .env"
            })

        # Payload gửi AI
        payload = {
            "model": "openrouter/free",
            "messages": [
                {
                    "role": "system",
                    "content": f"""
                                Bạn là ThamAI.

                                QUY CHẾ HOẠT ĐỘNG THAMAI-GOV-001:

                                Nội dung quy chế chính thức:

                                {governance_policy}

                                QUY TẮC KHI KHÔNG CÓ KẾT QUẢ BỘ NHỚ ĐƯỢC PHÉP:

                1. Chỉ trả lời câu hỏi hiện tại.
                2. Không khẳng định đã truy xuất dữ liệu nội bộ.
                3. Không tự bịa thông tin.
                """
                },
                {
                    "role": "user",
                    "content": message
                }
            ]
        }

        # Header Authorization

        headers_data = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY.strip()}",
            "Content-Type": "application/json"
        }

        # Gửi request OpenRouter
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers=headers_data,
            json=payload,
            timeout=60
        )

        # Response JSON
        result = response.json()

        # Nếu lỗi
        if "choices" not in result:

            return jsonify({
                "reply": "OpenRouter lỗi:\n" + str(result)
            })

        # Nội dung AI
        reply = result["choices"][0]["message"]["content"]

        return jsonify({
            "reply": reply
        })

    except Exception as e:

        print("LỖI AI:", str(e))

        return jsonify({
            "reply": f"Lỗi AI: {str(e)}"
        })

# =========================
# BUILD-64I.02I : AI GATEWAY ENDPOINT
# =========================

@app.route('/ai', methods=['POST'])
def ai_gateway():

    try:

        # ===== BUILD-AUTH-001 =====
        try:
            authorized = verify_internal_authorization(
                request.headers.get("Authorization")
            )
        except InternalAuthConfigurationError:
            logger.error("BUILD-AUTH-001 BLOCK: internal auth configuration unavailable")
            return jsonify({
                "reply": "Kết nối nội bộ chưa được cấu hình xác thực.",
                "error_code": "INTERNAL_AUTH_NOT_CONFIGURED"
            }), 503

        if not authorized:
            return jsonify({
                "reply": "Yêu cầu không được xác thực.",
                "error_code": "INTERNAL_AUTH_REQUIRED"
            }), 401
        # ===== END BUILD-AUTH-001 =====

        # ===== BUILD-THAMAI-GOV-001.4B =====
        governance = load_governance_policy()

        if governance.get("status") != "READY":

            logger.error(
                "THAMAI-GOV-001 BLOCK: %s",
                governance.get("reason", "Unknown governance error")
            )

            return jsonify({
                "reply": "ThamAI tạm dừng xử lý vì không xác minh được quy chế hoạt động.",
                "error_code": "GOVERNANCE_BLOCK"
            }), 503

        governance_policy = governance["policy"]

        # ===== END BUILD-THAMAI-GOV-001.4B =====

        data = request.get_json(silent=True) or {}
        message = data.get('message', '').strip()

        if not message:
            return jsonify({
                'reply': 'Anh chưa nhập nội dung.'
            }), 400

        if not OPENROUTER_API_KEY:
            return jsonify({
                'reply': 'Thiếu OPENAI_API_KEY trong file .env'
            }), 500

        payload = {
            'model': 'openrouter/free',
            'messages': [
                {
                    'role': 'system',
                    'content': f"""
                Bạn là ThamAI.

                QUY CHẾ HOẠT ĐỘNG THAMAI-GOV-001:

                Nội dung quy chế chính thức:

                {governance_policy}

                QUY TẮC TRẢ LỜI:

                - Trả lời tự nhiên, chính xác.
                - Không tự bịa thông tin.
                - Phải tuân thủ các nguyên tắc và giới hạn trong THAMAI-GOV-001.
                """
                },
                {
                    'role': 'user',
                    'content': message
                }
            ]
        }

        headers_data = {
            'Authorization': f'Bearer {OPENROUTER_API_KEY.strip()}',
            'Content-Type': 'application/json'
        }

        response = requests.post(
            url='https://openrouter.ai/api/v1/chat/completions',
            headers=headers_data,
            json=payload,
            timeout=60
        )

        result = response.json()

        if 'choices' not in result:
            return jsonify({
                'reply': 'OpenRouter lỗi:\n' + str(result)
            }), 502

        reply = result['choices'][0]['message']['content']

        return jsonify({
            'reply': reply
        })

    except Exception as e:

        print('LỖI AI GATEWAY:', str(e))

        return jsonify({
            'reply': f'Lỗi AI Gateway: {str(e)}'
        }), 500

# =========================
# RUN LOCAL
# =========================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )