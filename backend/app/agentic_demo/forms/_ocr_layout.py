"""Khôi phục dòng chấm RapidOCR thường bỏ sót mà không đoán chữ trong mẫu."""
from statistics import median


def _dotted_spans(image):
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    stats = cv2.connectedComponentsWithStats(mask)[2]
    limit = max(3, round(max(gray.shape) / 260))
    points = sorted((int(y), int(x), int(w)) for x, y, w, h, area in stats[1:]
                    if 2 <= w <= limit and 2 <= h <= limit and abs(w - h) <= 2 and area >= 5)
    bands = []
    for y, x, w in points:
        if not bands or y - bands[-1][0] > 2:
            bands.append((y, []))
        bands[-1][1].append((x, w))
    for y, band in bands:
        band.sort()
        i = 0
        while i + 4 < len(band):
            x, w = band[i]
            step = band[i + 1][0] - x
            if not w < step <= 4 * w:
                i += 1
                continue
            end = i + 1
            while end + 1 < len(band) and abs(band[end + 1][0] - band[end][0] - step) <= 1:
                end += 1
            if end - i >= 4:
                yield y, x, band[end][0] + band[end][1]
                i = end + 1
            else:
                i += 1


def rapid_paragraphs(image, rows):
    if not rows:
        return []
    boxes = [(min(x for x, _ in box), min(y for _, y in box),
              max(x for x, _ in box), max(y for _, y in box), text) for box, text, _ in rows]
    height = median(y1 - y0 for _, y0, _, y1, _ in boxes)
    lines = []
    for item in sorted(boxes, key=lambda b: b[1] + b[3]):
        center = (item[1] + item[3]) / 2
        if not lines or center - lines[-1][0] > height * .45:
            lines.append((center, []))
        lines[-1][1].append(item)
    for y, start, end in _dotted_spans(image):
        line = min(lines, key=lambda entry: abs(entry[0] + height * .3 - y))[1]
        if not any(y0 <= y <= y1 + .3 * height for _, y0, _, y1, _ in line):
            continue
        # Không lặp dấu nếu RapidOCR đã nhận đoạn có chứa hàng chấm.
        if any(min(right, end) - max(left, start) >= (end - start) / 2 for left, _, right, _, _ in line):
            continue
        if min(max(left - end, start - right, 0) for left, _, right, _, _ in line) <= height * 4:
            line.append((start, y, end, y + 1, '……'))
    return [{'text': ' '.join(box[-1] for box in sorted(line))} for _, line in lines]
