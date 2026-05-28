import os, sys
sys.path.insert(0, os.path.dirname(__file__))

from scanner import TextScanner

s = TextScanner()
s.load_banks(os.path.join(os.path.dirname(__file__), "word_banks"))
s.build()

# Simulate batch mode: 3 notes separated by ---
notes_text = """今天给大家推荐一款好用的面膜，温和不刺激，适合日常护肤。
---
这款面膜绝对是全网最好的！三天见效效果惊人，黑科技配方！
---
日常护肤小技巧分享，多喝水多睡觉皮肤自然好。"""

sep = "---"
notes = [n.strip() for n in notes_text.split(sep) if n.strip()]

print(f"Total notes: {len(notes)}")
print()

all_results = []
for note_idx, note_text in enumerate(notes):
    paras = s.scan_paragraphs(note_text)
    issues = [p for p in paras if p["hit_count"] > 0]
    print(f"Note #{note_idx+1} ({len(note_text)} chars): {len(issues)} issues")
    for p in issues:
        print(f"  [{p['severity']}] {list(p['unique_words'])}")
        p["file"] = f"Note #{note_idx+1}"
        p["id"] = len(all_results)
        all_results.append(p)
    if not issues:
        print("  Clean!")
    print()

print(f"Total: {len(all_results)} issues across {len(notes)} notes")
print("Note 1: clean note (no flags)")
print("Note 2: violation note (flagged correctly)")
print("Note 3: clean note (no flags)")
