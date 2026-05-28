import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from scanner import TextScanner

bank_dir = os.path.join(os.path.dirname(__file__), "word_banks")
scanner = TextScanner()
scanner.load_banks(bank_dir)
scanner.build()

print(f"词库加载: {scanner.word_count} 词, 分类: {scanner.categories}")
print()

# 测试文本: 模拟AI写的小红书种草笔记
test_text = """姐妹们！这款面膜真的是我用过最好的面膜了！

三天见效，用了一周皮肤白了一个度，绝对是全网最好用的美白产品！

它的黑科技配方来自诺贝尔奖技术，独家纳米级渗透，瞬间吸收，立竿见影！

我已经推荐给所有闺蜜了，大家都在用，零差评！

想要链接的姐妹私信我，加微信有惊喜哦～错过等一年！

这款产品销量第一，全国首家使用太空科技的面膜品牌，绝对是最顶级的选择！"""

print("=" * 60)
print("测试文本 (AI生成的小红书种草笔记):")
print("=" * 60)
print(test_text)
print("=" * 60)

paras = scanner.scan_paragraphs(test_text)
issue_paras = [p for p in paras if p["hit_count"] > 0]

print(f"\n段落数: {len(paras)}, 问题段落: {len(issue_paras)}")
print()

from replace_dict import REPLACEMENTS

for p in issue_paras:
    print(f"--- 第{p['para_idx']}段 [{p['severity']}] 命中{p['hit_count']}次 ---")
    print(f"  内容: {p['text'][:100]}")
    print(f"  违规词: {', '.join(sorted(p['unique_words']))}")
    print(f"  分类:")
    for h in p["hits"]:
        print(f"    [{h['category']}] {h['word']}")
    print(f"  替换建议:")
    for w in sorted(p["unique_words"])[:5]:
        repl = REPLACEMENTS.get(w, "—")
        print(f"    {w} → {repl}")
    print()

print(f"总计: {len(issue_paras)} 个问题段落, {sum(p['hit_count'] for p in issue_paras)} 处违规")
