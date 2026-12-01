"""Nhận diện offline và bổ sung từ khóa tiếng Việt cho riêng nhánh BM25."""
import re
from functools import cache
from unicodedata import normalize

# Từ khóa truy xuất, không mang kết luận pháp lý; dense vẫn nhận câu gốc.
_TERMS = {
    'probation': 'thử việc', 'minimum wage': 'lương tối thiểu', 'wage': 'tiền lương',
    'overtime': 'làm thêm giờ', 'annual leave': 'nghỉ hằng năm', 'leave': 'nghỉ phép',
    'maternity': 'thai sản', 'termination': 'chấm dứt hợp đồng', 'terminate': 'chấm dứt hợp đồng',
    'dismissal': 'sa thải', 'severance': 'trợ cấp thôi việc', 'notice': 'báo trước',
    'contract': 'hợp đồng lao động', 'social insurance': 'bảo hiểm xã hội',
    'working hours': 'thời giờ làm việc', 'night shift': 'làm việc ban đêm',
    'public holiday': 'nghỉ lễ', 'retirement': 'nghỉ hưu', 'disciplinary': 'kỷ luật lao động',
    'strike': 'đình công', 'trade union': 'công đoàn', 'work permit': 'giấy phép lao động',
    'foreign worker': 'lao động nước ngoài', 'occupational accident': 'tai nạn lao động',
    'collective agreement': 'thỏa ước lao động tập thể', 'employee': 'người lao động',
    'employer': 'người sử dụng lao động', 'workplace harassment': 'quấy rối tại nơi làm việc',
}


@cache
def _detector():
    from langdetect import DetectorFactory, PROFILES_DIRECTORY

    detector = DetectorFactory()
    detector.load_profile(PROFILES_DIRECTORY)
    detector.set_seed(0)
    return detector


def detect_language(text: str, default: str = 'vi') -> str:
    from langdetect.lang_detect_exception import LangDetectException

    sample = re.sub(r'\[[^\]\n]{1,60}\]', ' ', normalize('NFC', text))[:3000]
    if sum(ch.isalpha() for ch in sample) < 5:
        return default
    try:
        detector = _detector().create()
        detector.append(sample)
        first = detector.get_probabilities()[0]
        return first.lang if first.prob >= 0.65 else default
    except LangDetectException:
        return default


def sparse_keywords(text: str) -> str:
    """Dịch cụm từ offline theo bảng hẹp; không gọi LLM bằng câu hỏi thực."""
    return ' '.join(vi for en, vi in _TERMS.items() if re.search(rf'\b{en}(?:s|es|d)?\b', text.lower()))


def language_label(code: str) -> str:
    return {'en': 'English', 'vi': 'tiếng Việt'}.get(code, f'ngôn ngữ mã ISO {code}')
