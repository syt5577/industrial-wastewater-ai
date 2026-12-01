# -*- coding: utf-8 -*-
"""
阶段一：数据资产盘点（只读，不解析正文）
- 仅读取文件系统元数据 + SHA256
- 不打开、不解析、不转换任何办公文档正文
- 不修改/移动/重命名/复制原始文件
"""
import os
import re
import hashlib
import datetime
from pathlib import Path
from collections import defaultdict, Counter

import pandas as pd

SRC = Path(r"D:\工作文件\2026工作\外接污水")
OUT = Path(r"D:\工作文件\2026工作\外接污水_RAG整理\00_inventory")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 哈希
def sha256_of(path: Path, bufsize=1024 * 1024) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(bufsize)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except Exception as e:
        return f"ERROR:{type(e).__name__}"

# ---------------------------------------------------------------- 业务分类规则
# 顺序敏感：先命中者优先（越具体的规则越靠前）
CATEGORY_RULES = [
    # 8 污水接收标准及管理制度（最先：制度是顶层依据，且常含"细则/办法"）
    ("污水接收标准及管理制度", lambda p, n: any(k in n for k in [
        "管理制度", "管理办法", "实施细则", "接收标准", "接收限制", "管理规定", "管理规范"])),

    # 13 合同模板（限定在协议/合同类模板；结算单模版归结算）
    ("合同模板", lambda p, n: any(k in n for k in ["模板", "模版"]) and any(k in n for k in [
        "协议", "合同", "评估单", "委托书", "承诺书", "询价函"])),

    # 2 污水接收合同
    ("污水接收合同", lambda p, n: any(k in n for k in [
        "废水处理服务合同", "外委污水处理业务服务协议", "污水处理业务服务协议",
        "外委污水处理业务服务合同", "处理服务合同"])),

    # 运输服务合同（同属合同，但为运输环节）
    ("污水接收合同", lambda p, n: any(k in n for k in ["运输服务合同", "污水抽排转运运输服务合同"])),

    # 3 补充协议及商务备忘录
    ("补充协议及商务备忘录", lambda p, n: any(k in n for k in ["备忘录", "补充协议", "补充合同", "商务备忘"])),

    # 10 会议纪要
    ("会议纪要", lambda p, n: any(k in n for k in ["会议纪要", "洽商会", "会议记录", "座谈会"])),

    # 12 项目分析报告
    ("项目分析报告", lambda p, n: any(k in n for k in [
        "影响分析", "分析结果", "分析报告", "项目背景", "项目概述", "总结",
        "研究报告", "可行性", "技术文件", "恢复后分析", "项目分析"])),

    # 6 历史价格及收费记录
    ("历史价格及收费记录", lambda p, n: any(k in n for k in [
        "price_history", "价格", "成交价", "客户统计", "历史报价", "调价", "税率调整", "税额差"])),

    # 5 污水处理报价
    ("污水处理报价", lambda p, n: any(k in n for k in ["报价单", "报价", "投标", "询价", "比价"])),

    # 7 水量记录及结算资料
    ("水量记录及结算资料", lambda p, n: any(k in n for k in [
        "结算", "收款", "对账", "发票", "排污明细", "水量", "流量", "应收账款", "账款",
        "费用", "付款", "确认单", "运输结算", "收费"])),

    # 4 水质检测报告
    ("水质检测报告", lambda p, n: any(k in n for k in [
        "水质报告", "水质分析", "水质检测", "检验项目", "随车", "取样", "水质影响", "水质"])),

    # 9 业务流程及SOP
    ("业务流程及SOP", lambda p, n: any(k in n for k in [
        "评估单", "审批单", "流程图", "操作手册", "操作视频", "准入流程", "新增客户",
        "注册所需", "注册流程", "备案", "车辆进厂", "开通拉水", "运行维护", "申请"])),

    # 2 污水接收合同（兜底：服务协议）
    ("污水接收合同", lambda p, n: any(k in n for k in [
        "服务协议", "服务合同", "安全生产管理协议", "环保管理协议书", "环保管理协议"])),

    # 1 客户基本资料（须早于"客户往来函件"：承诺书/委托书/资质属主体资质材料，不是往来函件）
    ("客户基本资料", lambda p, n: any(k in n for k in [
        "营业执照", "执照", "排污许可证", "开户许可证", "身份证", "法人身份", "银行", "账户",
        "资质", "认证证书", "董事会", "授权委托书", "廉洁承诺", "logo", "简介", "完税", "缴费信息",
        "行政许可", "供应商基础信息", "供应商审批", "供应商准入"])),

    # 11 客户往来函件
    ("客户往来函件", lambda p, n: any(k in n for k in [
        "函", "说明", "反馈", "回馈", "回复", "mail", "邮件", "律师意见", "意见", "通知", "承诺书"])),
]

# 目录级兜底规则（文件名无信号时，用路径关键词）
PATH_FALLBACK = [
    ("客户基本资料", ["客户资质", "营业执照", "身份证", "银行信息", "排污许可证", "注册资料", "其他资质", "供应商基础信息"]),
    ("合同模板", ["模版文件"]),
    ("污水接收合同", ["合同附件", "合同扫描件", "律师意见", "运输合同"]),
    ("业务流程及SOP", ["报名资料", "注册流程", "询价文件"]),
    ("项目分析报告", ["01-项目背景与评估", "业务评估", "技术文件", "水质分析"]),
    ("水量记录及结算资料", ["04-月度结算", "05-月度结算", "结算"]),
    ("污水接收标准及管理制度", ["制度文件", "外接污水制度"]),
    ("历史价格及收费记录", ["价格"]),
    ("客户往来函件", ["税率调整文件"]),
]

# 敏感资料识别（仅按路径/文件名，不读内容）
SENSITIVE_RULES = [
    ("个人身份证件", ["身份证", "法人身份"]),
    ("银行账户信息", ["开户许可证", "基本账户", "基本存款账户", "银行信息", "银行"]),
    ("个人签字委托文件", ["授权委托书", "委托书", "廉洁承诺书", "承诺书", "董事会授权", "董事会决议"]),
    ("企业证照", ["营业执照", "排污许可证", "行政许可决定书", "认证证书", "资质"]),
    ("员工社保/纳税信息", ["缴费信息", "完税证明"]),
    ("商业价格与成交数据", ["price_history", "价格", "成交价", "报价单", "结算单", "收款明细", "对账单", "发票", "账款"]),
    ("合同商业条款", ["服务协议", "服务合同", "补充协议", "备忘录"]),
]

def classify(rel_path: str, name: str) -> tuple:
    p = rel_path.lower()
    n = name.lower()
    for cat, fn in CATEGORY_RULES:
        try:
            if fn(p, n):
                return cat, "文件名/扩展名规则命中"
        except Exception:
            continue
    for cat, keys in PATH_FALLBACK:
        if any(k.lower() in p for k in keys):
            return cat, "目录路径规则命中"
    return "待确认", "规则未命中"

def sensitivity(rel_path: str, name: str) -> tuple:
    p = (rel_path + "/" + name).lower()
    hits = []
    for label, keys in SENSITIVE_RULES:
        if any(k.lower() in p for k in keys):
            hits.append(label)
    if not hits:
        return "无", ""
    level = "高" if any(x in hits for x in ["个人身份证件", "银行账户信息", "个人签字委托文件", "员工社保/纳税信息"]) else "中"
    return level, "；".join(dict.fromkeys(hits))

# ---------------------------------------------------------------- RAG 判断
DOC_EXT = {".docx", ".doc", ".pdf", ".txt", ".md"}
SHEET_EXT = {".xlsx", ".xls", ".csv"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
OTHER_EXT = {".zip", ".mp4", ".vsdx", ".lnk"}

def rag_flags(ext: str, name: str, cat: str, size: int, rel_path: str) -> dict:
    n = name.lower()
    rag_ok, reason = "否", []
    ocr = "否"
    struct = "否"
    template = "否"
    history = "否"
    manual = "否"

    if ext in SHEET_EXT:
        struct = "是"
    if ext in IMG_EXT:
        ocr = "是"
        manual = "是"
    if ext == ".pdf":
        # 无法在不读正文的情况下确定是否扫描件，按体积粗判 + 命名信号
        if size > 1_000_000 or any(k in n for k in ["扫描", "盖章", "签盖", "签字版", "签盖版", "执照", "许可证", "身份证"]):
            ocr = "待确认"
            manual = "是"
    # Office 锁文件（~$ 开头）只有几十字节的占位，任何情况下都不应进入知识库
    if n.startswith("~$"):
        return {
            "rag_suitable": "否",
            "rag_reason": "Office 临时锁文件，非有效资料",
            "is_structured": "否",
            "is_template": "否",
            "ocr_needed": "否",
            "history_version": "否",
            "need_manual_check": "是",
        }

    if ext in (".zip", ".mp4", ".vsdx", ".lnk"):
        rag_ok = "否"
        reason.append("非文本可解析格式")
    elif ext == ".txt":
        rag_ok = "待确认"
        reason.append("纯文本但内容不明")
    elif ext in DOC_EXT or ext in SHEET_EXT:
        if cat in ("污水接收标准及管理制度", "业务流程及SOP", "污水接收合同", "补充协议及商务备忘录",
                   "项目分析报告", "会议纪要", "客户往来函件", "合同模板"):
            rag_ok = "是"
            reason.append(f"{cat}类文档，适合条款/流程/制度检索")
        elif cat == "水质检测报告":
            rag_ok = "部分"
            reason.append("以数值为主，向量检索价值有限，更适合结构化抽取")
        elif cat in ("历史价格及收费记录", "水量记录及结算资料", "污水处理报价"):
            rag_ok = "部分"
            reason.append("表格为主，优先结构化入库；其中说明性文字可入 RAG")
        elif cat == "客户基本资料":
            rag_ok = "否"
            reason.append("证照类，属敏感资质，不宜入通用知识库")
        else:
            rag_ok = "待确认"

    if ext in DOC_EXT and any(k in n for k in ["模板", "模版"]):
        template = "是"
    if any(k in n for k in ["修改版", "反馈", "回馈", "(1)", "(2)", "(3)", "_1", "_2", "初稿", "定稿", "终版", "未用到", "旧"]):
        history = "是"
        manual = "是"
    if any(k in n for k in ["新建文本文档", "untitled", "未命名", "副本", "复件"]):
        manual = "是"
    if ext == ".pdf" and ocr == "待确认":
        manual = "是"

    return {
        "rag_suitable": rag_ok,
        "rag_reason": "；".join(reason) if reason else "",
        "is_structured": struct,
        "is_template": template,
        "ocr_needed": ocr,
        "history_version": history,
        "need_manual_check": manual,
    }

# ---------------------------------------------------------------- 版本归一
# 注意：只剥离"版本/副本"语义后缀，绝不剥离业务语义数字。
# 关键约束：`_1` `_2` 这类数字后缀仅当位于文件名末尾时才视为副本编号；
# 形如 `..._8月` `..._10月` `...0720` 中的数字属于业务语义（月份/日期），必须保留，
# 否则会把"8月结算单 / 9月结算单 / 10月结算单"误判为同一文件的多个版本。
VER_PAT = re.compile(
    r"(\s*\((?:\d+|[一二三四五六七八九十]+)\)"      # 半角括号编号 (1) (2)
    r"|（(?:\d+|[一二三四五六七八九十]+)）"          # 全角括号编号 （1）
    r"|_\d{1,2}$"                                   # 仅文件名末尾的 _1 _2 副本编号（下划线形式，避免误吃 -10 这类日期）
    r"|[-_—\s]*(修改版|修改反馈|反馈|回馈|初稿|定稿|终版|终板|未用到|新版|旧版|"
    r"发送版|签字版|签盖版|盖章版|扫描版|副本|复件))",
    re.IGNORECASE,
)

def norm_name(name: str) -> str:
    """仅剥离版本/副本类后缀，保留业务语义主体（含月份/日期等业务数字）"""
    stem = Path(name).stem
    s = VER_PAT.sub("", stem)
    s = re.sub(r"[\s_\-—·.]+", "", s)
    s = re.sub(r"[（）()]+$", "", s)   # 清理剥离后残留的尾部空括号
    return s.lower()

# ---------------------------------------------------------------- 扫描
rows = []
all_dirs = []
for root, dirs, files in os.walk(SRC):
    root_p = Path(root)
    rel_root = root_p.relative_to(SRC).as_posix()
    all_dirs.append({
        "relative_dir": rel_root if rel_root != "." else "/",
        "depth": 0 if rel_root == "." else len(Path(rel_root).parts),
    })
    for fn in files:
        fp = root_p / fn
        try:
            st = fp.stat()
            size = st.st_size
            mtime = datetime.datetime.fromtimestamp(st.st_mtime)
        except Exception:
            size, mtime = -1, None
        ext = fp.suffix.lower()
        rel = fp.relative_to(SRC).as_posix()
        parent_rel = rel_root if rel_root != "." else "/"
        cat, cat_reason = classify(rel, fn)
        sens_lv, sens_type = sensitivity(rel, fn)
        fl = rag_flags(ext, fn, cat, size, rel)
        rows.append({
            "original_name": fn,
            "relative_path": rel,
            "parent_folder": parent_rel,
            "ext": ext,
            "size_bytes": size,
            "size_kb": round(size / 1024, 2) if size >= 0 else None,
            "mtime": mtime.strftime("%Y-%m-%d %H:%M:%S") if mtime else "",
            "sha256": "",
            "_abs": str(fp),
            "_norm": norm_name(fn),
            "business_category": cat,
            "category_reason": cat_reason,
            "sensitivity_level": sens_lv,
            "sensitivity_type": sens_type,
            **fl,
        })

print(f"[scan] files={len(rows)} dirs={len(all_dirs)}")

# SHA256
for i, r in enumerate(rows, 1):
    r["sha256"] = sha256_of(Path(r["_abs"]))
    if i % 50 == 0:
        print(f"  hashed {i}/{len(rows)}")

df = pd.DataFrame(rows)

# ---- 先排序 + 编号，之后所有分组都基于最终数据 ----
df = df.sort_values("relative_path").reset_index(drop=True)
df.insert(0, "file_id", [f"F{i:04d}" for i in range(1, len(df) + 1)])

hash_groups = defaultdict(list)
name_groups = defaultdict(list)
for i, r in df.iterrows():
    h = r["sha256"]
    if h and not str(h).startswith("ERROR"):
        hash_groups[h].append(i)
    # 同名判定：归一名称 + 扩展名 必须一致，避免 docx/pdf/jpg 混在一组
    if r["_norm"]:
        name_groups[(r["_norm"], r["ext"])].append(i)

exact_dup_idx = {}
for h, idxs in hash_groups.items():
    if len(idxs) > 1:
        for i in idxs:
            exact_dup_idx[i] = h

same_name_idx = {}
for key, idxs in name_groups.items():
    if len(idxs) <= 1:
        continue
    if len({df.loc[i, "sha256"] for i in idxs}) == 1:
        continue
    # 跨客户目录的同名文件（如各自营业执照）不是版本关系，剔除
    tops = {df.loc[i, "relative_path"].split("/")[0] for i in idxs}
    if len(tops) > 1:
        continue
    for i in idxs:
        same_name_idx[i] = key[0]

df["dup_flag"] = [("同内容完全重复" if i in exact_dup_idx
                   else ("同名疑似不同版本" if i in same_name_idx else "否"))
                  for i in df.index]
df["same_name_variant"] = ["是" if i in same_name_idx else "否" for i in df.index]

# 主键映射
path_to_id = dict(zip(df["relative_path"], df["file_id"]))
row_by_path = {r["relative_path"]: r for _, r in df.iterrows()}

# ================================================================ 输出 1: File_Inventory
inv_cols = ["file_id", "original_name", "relative_path", "parent_folder", "ext",
            "size_bytes", "size_kb", "mtime", "sha256", "business_category",
            "dup_flag", "same_name_variant", "rag_suitable", "is_structured",
            "is_template", "ocr_needed", "history_version", "need_manual_check",
            "sensitivity_level", "sensitivity_type", "category_reason"]
file_inv = df[inv_cols].copy()

# ================================================================ 输出 2: Duplicate_Candidates
dup_rows = []
# 完全重复
for h, idxs in hash_groups.items():
    if len(idxs) <= 1:
        continue
    paths = sorted({df.loc[i, "relative_path"] for i in idxs})
    keep = paths[0]
    for pth in paths:
        dup_rows.append({
            "dup_type": "完全重复（SHA256 一致）",
            "group_key": h[:16],
            "file_id": path_to_id[pth],
            "relative_path": pth,
            "ext": Path(pth).suffix.lower(),
            "size_kb": round(row_by_path[pth]["size_bytes"] / 1024, 2),
            "business_category": row_by_path[pth]["business_category"],
            "suggested_keep": "建议保留" if pth == keep else "可归档/去重（需人工确认）",
            "note": "字节级完全一致，可安全去重" if pth != keep else "组内路径排序靠前者，仅作候选",
        })
# 同名疑似不同版本
for key, idxs in name_groups.items():
    if len(idxs) <= 1:
        continue
    if len({df.loc[i, "sha256"] for i in idxs}) == 1:
        continue
    if len({df.loc[i, "relative_path"].split("/")[0] for i in idxs}) > 1:
        continue
    paths = sorted({df.loc[i, "relative_path"] for i in idxs})
    for pth in paths:
        sub = row_by_path[pth]
        dup_rows.append({
            "dup_type": "同名疑似不同版本（名称归一+扩展名相同，SHA256 不同）",
            "group_key": key[0][:40],
            "file_id": sub["file_id"],
            "relative_path": pth,
            "ext": sub["ext"],
            "size_kb": sub["size_kb"],
            "business_category": sub["business_category"],
            "suggested_keep": "待人工确认",
            "note": "需人工比对条款/数值差异后确定权威版本",
        })

dup_df = pd.DataFrame(dup_rows)
if dup_df.empty:
    dup_df = pd.DataFrame(columns=["dup_type", "group_key", "file_id", "relative_path", "ext",
                                   "size_kb", "business_category", "suggested_keep", "note"])

# ================================================================ 输出 3: Folder_Summary
folder_rows = []
for d in pd.DataFrame(all_dirs).itertuples():
    rel = d.relative_dir
    if rel == "/":
        sub = df
    else:
        sub = df[df["parent_folder"] == rel]
    folder_rows.append({
        "relative_dir": rel,
        "depth": d.depth,
        "direct_file_count": len(sub),
        "total_size_mb": round(sub["size_bytes"].sum() / 1024 / 1024, 2) if len(sub) else 0.0,
        "doc_count": int((sub["ext"].isin(DOC_EXT)).sum()) if len(sub) else 0,
        "sheet_count": int((sub["ext"].isin(SHEET_EXT)).sum()) if len(sub) else 0,
        "image_count": int((sub["ext"].isin(IMG_EXT)).sum()) if len(sub) else 0,
        "other_count": int((sub["ext"].isin(OTHER_EXT)).sum()) if len(sub) else 0,
        "main_categories": "；".join(f"{k}({v})" for k, v in sub["business_category"].value_counts().head(3).items()) if len(sub) else "",
        "sensitive_file_count": int((sub["sensitivity_level"] != "无").sum()) if len(sub) else 0,
    })
folder_df = pd.DataFrame(folder_rows).sort_values("relative_dir").reset_index(drop=True)

# 顶层（客户级）汇总
top_rows = []
df["top_folder"] = df["parent_folder"].apply(lambda x: "/" if x == "/" else x.split("/")[0])
for top, sub in df.groupby("top_folder"):
    top_rows.append({
        "top_folder": top,
        "file_count": len(sub),
        "total_size_mb": round(sub["size_bytes"].sum() / 1024 / 1024, 2),
        "doc_count": int(sub["ext"].isin(DOC_EXT).sum()),
        "sheet_count": int(sub["ext"].isin(SHEET_EXT).sum()),
        "image_count": int(sub["ext"].isin(IMG_EXT).sum()),
        "other_count": int(sub["ext"].isin(OTHER_EXT).sum()),
        "main_categories": "；".join(f"{k}({v})" for k, v in sub["business_category"].value_counts().head(4).items()),
        "sensitive_file_count": int((sub["sensitivity_level"] != "无").sum()),
    })
top_df = pd.DataFrame(top_rows).sort_values("file_count", ascending=False)

# ================================================================ 输出 4: Extension_Statistics
ext_rows = []
for ext, sub in df.groupby("ext"):
    ext_rows.append({
        "ext": ext if ext else "(无扩展名)",
        "count": len(sub),
        "total_size_mb": round(sub["size_bytes"].sum() / 1024 / 1024, 2),
        "avg_size_kb": round(sub["size_bytes"].mean() / 1024, 2),
        "max_size_mb": round(sub["size_bytes"].max() / 1024 / 1024, 2),
        "rag_suitable_yes": int((sub["rag_suitable"] == "是").sum()),
        "structured": int((sub["is_structured"] == "是").sum()),
        "ocr_needed": int((sub["ocr_needed"].isin(["是", "待确认"])).sum()),
    })
ext_df = pd.DataFrame(ext_rows).sort_values("count", ascending=False)

# ================================================================ 输出 5/6
rag_df = df[df["rag_suitable"] == "是"][
    ["file_id", "original_name", "relative_path", "ext", "size_kb", "business_category", "rag_reason"]
].copy()
rag_partial = df[df["rag_suitable"] == "部分"][
    ["file_id", "original_name", "relative_path", "ext", "size_kb", "business_category", "rag_reason"]
].copy()

struct_df = df[df["is_structured"] == "是"][
    ["file_id", "original_name", "relative_path", "ext", "size_kb", "business_category", "need_manual_check"]
].copy()

# ================================================================ 输出 7: 数据质量问题
issues = []
def add_issue(row, itype, severity, desc, action):
    issues.append({
        "file_id": row["file_id"],
        "relative_path": row["relative_path"],
        "issue_type": itype,
        "severity": severity,
        "description": desc,
        "suggested_action": action,
        "business_category": row["business_category"],
    })

for _, r in df.iterrows():
    n = r["original_name"]
    ext = r["ext"]
    # 1 零字节/异常小
    if r["size_bytes"] == 0:
        add_issue(r, "空文件", "高", "文件大小为 0 字节，可能为占位或损坏", "确认后归档或删除")
    elif r["size_bytes"] < 1024 and ext in DOC_EXT | SHEET_EXT:
        add_issue(r, "文件过小", "中", f"{r['size_bytes']} 字节，可能内容缺失", "打开确认是否为有效文档")
    # 2 Office 临时锁文件
    if n.startswith("~$"):
        add_issue(r, "Office 临时文件", "中", "以 ~$ 开头的 Office 锁文件，非正式资料", "清理，不入库")
    # 3 无意义命名
    if any(k in n.lower() for k in ["新建文本文档", "untitled", "未命名", "无标题"]):
        add_issue(r, "命名无意义", "高", "文件名不含任何业务信息，无法检索", "重命名为含客户+业务+日期的规范名")
    # 4 版本标识混乱
    if r["history_version"] == "是":
        add_issue(r, "版本标识不明确", "中", "文件名含修改版/反馈/(1)/未用到等版本痕迹，权威版本不明",
                  "人工确认最终版，其余移入 _archive")
    if "未用到" in n:
        add_issue(r, "废弃资料", "中", "文件名标注'未用到'，属未采用版本", "移入 _archive，不参与知识库")
    # 5 命名含空格/特殊字符
    if re.search(r"[（）()【】\[\]{}·、，,；;！!？?@#$%^&*+=|\\/\"<>]", n):
        add_issue(r, "文件名含特殊字符", "低", "含括号/逗号/空格等，部分解析器与路径处理易出错",
                  "入库时统一清洗为下划线")
    # 6 超长路径
    if len(r["relative_path"]) > 150:
        add_issue(r, "路径过深过长", "低", f"相对路径长度 {len(r['relative_path'])} 字符，Windows 260 字符限制有风险",
                  "后续整理时压平目录层级")
    # 7 超大文件
    if r["size_bytes"] > 10 * 1024 * 1024:
        if ext == ".pdf":
            act = "PDF 拆分/压缩后入库，或仅保留前若干页"
        elif ext in IMG_EXT:
            act = "图片压缩至 300KB 以下再入库"
        elif ext == ".mp4":
            act = "视频不入 RAG，仅登记索引"
        else:
            act = "评估是否必需；非必需则排除在知识库外"
        add_issue(r, "单文件过大", "中",
                  f"{r['size_bytes']/1024/1024:.1f} MB，影响解析与向量化效率", act)
    # 8 疑似扫描件
    if ext == ".pdf" and "待确认" == r["ocr_needed"]:
        add_issue(r, "疑似扫描件", "中", "PDF 体积大或命名含扫描/盖章/签字版，可能无文本层",
                  "入库前用 pdftotext 抽检文本层，无文本则需 OCR")
    # 9 图片类
    if ext in IMG_EXT:
        add_issue(r, "图片格式", "中", "图片无法直接文本检索，需 OCR 或仅做附件索引",
                  "鉴别为证照/截图后决定是否 OCR")
    # 10 待确认分类
    if r["business_category"] == "待确认":
        add_issue(r, "业务分类待确认", "高", "文件名与路径未命中任何业务分类规则", "人工归类后补入分类表")
    # 11 压缩包
    if ext == ".zip":
        add_issue(r, "压缩包未展开", "中", "内容不可见，无法判断资料完整性", "解压后按内容重新登记（本阶段不动）")
    # 12 视频/lnk
    if ext == ".mp4":
        add_issue(r, "视频资料", "低", "非文本资料，不适合 RAG", "仅登记，不入库")
    if ext == ".lnk":
        add_issue(r, "快捷方式文件", "低", "lnk 为快捷方式，非实体文件，指向可能失效", "定位真实文件或删除")
    # 13 敏感
    if r["sensitivity_level"] == "高":
        add_issue(r, "高敏感资料", "高", f"命中敏感类型：{r['sensitivity_type']}", "禁止进入通用知识库，单独加密存放并限权限")
    elif r["sensitivity_level"] == "中":
        add_issue(r, "中敏感资料", "中", f"命中敏感类型：{r['sensitivity_type']}", "入知识库前脱敏（金额/客户名/账号）")
    # 14 同名不同版本
    if r["same_name_variant"] == "是":
        add_issue(r, "同名不同版本并存", "中", "同一逻辑文件存在多个内容不同的版本", "人工确定权威版本，其余归档")
    # 15 日期异常（未来日期或极早）
    try:
        mt = datetime.datetime.strptime(r["mtime"], "%Y-%m-%d %H:%M:%S")
        if mt.year < 2015:
            add_issue(r, "修改时间异常偏早", "低", f"修改时间 {r['mtime'][:10]}，可能为文件复制导致", "以业务发生日期为准，勿据此判失效")
        if mt > datetime.datetime(2026, 12, 31):
            add_issue(r, "修改时间为未来", "低", f"修改时间 {r['mtime']}，超出当前时间", "核对系统时间或文件来源")
    except Exception:
        pass

issues_df = pd.DataFrame(issues)
if not issues_df.empty:
    issues_df = issues_df.drop_duplicates(subset=["file_id", "issue_type"]).reset_index(drop=True)
    issues_df.insert(0, "issue_id", [f"I{i:04d}" for i in range(1, len(issues_df) + 1)])
else:
    issues_df = pd.DataFrame(columns=["issue_id", "file_id", "relative_path", "issue_type",
                                      "severity", "description", "suggested_action", "business_category"])

# ================================================================ 写 Excel
inv_xlsx = OUT / "data_inventory.xlsx"
with pd.ExcelWriter(inv_xlsx, engine="openpyxl") as w:
    file_inv.to_excel(w, sheet_name="File_Inventory", index=False)
    dup_df.to_excel(w, sheet_name="Duplicate_Candidates", index=False)
    folder_df.to_excel(w, sheet_name="Folder_Summary", index=False)
    top_df.to_excel(w, sheet_name="TopLevel_Summary", index=False)
    ext_df.to_excel(w, sheet_name="Extension_Statistics", index=False)
    rag_df.to_excel(w, sheet_name="RAG_Candidates", index=False)
    rag_partial.to_excel(w, sheet_name="RAG_Partial", index=False)
    struct_df.to_excel(w, sheet_name="Structured_Data_Candidates", index=False)
    cat_df = df.groupby("business_category").agg(
        file_count=("file_id", "count"),
        total_size_mb=("size_bytes", lambda s: round(s.sum() / 1024 / 1024, 2)),
        doc_count=("ext", lambda s: int(s.isin(DOC_EXT).sum())),
        sheet_count=("ext", lambda s: int(s.isin(SHEET_EXT).sum())),
        image_count=("ext", lambda s: int(s.isin(IMG_EXT).sum())),
    ).reset_index().sort_values("file_count", ascending=False)
    cat_df.to_excel(w, sheet_name="Category_Statistics", index=False)

dq_xlsx = OUT / "data_quality_issues.xlsx"
with pd.ExcelWriter(dq_xlsx, engine="openpyxl") as w:
    issues_df.to_excel(w, sheet_name="Issues", index=False)
    if not issues_df.empty:
        sum_df = issues_df.groupby(["issue_type", "severity"]).size().reset_index(name="count") \
            .sort_values(["severity", "count"], ascending=[True, False])
        sum_df.to_excel(w, sheet_name="Issue_Summary", index=False)

# ================================================================ 控制台统计（供撰写 md）
print("\n===== STATS =====")
print("total_files", len(df))
print("total_dirs", len(all_dirs))
print("total_size_mb", round(df["size_bytes"].sum() / 1024 / 1024, 2))
print("\n-- ext --")
print(ext_df.to_string(index=False))
print("\n-- category --")
print(df["business_category"].value_counts().to_string())
print("\n-- rag --")
print(df["rag_suitable"].value_counts().to_string())
print("\n-- structured / ocr --")
print("structured", int((df["is_structured"] == "是").sum()))
print("ocr_yes", int((df["ocr_needed"] == "是").sum()), "ocr_unknown", int((df["ocr_needed"] == "待确认").sum()))
print("\n-- dup --")
print(df["dup_flag"].value_counts().to_string())
print("\n-- sensitivity --")
print(df["sensitivity_level"].value_counts().to_string())
print("\n-- sensitivity types --")
st = Counter()
for v in df["sensitivity_type"]:
    if v:
        for x in v.split("；"):
            st[x] += 1
for k, v in st.most_common():
    print(f"  {k}: {v}")
print("\n-- issues --")
print(f"total issues {len(issues_df)}")
if not issues_df.empty:
    print(issues_df["issue_type"].value_counts().to_string())
    print("\n-- severity --")
    print(issues_df["severity"].value_counts().to_string())
print("\n-- top folders --")
print(top_df.to_string(index=False))
print("\n-- manual check --")
print("need_manual", int((df["need_manual_check"] == "是").sum()))
print("待确认分类", int((df["business_category"] == "待确认").sum()))
print("\n-- hash errors --")
print(df[df["sha256"].astype(str).str.startswith("ERROR")][["file_id", "relative_path", "sha256"]].to_string(index=False))
print("\nOUT:", OUT)
