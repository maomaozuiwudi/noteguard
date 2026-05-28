import os


class WordBankManager:
    def __init__(self, bank_dir):
        self.bank_dir = bank_dir
        if not os.path.isdir(bank_dir):
            os.makedirs(bank_dir)

    def list_banks(self):
        banks = []
        for f in os.listdir(self.bank_dir):
            if f.endswith(".txt"):
                filepath = os.path.join(self.bank_dir, f)
                words = self._read_lines(filepath)
                banks.append({
                    "name": os.path.splitext(f)[0],
                    "filename": f,
                    "path": filepath,
                    "count": len(words),
                })
        return banks

    def load_bank(self, filename):
        filepath = os.path.join(self.bank_dir, filename)
        if not os.path.exists(filepath):
            return []
        return self._read_lines(filepath)

    def load_all(self):
        result = {}
        for f in os.listdir(self.bank_dir):
            if f.endswith(".txt"):
                filepath = os.path.join(self.bank_dir, f)
                words = self._read_lines(filepath)
                if words:
                    result[os.path.splitext(f)[0]] = words
        return result

    def save_bank(self, filename, words):
        filepath = os.path.join(self.bank_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            for w in words:
                f.write(w + "\n")

    def add_word(self, bank_name, word):
        filename = f"{bank_name}.txt"
        words = self.load_bank(filename)
        if word in words:
            return False
        words.append(word)
        self.save_bank(filename, words)
        return True

    def remove_word(self, bank_name, word):
        filename = f"{bank_name}.txt"
        words = self.load_bank(filename)
        if word not in words:
            return False
        words.remove(word)
        self.save_bank(filename, words)
        return True

    def get_bank_path(self, bank_name):
        return os.path.join(self.bank_dir, f"{bank_name}.txt")

    @staticmethod
    def _read_lines(filepath):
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
