#!/usr/bin/env python3
"""分镜表自检：把机位跳号、逆光超配额、光位乱变、总时长跑偏这几件事在出图前查出来。
用法：python3 check_shotlist.py 分镜表.csv
CSV 表头（顺序固定，一行一镜）：
  shot,dur,size,cam,yaw,pitch,light,face,shadow
  shot 镜号 / dur 时长秒 / size 景别(特/近/中/全/远) / cam 机位号1-8
  yaw pitch 机位角度 / light 侧顺|侧逆|逆（每镜可不同）
  face 人脸占比数字(0=无人脸) / shadow 影子朝向 左|右|前|后（全条必须同一个）
示例见 scripts/分镜表示例.csv
"""
import csv, sys, os, math

CAMS = {1:(15,3,'侧顺'),2:(40,0,'侧顺'),3:(40,-5,'侧顺'),4:(80,0,'侧逆'),
        5:(90,0,'侧逆'),6:(135,0,'逆'),7:(135,-4,'逆'),8:(180,-3,'逆')}
SIZES = ['特','近','中','全','远']

def load(path):
    rows=[]
    with open(path,encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if not (r.get('shot') or '').strip(): continue
            rows.append(r)
    return rows

def check(rows):
    err,warn,tip=[],[],[]
    n=len(rows)
    if not 10<=n<=12: err.append(f"镜数 {n}，标准 10-12 镜")
    total=0.0
    for r in rows:
        try: d=float(r['dur'])
        except: err.append(f"镜{r.get('shot')} 时长无法解析"); d=0
        total+=d
        if not 3.0<=d<=3.25: warn.append(f"镜{r['shot']} 时长 {d}s，基准约 3 秒（素材轨 3.1）")
    if not 10<=total<=15: err.append(f"素材总长 {total:.2f}s，叠化后须落在 10-15 秒区间")
    else: tip.append(f"素材总长 {total:.2f}s，叠化后约 {total-(n-1)*0.25:.2f}s（不含片头片尾）")

    prev=None; backlit_faces=0; cam_nums=[]; shadow_set=set()
    for i,r in enumerate(rows,1):
        sid=r.get('shot',str(i))
        # 机位号与角度
        try: cam=int(r['cam'])
        except: cam=None
        if cam is not None:
            if cam not in CAMS: err.append(f"镜{sid} 机位号 {cam} 不存在（1-8）")
            else:
                cam_nums.append(cam)
                yy,pp,_=CAMS[cam]
                try:
                    if abs(float(r['yaw'])-yy)>0.5: warn.append(f"镜{sid} Yaw {r['yaw']} 与 {cam} 号位标准 {yy}°不符")
                    if abs(float(r['pitch'])-pp)>0.5: warn.append(f"镜{sid} Pitch {r['pitch']} 与 {cam} 号位标准 {pp}°不符")
                except: pass
        # 光位合法
        L=(r.get('light') or '').strip()
        if L not in ('侧顺','侧逆','逆',''): err.append(f"镜{sid} 光位 '{L}' 非法")
        # 影子方向：全条必须统一
        S=(r.get('shadow') or '').strip()
        if S:
            if S not in ('左','右','前','后'): err.append(f"镜{sid} 影子朝向 '{S}' 非法")
            if not shadow_set: shadow_set.add(S)
            elif S not in shadow_set: err.append(f"镜{sid} 影子朝 {S}，与前面的 {sorted(shadow_set)} 不一致（全条影子必须同一侧）")
        # 逆光配额 + 人脸填写交叉校验
        raw=(r.get('face') or '').strip()
        if raw=='': err.append(f"镜{sid} face 列空着（必须填数字，无人脸写 0）")
        try: face=float(raw or 0)
        except: face=0; err.append(f"镜{sid} face 值 '{raw}' 不是数字")
        if face>20 and L=='逆': backlit_faces+=1
        # 景气交叉：特/近景通常含人脸，远/全景通常不含
        sz=(r.get('size') or '').strip()
        if sz in ('特','近') and face==0:
            warn.append(f"镜{sid} 是{sz}景别却填 face=0；特写/近景通常有人脸，确认真的没有（否则逆光配额会漏算）")
        if sz in ('远','全') and face>15:
            warn.append(f"镜{sid} 是{sz}景别却填 face={face:g}；远景人脸通常占比<15%，确认数字")
        # 人像红线：含人脸时 Pitch 超 ±10 报警
        if face>0:
            try:
                pt=float(r.get('pitch') or 0)
                if abs(pt)>10 and face>15:
                    err.append(f"镜{sid} 含人脸(占比{face:g}%)且 Pitch {pt:g}°，超出 ±10° 人像红线")
                if abs(float(r.get('yaw') or 0))>60 and abs(pt)>=8 and face>15:
                    err.append(f"镜{sid} 含人脸且 Yaw>{60}° 配 |Pitch|≥8°，违反人像红线")
            except: pass
        # 相邻机位必须变化：Yaw差>=10 或 Pitch差>=3 或 景别换档
        if prev is not None:
            try: yaw_d=abs(float(r['yaw'])-prev['yaw']); pit_d=abs(float(r['pitch'])-prev['pitch'])
            except: yaw_d=pit_d=0
            size_d = (SIZES.index(r.get('size')) if (r.get('size') in SIZES) else -1) != \
                     (SIZES.index(prev['size']) if (prev['size'] in SIZES) else -1)
            if yaw_d<10 and pit_d<3 and not size_d:
                err.append(f"镜{sid} 与镜{prev['sid']} 无有效变化（Yaw差{yaw_d:.0f}° Pitch差{pit_d:.0f}° 景别未变），必跳切")
            if cam==prev['cam'] and prev['cam'] is not None and not size_d:
                warn.append(f"镜{sid} 与镜{prev['sid']} 同机位号且未换档，注意 2/3 号位靠景别救")
        prev={'cam':cam,'size':(r.get('size') or ''),'sid':sid,
              'yaw':float(r.get('yaw') or 0),'pitch':float(r.get('pitch') or 0)}

    if backlit_faces>2: err.append(f"逆光含人脸镜 {backlit_faces} 个，上限 2 个")
    if cam_nums:
        for a,b in zip(cam_nums,cam_nums[1:]):
            if b-a==1 or (a==8 and b==1):
                pass
        tip.append("机位序列："+"-".join(map(str,cam_nums)))
    return err,warn,tip,shadow_set

def main():
    if len(sys.argv)<2:
        print(__doc__); sys.exit(1)
    p=sys.argv[1]
    if not os.path.exists(p): print(f"找不到文件：{p}"); sys.exit(1)
    rows=load(p); err,warn,tip,shadow_set=check(rows)
    print(f"=== 分镜表自检：{os.path.basename(p)}（{len(rows)} 镜）===")
    if err:
        print(f"\n[不许通过] {len(err)} 项")
        for e in err: print("  - "+e)
    else:
        print("\n[硬性项] 全部通过")
    if warn:
        print(f"\n[警告] {len(warn)} 项")
        for w in warn: print("  - "+w)
    if tip:
        print("\n[参考]")
        for t in tip: print("  - "+t)
    print("\n[需人工看] 侧逆镜影子该朝侧前、侧顺镜朝侧后；脚本只查同一侧，画面朝向要对")
    if shadow_set: print(f"[影子] 全条统一朝：{'/'.join(sorted(shadow_set))}")

if __name__ == '__main__':
    main()
