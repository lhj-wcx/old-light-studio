#!/usr/bin/env python3
"""文案体检：大词七禁 + AI 腔六检 + 句长统计。
用法：python3 check_copy.py 文案.txt
诚实说明：A1/A4/A6 是启发式判断，会误报，只报"疑似"，最终由人定。
"""
import sys, re, os

BIG_WORDS = ['岁月','时光','美好','幸福','童年回忆','治愈','温暖']
A3_WORDS  = ['仿佛','似乎','犹如','宛如','好像']
A5_WORDS  = ['感动','怀念','难忘','温情','暖心','心酸','泪目','戳心']
# 常见四字词（不完整，只作提示）
IDIOMS = ['光阴似箭','岁月如梭','物是人非','时过境迁','历历在目','恍如昨日','历久弥新',
          '回味无穷','魂牵梦萦','念念不忘','白驹过隙','沧海桑田','转瞬即逝','稍纵即逝',
          '油然而生','油光可鉴','井然有序','繁花似锦','夜深人静','万籁俱寂','一日三餐',
          '粗茶淡饭','家长里短','柴米油盐','鸡犬相闻','炊烟袅袅','人间烟火']

def split_sent(t):
    parts = re.split(r'[。！？；\n]+', t)
    return [p.strip() for p in parts if p.strip()]

def count_cn(s):
    return len(re.findall(r'[\u4e00-\u9fff]', s))

def check(text):
    err, warn = [], []
    sents = split_sent(text)
    lens = [count_cn(s) for s in sents]
    total = sum(lens)

    # 大词
    for w in BIG_WORDS:
        if w in text: err.append(f"大词禁用：出现「{w}」")
    # A3
    hit=[w for w in A3_WORDS if w in text]
    if hit: err.append(f"A3 虚词：{'、'.join(hit)}（出现即中，删掉换具体动作）")
    # A5
    hit=[w for w in A5_WORDS if w in text]
    if hit: err.append(f"A5 情绪贴标签：{'、'.join(hit)}（改成做了什么，不写感觉）")
    # 长句
    for i,s in enumerate(sents,1):
        if lens[i-1] > 14: warn.append(f"第{i}句 {lens[i-1]} 字：{s[:20]}（超 14 字建议拆）")
    # A6 疑似对称
    for i in range(len(lens)-2):
        trio = lens[i:i+3]
        if max(trio)-min(trio) <= 2 and all(4 <= x <= 14 for x in trio):
            warn.append(f"A6 疑似对称：第{i+1}-{i+3}句字数 {trio}，像对仗（真人会不匀）")
    # A1 疑似排比：句首 2 字重复 ≥3
    heads = [s[:2] for s in sents if count_cn(s[:2])==2]
    for h in set(heads):
        if heads.count(h) >= 3: warn.append(f"A1 疑似排比：{heads.count(h)} 句以「{h}」起头")
    # A4 成语连用
    for i in range(len(sents)):
        got=[w for w in IDIOMS if w in sents[i]]
        if len(got)>=2: warn.append(f"A4 疑似：第{i+1}句连用 {'、'.join(got)}")
    both=[w for w in IDIOMS if w in text]
    if len(both)>=3: warn.append(f"A4 疑似：全篇四字词 {len(both)} 个（{'、'.join(both[:5])}）")

    stats = dict(sentences=len(sents), chars=total,
                 avg=round(total/len(sents),1) if sents else 0,
                 longest=max(lens) if lens else 0, shortest=min(lens) if lens else 0)
    return err, warn, stats, sents, lens

def main():
    if len(sys.argv)<2: print(__doc__); sys.exit(1)
    p=sys.argv[1]
    if not os.path.exists(p): print(f"找不到文件：{p}"); sys.exit(1)
    text=open(p,encoding='utf-8').read()
    err,warn,st,sents,lens=check(text)
    print(f"=== 文案体检：{os.path.basename(p)} ===")
    print(f"句数 {st['sentences']}｜总字数 {st['chars']}｜平均句长 {st['avg']}｜最长 {st['longest']}｜最短 {st['shortest']}")
    flag = '不通过' if err else '通过（有提示项请人看）'
    print(f"\n[结论] {flag}")
    if err:
        print(f"\n[必须改] {len(err)} 项")
        for e in err: print("  - "+e)
    if warn:
        print(f"\n[疑似/建议] {len(warn)} 项")
        for w in warn: print("  - "+w)
    print("\n[句长曲线] "+" ".join(f"{n}({l})" for n,l in enumerate(lens,1)))
    print("[提醒] A1/A4/A6 为启发式，误报请自行判断；本脚本只管写作侧，不替代人读一遍。")

if __name__=='__main__':
    main()
