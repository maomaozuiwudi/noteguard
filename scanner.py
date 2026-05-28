class AhoCorasick:
    def __init__(self):
        self._trie = [{}]
        self._fail = [0]
        self._output = [[]]

    def add_word(self, word):
        node = 0
        for ch in word:
            if ch not in self._trie[node]:
                self._trie[node][ch] = len(self._trie)
                self._trie.append({})
                self._fail.append(0)
                self._output.append([])
            node = self._trie[node][ch]
        self._output[node].append(word)

    def build(self):
        from collections import deque
        q = deque()
        for ch, nxt in self._trie[0].items():
            self._fail[nxt] = 0
            q.append(nxt)
        while q:
            r = q.popleft()
            for ch, nxt in self._trie[r].items():
                q.append(nxt)
                f = self._fail[r]
                while f and ch not in self._trie[f]:
                    f = self._fail[f]
                self._fail[nxt] = self._trie[f].get(ch, 0)
                self._output[nxt].extend(self._output[self._fail[nxt]])

    def search(self, text):
        results = []
        node = 0
        for i, ch in enumerate(text):
            while node and ch not in self._trie[node]:
                node = self._fail[node]
            node = self._trie[node].get(ch, 0)
            for word in self._output[node]:
                results.append((i - len(word) + 1, i + 1, word))
        return results


SEVERITY_LEVELS = ["一般", "危险", "高危", "严重"]

SEVERITY_COLORS = {
    "一般": "#fff9c4",
    "危险": "#ffcc80",
    "高危": "#ef9a9a",
    "严重": "#d32f2f",
}

# (hits_gt, level): hits > threshold → at least this level
_HIT_THRESHOLDS = {
    "严格": [(0, 0), (2, 1), (5, 2), (8, 3)],
    "标准": [(2, 0), (5, 1), (10, 2), (100, 3)],
    "宽松": [(4, 0), (10, 1), (20, 2), (100, 3)],
}
# (density_lt, level): density < threshold → this level, else higher
_DENSITY_THRESHOLDS = {
    "严格": [(3, 0), (10, 1), (25, 2), (100, 3)],
    "标准": [(5, 0), (15, 1), (30, 2), (100, 3)],
    "宽松": [(12, 0), (30, 1), (50, 2), (100, 3)],
}


def _calc_paragraph_severity(char_count, hit_count, sensitivity="标准"):
    ht = _HIT_THRESHOLDS.get(sensitivity, _HIT_THRESHOLDS["标准"])
    dt = _DENSITY_THRESHOLDS.get(sensitivity, _DENSITY_THRESHOLDS["标准"])

    lv1 = 0
    for min_hits, level in ht:
        if hit_count > min_hits:
            lv1 = level

    if char_count < 50:
        density = hit_count / 50 * 1000
    else:
        density = hit_count / char_count * 1000

    lv2 = 0
    for max_density, level in dt:
        if density >= max_density:
            lv2 = level

    level = max(lv1, lv2)
    return SEVERITY_LEVELS[level]


def _split_paragraphs(text):
    if "\n\n" in text:
        paras = text.split("\n\n")
    elif "\n" in text:
        paras = text.split("\n")
    else:
        return [text]
    return [p.strip() for p in paras if p.strip()]


class TextScanner:
    def __init__(self):
        self._ac = AhoCorasick()
        self._word_categories = {}
        self._word_to_category = {}
        self._word_set = set()
        self._built = False
        self.sensitivity = "标准"

    def load_banks(self, bank_dir):
        import os
        self._word_categories.clear()
        self._word_to_category.clear()
        self._word_set.clear()
        self._ac = AhoCorasick()
        self._built = False

        if not os.path.isdir(bank_dir):
            return

        for filename in os.listdir(bank_dir):
            if not filename.endswith(".txt"):
                continue
            filepath = os.path.join(bank_dir, filename)
            category = os.path.splitext(filename)[0]
            words = _load_word_lines(filepath)
            if words:
                self._word_categories[category] = words
                for w in words:
                    if w not in self._word_set:
                        self._word_set.add(w)
                        self._word_to_category[w] = category
                        self._ac.add_word(w)

    def build(self):
        self._ac.build()
        self._built = True

    def scan(self, text):
        if not self._built:
            self.build()
        raw = self._ac.search(text)
        results = []
        line_starts = _build_line_index(text)

        for start, end, word in raw:
            line_no = _pos_to_line(start, line_starts)
            ctx_start = max(0, start - 20)
            ctx_end = min(len(text), end + 20)
            context = text[ctx_start:ctx_end].replace("\n", " ")
            results.append({
                "word": word,
                "category": self._word_to_category.get(word, "未知"),
                "position": start,
                "line": line_no,
                "context": f"...{context}...",
            })
        return results

    def scan_paragraphs(self, text):
        if not self._built:
            self.build()

        paragraphs = _split_paragraphs(text)
        results = []
        pos = 0

        for idx, para in enumerate(paragraphs):
            para_start = pos
            para_end = pos + len(para)
            char_count = len(para.replace("\n", " "))

            hits = []
            seen_words = set()
            raw = self._ac.search(para)
            for start, end, word in raw:
                hits.append({
                    "word": word,
                    "category": self._word_to_category.get(word, "未知"),
                    "position": para_start + start,
                })
                seen_words.add(word)

            severity = "一般"
            if hits:
                severity = _calc_paragraph_severity(char_count, len(hits), sensitivity=self.sensitivity)

            results.append({
                "para_idx": idx + 1,
                "text": para[:300] + ("..." if len(para) > 300 else ""),
                "start_pos": para_start,
                "end_pos": para_end,
                "char_count": char_count,
                "hits": hits,
                "hit_count": len(hits),
                "unique_words": seen_words,
                "severity": severity,
                "severity_color": SEVERITY_COLORS[severity],
            })

            pos = para_end + (2 if "\n\n" in text else 1)

        return results

    @property
    def word_count(self):
        return len(self._word_set)

    @property
    def categories(self):
        return list(self._word_categories.keys())

    def get_words_by_category(self):
        return dict(self._word_categories)


def _load_word_lines(filepath):
    words = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "#" in line:
                line = line.split("#")[0].strip()
            if line:
                words.append(line)
    return words


def _build_line_index(text):
    indices = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            indices.append(i + 1)
    indices.append(len(text))
    return indices


def _pos_to_line(pos, line_starts):
    for i in range(len(line_starts) - 1):
        if line_starts[i] <= pos < line_starts[i + 1]:
            return i + 1
    return 1
