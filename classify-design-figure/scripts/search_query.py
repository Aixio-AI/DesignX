"""Interpret search terms without turning event copy into image constraints."""
import re
import unicodedata

from image_geometry import canonical_ratio


_PAIR = re.compile(
    r"(?<![a-z0-9_])(?P<tag>aspect_ratio_|ratio_)?"
    r"(?P<w>\d+)\s*(?P<sep>[:/_])\s*(?P<h>\d+)(?![0-9_])"
)
_CLOCK = r"(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s*[ap]\.?m\.?)?"
_DATE = r"(?:\d{4}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{1,2}|\d{1,2}/\d{1,2}(?:/\d{2,4})?)"
# Match the complete interval before considering individual pairs. Either end
# can look exactly like a screen format (e.g. 9:16 AM – 4:30 PM).
_INTERVAL = re.compile(rf"(?<![\d_]){_CLOCK}\s*(?:[-–—~〜至到]|to|until)\s*{_CLOCK}(?![\d_:])")
_DATE_OR_CLOCK = re.compile(
    rf"(?<![\d_])(?:{_DATE}(?:(?:t|,?\s+){_CLOCK}(?!\s*(?:poster|海报|画幅|比例)))?"
    r"|\d{1,2}:\d{2}:\d{2})(?![\d_])"
)
_TIME_BEFORE = re.compile(r"(?:\b(?:at|time|from|until|starts?|ends?)|时间|开场|开始|结束|上午|下午|晚上)\s*:?\s*$")
_TIME_AFTER = re.compile(r"\s*(?:[ap]\.?m\.?\b|开场|开始|结束)")


def explicit_ratio(value):
    ratio = canonical_ratio(unicodedata.normalize("NFKC", value))
    if ratio in {"portrait", "landscape", "square", "mixed_aspect_ratios"} or re.fullmatch(
            r"[1-9]\d*:[1-9]\d*", ratio):
        return ratio
    raise ValueError("Expected a positive width:height or an orientation.")


def split_query(text, explicit):
    """Explicit filters win. Only infer an unambiguous ratio from free text."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = _INTERVAL.sub(" ", text)
    text = _DATE_OR_CLOCK.sub(" ", text)
    ratios = []

    def extract(match):
        if explicit:
            return " "
        width, height, sep = match["w"], match["h"], match["sep"]
        if max(len(width), len(height)) > 9 or not int(width) or not int(height):
            return " "
        if not match["tag"]:
            if sep == "/" and min(int(width), int(height)) <= 31:
                return " "
            if sep == ":" and int(width) <= 23 and len(height) == 2 and int(height) < 60:
                # Common screen formats also look like times. Respect clock cues.
                if ((width, height) not in {("9", "16"), ("16", "10"), ("10", "16")}
                        or _TIME_BEFORE.search(text[:match.start()])
                        or _TIME_AFTER.match(text[match.end():])):
                    return " "
        ratios.append(canonical_ratio(match[0]))
        return " "

    terms = _PAIR.sub(extract, text)
    return terms, ratios


# Offline hints for common briefs. Keep the original tokens for local Chinese
# metadata and let the selected catalog override these defaults via aliases.
TYPE_HINTS = {
    "海报": "Poster", "广告": "Advertisement", "演示文稿": "Presentation",
    "幻灯片": "Presentation", "传单": "Flyer", "名片": "Business Card",
    "封面": "Cover Graphic", "书籍封面": "Book Cover", "菜单": "Menu",
    "商品主图": "Product Main Image", "横幅": "Banner", "邀请函": "Invitation",
}
_TERMS = {
    "咖啡节": "coffee festival", "咖啡": "coffee", "奶茶": "milk tea",
    "柠檬": "lemon", "汽水": "soda", "气泡水": "sparkling water",
    "气泡饮料": "sparkling beverage", "饮料": "beverage", "饮品": "beverage",
    "果汁": "juice", "葡萄": "grape", "雪糕": "ice cream", "冰淇淋": "ice cream",
    "美食": "food", "甜品": "dessert", "餐厅": "restaurant", "美妆": "beauty",
    "护肤": "skincare", "手机": "smartphone", "耳机": "headphones", "机器人": "robot",
    "深圳": "shenzhen", "旅游": "travel", "城市": "city", "风景": "landscape",
    "音乐节": "music festival", "音乐": "music", "运动": "sports", "促销": "promotion",
    "新品": "launch", "活动": "event", "夏日": "summer", "夏季": "summer",
    "春节": "chinese new year", "圣诞": "christmas", "教育": "education",
    "科技": "technology", "科研": "research", "学术": "academic", "年报": "annual report",
    "极简": "minimal", "复古": "retro", "现代": "modern", "插画": "illustration",
    "金属": "metallic", "蓝色": "blue", "红色": "red", "绿色": "green",
}
_TERM_PATTERN = re.compile("|".join(sorted(_TERMS, key=len, reverse=True)))


def expanded_terms(text, meta):
    """Expand known words once per query, never on every catalog document."""
    if text.isascii():
        return text
    aliases = meta.get("aliases", {})
    local = {key: target for group in aliases.values() if isinstance(group, dict)
             for key, target in group.items() if key and not key.isascii()
             and isinstance(target, str) and key in text}
    extra = [text, *local.values()]
    for key in sorted(local, key=len, reverse=True):
        text = text.replace(key, " ")
    extra.extend(_TERMS[m[0]] for m in _TERM_PATTERN.finditer(text))
    return " ".join(extra)
