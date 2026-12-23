"""本地只读分析入库报告。python view_ingestion.py [报告或输出目录]"""
import argparse
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
import sys
import webbrowser

HELP = {
    "docx_table_header_invalid": ("表头占满整张表", "检查指定表格的行数、重复标题行和 header_rows 设置。签字栏可能只是排版表。"),
    "docx_body_element": ("Word 正文块不受支持", "按块号定位。记录原始 XML 元素类型，再判断是否包含业务内容。"),
    "docx_unsupported_content": ("Word 段落含不支持的内容", "检查段落附近的特殊对象。未核对内容前不要直接忽略。"),
    "docx_read_failed": ("Word 读取异常", "原始消息会显示异常类型。用原件副本复现，查看完整异常堆栈。仅凭类型无法判定根因。"),
    "xlsx_formula_cache_unverified": ("公式结果未核验", "在 Excel 中核对对应范围的公式、外部引用及重算结果，确认后再配置。"),
    "xlsx_disjoint_rows": ("表格内部有空行", "检查工作表是否含多个区域。按实际区域配置读取范围，保留各区表头。"),
    "EMPTY_DOCUMENT": ("没有可入库正文", "查看同文件警告。若是扫描页，使用本地 OCR 并核对数字、单位及比较符。"),
    "docx_table_header_unmarked": ("Word 未标记表头", "核对表头行数，尤其检查跨块表格是否重复列名。"),
    "xlsx_table_header_unconfirmed": ("Excel 表头未确认", "检查合并单元格及表头行数。"),
    "IMAGE_NOT_PROCESSED": ("图片未解析", "确认图片是否包含关键证据。必要时进行本地识别和人工复核。"),
    "ATOMIC_CHUNK_TOO_LONG": ("不可拆分的内容超长", "检查原始表格行、表头和切片长度配置。"),
    "INVENTORY_HASH_MISMATCH": ("文件与盘点记录不一致", "核对原件版本及盘点清单，不要直接跳过校验。"),
    "docx_toc_removed": ("目录已移除", "抽查章节和正文是否完整。"),
}
def h(x):
    return escape(str(x))
def locate(loc):
    if not isinstance(loc,dict):
        return str(loc or "报告未提供位置")
    names={"sheet":"工作表","range":"区域","page":"页","table":"表格","paragraph":"段落","block":"块","row_start":"起始行","row_end":"结束行","path":"路径","image":"图片"}
    return " · ".join(f"{v} {loc[k]}" for k,v in names.items() if k in loc) or json.dumps(loc,ensure_ascii=False)
def render(r):
    docs=r["sources"]
    counts=Counter(d["status"] for d in docs)
    groups=Counter()
    def severity(i):
        return str(i.get("severity","unknown")).lower()
    def code(i):
        return str(i.get("code","UNKNOWN"))
    def issue(i):
        c=code(i)
        label,tip=HELP.get(c,(c,"按原始消息和位置排查。"))
        return f'<article><b>{h(label)}</b> <code>{h(c)}</code><p>{h(locate(i.get("location")))}</p><div>{h(i.get("message",""))}</div><p>建议 · {h(tip)}</p></article>'
    totals=Counter(severity(i) for d in docs for i in d.get("issues",[]))
    for d in docs:
        if d["status"]=="failed":
            groups.update(sorted({code(i) for i in d.get("issues",[]) if severity(i)=="error"}))
    snap=r.get("snapshot_id")
    state="已生成快照" if snap else "未生成快照"
    out=['''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>入库检查</title><style>
body{margin:0;background:#f3f6f8;color:#183449;font:15px/1.6 "Microsoft YaHei",sans-serif}main{max-width:1060px;margin:32px auto;padding:0 16px}h1{font-size:28px;margin:6px 0}h2{font-size:18px;margin:20px 0 7px}p{margin:4px 0;color:#50677a}code{color:#526b7b;overflow-wrap:anywhere}details,section{border:1px solid #dbe4eb;background:white;padding:14px;border-radius:9px;margin:8px 0;overflow-wrap:anywhere}summary{cursor:pointer}article{padding:12px;background:#f5f8fa;margin:10px 0;border-left:3px solid #97b0bd}.bad{color:#b13520}.ok{color:#057465}button,input{font:inherit;background:white;border:1px solid #bccdd6;padding:6px 12px;margin:4px;border-radius:7px}button{cursor:pointer}button.on{background:#125964;color:white}strong{font-size:24px;padding:0 18px 0 5px}small{color:#587080}input{width:min(90%,350px)}
</style><main>''']
    out.append(f'<small>本地报告　/　{h(r.get("run_id",""))}　·　{h(r.get("started_at",""))}</small><h1>批量入库检查　<span class="{"ok" if r.get("ok") else "bad"}">{state}</span></h1>')
    stats=r.get("statistics",{})
    cards=[("扫描",len(docs)),("处理成功",counts["processed"]),("失败",counts["failed"]),("待批",counts["pending"]),("复用",counts["skipped"]),("子块",stats.get("child_chunks","—"))]
    out.append("<section>"+''.join(f'{k} <strong>{h(v)}</strong>' for k,v in cards)+f'<p>文件级错误 {totals["error"]} 条　警告 {totals["warning"]} 条　未处理图片 {h(stats.get("unprocessed_images","—"))} 张</p></section>')
    if r.get("issues"):
        out.append("<h2>批次级问题</h2>"+''.join(map(issue,r["issues"])))
    out.append('<h2>失败原因</h2><p>按涉及文件数统计。同一文件可能有多个错误码。点击原因筛选，点击文件查看位置。</p><div id="filters"><button data-f="failed">失败文件</button><button data-f="all">全部文件</button><button data-f="warn">含警告</button>')
    for c,n in groups.most_common():
        out.append(f'<button data-f="e:{h(c)}">{h(HELP.get(c,(c,))[0])} · {n}</button>')
    out.append('</div><h2 id="count"></h2><input id="q" placeholder="搜索文件名、编号或错误码"><button id="expand">展开当前文件</button><button id="fold">收起</button>')
    for d in sorted(docs,key=lambda d:d["status"]!="failed"):
        a=d.get("issues",[])
        err=[i for i in a if severity(i)=="error"]
        other=[i for i in a if severity(i)!="error"]
        tags=[d["status"]]+["e:"+code(i) for i in err]+(["warn"] if any(severity(i)=="warning" for i in a) else [])
        labels=dict.fromkeys(HELP.get(code(i),(code(i),))[0] for i in err)
        out.append(f"""<details class="doc" data-tags="{h(json.dumps(tags))}"><summary><b class="{'bad' if 'failed' in tags else 'ok'}">{h(d['status'])}</b>　{h(d.get('doc_id',''))}　{h(d.get('source_relpath',''))}<br><small>{h(' / '.join(labels)) or '子块 '+h(d.get('children','—'))}　·　错误 {len(err)} 条</small></summary>""")
        out.extend(map(issue,err))
        if other:
            out.append(f'<details><summary>警告及其他信息（{len(other)}）</summary>'+''.join(map(issue,other))+'</details>')
        out.append('</details>')
    out.append('''<script>
const docs=[...document.querySelectorAll('.doc')],buttons=[...document.querySelectorAll('[data-f]')],q=document.querySelector('#q');
let mode=docs.some(d=>JSON.parse(d.dataset.tags).includes('failed'))?'failed':'all';
function show(){let n=0;for(const d of docs){d.hidden=!(mode==='all'||JSON.parse(d.dataset.tags).includes(mode))||!d.textContent.toLowerCase().includes(q.value.trim().toLowerCase());if(!d.hidden)n++}
document.querySelector('#count').textContent='文件明细 · '+n+' 份';buttons.forEach(b=>b.classList.toggle('on',mode===b.dataset.f))}
buttons.forEach(b=>b.onclick=()=>{mode=b.dataset.f;show()});q.oninput=show;
document.querySelector('#expand').onclick=()=>docs.forEach(d=>d.open=!d.hidden);
document.querySelector('#fold').onclick=()=>docs.forEach(d=>d.open=false);show()
</script></main></html>''')
    return ''.join(out)
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path",nargs="?",type=Path,default=Path("C:/Users/Administrator/Desktop/目前文件/第一批入库结果"))
    cli.add_argument("--no-open",action="store_true")
    args=cli.parse_args()
    path=args.path
    files=[path] if path.is_file() else sorted(path.glob("runs/*/processing_report.json"),key=lambda p:p.parent.name,reverse=True)
    for f in files:
        r=json.loads(f.read_text(encoding="utf-8-sig"))
        if r.get("mode")!="run":
            continue
        target=f.with_name("ingestion_review.html")
        target.write_text(render(r),encoding="utf-8")
        print("运行编号",r.get("run_id"),"\n查看报告",target.resolve())
        if not args.no_open:
            if os.name=="nt":
                os.startfile(str(target.resolve()))
            else:
                webbrowser.open(target.resolve().as_uri())
        return
    sys.exit("未找到正式 run 报告。请指定入库输出目录或 processing_report.json 文件。")
if __name__=="__main__":
    main()
