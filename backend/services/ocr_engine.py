import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Try importing PaddleOCR, gracefully handle unavailability
try:
    from paddleocr import PaddleOCR
    _ocr = PaddleOCR(use_angle_cls=True, lang='ch', show_log=False)
    OCR_AVAILABLE = True
except Exception as e:
    logger.warning(f"PaddleOCR not available: {e}")
    _ocr = None
    OCR_AVAILABLE = False


async def ocr_image(image_path: str) -> str:
    """Run OCR on image, return extracted text."""
    if not OCR_AVAILABLE:
        raise RuntimeError(
            "PaddleOCR is not installed. Install with: pip install paddleocr paddlepaddle"
        )
    result = _ocr.ocr(image_path, cls=True)
    lines = []
    if result and result[0]:
        for line_info in result[0]:
            if line_info and len(line_info) >= 2:
                text = line_info[1][0]
                lines.append(text)
    return "\n".join(lines)


def parse_fund_data_from_text(text: str) -> list[dict]:
    """Extract fund holding data from OCR/raw text using regex.

    Handles common patterns from Alipay/Tiantian fund screenshots:
    - Fund codes (6 digits starting with 0/1/2/5/6/7)
    - Money amounts (¥ or plain numbers)
    - Return percentages (+12.3%, -5.2%)
    """
    results = []
    lines = text.strip().split("\n")

    fund_code_pattern = re.compile(r'\b(\d{6})\b')
    amount_pattern = re.compile(r'[¥￥]?\s*([\d,]+\.?\d{0,2})')

    current_fund = {}

    for line in lines:
        line = line.strip()
        if not line:
            if current_fund and "fund_code" in current_fund:
                results.append(current_fund)
            current_fund = {}
            continue

        # Detect fund code (6 digits, valid prefix)
        code_match = fund_code_pattern.search(line)
        if code_match and "fund_code" not in current_fund:
            code = code_match.group(1)
            if code.startswith(("0", "1", "2", "5", "6", "7")):
                current_fund["fund_code"] = code
                name_part = line[:code_match.start()].strip()
                if name_part:
                    current_fund["fund_name"] = re.sub(r'[代号碼\(\)]', '', name_part).strip()

        # Detect amounts
        amount_matches = amount_pattern.findall(line)
        for amt_str in amount_matches:
            amt = float(amt_str.replace(",", ""))
            if amt >= 100 and "buy_amount" not in current_fund:
                current_fund["buy_amount"] = amt

        # Detect percentage
        pct_match = re.search(r'([+-]?\d+\.?\d*)%', line)
        if pct_match and "return_pct" not in current_fund:
            current_fund["return_pct"] = float(pct_match.group(1))

    if current_fund and "fund_code" in current_fund:
        results.append(current_fund)

    return results
