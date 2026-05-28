import os, sys
sys.path.insert(0, os.path.dirname(__file__))

from scanner import TextScanner

s = TextScanner()
s.load_banks(os.path.join(os.path.dirname(__file__), "word_banks"))
s.build()

# 4paragraphs: 0 hits, 1 hit, 4 hits, 10 hits
text = """这个产品颜色很好看推荐给大家日常使用。

这个产品绝对是最好用的推荐给大家。

这个产品绝对是最好用的全网销量第一三天见效推荐给大家。

这个产品绝对是最好用的全网销量第一三天见效立竿见影黑科技配方诺贝尔奖技术独家纳米级推荐给大家使用哦。"""

print("Chars:", len(text))
print()

for sensitivity in ["严格", "标准", "宽松"]:
    s.sensitivity = sensitivity
    paras = s.scan_paragraphs(text)
    print(f"=== {sensitivity} ===")
    for p in paras:
        w = list(p["unique_words"])
        status = "FLAG" if p["hit_count"] > 0 else "ok"
        print(f"  p{p['para_idx']}: [{p['severity']}] hits={p['hit_count']} chars={p['char_count']} {status}")
        if p['hit_count'] > 0:
            print(f"    words: {w}")
    print()
