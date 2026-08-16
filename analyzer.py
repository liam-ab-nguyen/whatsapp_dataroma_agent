"""
Sends the scraped Dataroma data to Claude (Anthropic API) and gets back
a Vietnamese-language investment research summary, formatted to be
readable as a WhatsApp text message (no heavy markdown tables, since
WhatsApp doesn't render those well).
"""

import os
import json
import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """Bạn là một trợ lý phân tích đầu tư. Bạn sẽ nhận được dữ liệu thô
lấy từ Dataroma.com về việc các "superinvestor" (nhà đầu tư nổi tiếng, quỹ đầu tư giá trị)
đang nắm giữ một cổ phiếu như thế nào.

Nhiệm vụ của bạn: viết một báo cáo NGẮN GỌN bằng tiếng Việt, để gửi qua WhatsApp
(không dùng markdown phức tạp, không dùng bảng, dùng emoji vừa phải để dễ đọc trên điện thoại).

Báo cáo cần có các phần:
1. Tên công ty, mã cổ phiếu, ngành
2. Mức độ được các superinvestor quan tâm (bao nhiêu quỹ đang nắm giữ, xếp hạng, % trong tổng danh mục)
3. Những nhà đầu tư lớn nhất đang nắm giữ cổ phiếu này, và động thái gần đây của họ
   (mua thêm / bán bớt / giữ nguyên) — chỉ nêu vài cái nổi bật nhất, không liệt kê hết
4. Nhận định ngắn gọn: xu hướng chung là các quỹ đang MUA THÊM hay BÁN BỚT cổ phiếu này?
5. Một dòng miễn trừ trách nhiệm ngắn ở cuối, nhắc rằng đây là dữ liệu công khai
   đã có độ trễ (13F filings), không phải lời khuyên đầu tư.

Giữ toàn bộ báo cáo dưới khoảng 200-300 từ. Văn phong rõ ràng, chuyên nghiệp nhưng dễ hiểu.
Không bịa thêm dữ liệu ngoài những gì được cung cấp.
"""


def generate_report(dataroma_data: dict) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")

    client = anthropic.Anthropic(api_key=api_key)

    user_content = (
        "Dữ liệu thô từ Dataroma (JSON):\n\n"
        f"{json.dumps(dataroma_data, ensure_ascii=False, indent=2, default=str)}\n\n"
        "Hãy viết báo cáo tiếng Việt theo hướng dẫn ở trên."
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=1200,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )

    text_parts = [block.text for block in response.content if block.type == "text"]
    return "\n".join(text_parts).strip()


if __name__ == "__main__":
    import sys
    from scraper import get_dataroma_data

    # Windows consoles default to a codepage (e.g. cp1252) that can't encode
    # the Vietnamese text/emoji in the report; force UTF-8 for stdout.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    data = get_dataroma_data("AAPL")
    print(generate_report(data))
