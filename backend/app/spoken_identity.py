"""Uzbek spoken and keypad formats used by the call handler and registry lookup."""
import re
from datetime import date, datetime

if __package__:
    from .passport_standard import NUMBER_PREFIXES, PASSPORT_SERIES, passport_series
else:
    from passport_standard import NUMBER_PREFIXES, PASSPORT_SERIES, passport_series


def normalize(text):
    return re.sub(r"['’‘ʻʼ`]", "", text.casefold())


ONES = dict(zip("nol bir ikki uch tort besh olti yetti sakkiz toqqiz".split(), range(10)))
UNIT_VALUES = ONES | {str(value): value for value in ONES.values()}
TENS = dict(zip("on yigirma ottiz qirq ellik oltmish yetmish sakson toqson".split(), range(10, 100, 10)))
NUMBER_WORD = re.compile("|".join(sorted((*ONES, *TENS, "yuz", "ming", "million"), key=len, reverse=True)) + r"|[0-9]+")
SCALES = {"ming": 1000, "million": 1000000}
NUMBER_STEMS = set(ONES) | set(TENS) | {"yuz", "ming"}


def under_thousand(words, pos):
    """Read a single group and leave the next spoken group untouched."""
    word = words[pos]
    prefix = 0
    if word == "yuz":
        prefix = 100
        pos += 1
    elif (pos + 1 < len(words) and words[pos + 1] == "yuz"
          and UNIT_VALUES.get(word, 0)):
        prefix = UNIT_VALUES[word] * 100
        pos += 2
    if pos == len(words) or words[pos] in SCALES:
        return str(prefix), pos
    word = words[pos]
    if word in TENS:
        tail = TENS[word]
        pos += 1
        if pos < len(words) and UNIT_VALUES.get(words[pos], 0) and words[pos + 1:pos + 2] != ["yuz"]:
            tail += UNIT_VALUES[words[pos]]
            pos += 1
        return str(prefix + tail), pos
    if prefix and (word == "nol" or word == "yuz" or words[pos + 1:pos + 2] == ["yuz"]
                   or (word.isdigit() and (word.startswith("0") or int(word) >= 100))):
        return str(prefix), pos
    value = str(ONES.get(word, word))
    return (str(prefix + int(value)) if prefix else value), pos + 1


def digit_groups(text):
    """Concatenate spoken groups, preserving zeroes and explicit pauses."""
    groups = []
    # Whisper can stretch the vowel in "uch" on narrowband telephone audio.
    normalized = re.sub(r"\b(?:u+uch|uich)\b", "uch", normalize(text))
    normalized = re.sub(r"yigi(?:rtma|rdma|rdishma)|yigrima", "yigirma", normalized)
    for part in re.split(r"[.,/\-]+", normalized):
        words = NUMBER_WORD.findall(part)
        if "".join(words) != "".join(part.split()):
            return ""
        pos = 0
        while pos < len(words):
            total, last_scale = 0, float("inf")
            while pos < len(words):
                if words[pos] in SCALES:
                    group = "1"
                else:
                    group, pos = under_thousand(words, pos)
                if pos == len(words) or words[pos] not in SCALES:
                    break
                scale = SCALES[words[pos]]
                if scale >= last_scale or int(group) >= 1000:
                    return ""
                total += int(group) * scale
                last_scale = scale
                pos += 1
                group = "0"
            groups.append(str(total + int(group)) if total else group)
    return "".join(groups)


def passport_number(text):
    value = normalize(text).strip(" .,!?")
    value = re.sub(r"^(?:(?:mening|men)\s+)?(?:(?:pas{1,2}port(?:im|imning)?|hujjatim)\s*)?"
                   r"(?:seriya(?:si|m)?\s*)?[:,-]?\s*", "", value)
    # Test only known pronunciations. The remainder must be a complete number.
    for series, pattern in NUMBER_PREFIXES:
        match = pattern.match(value)
        if match:
            tail = value[match.end():].lstrip(" .,-")
            tail = re.sub(r"^(?:raqam(?:i|im)?|nomer(?:i|im)?)\s*[:,-]?\s*", "", tail)
            digits = digit_groups(tail)
            if re.fullmatch(r"[0-9]{7,8}", digits):
                return series + digits
    return ""


MONTHS = "yanvar fevral mart aprel may iyun iyul avgust sentabr oktabr noyabr dekabr".split()


def calendar_date(year, month, day):
    try:
        result = date(int(year), int(month), int(day))
        if result.year >= 1000 and result <= date.today():
            return result.isoformat()
    except (ValueError, OverflowError):
        pass
    return ""


def birth_date(text):
    value = normalize(text).strip(" .,!?")
    value = re.sub(r"^(?:(?:men|mening)\s+)?(?:tugilgan (?:kunim|sanam)\s*[:,-]?\s*)?", "", value)
    value = re.sub(r"\s+tugilganman$", "", value)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %m %Y", "%d%m%Y"):
        if fmt == "%d%m%Y" and not re.fullmatch(r"[0-9]{8}", value):
            continue
        try:
            d = datetime.strptime(value, fmt)
            return calendar_date(d.year, d.month, d.day)
        except ValueError:
            pass

    # Keep day/month/year boundaries even with mixed Whisper output ("7-aprel 2003-yil").
    words = re.sub(r"[-.,/]", " ", value).split()
    parts = []
    for word in words:
        if word in ("yil", "yili", "yilda", "yilning", "oy", "oyi", "oyining", "kun", "kuni"):
            continue
        word = re.sub(r"^([0-9]+)(?:inchi|nchi|chi)$", r"\1", word)
        month = re.fullmatch(r"(" + "|".join(MONTHS) + r")(?:da|ida|ning|ining)", word)
        if month:
            word = month[1]
        if word not in ONES and word not in TENS:
            for ending in ("inchi", "nchi"):
                if word.endswith(ending) and word[:-len(ending)] in NUMBER_STEMS:
                    word = word[:-len(ending)]
                    break
        parts.append(word)
    months = [i for i, word in enumerate(parts) if word in MONTHS]
    dates = set()
    if months:
        if len(months) != 1:
            return ""
        pos = months[0]
        month = MONTHS.index(parts[pos]) + 1
        if 0 < pos < len(parts) - 1:
            splits = [(parts[:pos], parts[pos + 1:])]
        else:
            numbers = parts[1:] if pos == 0 else parts[:-1]
            splits = [(numbers[:i], numbers[i:]) for i in range(1, len(numbers))]
        for left, right in splits:
            a, b = digit_groups(" ".join(left)), digit_groups(" ".join(right))
            if len(a) == 4 and 1 <= len(b) <= 2:
                dates.add(calendar_date(a, month, b))
            if len(b) == 4 and 1 <= len(a) <= 2:
                dates.add(calendar_date(b, month, a))
    else:
        # A numeric spoken date follows the prompted day, month, year order.
        digits = digit_groups(" ".join(parts))
        if len(digits) == 8:
            return calendar_date(digits[4:], digits[2:4], digits[:2])
        for i in range(1, len(parts) - 1):
            day = digit_groups(" ".join(parts[:i]))
            if not 1 <= len(day) <= 2:
                continue
            for j in range(i + 1, len(parts)):
                month = digit_groups(" ".join(parts[i:j]))
                year = digit_groups(" ".join(parts[j:]))
                if 1 <= len(month) <= 2 and len(year) == 4:
                    dates.add(calendar_date(year, month, day))
    dates.discard("")
    return dates.pop() if len(dates) == 1 else ""


def normalized_field(field, text):
    if field in ("passport", "passport_series"):
        return passport_number(text) or passport_series(text)
    if field == "passport_number":
        digits = digit_groups(text)
        return digits if re.fullmatch(r"[0-9]{7,8}", digits) else ""
    if field == "birth_date":
        return birth_date(text)
    return ""
