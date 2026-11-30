"""Prepare contact details, quantities and dates for German or English synthesis."""
from decimal import Decimal
import re
import unicodedata

from num2words import num2words


_MONTHS = {
    'de': ('Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August',
           'September', 'Oktober', 'November', 'Dezember'),
    'en': ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
           'September', 'October', 'November', 'December'),
}


def _spoken_contacts(text: str, language: str) -> str:
    symbols = dict(zip('.@_+-/:?=&%',
        ('Punkt', ', ät,', 'Unterstrich', 'Pluszeichen', 'Bindestrich', 'Schrägstrich',
         'Doppelpunkt', 'Fragezeichen', 'gleich', 'Ampersand', 'Prozent') if language == 'de' else
        ('dot', ', at,', 'underscore', 'plus sign', 'hyphen', 'slash',
         'colon', 'question mark', 'equals', 'ampersand', 'percent')))

    def identifier(value):
        parts = []
        for token in re.findall(r'\d+|[^\W\d_]+|[^\w\s]|_', value):
            if token.isdigit():
                parts.extend(num2words(int(char), lang=language) for char in token)
            elif token.isalpha():
                if len(token) <= 3:
                    token = ' '.join(token.upper())
                parts.append(token)
            else:
                parts.append(symbols.get(token, token))
        # A short boundary keeps "two at" from being heard as a single number.
        return ' '.join(parts).replace(' ,', ',')

    def website(raw):
        value = raw.rstrip('.,;:!?)]}')
        tail = raw[len(value):]
        return identifier(re.sub(r'^https?://', '', value, flags=re.I)) + tail

    website_pattern = (r'(?<![\w@.+-])(?:(?:https?://|www\.)[^\s<>]+|'
                       r'(?:[a-z\d-]+\.)+(?:de|com|org|net|edu|gov|io|eu|uk)\b(?:/[^\s<>]*)?)')
    # Addresses are verbalized before punctuation filtering can erase their separators.
    email = r'(?<![\w.+-])[\w+-]+(?:\.[\w+-]+)*@(?:[\w-]+\.)+[^\W\d_]{2,}(?![\w-])'
    text = re.sub(rf'(?P<email>{email})|(?P<website>{website_pattern})',
                  lambda m: identifier(m['email']) if m['email'] else website(m['website']), text, flags=re.I)

    def phone(value, minimum=7):
        if not minimum <= sum(char.isdigit() for char in value) <= 20:
            return value
        return ('plus ' if value.startswith('+') else '') + ' '.join(
            num2words(int(char), lang=language) for char in value if char.isdigit())

    phone_body = r'(?:[\d ()/-]|\.(?=\d))*\d'
    text = re.sub(rf'(?<![\w+])\+\d{phone_body}\b', lambda m: phone(m[0]), text)
    # A label distinguishes domestic/short telephone numbers from counts or dates.
    return re.sub(r'\b((?:Tel\.?|Telefon(?:nummer)?|phone|call|telephone)(?=\s|:)\s*'
                  rf'(?:(?:ist|is)\s*)?:?\s*)(\d{phone_body})\b',
                  lambda m: m[1] + phone(m[2], minimum=3), text, flags=re.I)


def _spoken_quantities(text: str, language: str, numeral: str) -> str:
    text = re.sub(r'([€$£])\s*([+−-])(?=\d)', r'\2\1', text)
    text = re.sub(r'(?<!\w)[+−-](?=\d|[€$£]\s*\d)',
                  lambda m: 'plus ' if m[0] == '+' else 'minus ', text)
    thousands, decimal = ('.', ',') if language == 'de' else (',', '.')

    def value(raw):
        return Decimal(raw.replace(thousands, '').replace(' ', '').replace(decimal, '.'))

    def money(amount, currency):
        amount_value = value(amount)
        code = {'€': 'EUR', '$': 'USD', '£': 'GBP'}[currency]
        if amount_value.as_tuple().exponent < -2:
            unit = {'de': {'€': 'Euro', '$': 'Dollar', '£': 'Pfund'},
                    'en': {'€': 'euros', '$': 'dollars', '£': 'pounds'}}[language][currency]
            return amount + ' ' + unit
        spoken = num2words(amount_value, lang=language, to='currency', currency=code)
        if amount_value == amount_value.to_integral():
            spoken = spoken.rsplit(' und ' if language == 'de' else ', ', 1)[0]
        return spoken

    text = re.sub(rf'(?<![\w.,])({numeral})\s*([€$£])', lambda m: money(m[1], m[2]), text)
    text = re.sub(rf'([€$£])\s*({numeral})(?!\w|[.,]\d)', lambda m: money(m[2], m[1]), text)
    units = {
        'de': {'°C': ('Grad Celsius', 'Grad Celsius'), '°F': ('Grad Fahrenheit', 'Grad Fahrenheit'),
               '%': ('Prozent', 'Prozent'), 'kg': ('Kilogramm', 'Kilogramm'), 'g': ('Gramm', 'Gramm'),
               'km': ('Kilometer', 'Kilometer'), 'm': ('Meter', 'Meter'), 'cm': ('Zentimeter', 'Zentimeter'),
               'mm': ('Millimeter', 'Millimeter'), 'km/h': ('Kilometer pro Stunde', 'Kilometer pro Stunde'),
               'm/s': ('Meter pro Sekunde', 'Meter pro Sekunde')},
        'en': {'°C': ('degree Celsius', 'degrees Celsius'), '°F': ('degree Fahrenheit', 'degrees Fahrenheit'),
               '%': ('percent', 'percent'), 'kg': ('kilogram', 'kilograms'), 'g': ('gram', 'grams'),
               'km': ('kilometre', 'kilometres'), 'm': ('metre', 'metres'), 'cm': ('centimetre', 'centimetres'),
               'mm': ('millimetre', 'millimetres'), 'km/h': ('kilometre per hour', 'kilometres per hour'),
               'm/s': ('metre per second', 'metres per second')},
    }[language]

    def measure(match):
        amount, unit = match[1], match[2]
        singular = value(amount) == 1
        if singular and language == 'de':
            amount = 'ein'
        return amount + ' ' + units[unit][0 if singular else 1]

    unit_pattern = '|'.join(re.escape(unit) for unit in sorted(units, key=len, reverse=True))
    return re.sub(rf'(?<![\w.,])({numeral})\s*({unit_pattern})(?!\w)', measure, text)


def speech_sentences(text: str) -> list[str]:
    sentences = []
    for part in re.split(r'(?<=[.!?])\s+(?=[A-ZÄÖÜ])', text.strip()):
        if sentences and re.search(r'\b(?:Dr|Prof|Mr|Mrs|Ms)\.$', sentences[-1]):
            sentences[-1] += ' ' + part
        elif part:
            sentences.append(part)
    return sentences


def speech_chunks(text: str, target_chars: int = 80) -> list[str]:
    """Prepare long sentences at clause boundaries, without cutting word groups."""
    chunks = []
    for sentence in speech_sentences(text):
        if target_chars <= 0 or len(sentence) <= target_chars * 1.5:
            chunks.append(sentence)
            continue
        clauses = re.split(r'(?<=[,;:])\s+|\s+(?=(?:und|and)\s)', sentence)
        sentence_chunks, current = [], ''
        for clause in clauses:
            if len(current) >= 24 and len(current) + len(clause) + 1 > target_chars:
                sentence_chunks.append(current)
                current = ''
            current = f'{current} {clause}'.strip()
        if current:
            if sentence_chunks and len(current) < 24:
                sentence_chunks[-1] += ' ' + current
            else:
                sentence_chunks.append(current)
        chunks.extend(sentence_chunks)
    return chunks


def spoken_text(text: str, language: str) -> str:
    if language not in ('de', 'en'):
        raise ValueError('Speech text requires an explicit German or English language')
    text = unicodedata.normalize('NFKC', text)
    text = _spoken_contacts(text, language)

    def number(value):
        return num2words(int(value), lang=language)

    def room(match):
        parts = []
        for char in match[2]:
            if char.isdigit():
                parts.append(number(char))
            elif char.isalpha():
                parts.append(char.upper())
            elif char == '-':
                if parts:
                    parts[-1] += ','
            elif char in '/.':
                parts.append({'de': {'/': 'Schrägstrich', '.': 'Punkt'},
                              'en': {'/': 'slash', '.': 'point'}}[language][char])
        return match[1] + ' ' + ' '.join(parts)

    text = re.sub(r'\b(Raum|room)\s+([A-Za-z]{0,3}[-/ ]?\d(?:[\w./-]*\w)?)',
                  room, text, flags=re.I)

    abbreviations = (
        ((r'\bz\s*\.\s*B\.', 'zum Beispiel'), (r'\bd\s*\.\s*h\.', 'das heißt'),
         (r'\bbzw\.', 'beziehungsweise'), (r'\bca\.', 'circa'),
         (r'\bDr\.', 'Doktor'), (r'\bProf\.', 'Professor'), (r'\bTel\.', 'Telefon'))
        if language == 'de' else
        ((r'\be\s*\.\s*g\.', 'for example'), (r'\bi\s*\.\s*e\.', 'that is'),
         (r'\bDr\.', 'Doctor'), (r'\bProf\.', 'Professor'), (r'\bapprox\.', 'approximately'))
    )
    for pattern, replacement in abbreviations:
        text = re.sub(pattern, replacement + ' ', text, flags=re.I)
    text = re.sub(r'\b(?:PDF|URL)\b', lambda m: ' '.join(m[0]), text)

    # Dates must lose their ordinal dots before sentence detection or decimal expansion.
    day = r'(?:0?[1-9]|[12]\d|3[01])'
    months = '|'.join(_MONTHS[language])
    if language == 'de':
        text = re.sub(rf'(?<![\w.])({day})\.(0?[1-9]|1[0-2])\.(\d{{4}})(?!\w|\.\d)',
                      lambda m: f'{m[1]}. {_MONTHS[language][int(m[2]) - 1]} {m[3]}', text)

        def german_date(match):
            prefix = match[1] or ''
            ordinal = num2words(int(match[2]), lang='de', to='ordinal')
            if not prefix:
                ordinal += 'r'
            elif prefix.lower() != 'der':
                ordinal += 'n'
            return (prefix + ' ' if prefix else '') + ordinal + ' ' + match[3]

        text = re.sub(rf'\b(?:(am|vom|zum|dem|den|des|der)\s+)?({day})\.\s*({months})\b',
                      german_date, text, flags=re.I)
    else:
        text = re.sub(rf'\b({months})\s+(?:the\s+)?({day})(?:st|nd|rd|th)?\b',
                      lambda m: m[1] + ' ' + num2words(int(m[2]), lang='en', to='ordinal'), text, flags=re.I)
        text = re.sub(rf'\b(?:the\s+)?({day})(?:st|nd|rd|th)?\s+({months})\b',
                      lambda m: 'the ' + num2words(int(m[1]), lang='en', to='ordinal') + ' of ' + m[2],
                      text, flags=re.I)

    def clock(match):
        hours, minutes = int(match[1]), int(match[2])
        seconds = int(match[3]) if match[3] is not None else None
        if hours > 23 or minutes > 59 or seconds is not None and seconds > 59:
            return match[0]
        period_hint = (match[4] or '').lower().replace('.', '')
        if period_hint in ('am', 'pm'):
            if not 1 <= hours <= 12:
                return match[0]
            hours = hours % 12 + (12 if period_hint == 'pm' else 0)
        second = ''
        if seconds is not None:
            if language == 'de':
                second = ' und ' + ('eine Sekunde' if seconds == 1 else number(seconds) + ' Sekunden')
            else:
                second = ' and ' + number(seconds) + (' second' if seconds == 1 else ' seconds')
        if language == 'de':
            hour = 'ein' if hours == 1 else number(hours)
            return hour + ' Uhr' + (' ' + number(minutes) if minutes else '') + second
        if not minutes and hours in (0, 12):
            noon = 'midnight' if hours == 0 else 'noon'
            return second.removeprefix(' and ') + ' past ' + noon if second else noon
        period = 'in the morning' if hours < 12 else 'in the afternoon' if hours < 18 else 'in the evening'
        minute = ' oh ' + number(minutes) if 0 < minutes < 10 else ' ' + number(minutes) if minutes else ''
        if seconds is not None and not minutes:
            minute = " o'clock"
        return number(hours % 12 or 12) + minute + second + ' ' + period

    text = re.sub(r'(?:(?<=\d)|(?<=\bam)|(?<=\bpm))\s*[–—]\s*(?=\d)',
                  ' bis ' if language == 'de' else ' to ', text, flags=re.I)
    text = re.sub(r'\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b(?:\s*(Uhr\b|[ap]\.?m\.?\b))?',
                  clock, text, flags=re.I)
    thousands, decimal = ('.', ',') if language == 'de' else (',', '.')

    def numeral(match):
        integer, point, fraction = match[0].partition(decimal)
        spoken = number(integer.replace(thousands, '').replace(' ', ''))
        if point:
            spoken += (' Komma ' if language == 'de' else ' point ') + ' '.join(number(c) for c in fraction)
        return spoken

    # Match a whole, locale-valid numeral; do not partially rewrite IDs or separator chains.
    grouped = rf'\d{{1,3}}(?:{re.escape(thousands)}\d{{3}})+|\d{{1,3}}(?: \d{{3}})+'
    number_pattern = rf'(?:{grouped}|\d+)(?:{re.escape(decimal)}\d+)?'
    text = _spoken_quantities(text, language, number_pattern)
    text = re.sub(rf'(?<![\w.,]){number_pattern}(?!\w|[.,]\d)',
                  numeral, text)
    return re.sub(r'\s+', ' ', text).strip()
