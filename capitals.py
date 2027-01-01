"""Resolve explicit capital questions using the existing GeoNames index."""
import re
import unicodedata
from collections import defaultdict

import geonamescache
from babel import Locale


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"\w+", text))


def title_key(title):
    return "".join(c for c in unicodedata.normalize("NFD", title.casefold())
                   if not unicodedata.combining(c))


def forms(name, language):
    yield name
    if language == "kk":
        # Constrain suffix removal to known names, never arbitrary city terms.
        last = next((c for c in reversed(name) if c in "аәеёиіоөұүыэюя"), "")
        vowel = "і" if last in "әеёіөүэ" else "ы"
        initial = "н" if name[-1] in "аәеёиіоөұүыэюямнң" else (
            "т" if name[-1] in "кқпстфхцчшщ" else "д")
        yield name + initial + vowel + "ң"
    if language == "ru":
        if name.endswith("ия"):
            yield name[:-1] + "и"
        elif name.endswith("а"):
            yield name[:-1] + ("и" if name[-2] in "гкхжчшщ" else "ы")
        elif name.endswith("й"):
            yield name[:-1] + "я"
        elif name.endswith("ы"):
            yield name[:-1] + "ов"
        elif name[-1] not in "аеёиоуыэюяь":
            yield name + "а"


def one_edit(a, b):
    if len(a) > len(b):
        return one_edit(b, a)
    if len(b) - len(a) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    i = next((i for i, c in enumerate(a) if c != b[i]), len(a))
    return a[i:] == b[i+1:]


class CapitalLookup:
    def __init__(self, db):
        self.names = defaultdict(set)
        self.rows = {}
        candidates = defaultdict(list)
        for key, title, body in db.execute(
            """SELECT rowid,title,body FROM docs WHERE docs MATCH 'body:Capital'
               AND url LIKE 'https://www.geonames.org/%' ORDER BY pop DESC, rowid"""
        ):
            if body.startswith("Capital in "):
                candidates[body[11:].partition(" · ")[0]].append((key, title))
        locales = {lang: Locale.parse(lang).territories for lang in ("en", "ru", "kk")}
        for code, meta in geonamescache.GeonamesCache().get_countries().items():
            cities = candidates.get(locales["en"].get(code), [])
            # GeoNames aliases can label multiple cities. Prefer the largest
            # exact title match (e.g. Washington), including accent variants.
            exact = [key for key, title in cities if title_key(title) == title_key(meta["capital"])]
            if exact:
                self.rows[code] = exact[0]
            elif len(cities) == 1:
                self.rows[code] = cities[0][0]
            for lang, countries in locales.items():
                if code in countries:
                    for form in forms(normalize(countries[code]), lang):
                        self.names[form].add(code)
        aliases = {
            "US": ("сша", "usa", "ақш", "ақш-тың", "the united states"),
            "GB": ("uk", "the uk", "the united kingdom"),
            "AE": ("оаэ", "uae"), "TR": ("turkey",),
            "KR": ("южная корея", "южной кореи", "республики корея"),
            "PH": ("филиппин", "филиппиннің", "the philippines"),
            "NL": ("the netherlands",),
        }
        for code, names in aliases.items():
            for name in names:
                self.names[normalize(name)].add(code)

    def resolve(self, query):
        match = re.fullmatch(
            r"(?:(?:what is the )?capital of|(?:какая )?столица) (.+)|(.+) (?:астанасы|елордасы)",
            normalize(query),
        )
        if not match:
            return None
        name = match[1] or match[2]
        codes = self.names.get(name, set())
        if not codes and len(name) >= 6:
            codes = {code for alias, values in self.names.items()
                     if one_edit(name, alias) for code in values}
        if len(codes) == 1:
            return self.rows.get(next(iter(codes)))
        return None
