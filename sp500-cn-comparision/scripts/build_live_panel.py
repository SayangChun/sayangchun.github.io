# -*- coding: utf-8 -*-
"""
渲染精简后的最新官方数据面板：
  - build_main_panel  -> #p10   实时与限购（场内精简表 + 场外精简表 + 折叠公告与口径）
  - build_share_panel -> #pshare 场内新增份额（份额存量/净增汇总表 + 新增柱状图/累计对比曲线 + 折叠明细）
  - build_prem_panel  -> #pprem  溢价历史走势（折线图 + 区间统计，明细折叠）
  - build_script      -> 内嵌精简 window.__FUND_DATA__ 并驱动上述交互

纯内嵌数据 + 原生 JS/SVG，无外部 CDN 依赖，适配任意子路径（如 /sp500-cn-comparision/）。
"""
import html
import json
from datetime import datetime, timedelta


CSS = r"""
.site-head{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin:2px 0 4px}
.site-head h1{font-size:22px;line-height:1.35;margin:0;letter-spacing:-.3px}
.site-head .crumb{font-size:12.5px;color:var(--ink3)}
.site-head .crumb a{color:var(--ink2)}
.head-meta{font-size:12.5px;color:var(--ink3);margin:4px 0 0;line-height:1.7}
.tabs{position:sticky;top:0;z-index:40;background:rgba(246,247,249,.96);backdrop-filter:blur(8px);
  display:flex;gap:2px;flex-wrap:nowrap;overflow-x:auto;margin:14px 0 0;padding-top:6px;border-bottom:1px solid var(--line)}
.tab{padding:9px 16px;border:none;background:none;cursor:pointer;font-size:13.5px;color:var(--ink2);
  border-bottom:2px solid transparent;font-family:inherit;font-weight:500;white-space:nowrap}
.tab:hover{color:var(--ink)}
.tab.on{color:var(--blue);border-bottom-color:var(--blue);font-weight:600}
.panel{padding-top:14px;scroll-margin-top:56px}
.hpane{scroll-margin-top:56px}

.lv-banner{background:#f8fafc;border:1px solid var(--line);border-left:3px solid var(--blue);
  border-radius:8px;padding:10px 14px;margin:0 0 14px;font-size:13px;color:var(--ink2);line-height:1.75}
.lv-banner b{color:var(--ink)}
.lv-banner .subline{font-size:12.5px;color:var(--ink3)}
.lv-sec-title{font-size:16px;margin:22px 0 8px;font-weight:650;color:var(--ink);letter-spacing:-.1px}
.lv-sec-title .code-tag{font-size:12px;font-weight:400;color:var(--ink3);margin-left:8px}
.lv-sub{font-size:12px;color:var(--ink3);margin:4px 0 0;line-height:1.65}

.lv-toolbar{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:8px 0 10px;font-size:12.5px}
.lv-toolbar input[type=text],.lv-toolbar select,.sh-select{font:inherit;font-size:12.5px;padding:4px 8px;
  border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}
.lv-btn{border:1px solid var(--line);background:#fff;color:var(--ink2);border-radius:6px;
  padding:4px 10px;font-size:12px;cursor:pointer}
.lv-btn:hover{border-color:var(--blue);color:var(--blue)}
.lv-pills{display:inline-flex;gap:2px;background:#eceef2;padding:2px;border-radius:7px;flex-wrap:wrap}
.lv-pills button{border:none;background:transparent;padding:4px 10px;font-size:12.5px;border-radius:5px;cursor:pointer;color:var(--ink2);font-family:inherit}
.lv-pills button.on{background:#fff;color:var(--ink);font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}

.lv-series-bar{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 2px;align-items:center}
.lv-schip{display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:999px;
  border:1px solid var(--line);background:#fff;font-size:12px;cursor:pointer;user-select:none;color:var(--ink3)}
.lv-schip.on{border-color:currentColor;color:var(--ink);font-weight:600;background:#f8fafc}
.lv-schip .dot2{width:8px;height:8px;border-radius:50%;display:inline-block}

.tablebox{overflow-x:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px}
table.lv-table{font-size:12.5px;font-variant-numeric:tabular-nums}
table.lv-table th{padding:7px 10px;font-size:12px;color:var(--ink2);font-weight:600;background:#f8fafc;
  cursor:pointer;user-select:none;white-space:nowrap}
table.lv-table th:hover{color:var(--blue)}
table.lv-table td{padding:6px 10px;vertical-align:middle;white-space:nowrap;border-bottom:1px solid var(--line2)}
table.lv-table tbody tr:last-child td{border-bottom:none}
table.lv-table th:first-child,table.lv-table td:first-child{position:sticky;left:0;background:#fff;z-index:2}
table.lv-table th:first-child{background:#f8fafc;z-index:3}
.lv-code-inline{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:11.5px;color:var(--ink3);margin-left:5px}
.lv-subline{font-size:11px;color:var(--ink3);margin-top:1px;font-weight:400}
.lv-note-inline{font-size:12px;color:var(--ink3)}
.lv-up{color:#c0392b}.lv-down{color:#0d9488}
.chip{display:inline-block;padding:1px 7px;border-radius:5px;font-size:11.5px;font-weight:500;line-height:1.6}
.chip.lv-ok{background:#e9f7f5;color:#0d9488}
.chip.lv-pause{background:#f1f3f5;color:#6b7280}
.chip.lv-warn{background:#fdf0ee;color:#c0392b}
.chip.lv-limit{background:#fdf5e6;color:#b45309}
.chip.lv-etf{background:#eff4ff;color:#1d4ed8}
a.share-link{color:var(--blue);text-decoration:none;border-bottom:1px dashed #93c5fd}
a.share-link:hover{border-bottom-style:solid}

details.fold{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 13px;margin:12px 0}
details.fold summary{cursor:pointer;font-weight:500;font-size:12.5px;color:var(--ink2);user-select:none}
details.fold[open] summary{margin-bottom:8px;color:var(--ink)}
details.fold h2{font-size:15px;margin:14px 0 4px}
details.fold h3{font-size:13.5px;margin:12px 0 6px}
details.fold table.wrap-cells th,details.fold table.wrap-cells td{white-space:normal}
table th[data-dir="asc"]::after{content:" ↑";color:var(--blue)}
table th[data-dir="desc"]::after{content:" ↓";color:var(--blue)}
@media (max-width:640px){
  .wrap{padding:14px 12px 40px}
  .site-head h1{font-size:19px}
  .tab{padding:8px 12px;font-size:13px}
  table.lv-table td,table.lv-table th{padding:6px 8px}
}

.chart-wrap{position:relative;width:100%;background:#fff;border:1px solid var(--line);border-radius:8px;
  padding:8px 8px 4px;margin-top:6px}
.chart-wrap svg{width:100%;height:auto;display:block;overflow:visible}
.lv-tooltip{position:absolute;display:none;pointer-events:none;background:rgba(17,24,39,.94);color:#fff;
  font-size:12px;line-height:1.65;padding:8px 11px;border-radius:7px;z-index:20;box-shadow:0 4px 14px rgba(0,0,0,.2);
  min-width:185px;font-variant-numeric:tabular-nums}
#lv-daybar,#sh-daybar{margin:6px 0 0;padding:7px 11px;background:#f8fafc;border:1px solid var(--line2);border-radius:6px;
  font-size:12px;color:var(--ink2);line-height:1.65}
.lv-dist{display:flex;height:9px;border-radius:4px;overflow:hidden;min-width:110px;background:#eef1f4}
.lv-dist i{display:block;height:100%}
.hist-bar{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center;margin:0 0 12px;padding:9px 12px;
  background:#f8fafc;border:1px solid var(--line);border-radius:8px;font-size:12.5px;color:var(--ink2)}
.hist-bar select{font:inherit;font-size:12.5px;padding:4px 9px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}
.hpane h2{display:none}
footer{margin-top:36px;padding-top:16px}
"""


def esc(x):
    return html.escape(str(x if x is not None else "—"))


def fmt_pct(v, nd=2, sign=True):
    if v is None:
        return '<span class="dim">—</span>'
    cls = "lv-up" if v > 0 else ("lv-down" if v < 0 else "")
    s = ("+%." + str(nd) + "f%%") if (sign and v > 0) else ("%." + str(nd) + "f%%")
    return '<span class="%s">%s</span>' % (cls, s % v)


def md_short(iso_d):
    return (iso_d or "")[5:10] or "—"


def fmt_sh_delta(v):
    """份额净增展示：v 单位亿份。红=净增（申购/转入多），绿=净减（赎回/转出多）。"""
    if v is None:
        return '<span class="dim">—</span>'
    if abs(v) < 1e-6:
        return '<span class="dim">0</span>'
    cls = "lv-up" if v > 0 else "lv-down"
    sign = "+" if v > 0 else "-"
    av = abs(v)
    if av >= 0.005:
        body = "%.2f 亿" % av
    else:
        wan = av * 10000.0
        if wan >= 10:
            body = "%.0f 万份" % wan
        elif wan >= 1:
            body = "%.2f 万份" % wan
        else:
            body = "%d 份" % int(round(av * 1e8))
    return '<span class="%s">%s%s</span>' % (cls, sign, body)


def build_p0_correction(fd):
    rows = []
    for e in fd.get("err_examples", []):
        ws = ("+%.2f%%" % e["wrong_same_day"]) if e.get("wrong_same_day") is not None else "尚未披露（无法计算）"
        wcls = ' style="color:#c0392b;font-weight:700"' if e.get("wrong_same_day") is not None else ' class="dim"'
        rows.append(
            "<tr><td>%s</td><td>%.3f</td><td>%s</td><td%s>%s</td>"
            "<td data-v=\"%.2f\"><b>+%.2f%%</b></td><td data-v=\"%.2f\">+%.2f%%</td></tr>" % (
                esc(e["date"]), e["close"],
                ("%.4f" % e["nav_same_fsrq"]) if e.get("nav_same_fsrq") else "未披露",
                wcls, ws,
                e.get("aligned") or 0, e.get("aligned") or 0,
                e.get("book") or 0, e.get("book") or 0))
    tpl = (
        '<div class="note" style="background:#fef2f2;border-color:#fecaca;color:#7f1d1d">'
        '<b>历史存档与口径勘误（固定基准 2026-11-19，请勿当作当前行情）：</b>本页数字停留在 <b>2026-11-19</b>。'
        '当时「溢价」用 <code>A股收盘价(t) ÷ FSRQ=t 单位净值 − 1</code>，混入了当夜尚未开盘的美股涨跌'
        '（如 11-19 博时算成 12.81%，对齐昨夜已收盘美股口径为 10.56%）。当前实时数据请看顶部「实时与限购」。'
        '</div>'
        '<h3 style="color:#991b1b">附：原溢价口径失真对照（博时 ETF 513500）</h3>'
        '<div class="tablebox"><table><thead><tr><th>A股日期 t</th><th>当日收盘价</th>'
        '<th>FSRQ=t 单位净值</th><th>原旧口径 P(t)/NAV(t)−1</th>'
        '<th>对齐昨夜净值 P(t)/NAV(t−1)−1</th><th>账面静态 P(t)/次新净值−1</th>'
        '</tr></thead><tbody>__ROWS__</tbody></table></div>')
    return (tpl.replace("__NAV_ASOF__", esc(fd.get("nav_asof")))
            .replace("__ROWS__", "".join(rows)))


# ---------------------------------------------------------------- 份额统计计算

def _non_null_series(sh_obj, code):
    dates = (sh_obj or {}).get("dates") or []
    arr = ((sh_obj or {}).get("s") or {}).get(code) or []
    pts = []
    for i in range(min(len(dates), len(arr))):
        if isinstance(arr[i], (int, float)):
            pts.append((dates[i], float(arr[i])))
    return pts


def compute_share_summary(sh_obj):
    """返回 {code: {last_d, last_v, d1, d5, d20, d60, d1y, pct5, pct20, pct1y, p20}}。"""
    out = {}
    for code, pts in ((c, _non_null_series(sh_obj, c)) for c in ["513500", "513650", "159655", "159612", "161125"]):
        if len(pts) < 2:
            continue
        last_d, last_v = pts[-1]

        def diff_w(w):
            if len(pts) > w:
                base_v = pts[-1 - w][1]
            else:
                base_v = pts[0][1]
            d = last_v - base_v
            pct = (d / base_v * 100) if base_v else None
            return d, pct

        d1, _ = diff_w(1)
        d5, p5 = diff_w(5)
        d20, p20 = diff_w(20)
        d60, _ = diff_w(60)
        # 近1年按自然日对齐基准
        try:
            cut = (datetime.strptime(last_d, "%Y-%m-%d").date() - timedelta(days=365)).isoformat()
        except Exception:
            cut = None
        base_1y = pts[0][1]
        if cut:
            for dd, vv in pts:
                if dd <= cut:
                    base_1y = vv
                else:
                    break
        d1y = last_v - base_1y
        p1y = (d1y / base_1y * 100) if base_1y else None
        out[code] = {
            "last_d": last_d, "last_v": last_v,
            "d1": d1, "d5": d5, "d20": d20, "d60": d60, "d1y": d1y,
            "pct5": p5, "pct20": p20, "pct1y": p1y,
        }
    return out


def _small_pct(v):
    if v is None:
        return ""
    if abs(v) < 0.05:
        s = "0.0%"
    elif v > 0:
        s = "+%.1f%%" % v
    else:
        s = "%.1f%%" % v
    return '<div class="lv-subline">%s</div>' % s


def _fmt_sh_plain(v):
    if v is None:
        return "—"
    if abs(v) < 1e-6:
        return "0"
    sign = "+" if v > 0 else "-"
    av = abs(v)
    if av >= 0.005:
        return "%s%.2f 亿份" % (sign, av)
    wan = av * 10000.0
    if wan >= 10:
        return "%s%.0f 万份" % (sign, wan)
    if wan >= 1:
        return "%s%.2f 万份" % (sign, wan)
    return "%s%d 份" % (sign, int(round(av * 1e8)))


# ---------------------------------------------------------------- 面板 1：实时与限购 (#p10)

def _sip_short(sip):
    s = sip or ""
    if "暂停定投" in s or "定投一栏即为「否」" in s or ("暂停" in s and "定投" in s and "开通" not in s):
        return "暂停定投"
    if "不支持" in s or "「否」" in s or "一栏即为「否」" in s:
        return "不支持"
    if "限额" in s or "计入" in s:
        return "限额内可投"
    if "可" in s or "开通" in s:
        return "可定投"
    return (s[:6] + "…") if len(s) > 6 else (s or "—")


def build_main_panel(fd):
    listed = fd.get("listed", [])
    otc = fd.get("otc", [])
    spx = fd.get("spx", {})
    fx = fd.get("fx", {})
    es = fd.get("es_futures") or {}
    nav_asof = fd.get("nav_asof")
    today_d = fd.get("today") or ""

    warns = fd.get("warnings") or []
    warn_html = ""
    if warns:
        warn_html = ('<div class="note" style="margin:0 0 12px;padding:9px 13px;font-size:12.5px">'
                     '<b>数据健康提示（部分源超时，已沿用上次快照）：</b>'
                     + "；".join(esc(w) for w in warns[:6]) + "</div>")

    # 动态概览横幅（全部从当轮数据计算，不写死某一天的具体限额数字）
    buyable = sorted([x for x in otc if (x.get("limit_num") or 0) > 0],
                     key=lambda z: (-z["limit_num"], z["code"]))
    buy_parts = []
    for x in buyable:
        lim = x["limit_num"]
        lim_s = ("%d" % lim) if float(lim).is_integer() else str(lim)
        extra = ""
        if "直销暂停" in (x.get("rule_status") or "") or "代销" in (x.get("rule_status") or ""):
            extra = "（代销）"
        buy_parts.append("%s <b>%s 元/日</b>%s" % (esc(x["short"]), lim_s, extra))
    paused_cnt = len(otc) - len(buyable)
    hol_codes = [x for x in otc if x.get("today_holiday_note")]
    resumes = sorted({x.get("holiday_resume") for x in hol_codes if x.get("holiday_resume")})
    if buy_parts:
        l1 = "<b>场外基线可买</b>：" + "、".join(buy_parts) + ("；<b>其余 %d 只暂停申购</b>。" % paused_cnt)
    else:
        l1 = "<b>场外基线可买</b>：当前无份额开放常规申购（%d 只均暂停，以今日公告为准）。" % paused_cnt
    if hol_codes:
        l1 += (" <span class='lv-subline' style='display:inline'>今日因境外节假日休市，<b>%d/%d</b> 只份额临时暂停场外申赎%s。</span>"
               % (len(hol_codes), len(otc), ("（预计 %s 恢复）" % " / ".join(resumes)) if resumes else ""))
    else:
        l1 += " <span class='lv-subline' style='display:inline'>今日未检出新增境外休市临时暂停（最新净值 FSRQ=%s）。</span>" % esc(nav_asof)

    halt_desc = []
    warn_names = []
    for x in listed:
        if x.get("today_halts"):
            hs = x["today_halts"][0]
            st, en = hs.get("start"), hs.get("end")
            if st and en:
                halt_desc.append("%s（%s–%s）" % (x["short"], st, en))
            elif st:
                halt_desc.append("%s（%s 起停牌，复牌时间见公告）" % (x["short"], st))
            else:
                halt_desc.append("%s（时段以公告原文为准）" % x["short"])
        if any(a.get("date") == today_d for a in (x.get("risk_ann") or [])) and not x.get("today_halts"):
            warn_names.append(x["short"])
    pvals = [x["prem_rt"] for x in listed if x.get("prem_rt") is not None]
    l2_parts = []
    if pvals:
        l2_parts.append("场内 5 只修正实时溢价 <b>%.2f%%–%.2f%%</b>" % (min(pvals), max(pvals)))
    if halt_desc:
        l2_parts.append("今日停复牌公告提示：" + "、".join(halt_desc))
    if warn_names:
        l2_parts.append("今日发溢价风险提示：" + "、".join(warn_names))
    l2 = "；".join(l2_parts) + "。" if l2_parts else "场内二级市场照常交易（非交易时段为最近收盘价）。"

    # 场内份额汇总（用于首屏场内表的「场内份额 / 日增」列）
    sh_sum = compute_share_summary(fd.get("shares"))

    lrows = []
    for x in listed:
        halts = x.get("today_halts") or []
        if halts:
            hs = halts[0]
            st, en = hs.get("start"), hs.get("end")
            tag = ""
            if st and en:
                tag = "<div class='lv-subline' style='color:#c0392b'>今日停牌时段 %s–%s</div>" % (esc(st), esc(en))
            elif st:
                tag = "<div class='lv-subline' style='color:#c0392b'>今日 %s 起停牌</div>" % esc(st)
            dyn_html = '<a href="%s" target="_blank" rel="noopener">停复牌公告 ↗</a>%s' % (esc(hs["url"]), tag)
        else:
            rlinks = [a for a in (x.get("risk_ann") or []) if a.get("date") == today_d and a.get("kind") == "warn"]
            if rlinks:
                dyn_html = '<a href="%s" target="_blank" rel="noopener">溢价风险提示 ↗</a>' % esc(rlinks[0]["url"])
            else:
                dyn_html = '<span class="dim" style="font-size:11.5px">今日无新停复牌提示</span>'

        sgzt = x.get("sgzt") or ""
        if x.get("kind") == "LOF":
            sub_state = ("<span class='chip lv-pause'>场外暂停申购</span> <span class='lv-subline' style='display:inline'>场内可买卖</span>")
        elif sgzt == "暂停申购":
            sub_state = "<span class='chip lv-pause'>一级暂停申购</span>"
        elif "限制" in sgzt:
            sub_state = '<span class="chip lv-limit">一级限大额</span>'
        else:
            sub_state = "<span class='chip lv-ok'>一级可申购</span>"

        mg, cu = x.get("mgmt_fee"), x.get("cust_fee")
        fee_tot = x.get("fee_now_total") if x.get("fee_now_total") is not None else (round(mg + cu, 2) if (mg is not None and cu is not None) else None)
        fee_s = ("%.2f%%" % fee_tot) if fee_tot is not None else "—"
        fee_title = "\n".join(t for t in [
            "合同年费：管理费 %.2f%% + 托管费 %.2f%%（场内份额不收销售服务费）" % (mg, cu) if (mg is not None and cu is not None) else "",
            ("【2027-01-01 费率核对】" + x["fee_note"]) if x.get("fee_note") else "",
            ("【一级申赎费用】" + x["sub_fee_text"]) if x.get("sub_fee_text") else "",
            ("【赎回/卖出费用】" + x["red_fee_text"]) if x.get("red_fee_text") else "",
            ("费率依据（%s）：%s" % (x.get("fee_ann_label") or "文件", x.get("fee_eff_date") or "2027-01-01")) if x.get("fee_ann_url") else "",
        ] if t)
        l_fee_extra = ""
        if x.get("kind") == "LOF" and x.get("fee_ann_url"):
            l_fee_extra += ('<div class="lv-subline"><a href="%s" target="_blank" rel="noopener" '
                            'title="%s">场内申赎费率新规 ↗</a></div>') % (esc(x["fee_ann_url"]), esc(fee_title))
        lfn = x.get("fee_new_notices") or []
        if lfn:
            l_fee_extra += (' <a href="%s" target="_blank" rel="noopener" style="color:#c0392b;font-size:11.5px" '
                            'title="%s">费率提醒</a>') % (esc(lfn[0]["url"]), esc("\n".join(n["title"] for n in lfn)))

        qc = x.get("quote_chg_pct")
        qc_s = ("%.2f%%" % qc if qc < 0 else "+%.2f%%" % qc) if qc is not None else "—"
        qc_cls = "lv-up" if (qc or 0) >= 0 else "lv-down"
        price_s = ("%.3f" % x["price"]) if x.get("price") is not None else "—"

        sh = sh_sum.get(x["code"])
        if sh:
            sh_cell = ('<a href="#pshare" data-goto="pshare" class="share-link" title="点击查看场内新增份额详情">'
                       '%.2f 亿</a><div class="lv-subline">日增 ' + fmt_sh_delta(sh["d1"]) + "</div>") % sh["last_v"]
        else:
            sh_cell = "—"

        lrows.append(
            "<tr>"
            '<td class="name"><b>%s</b><span class="lv-code-inline">%s</span></td>'
            '<td data-v="%s"><b>%s</b> <span class="%s" style="font-size:11.5px">%s</span><div class="lv-subline">%s</div></td>'
            '<td data-v="%s"><b>%s</b><div class="lv-subline">账面静态 %s</div></td>'
            '<td data-v="%s">%s<div class="lv-subline">昨收对齐（%s）</div></td>'
            '<td data-v="%s">%s<div class="lv-subline">FSRQ %s</div></td>'
            '<td data-v="%s">%s</td>'
            '<td data-v="%s" title="%s">%s<div class="lv-subline">%s</div></td>'
            '<td style="text-align:left">%s %s%s</td>'
            "</tr>" % (
                esc(x["short"]), esc(x["code"]),
                x.get("price") or 0, price_s, qc_cls, qc_s, esc(x.get("market_phase") or ""),
                x.get("prem_rt") or 0, fmt_pct(x.get("prem_rt")),
                ("%.2f%%" % x["prem_naive"]) if x.get("prem_naive") is not None else "—",
                x.get("prem_last_close_aligned") or 0, fmt_pct(x.get("prem_last_close_aligned")),
                esc(x.get("last_close_date") or ""),
                x.get("nav") or 0, ("%.4f" % x["nav"]) if x.get("nav") is not None else "—", esc(md_short(x.get("nav_date"))),
                (sh or {}).get("last_v") or 0, sh_cell,
                fee_tot or 0, esc(fee_title), fee_s, ("管 %.2f 托 %.2f" % (mg, cu)) if (mg is not None and cu is not None) else "",
                sub_state, dyn_html, l_fee_extra))

    # 场外精简表（7 列；费率与赎回列带详细悬停，另配下方 6 列折叠明细表供触屏/展开查看）
    otc_sorted = sorted(otc, key=lambda z: (0 if (z.get("limit_num") or 0) > 0 else 1,
                                            -(z.get("limit_num") or 0), z.get("family") or "", z.get("share") or ""))
    orows, fd_rows = [], []
    for x in otc_sorted:
        mg, cu = x.get("mgmt_fee"), x.get("cust_fee")
        s_std = x.get("service_fee_std") if x.get("service_fee_std") is not None else (x.get("service_fee") or 0.0)
        s_now = x.get("service_fee_now") if x.get("service_fee_now") is not None else s_std
        promo = abs(s_now - s_std) > 1e-9
        tot_now = x.get("fee_now_total")
        if tot_now is None and mg is not None and cu is not None:
            tot_now = round(mg + cu + s_now, 4)
        std_tot = x.get("fee_std_total")
        if std_tot is None and mg is not None and cu is not None:
            std_tot = round(mg + cu + s_std, 4)
        mg_txt = ("%.2f" % mg) if mg is not None else "—"
        cu_txt = ("%.2f" % cu) if cu is not None else "—"
        fee_lines = [
            "当前执行管托销：管 %s%% + 托 %s%% + 销 %.2f%%%s = %s%%" % (
                mg_txt, cu_txt, s_now, "（优惠后）" if promo else "", ("%.2f" % tot_now) if tot_now is not None else "—"),
        ]
        if promo:
            fee_lines.append("合同名义管托销合计 %.2f%%（合同销售服务费档 %.2f%%）；主表带 * 为优惠执行价" % (std_tot or 0, s_std))
        fee_lines += [
            "【费率变动】" + (x.get("fee_note") or "合同名义年费；联接基金投自家目标 ETF 部分豁免本层管托费"),
            "【申购费】" + (x.get("sub_fee_text") or "—"),
            "【个人赎回费】" + (x.get("red_fee_text") or "—"),
            "【返还与豁免】" + (x.get("rebate_text") or "—"),
            "费率文件（自 %s 起生效，核对日 %s）：点「费率 ↗」查看" % (x.get("fee_eff_date") or "2027-01-01", x.get("fee_checked_date") or "2027-01-02"),
        ]
        fee_title = "\n".join(fee_lines)
        sub_fee_s = ("%.2f%%" % tot_now) if tot_now is not None else "—"

        rule_title = "%s｜%s（自 %s 起，以基金公司最新公告为准）" % (
            x.get("rule_status") or "", x.get("rule_detail") or "", x.get("eff_date") or "")
        hol_buy_tag = ""
        if x.get("today_holiday_note") and "暂停申购" in x.get("today_holiday_note"):
            hol_buy_tag = ' <span class="chip lv-limit">今日休市暂停</span>'
        if (x.get("limit_num") or 0) > 0:
            lim = x["limit_num"]
            lim_s = ("%d" % lim) if float(lim).is_integer() else str(lim)
            sub_chip = '<span class="chip lv-limit" title="%s">限 %s 元/日</span>' % (esc(rule_title), lim_s)
        else:
            sub_chip = '<span class="chip lv-pause" title="%s">暂停申购</span>' % esc(rule_title)
        status_key = "limit" if (x.get("limit_num") or 0) > 0 else "pause"

        sip_s = _sip_short(x.get("sip_rule"))
        sip_title = esc(x.get("sip_rule") or "—")
        rd_title_base = "个人赎回费率（2027-01-01 起规则）：" + (x.get("red_fee_text") or "—")
        if x.get("today_holiday_note"):
            if "暂停赎回" in x.get("today_holiday_note"):
                rd_cell = '<span class="chip lv-limit" title="%s">休市暂停赎回</span>' % esc(rd_title_base + "\n" + x["today_holiday_note"])
            else:
                rd_cell = '<span title="%s">可赎回</span>' % esc(rd_title_base + "\n" + x["today_holiday_note"])
        else:
            rd_cell = '<span title="%s">%s</span>' % (esc(rd_title_base + "\n今日接口状态：" + (x.get("shzt") or "开放赎回")),
                     "可赎回" if "开放" in (x.get("shzt") or "开放赎回") else esc(x.get("shzt")))

        newn = x.get("new_rule_notices") or []
        new_html = (' <a href="%s" target="_blank" rel="noopener" style="color:#c0392b;font-size:11.5px" title="%s">新规提醒</a>'
                    % (esc(newn[0]["url"]), esc("\n".join(n["title"] for n in newn)))) if newn else ""
        fee_url = x.get("fee_ann_url") or x["ann_url"]
        fee_link_title = "费率依据（%s，自 %s 起生效）：%s" % (
            x.get("fee_ann_label") or "文件", x.get("fee_eff_date") or "2027-01-01", x.get("fee_note") or "")
        search_txt = (x["short"] + " " + x["code"] + " " + (x.get("full_hint") or "") + " " + (x.get("family") or "")).lower()
        orows.append(
            '<tr data-share="%s" data-status="%s" data-family="%s" data-text="%s">' % (
                esc(x["share"]), status_key, esc(x["family"]), esc(search_txt))
            + '<td class="name"><b>%s</b><span class="lv-code-inline">%s</span></td>' % (esc(x["short"]), esc(x["code"]))
            + '<td data-v="%.4f">%s<div class="lv-subline">%s</div></td>' % (
                x.get("nav") or 0, ("%.4f" % x["nav"]) if x.get("nav") is not None else "—", esc(md_short(x.get("nav_date"))))
            + '<td data-v="%.2f" title="%s">%s<div class="lv-subline">销 %.2f%%%s</div></td>' % (
                tot_now or 0, esc(fee_title), sub_fee_s, s_now, "*" if promo else "")
            + '<td data-v="%d">%s%s</td>' % (x.get("limit_num") or 0, sub_chip, hol_buy_tag)
            + '<td title="%s" style="color:%s">%s</td>' % (sip_title, "#6b7280" if sip_s in ("暂停定投", "不支持") else "#1a1d21", esc(sip_s))
            + "<td>%s</td>" % rd_cell
            + '<td style="text-align:left"><a href="%s" target="_blank" rel="noopener" title="%s">公告 ↗</a> <a href="%s" target="_blank" rel="noopener" title="%s">费率 ↗</a>%s</td>' % (
                esc(x["ann_url"]), esc("申购/限购依据：" + x.get("ann_title", "")), esc(fee_url), esc(fee_link_title), new_html)
            + "</tr>")

        svc_cell = esc(x.get("fee_change_short") or ("%.2f%%" % s_std))
        fd_rows.append(
            "<tr>"
            '<td class="name" style="text-align:left;white-space:nowrap"><b>%s</b> <span class="lv-code-inline">%s</span></td>'
            '<td data-v="%.2f" style="text-align:left;white-space:nowrap"><b>%.2f%%</b><div class="lv-subline">%s + %s</div></td>'
            '<td data-v="%.2f" style="text-align:left;white-space:nowrap">%s</td>'
            '<td style="text-align:left">%s</td>'
            '<td style="text-align:left">%s</td>'
            '<td style="text-align:left">%s<div style="margin-top:4px"><a href="%s" target="_blank" rel="noopener">费率依据：%s ↗</a></div></td>'
            "</tr>" % (
                esc(x["short"]), esc(x["code"]),
                (mg or 0) + (cu or 0), (mg or 0) + (cu or 0), mg_txt, cu_txt,
                s_now, svc_cell,
                esc(x.get("sub_fee_text") or "—"),
                esc(x.get("red_fee_text") or "—"),
                esc(x.get("rebate_text") or "—"), esc(fee_url), esc(x.get("fee_ann_label") or "文件")))
    fee_detail_html = "".join(fd_rows)

    # 公告折叠表（最近 16 条）
    ann_rows_all = []
    for x in listed:
        for a in (x.get("risk_ann") or []):
            ann_rows_all.append((a["date"], a["id"], x["short"], a["kind"], a["title"], a["url"]))
    ann_rows_all.sort(key=lambda z: (z[0], z[1]), reverse=True)
    seen_ann, top_anns = set(), []
    for row in ann_rows_all:
        if row[1] in seen_ann:
            continue
        seen_ann.add(row[1])
        top_anns.append(row)
        if len(top_anns) >= 16:
            break
    ann_html = "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td>'
        '<td style="text-align:left;white-space:normal"><a href="%s" target="_blank" rel="noopener">%s ↗</a></td></tr>' % (
            esc(d), esc(short), '<span class="chip lv-warn">停复牌</span>' if kind == "halt" else '<span class="chip lv-limit">风险提示</span>',
            esc(url), esc(title)) for d, _, short, kind, title, url in top_anns)

    cc = fd.get("cross_check") or {}
    es_price = ("%.2f" % es.get("price")) if es.get("price") else "—"
    es_chg = ("+%.2f%%" % es.get("chg_pct")) if es.get("chg_pct") is not None else "—"
    es_state = "报价 20 分钟内、期货活跃" if es.get("active") else "报价静止（美股/期货休市或非交易时段）"
    fx_now = ("%.4f" % fx.get("price")) if fx.get("price") else "—"
    fx_time = esc(fx.get("time") or "—")

    tpl = r"""
__WARN_HTML__
<div class="lv-banner">
  <div>__BUY_LINE__</div>
  <div style="margin-top:2px">__L2_LINE__</div>
</div>

<h3 class="lv-sec-title" style="margin-top:8px">场内行情与溢价<span class="code-tag">5 只：4 ETF + 1 LOF · 二级市场按场内价实时成交</span></h3>
<div class="tablebox"><table class="lv-table" id="lv-t-listed">
<thead><tr>
  <th>产品</th><th>最新价 / 涨跌</th>
  <th title="现价 ÷ 估算净值 − 1；估算净值对齐最近已收盘美股 SPX 与汇率">实时修正溢价</th>
  <th title="最近收盘价 ÷ 严格早于昨收的最近 FSRQ 净值 − 1（与溢价历史曲线同口径）">昨收对齐溢价</th>
  <th>最新净值</th>
  <th title="交易所清算后场内份额与最近一日净增；点击查看份额与新增详情">场内份额 / 日增</th>
  <th title="管理费+托管费合同年费率（2027-01-01 未调整）；一级市场申赎佣金或 LOF 申赎费新规悬停查看">管+托年费</th><th style="text-align:left">一级申赎与今日官方动态</th>
</tr></thead><tbody>__LISTED_ROWS__</tbody></table></div>
<p class="lv-sub">点击「场内份额」数字可跳转「场内新增份额」详情；点任意表头可排序（再点一次切换升降序）。场外节假日临时休市时，场内二级市场在非停牌时段仍可正常买卖。</p>
<details class="fold"><summary>溢价口径说明与宏观参考值（实时修正公式 / 账面静态 / 昨收对齐的区别）</summary>
  <ul style="font-size:12.5px;margin:6px 0">
    <li><b>实时修正溢价</b>（推荐看当前贵贱）：现价 ÷ 估算净值 − 1，其中 估算净值 = 最新 FSRQ 净值 ×（最近已收盘美股 SPX ÷ 净值日 SPX）×（最新 USDCNY ÷ 净值日汇率）。SPX 最近收盘 <b>__SPX_LAST__</b>（__SPX_LAST_DATE__，较净值日收盘 __SPX_CHG__%）。</li>
    <li><b>账面静态溢价</b>：现价 ÷ 最新已披露 FSRQ 净值 − 1（未扣昨夜已发生但尚未披露进 FSRQ 的美股涨跌，仅列于副行供对照）。</li>
    <li><b>昨收对齐溢价</b>：昨收价 ÷ 严格早于昨收的最近 FSRQ 净值 − 1，与「溢价走势」页签的历史收盘曲线完全同口径。</li>
    <li><b>期货与汇率参考</b>：ES 期货最新 <b>__ES_PRICE__</b>（较昨结 __ES_CHG__%，__ES_STATE__）；USDCNY <b>__FX_NOW__</b>（__FX_TIME__）。</li>
    <li><b>2027-01-01 场内费率变化（管托未变，变的是一级申赎佣金 / LOF 申赎费）</b>：4 只 ETF 管理+托管年费仍为 0.75%–0.80%；一级市场申购赎回代办券商佣金上限调整为 <b>不超过 0.3%</b>（博时 513500、华夏 159655、国泰 159612）或 <b>不超过 0.2%</b>（南方 513650，具体以代办券商执行为准），二级市场买卖只付券商交易佣金。<b>易方达 LOF 161125</b> 自 2027-01-01 起<b>场内申购费率不再为 0、调整为与场外一致</b>（A 类人民币 500 万以下 0.30%），且场内 A 类人民币赎回费率与场外一致（个人满 7 天 0%）；二级市场买入 LOF 份额的赎回费新旧衔接切换日见易方达费率公告。</li>
  </ul>
</details>

<h3 class="lv-sec-title">场外基金与限购<span class="code-tag">14 只人民币份额 · 按基金净值申赎、自身无二级市场溢价</span></h3>
<div class="lv-toolbar" id="lv-otc-filter">
  <input type="text" id="lv-q" placeholder="搜索代码 / 简称 / 公司（如 摩根）" style="min-width:200px">
  <select id="lv-f-status"><option value="">全部申购状态</option><option value="limit">可申购（含限额）</option><option value="pause">暂停申购</option></select>
  <select id="lv-f-share"><option value="">全部类别</option><option>A</option><option>C</option><option>D</option><option>E</option></select>
  <button class="lv-btn" id="lv-reset-filter">重置</button>
  <span class="lv-note-inline" id="lv-filter-count"></span>
  <span class="lv-note-inline">｜展开下方「费率调整逐只对照」看全部费率，或悬停「费率 / 限额 / 赎回」</span>
</div>
<div class="tablebox"><table class="lv-table" id="lv-t-otc">
<thead><tr>
  <th>份额 / 代码</th><th>单位净值</th>
  <th title="主数字＝管理+托管+当前执行销售服务费；副行＝当前执行销售服务费率（带 * 为优惠执行价）。2027-01-01 起直销及持有满一年份额的销售服务费有返还规则，悬停看全文">管托销年费</th>
  <th style="text-align:center">常规申购 / 限额</th><th>定投</th><th>赎回（今日）</th><th style="text-align:left">官方依据</th>
</tr></thead><tbody id="lv-otc-body">__OTC_ROWS__</tbody></table></div>
<p class="lv-sub">排序：可申购（含限额）在前，其余按基金公司归组。「常规申购」是公告基线规则，叠加今日境外休市后部分份额当日暂停申赎，已在列中标注。「公告 ↗」为申购状态依据，「费率 ↗」为 2027 费率文件依据。</p>

<details class="fold"><summary>2027-01-01 费率调整逐只对照（7 只份额销服费降至 0.20%，个人满 7 天赎回免费；点击展开）</summary>
  <div class="lv-sub" style="margin:4px 0 8px">
    依据各公司 2026-12-26~31 发布的修订公告及 <b>2027-01-01 生效</b>的基金合同、招募说明书（更新）、产品资料概要逐份核读（核对日 __FEE_CHECKED_DATE__）。
    <b>管理费与托管费合同费率本轮全部未变</b>；主要变化是：① 7 只份额合同销售服务费降到 0.20%（6 只 C 类 + 天弘 D，博时 E 保持合同 0.10%、优惠价 0.01% 延续）；
    ② 直销渠道免申购费，A 类其他代销申购费进入指数型 0.3% 上限档（各家分档见表）；③ <b>个人投资者持有满 7 天赎回费率普遍降为 0%</b>（原 A 类 7 日–2 年 0.50%、天弘 A 7–180 天 0.50%、天弘 D 7–30 天 1.00% 等均下调）。
  </div>
  <div class="tablebox"><table class="lv-table wrap-cells" style="min-width:1100px" title="单元格内 0.60 + 0.20 等数字依次为「管理费 + 托管费」">
  <thead><tr>
    <th style="text-align:left">份额 / 代码</th><th style="text-align:left" title="加粗为管托合计，下方小字为「管理费 + 托管费」">管+托</th><th style="text-align:left">销售服务费变化</th>
    <th style="text-align:left;min-width:180px">申购费（现行）</th><th style="text-align:left;min-width:230px">赎回费（个人为主，含存量衔接）</th>
    <th style="text-align:left;min-width:250px">返还与豁免要点 / 依据</th>
  </tr></thead><tbody>__FEE_DETAIL_ROWS__</tbody></table></div>
  <p class="lv-sub" style="margin-top:6px">
    <b>口径提醒</b>：① 净值中销售服务费仍按合同档（或优惠档）每日计提，符合返还条件的部分采用「<b>先收后返</b>」——在赎回或合同终止时随赎回款/清算款返还，返还金额、持有天数与份额明细<b>以登记机构确认数据为准</b>。
    ② 自 2027-01-01 起赎回费<b>全额计入基金财产</b>；2026-12-31 前买入的存量份额赎回按<b>新旧费率孰低</b>执行（因此持有满 7 天的存量个人份额同样受益；机构新申购份额按新费率表执行）。
    ③ 产品资料概要中的「基金运作综合费率（年化）」（如 ETF 的 0.76%–0.78%）还包含审计费、信息披露费等按年金额摊算的固定费用，<b>不是管托费率上调</b>，也不在本表管托销口径内。
  </p>
</details>

<details class="fold"><summary>场外口径补充说明（费率、联接净值传导、申购状态字段区别）</summary>
  <ul style="font-size:12.5px;margin:6px 0">
    <li><b>费率列口径</b>：主数字为「管理 + 托管 + 当前执行销售服务费」；副行「销 X%」为当前执行销售服务费率，带 <code>*</code>（如博时 E 的 0.01%）表示当前为<b>优惠执行价</b>、悬停可见合同档（博时 E 合同档 0.10%）。本轮费率以 <b>2027-01-01 生效的合同/招募书/概要 PDF</b> 核定值为准——天天基金 F10 截至核对日对个别份额存在滞后（如摩根 C 仍显 0.30%、天弘 D 仍显 0.25%）或展示优惠价（博时 E 0.01%），脚本已用 PDF 核定值覆盖并在 <code>fee_f10_diffs</code> 留痕。联接基金投资自家目标 ETF 的部分<b>豁免本层管托费</b>；历史中报穿透综合费率见「历史研究存档」（固定 2026-06-30 存档口径，不回改）。</li>
    <li><b>联接净值与场内溢价的关系</b>：日净值回归显示联接净值与目标 ETF <b>净值</b>相关性约 1.000、与场内价格相关性仅 0.05–0.13，即联接按目标 ETF 净值传导，<b>不直接承担场内二级溢价</b>。</li>
    <li><b>接口状态与节假日暂停</b>：<code>SGZT/SHZT</code> 是常规合同状态（<code>SHZT=开放赎回</code> 不代表节假日不休市），节假日临时暂停申赎以基金公司公告 PDF 为准，本页已叠加公告核对。</li>
    <li>场外份额规模（季报口径）与近 1 月/1 年收益未挤进本表以保持清爽；LOF 场外份额（161125 / 012860）与同代码场内交易份额（161125）分开统计。</li>
  </ul>
</details>

<details class="fold"><summary>近期官方溢价风险提示与停复牌公告（最近 __ANN_N__ 条，点击展开）</summary>
  <div class="tablebox" style="border:none"><table class="lv-table">
  <thead><tr><th>日期</th><th>基金</th><th>类型</th><th style="text-align:left">公告标题（PDF 原文）</th></tr></thead>
  <tbody>__ANN_ROWS__</tbody></table></div>
</details>

<details class="fold"><summary>数据来源、时点对齐与收录范围</summary>
  <div class="tablebox" style="border:none"><table class="lv-table wrap-cells">
  <thead><tr><th style="text-align:left">数据项</th><th style="text-align:left">来源</th><th style="text-align:left">口径说明</th></tr></thead>
  <tbody>
  <tr><td style="text-align:left">单位净值、申赎状态</td><td style="text-align:left">基金公司净值披露（<code>lsjz</code> / <code>pingzhongdata</code>）+ 公告 PDF</td><td style="text-align:left"><code>FSRQ=d</code> 对应美东 d 日收盘（北京 d+1 日凌晨结束），披露存在 T+1 以上时滞属正常。</td></tr>
  <tr><td style="text-align:left">场内价格、成交额、停复牌</td><td style="text-align:left">腾讯行情 <code>qt.gtimg.cn</code>（取交易所行情时间戳）+ 不复权日 K + 公告 PDF</td><td style="text-align:left">盘中实时价带时间戳；历史曲线只用已完成交易日收盘价，不混入盘中价。</td></tr>
  <tr><td style="text-align:left">标普500 点位与汇率</td><td style="text-align:left">SPX 日线（东财 <code>100.SPX</code>，与腾讯 <code>usINX</code> 交叉核对），USDCNY 在岸即期（腾讯）</td><td style="text-align:left">在岸即期汇率与基金估值汇率可能有极小差异。</td></tr>
  <tr><td style="text-align:left">场内份额与新增</td><td style="text-align:left">深交所官方基金规模接口（<code>scsj_fund_jjgm</code>）；沪市用东财日度份额 + 上交所官方 <code>TOT_VOL</code> 逐日核对覆盖</td><td style="text-align:left">均为<b>交易所每日清算后份额</b>。深市直接取官方；沪市最新日期严格截断至上交所已披露清算日并覆盖核对，避免混入盘中未清算数据。</td></tr>
  <tr><td style="text-align:left">费率与规则</td><td style="text-align:left">基金公司合同/招募说明书（更新）/产品资料概要/费率调整公告 PDF 逐份核读（2027-01-01 生效）+ 天天基金 F10（规模/辅助核对）</td><td style="text-align:left">2027-01-01 批次费率已用官方 PDF 覆盖 F10 滞后值（核对日 __FEE_CHECKED_DATE__）；脚本每轮自动检索更晚的限购/恢复与<b>费率调整</b>公告，若有新规则出现会在行内给出红字「新规提醒 / 费率提醒」链接，提示人工复核基线。</td></tr>
  <tr><td style="text-align:left">第三方抽样比对</td><td style="text-align:left">ibyteai 溢价序列（仅作交叉核对）</td><td style="text-align:left">自算「收盘价 ÷ 严格早于当日的最近 FSRQ 净值」与参考站 513500 近 1 年序列核对：<b>__CC_MATCH__/__CC_TOTAL__ 天一致，最大差 __CC_DIFF__ pp</b>。</td></tr>
  <tr><td style="text-align:left">收录与排除</td><td style="text-align:left">仅收录<b>市值加权纯标普500</b>且普通个人投资者可买的人民币份额：场内 4 ETF + 易方达 LOF（161125），场外 14 只份额（A/C/D/E 类）。<b>不纳入仅限基金投顾渠道申购的 T 类份额</b>（如博时联接 T 031837、天弘FOF T 031530，普通个人账户无法直接申购），同时排除美元份额（币种不同）与标普等权重/标普100/油气/消费/生物科技/信息科技等非纯市值加权指数产品。</td></tr>
  </tbody></table></div>
</details>
"""
    return (tpl
            .replace("__WARN_HTML__", warn_html)
            .replace("__BUY_LINE__", l1)
            .replace("__L2_LINE__", l2)
            .replace("__LISTED_ROWS__", "".join(lrows))
            .replace("__OTC_ROWS__", "".join(orows))
            .replace("__FEE_DETAIL_ROWS__", fee_detail_html)
            .replace("__FEE_CHECKED_DATE__", esc(fd.get("fee_checked_date") or "2027-01-02"))
            .replace("__ANN_N__", str(len(top_anns)))
            .replace("__ANN_ROWS__", ann_html)
            .replace("__SPX_LAST__", ("%.2f" % spx.get("last_close")) if spx.get("last_close") else "—")
            .replace("__SPX_LAST_DATE__", esc(spx.get("last_date") or "—"))
            .replace("__SPX_CHG__", ("%+.3f" % (spx.get("spx_chg_since_nav_pct") or 0)))
            .replace("__ES_PRICE__", es_price).replace("__ES_CHG__", es_chg).replace("__ES_STATE__", esc(es_state))
            .replace("__FX_NOW__", fx_now).replace("__FX_TIME__", fx_time)
            .replace("__CC_MATCH__", str(cc.get("matched") or 0))
            .replace("__CC_TOTAL__", str(cc.get("total") or 0))
            .replace("__CC_DIFF__", str(cc.get("max_abs_diff_pp") if cc.get("max_abs_diff_pp") is not None else "—")))


# ---------------------------------------------------------------- 面板 2：场内新增份额 (#pshare)

def build_share_panel(fd):
    listed = fd.get("listed", [])
    sh = fd.get("shares") or {}
    sh_dates = sh.get("dates") or []
    summ = compute_share_summary(sh)
    asof = sh.get("asof") or (sh_dates[-1] if sh_dates else "—")
    sse_latest = sh.get("sse_latest")

    if not summ:
        return '<div class="note">暂未获取到场内份额历史数据，请先运行 <code>python scripts/official_data.py</code>。</div>'

    # 动态一句话概括（按近 20 日净增自动归类）
    growing = []
    flat = []
    shrinking = []
    for x in listed:
        s = summ.get(x["code"])
        if not s:
            continue
        if s["d20"] > 0.005:
            growing.append("%s <b>%s</b>%s" % (
                esc(x["short"]), esc(_fmt_sh_plain(s["d20"])),
                ("（+%.1f%%）" % s["pct20"]) if s["pct20"] is not None else ""))
        elif s["d20"] < -0.005:
            shrinking.append(esc(x["short"]))
        else:
            flat.append(esc(x["short"]))
    insight_parts = []
    if growing:
        insight_parts.append("近 20 个交易日份额净增：" + "、".join(growing))
    if flat:
        insight_parts.append("份额基本零增长：" + "、".join(flat))
    if shrinking:
        insight_parts.append("份额净减：" + "、".join(shrinking))
    insight = "；".join(insight_parts) + "。" if insight_parts else ""

    rows = []
    for x in listed:
        c = x["code"]
        s = summ.get(c)
        if not s:
            continue
        rows.append(
            "<tr>"
            '<td class="name"><span class="dot" style="background:%s;display:inline-block;margin-right:5px"></span><b>%s</b>'
            '<span class="lv-code-inline">%s</span></td>' % (esc(x["color"]), esc(x["short"]), esc(x["code"])) +
            '<td data-v="%.6f"><b>%.2f 亿</b><div class="lv-subline">%s</div></td>' % (s["last_v"], s["last_v"], esc(md_short(s["last_d"]))) +
            '<td data-v="%.6f">%s</td>' % (s["d1"], fmt_sh_delta(s["d1"])) +
            '<td data-v="%.6f">%s%s</td>' % (s["d5"], fmt_sh_delta(s["d5"]), _small_pct(s["pct5"])) +
            '<td data-v="%.6f">%s%s</td>' % (s["d20"], fmt_sh_delta(s["d20"]), _small_pct(s["pct20"])) +
            '<td data-v="%.6f">%s</td>' % (s["d60"], fmt_sh_delta(s["d60"])) +
            '<td data-v="%.6f">%s%s</td>' % (s["d1y"], fmt_sh_delta(s["d1y"]), _small_pct(s["pct1y"])) +
            '<td data-v="%.2f">%s</td>' % (x.get("prem_rt") or 0, fmt_pct(x.get("prem_rt"))) +
            "</tr>")

    options_html = "".join('<option value="%s">%s（%s）</option>' % (x["code"], esc(x["short"]), esc(x["code"])) for x in listed)
    sse_note = ("上交所官方最新清算日为 <b>%s</b>，沪市份额已核对至该日；" % esc(sse_latest)) if sse_latest else ""
    tpl = r"""
<p class="lv-sub" style="margin:0 0 10px">口径：<b>交易所每日清算后场内份额</b>（T 日申赎份额于晚间清算后披露，故最新份额日期 __ASOF__ 通常比当日行情早一个交易日）。
深市 3 只全部取自深交所官方基金规模接口；沪市 2 只用上交所官方 <code>TOT_VOL</code> 逐日核对最近交易日，历史来自东财日度份额序列。
易方达 LOF（161125）仅统计<b>场内上市份额</b>，不含场外份额。__SSE_NOTE__若交易所个别交易日未发布规模，缺失日不填 0、差额顺延至下一披露日一并计入。</p>

<div class="lv-banner"><b>份额净增怎么看：</b>场内份额增加 = 一级市场新份额被申购创设（或转托管净流入），是 QDII 额度与套利资金进场的直接证据；份额持续净增通常有助于消化场内溢价，份额锁死（零增长）则溢价缺乏新增供给压制。颜色仅表示份额增减方向（红增绿减），不代表净值涨跌。</div>

<h3 class="lv-sec-title" style="margin-top:12px">场内份额存量与区间新增<span class="code-tag">单位：亿份；新增 = 期末份额 − 期初基准份额</span></h3>
<div class="tablebox"><table class="lv-table" id="sh-summary-table" data-nosort="0">
<thead><tr>
  <th>产品</th><th>最新场内份额</th>
  <th title="最近两个清算日份额差">近1日新增</th>
  <th title="最近 5 个交易日累计新增份额（含幅度）">近5日新增</th>
  <th title="最近 20 个交易日累计新增份额（含幅度）">近20日新增</th>
  <th title="最近 60 个交易日累计新增份额">近60日新增</th>
  <th title="近一年（自然日对齐）累计新增份额（含幅度）">近1年新增</th>
  <th title="当前实时修正溢价，供对照">当前修正溢价</th>
</tr></thead><tbody>__SHARE_SUM_ROWS__</tbody></table></div>
<p class="lv-sub">__INSIGHT__（上方汇总为固定窗口口径，不受下方图表时间范围切换影响。）</p>

<h3 class="lv-sec-title">新增份额与份额走势</h3>
<div class="lv-toolbar">
  <div class="lv-pills" id="sh-view-pills">
    <button data-v="day" class="on">每日新增（柱状）</button>
    <button data-v="cum">区间累计新增（多线对比）</button>
  </div>
  <div class="lv-pills" id="sh-range-pills">
    <button data-r="3m">近3月</button><button data-r="6m">近6月</button>
    <button data-r="1y" class="on">近1年</button><button data-r="3y">近3年</button>
  </div>
  <span class="lv-note-inline" id="sh-mode-hint"></span>
</div>
<div class="lv-series-bar" id="sh-series-bar"></div>
<div class="chart-wrap" id="sh-chart-wrap">
  <div id="sh-chart"></div>
  <div class="lv-tooltip" id="sh-tooltip"></div>
</div>
<div id="sh-daybar"></div>

<div class="tablebox" style="margin-top:10px"><table class="lv-table" id="sh-stat-table">
<thead><tr><th style="text-align:left">所选区间统计</th><th>期末份额(亿份)</th><th>区间净增(亿份)</th><th>区间增幅</th><th>份额净增天数占比</th></tr></thead>
<tbody id="sh-stat-body"></tbody></table></div>

<details class="fold" id="sh-detail-details">
  <summary>每日份额与新增明细（含当日对齐溢价对照，点击展开）</summary>
  <div class="lv-toolbar">
    <label>产品 <select class="sh-select" id="sh-detail-code">__DETAIL_OPTIONS__</select></label>
    <span class="lv-note-inline" id="sh-detail-info"></span>
  </div>
  <div class="tablebox"><table class="lv-table">
    <thead><tr><th>清算日期</th><th>场内份额(亿份)</th><th>当日新增(亿份)</th><th>当日份额变化</th><th>当日收盘对齐溢价</th></tr></thead>
    <tbody id="sh-detail-body"></tbody></table></div>
  <div style="margin-top:8px"><button class="lv-btn" id="sh-more-btn">加载更多（+50 条）</button></div>
</details>
"""
    return (tpl
            .replace("__ASOF__", esc(asof))
            .replace("__SSE_NOTE__", sse_note)
            .replace("__SHARE_SUM_ROWS__", "".join(rows))
            .replace("__INSIGHT__", insight)
            .replace("__DETAIL_OPTIONS__", options_html))


# ---------------------------------------------------------------- 面板 3：溢价历史走势 (#pprem)

def build_prem_panel(fd):
    listed = fd.get("listed", [])
    options_html = "".join('<option value="%s">%s（%s）</option>' % (x["code"], esc(x["short"]), esc(x["code"])) for x in listed)
    return r"""
<p class="lv-sub" style="margin:0 0 10px">历史收盘口径：<b>收盘价(t) ÷ FSRQ 严格早于当日的最近单位净值 − 1</b>（主口径「a」），把分母精确对齐到 A股收盘前最近一场已结束的美股；
「b」账面静态口径为 <code>收盘价 ÷ 次新披露净值 − 1</code>（受披露滞后影响偏大）。盘中「实时修正溢价」不混入本曲线。</p>
<div class="lv-series-bar" id="lv-series-bar"></div>
<div class="lv-toolbar">
  <div class="lv-pills" id="lv-range-pills">
    <button data-r="3m">近3月</button><button data-r="6m">近6月</button>
    <button data-r="1y" class="on">近1年</button><button data-r="3y">近3年</button>
    <button data-r="5y">近5年</button><button data-r="all">全部</button>
  </div>
  <div class="lv-pills" id="lv-metric-pills">
    <button data-m="a" class="on">对齐昨夜净值（主口径）</button>
    <button data-m="b">账面静态（披露滞后口径）</button>
  </div>
  <label style="font-size:12.5px;color:var(--ink2);cursor:pointer"><input type="checkbox" id="lv-show-halt" checked> 标记停复牌事件</label>
</div>
<div class="chart-wrap" id="lv-chart-wrap">
  <div id="lv-chart"></div>
  <div class="lv-tooltip" id="lv-tooltip"></div>
</div>
<div id="lv-daybar"></div>

<div class="tablebox" style="margin-top:10px"><table class="lv-table" id="lv-stat-table">
<thead><tr>
  <th style="text-align:left">区间统计（随所选时间/口径重算）</th><th>区间末值</th><th>均值</th>
  <th>区间最高</th><th>区间最低</th><th>末值历史分位</th>
  <th style="text-align:left">分布（&lt;0% / 0–3% / 3–6% / 6–10% / ≥10%）</th>
</tr></thead><tbody id="lv-stat-body"></tbody></table></div>
<p class="lv-sub">分布色带从左到右：折价 &lt;0%（绿）→ 0–3%（蓝）→ 3–6%（琥珀）→ 6–10%（橙红）→ ≥10%（深红）。仅为中性区间划分，不代表买卖建议。</p>

<details class="fold" id="lv-detail-details">
  <summary>每日溢价明细表（含对齐净值与净值日期，点击展开）</summary>
  <div class="lv-toolbar">
    <label>查看产品 <select id="lv-detail-code" class="sh-select">__DETAIL_OPTIONS__</select></label>
    <span class="lv-note-inline" id="lv-detail-info"></span>
  </div>
  <div class="tablebox"><table class="lv-table">
  <thead><tr>
    <th>交易日 t</th><th>A股收盘价</th><th>对齐净值</th>
    <th>对齐净值日期 FSRQ</th><th>对齐溢价率（主口径）</th><th>账面静态溢价率</th>
  </tr></thead><tbody id="lv-detail-body"></tbody></table></div>
  <div style="margin-top:8px"><button class="lv-btn" id="lv-more-btn">加载更多（每次 +50 条）</button></div>
</details>
""".replace("__DETAIL_OPTIONS__", options_html)


def build_panel_html(fd):
    """兼容外部直接调用：依次拼接三块面板 HTML。"""
    return build_main_panel(fd) + build_share_panel(fd) + build_prem_panel(fd)


# ---------------------------------------------------------------- 前端 JS（溢价图 + 份额图 + 场外筛选）

PANEL_JS = r"""
<script>
window.__FUND_DATA__ = __DATA_JSON__;
(function(){
  var D = window.__FUND_DATA__;
  if (!D || !D.history) return;
  var listed = D.listed || [];
  var byCode = {};
  listed.forEach(function(x){ byCode[x.code] = x; });
  var dates = D.history.dates || [];
  var nDates = dates.length;
  var ndates = D.history.ndates || [];

  function escHtml(s){
    return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }
  function histVal(s, key, gi){
    if (!s || !s[key]) return null;
    var j = gi - (s.s0 || 0);
    if (j < 0 || j >= s[key].length) return null;
    return s[key][j];
  }
  function histNd(s, gi){
    if (!s || !s.ni) return '';
    var j = gi - (s.s0 || 0);
    if (j < 0 || j >= s.ni.length) return '';
    var ni = s.ni[j];
    return (ni >= 0 && ni < ndates.length) ? ndates[ni] : '';
  }

  // 停复牌事件索引（由后端精简传入 D.halts：{d, c, t, u}）
  var haltMap = {};
  (D.halts || []).forEach(function(h){
    if (!haltMap[h.d]) haltMap[h.d] = [];
    haltMap[h.d].push({code: h.c, title: h.t, url: h.u, short: (byCode[h.c] || {}).short || h.c});
  });

  // 每个产品的日期 -> 主口径溢价映射（供份额明细与份额悬浮框对照当日溢价）
  var premByDate = {};
  listed.forEach(function(x){
    var s = D.history.series[x.code] || {};
    var m = {};
    for (var i = 0; i < nDates; i++) {
      var v = histVal(s, 'a', i);
      if (v !== null && v !== undefined) m[dates[i]] = v;
    }
    premByDate[x.code] = m;
  });

  // 场外筛选
  function applyOtcFilter(){
    var qEl = document.getElementById('lv-q');
    if (!qEl) return;
    var q = (qEl.value || '').trim().toLowerCase();
    var st = document.getElementById('lv-f-status').value;
    var sh = document.getElementById('lv-f-share').value;
    var rows = document.querySelectorAll('#lv-otc-body tr');
    var shown = 0;
    Array.prototype.forEach.call(rows, function(r){
      var ok = true;
      if (q && (r.getAttribute('data-text') || '').indexOf(q) < 0) ok = false;
      if (sh && r.getAttribute('data-share') !== sh) ok = false;
      if (st && r.getAttribute('data-status') !== st) ok = false;
      r.style.display = ok ? '' : 'none';
      if (ok) shown++;
    });
    document.getElementById('lv-filter-count').textContent = '显示 ' + shown + ' / ' + rows.length + ' 只';
  }
  if (document.getElementById('lv-q')) {
    ['lv-q','lv-f-share','lv-f-status'].forEach(function(id){
      var el = document.getElementById(id);
      if (el) { el.addEventListener('input', applyOtcFilter); el.addEventListener('change', applyOtcFilter); }
    });
    var rst = document.getElementById('lv-reset-filter');
    if (rst) rst.addEventListener('click', function(){
      document.getElementById('lv-q').value = '';
      document.getElementById('lv-f-share').value = '';
      document.getElementById('lv-f-status').value = '';
      applyOtcFilter();
    });
    applyOtcFilter();
  }

  function niceTicks(vmin, vmax, count){
    var span = (vmax - vmin) || 1;
    var rawStep = span / (count || 4);
    var mag = Math.pow(10, Math.floor(Math.log(rawStep) / Math.LN10));
    var norm = rawStep / mag;
    // 只用 1/2/5 序列，避免 2.5 步长（如 0.25）在有限小数位下产生不均匀刻度标签
    var step = (norm >= 5 ? 5 : (norm >= 2 ? 2 : 1)) * mag;
    var y0 = Math.floor(vmin / step) * step, y1 = Math.ceil(vmax / step) * step;
    if (y1 === y0) y1 = y0 + step;
    return {lo: y0, hi: y1, step: step};
  }
  function tickStr(v, step, suffix){
    var nd = step < 1 ? Math.min(6, Math.max(1, Math.ceil(-Math.log(step) / Math.LN10 - 1e-9))) : 0;
    var s = Math.abs(v) < step * 1e-4 ? (0).toFixed(nd) : (v > 0 && suffix === '%' ? '+' + v.toFixed(nd) : v.toFixed(nd));
    return s + (suffix || '');
  }

  // ================= 溢价历史折线图 =================
  var state = { selected: ['513500','513650','159655','159612','161125'], range: '1y', metric: 'a', showHalt: true };
  var detailState = { code: '513500', shown: 30, rendered: false };

  function premWindowStartIdx(){
    var r = state.range;
    if (r === 'all') return 0;
    var daysBack = {'3m':92,'6m':183,'1y':365,'3y':1096,'5y':1826}[r] || 365;
    var endIso = dates[nDates - 1] || '';
    if (!endIso) return 0;
    var dt = new Date(endIso + 'T00:00:00Z');
    dt.setUTCDate(dt.getUTCDate() - daysBack);
    var cut = dt.toISOString().slice(0, 10);
    var lo = 0, hi = nDates - 1, ans = 0;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (dates[mid] >= cut) { ans = mid; hi = mid - 1; } else { lo = mid + 1; }
    }
    return ans;
  }

  function renderSeriesBar(){
    var bar = document.getElementById('lv-series-bar');
    if (!bar) return;
    bar.innerHTML = listed.map(function(x){
      var on = state.selected.indexOf(x.code) >= 0;
      return '<span class="lv-schip ' + (on ? 'on' : '') + '" data-code="' + x.code + '" style="' + (on ? 'color:' + x.color : '') + '">'
        + '<i class="dot2" style="background:' + (on ? x.color : '#cbd5e1') + '"></i>' + escHtml(x.short) + '</span>';
    }).join('');
    Array.prototype.forEach.call(bar.querySelectorAll('.lv-schip'), function(el){
      el.addEventListener('click', function(){
        var c = el.getAttribute('data-code');
        var i = state.selected.indexOf(c);
        if (i >= 0) {
          if (state.selected.length > 1) state.selected.splice(i, 1);
        } else {
          state.selected.push(c);
          state.selected.sort(function(a,b){ return listedOrder(a)-listedOrder(b); });
        }
        renderAllPrem();
      });
    });
  }
  function listedOrder(c){
    for (var i=0;i<listed.length;i++) if (listed[i].code===c) return i;
    return 99;
  }

  function renderChart(){
    var wrap = document.getElementById('lv-chart');
    if (!wrap) return;
    var i0 = premWindowStartIdx();
    var subDates = dates.slice(i0);
    var N = subDates.length;
    var metric = state.metric;
    var W = 980, H = 360, L = 58, R = 34, T = 32, B = 44;
    var pw = W - L - R, ph = H - T - B;
    var vmin = Infinity, vmax = -Infinity;
    state.selected.forEach(function(c){
      var s = D.history.series[c] || {};
      for (var i = i0; i < nDates; i++) {
        var v = histVal(s, metric, i);
        if (v !== null && v !== undefined) {
          if (v < vmin) vmin = v;
          if (v > vmax) vmax = v;
        }
      }
    });
    if (!isFinite(vmin)) { vmin = 0; vmax = 1; }
    var pad = (vmax - vmin) * 0.08 || 1;
    var tk = niceTicks(vmin - pad, vmax + pad, 4);
    vmin = tk.lo; vmax = tk.hi;
    var step = tk.step;

    function xPos(i){ return L + (N <= 1 ? 0 : i * pw / (N - 1)); }
    function yPos(v){ return T + (vmax - v) * ph / (vmax - vmin); }

    var svg = [];
    svg.push('<svg viewBox="0 0 ' + W + ' ' + H + '" id="lv-svg" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,PingFang SC,Microsoft YaHei,sans-serif">');
    for (var yv = vmin; yv <= vmax + step * 0.01; yv += step) {
      var yy = yPos(yv);
      var isZero = Math.abs(yv) < step * 0.05;
      svg.push('<line x1="' + L + '" y1="' + yy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + yy.toFixed(1) + '" stroke="' + (isZero ? '#94a3b8' : '#e6e9ef') + '" stroke-width="' + (isZero ? 1.2 : 1) + '" ' + (isZero ? 'stroke-dasharray="4,3"' : '') + '/>');
      svg.push('<text x="' + (L - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="#6b7280">' + tickStr(yv, step, '%') + '</text>');
    }
    var tickCount = Math.min(7, N);
    for (var ti = 0; ti < tickCount; ti++) {
      var idx = tickCount <= 1 ? 0 : Math.round(ti * (N - 1) / (tickCount - 1));
      var ds = subDates[idx] || '';
      var lblX = (state.range === '3m' || state.range === '6m') ? ds.slice(5) : ds.slice(0, 7);
      var xx = xPos(idx);
      svg.push('<line x1="' + xx.toFixed(1) + '" y1="' + (H - B) + '" x2="' + xx.toFixed(1) + '" y2="' + (H - B + 4) + '" stroke="#94a3b8"/>');
      svg.push('<text x="' + xx.toFixed(1) + '" y="' + (H - B + 19) + '" text-anchor="middle" font-size="11" fill="#6b7280">' + lblX + '</text>');
    }
    svg.push('<line x1="' + L + '" y1="' + (H - B) + '" x2="' + (W - R) + '" y2="' + (H - B) + '" stroke="#cbd5e1"/>');

    if (state.showHalt) {
      var haltIndices = [];
      for (var k = i0; k < nDates; k++) {
        var items = haltMap[dates[k]] || [];
        if (items.some(function(it){ return state.selected.indexOf(it.code) >= 0; })) haltIndices.push(k);
      }
      var stride = Math.max(1, Math.ceil(haltIndices.length / 45));
      for (var hi2 = 0; hi2 < haltIndices.length; hi2 += stride) {
        var ix = haltIndices[hi2];
        var lx = xPos(ix - i0);
        svg.push('<line x1="' + lx.toFixed(1) + '" y1="' + T + '" x2="' + lx.toFixed(1) + '" y2="' + (H - B) + '" stroke="#fca5a5" stroke-width="0.8" stroke-dasharray="2,4" opacity="0.55"/>');
        svg.push('<path d="M ' + lx.toFixed(1) + ' ' + (T - 4) + ' L ' + (lx + 4).toFixed(1) + ' ' + (T - 10) + ' L ' + (lx - 4).toFixed(1) + ' ' + (T - 10) + ' Z" fill="#ef4444" opacity="0.85"/>');
      }
    }

    state.selected.forEach(function(c){
      var meta = byCode[c] || {};
      var s = D.history.series[c] || {};
      var pts = [];
      for (var i = i0; i < nDates; i++) {
        var v = histVal(s, metric, i);
        if (v !== null && v !== undefined) pts.push(xPos(i - i0).toFixed(1) + ',' + yPos(v).toFixed(1));
      }
      if (pts.length) svg.push('<polyline fill="none" stroke="' + (meta.color || '#2563eb') + '" stroke-width="1.7" stroke-linejoin="round" points="' + pts.join(' ') + '"/>');
    });

    svg.push('<g id="lv-cross" style="display:none">'
      + '<line id="lv-cross-line" y1="' + T + '" y2="' + (H - B) + '" stroke="#475569" stroke-width="1" stroke-dasharray="3,3"/>'
      + '<g id="lv-cross-dots"></g></g>');
    svg.push('<rect id="lv-hit" x="' + L + '" y="' + T + '" width="' + pw + '" height="' + ph + '" fill="transparent"/>');
    svg.push('</svg>');
    wrap.innerHTML = svg.join('');

    function showAt(globalIdx){
      globalIdx = Math.max(i0, Math.min(nDates - 1, globalIdx));
      var ds = dates[globalIdx];
      var svgEl = document.getElementById('lv-svg');
      var rect = svgEl.getBoundingClientRect();
      var scaleX = W / rect.width;
      var cx = xPos(globalIdx - i0);
      document.getElementById('lv-cross').style.display = '';
      var cl = document.getElementById('lv-cross-line');
      cl.setAttribute('x1', cx); cl.setAttribute('x2', cx);
      var dots = [], tipRows = [];
      state.selected.forEach(function(c){
        var s = D.history.series[c] || {};
        var v = histVal(s, metric, globalIdx);
        var meta = byCode[c] || {};
        if (v !== null && v !== undefined) {
          dots.push('<circle cx="' + cx.toFixed(1) + '" cy="' + yPos(v).toFixed(1) + '" r="3.6" fill="#fff" stroke="' + meta.color + '" stroke-width="2"/>');
          tipRows.push('<div style="display:flex;justify-content:space-between;gap:14px"><span>' + escHtml(meta.short) + '</span><b>' + (v >= 0 ? '+' : '') + v.toFixed(2) + '%</b></div>');
        }
      });
      document.getElementById('lv-cross-dots').innerHTML = dots.join('');
      var wrapBox = document.getElementById('lv-chart-wrap').getBoundingClientRect();
      var tip = document.getElementById('lv-tooltip');
      tip.innerHTML = '<div style="font-weight:600;margin-bottom:4px">' + ds + '（收盘）</div>' + tipRows.join('');
      tip.style.display = 'block';
      var pxInWrap = (cx * scaleX) + (rect.left - wrapBox.left) + 14;
      var tw = tip.offsetWidth || 210;
      if (pxInWrap + tw > wrapBox.width - 10) pxInWrap = pxInWrap - tw - 28;
      tip.style.left = Math.max(4, pxInWrap) + 'px';
      tip.style.top = '12px';

      var closeAll = state.selected.map(function(c){
        var cv = histVal(D.history.series[c] || {}, 'c', globalIdx);
        return (byCode[c] || {}).short + ' ' + (cv != null ? Number(cv).toFixed(3) : '—');
      });
      var evs = (haltMap[ds] || []).filter(function(it){ return state.selected.indexOf(it.code) >= 0; });
      var evHtml = evs.length ? '<br><span style="color:#b45309">当日停复牌公告：</span>' +
        evs.slice(0, 6).map(function(e){ return '<a href="' + escHtml(e.url) + '" target="_blank" rel="noopener" style="color:#2563eb">' + escHtml(e.short) + ' ↗</a>'; }).join(' ') : '';
      var s0 = D.history.series[state.selected[0]] || {};
      var ndTxt = histNd(s0, globalIdx) ? ' ｜ 净值锚 FSRQ=' + histNd(s0, globalIdx) : '';
      document.getElementById('lv-daybar').innerHTML = '<b>' + ds + '</b> ｜ 收盘 ' + escHtml(closeAll.join('，')) + ndTxt + evHtml;
    }
    function hideCross(){
      var g = document.getElementById('lv-cross');
      if (g) g.style.display = 'none';
      document.getElementById('lv-tooltip').style.display = 'none';
    }
    var hit = document.getElementById('lv-hit');
    hit.addEventListener('mousemove', function(ev){
      var r = hit.getBoundingClientRect();
      var frac = Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width));
      showAt(i0 + Math.round(frac * (N - 1)));
    });
    hit.addEventListener('mouseleave', hideCross);
    hit.addEventListener('touchstart', function(ev){
      if (ev.touches && ev.touches[0]) {
        var r = hit.getBoundingClientRect();
        var frac = Math.max(0, Math.min(1, (ev.touches[0].clientX - r.left) / r.width));
        showAt(i0 + Math.round(frac * (N - 1)));
      }
    }, {passive:true});

    if (nDates > 0) {
      var lastIdx = nDates - 1;
      var summary = listed.map(function(x){
        var v = histVal(D.history.series[x.code] || {}, 'a', lastIdx);
        return escHtml(x.short) + ' <b>' + (v != null ? (v >= 0 ? '+' : '') + v.toFixed(2) + '%' : '—') + '</b>';
      }).join(' · ');
      document.getElementById('lv-daybar').innerHTML = '最新已完成交易日 <b>' + dates[lastIdx] + '</b> 收盘对齐溢价：' + summary
        + '<br><span style="font-size:11.5px;color:#7c848e">鼠标移入图表查看任意交易日详情及当日停复牌公告链接；盘中「实时修正溢价」见「实时与限购」页签。</span>';
    }
  }

  function fmtStat(v){ return v == null ? '—' : ((v >= 0 ? '+' : '') + v.toFixed(2) + '%'); }

  function renderStats(){
    var body = document.getElementById('lv-stat-body');
    if (!body) return;
    var i0 = premWindowStartIdx();
    var metric = state.metric;
    var htmlRows = [];
    state.selected.forEach(function(c){
      var meta = byCode[c] || {};
      var s = D.history.series[c] || {};
      var vals = [], dts = [];
      for (var i = i0; i < nDates; i++) {
        var v = histVal(s, metric, i);
        if (v !== null && v !== undefined) { vals.push(v); dts.push(dates[i]); }
      }
      if (!vals.length) return;
      var lastV = vals[vals.length - 1];
      var mean = vals.reduce(function(a,b){return a+b;}, 0) / vals.length;
      var maxV = Math.max.apply(null, vals), minV = Math.min.apply(null, vals);
      var maxD = dts[vals.indexOf(maxV)], minD = dts[vals.indexOf(minV)];
      var le = vals.filter(function(v){ return v <= lastV + 1e-9; }).length;
      var pctRank = le / vals.length * 100;
      var bins = [0,0,0,0,0];
      vals.forEach(function(v){ if (v < 0) bins[0]++; else if (v < 3) bins[1]++; else if (v < 6) bins[2]++; else if (v < 10) bins[3]++; else bins[4]++; });
      var cols = ['#0d9488','#3b82f6','#f59e0b','#ef4444','#991b1b'];
      var bar = '<div class="lv-dist" title="' + bins.map(function(n,i){return n+'天';}).join(' / ') + '">';
      for (var b = 0; b < 5; b++) {
        var pb = bins[b] / vals.length * 100;
        if (pb > 0) bar += '<i style="width:' + pb.toFixed(2) + '%;background:' + cols[b] + '"></i>';
      }
      bar += '</div>';
      htmlRows.push('<tr><td style="text-align:left"><b style="color:' + meta.color + '">' + escHtml(meta.short) + '</b></td>'
        + '<td data-v="' + lastV.toFixed(2) + '"><b>' + fmtStat(lastV) + '</b></td>'
        + '<td data-v="' + mean.toFixed(2) + '">' + fmtStat(mean) + '</td>'
        + '<td data-v="' + maxV.toFixed(2) + '">' + fmtStat(maxV) + '<div class="lv-subline">' + maxD + '</div></td>'
        + '<td data-v="' + minV.toFixed(2) + '">' + fmtStat(minV) + '<div class="lv-subline">' + minD + '</div></td>'
        + '<td data-v="' + pctRank.toFixed(1) + '">' + pctRank.toFixed(1) + '%</td>'
        + '<td>' + bar + '<div class="lv-subline">' + bins.join(' / ') + ' 天（共 ' + vals.length + ' 天）</div></td></tr>');
    });
    body.innerHTML = htmlRows.join('');
  }

  function renderDetail(resetCount){
    if (resetCount) detailState.shown = 30;
    var sel = document.getElementById('lv-detail-code');
    if (!sel || !document.getElementById('lv-detail-body')) return;
    detailState.code = sel.value || detailState.code;
    detailState.rendered = true;
    var c = detailState.code;
    var i0 = premWindowStartIdx();
    var s = D.history.series[c] || {};
    var rows = [];
    for (var i = nDates - 1; i >= i0; i--) {
      if (histVal(s, 'c', i) !== null && histVal(s, 'c', i) !== undefined) rows.push(i);
    }
    var shown = rows.slice(0, detailState.shown);
    document.getElementById('lv-detail-body').innerHTML = shown.map(function(i){
      var cv = histVal(s, 'c', i), nv = histVal(s, 'n', i);
      var av = histVal(s, 'a', i), bv = histVal(s, 'b', i);
      return '<tr><td>' + dates[i] + '</td><td data-v="' + cv + '">' + Number(cv).toFixed(3) + '</td>'
        + '<td>' + (nv != null ? Number(nv).toFixed(4) : '—') + '</td>'
        + '<td>' + (histNd(s, i) || '—') + '</td>'
        + '<td data-v="' + (av != null ? av : -9999) + '"><b>' + (av != null ? (av >= 0 ? '+' : '') + av.toFixed(2) + '%' : '—') + '</b></td>'
        + '<td data-v="' + (bv != null ? bv : -9999) + '">' + (bv != null ? (bv >= 0 ? '+' : '') + bv.toFixed(2) + '%' : '—') + '</td></tr>';
    }).join('');
    document.getElementById('lv-detail-info').textContent = '当前时间范围内共 ' + rows.length + ' 个交易日，已显示 ' + Math.min(shown.length, rows.length) + ' 条';
    document.getElementById('lv-more-btn').style.display = shown.length < rows.length ? '' : 'none';
  }

  function renderAllPrem(){
    renderSeriesBar();
    renderChart();
    renderStats();
    if (detailState.rendered) renderDetail(true);
  }

  Array.prototype.forEach.call(document.querySelectorAll('#lv-range-pills button'), function(b){
    b.addEventListener('click', function(){
      Array.prototype.forEach.call(document.querySelectorAll('#lv-range-pills button'), function(o){ o.classList.remove('on'); });
      b.classList.add('on'); state.range = b.getAttribute('data-r'); renderAllPrem();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll('#lv-metric-pills button'), function(b){
    b.addEventListener('click', function(){
      Array.prototype.forEach.call(document.querySelectorAll('#lv-metric-pills button'), function(o){ o.classList.remove('on'); });
      b.classList.add('on'); state.metric = b.getAttribute('data-m'); renderAllPrem();
    });
  });
  if (document.getElementById('lv-show-halt')) {
    document.getElementById('lv-show-halt').addEventListener('change', function(e){ state.showHalt = e.target.checked; renderChart(); });
  }
  if (document.getElementById('lv-detail-code')) {
    document.getElementById('lv-detail-code').addEventListener('change', function(){ renderDetail(true); });
  }
  if (document.getElementById('lv-more-btn')) {
    document.getElementById('lv-more-btn').addEventListener('click', function(){ detailState.shown += 50; renderDetail(false); });
  }
  var lvDet = document.getElementById('lv-detail-details');
  if (lvDet) lvDet.addEventListener('toggle', function(){ if (lvDet.open && !detailState.rendered) renderDetail(true); });
  renderAllPrem();

  // ================= 场内份额与新增 =================
  var S = D.shares || {dates: [], s: {}};
  var shDates = S.dates || [];
  var nSh = shDates.length;

  function defaultShareCode(){
    var best = '513500', bestAbs = -1;
    listed.forEach(function(x){
      var arr = S.s[x.code] || [];
      var lastV = null, baseV = null, n = 0;
      for (var i = arr.length - 1; i >= 0; i--) {
        if (arr[i] !== null && arr[i] !== undefined) {
          if (lastV === null) { lastV = arr[i]; n = 0; }
          if (n === 20) { baseV = arr[i]; break; }
          n++;
          baseV = arr[i];
        }
      }
      var d = (lastV !== null && baseV !== null) ? Math.abs(lastV - baseV) : 0;
      if (d > bestAbs) { bestAbs = d; best = x.code; }
    });
    return best;
  }

  var shState = { view: 'day', range: '1y', one: defaultShareCode(), multi: listed.map(function(x){ return x.code; }) };
  var shDetState = { shown: 30, rendered: false };

  function shWindowStartIdx(){
    var r = shState.range;
    if (!nSh) return 0;
    if (r === 'all') return 0;
    var daysBack = {'3m':92,'6m':183,'1y':365,'3y':1096}[r] || 365;
    var endIso = shDates[nSh - 1] || '';
    var dt = new Date(endIso + 'T00:00:00Z');
    dt.setUTCDate(dt.getUTCDate() - daysBack);
    var cut = dt.toISOString().slice(0, 10);
    var lo = 0, hi = nSh - 1, ans = 0;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (shDates[mid] >= cut) { ans = mid; hi = mid - 1; } else { lo = mid + 1; }
    }
    return ans;
  }

  function shArr(c){ return S.s[c] || []; }

  function prevValidShare(arr, i){
    for (var j = i - 1; j >= 0; j--) {
      if (arr[j] !== null && arr[j] !== undefined) return arr[j];
    }
    return null;
  }

  // 预计算每只份额的日增量与前缀和（区间累计 O(1) 查询，避免长区间 O(N^2) 重算）
  var shDeltaMap = {}, shCumMap = {};
  listed.forEach(function(x){
    var c = x.code, arr = shArr(c), dArr = [], cArr = [], run = 0;
    for (var i = 0; i < nSh; i++) {
      var pv = prevValidShare(arr, i);
      var cur = (i < arr.length) ? arr[i] : null;
      var dv = (cur !== null && cur !== undefined && pv !== null) ? (cur - pv) : null;
      dArr.push(dv);
      if (dv !== null) run += dv;
      cArr.push(run);
    }
    shDeltaMap[c] = dArr;
    shCumMap[c] = cArr;
  });

  function shDeltaAt(c, i){
    var dArr = shDeltaMap[c] || [];
    return (i >= 0 && i < dArr.length) ? dArr[i] : null;
  }

  function shCumRange(c, startIdx, endIdx){
    if (endIdx < startIdx) return 0;
    var cm = shCumMap[c] || [];
    var endV = cm[endIdx] || 0;
    var prevV = startIdx > 0 ? (cm[startIdx - 1] || 0) : 0;
    return endV - prevV;
  }

  function fmtShShort(v){
    if (v === null || v === undefined) return '—';
    if (Math.abs(v) < 1e-6) return '0';
    var sign = v > 0 ? '+' : '-';
    var av = Math.abs(v);
    if (av >= 0.005) return sign + av.toFixed(2) + ' 亿';
    var wan = av * 10000;
    if (wan >= 10) return sign + wan.toFixed(0) + ' 万份';
    if (wan >= 1) return sign + wan.toFixed(2) + ' 万份';
    return sign + Math.round(av * 1e8) + ' 份';
  }

  function renderShChips(){
    var bar = document.getElementById('sh-series-bar');
    if (!bar) return;
    var hint = document.getElementById('sh-mode-hint');
    if (hint) hint.textContent = shState.view === 'day' ? '柱状图：单只查看，点击上方标签切换产品' : '累计净增曲线：可多选对比（自区间起点累计的净增份额，单位亿份）';
    bar.innerHTML = listed.map(function(x){
      var on = (shState.view === 'day') ? (shState.one === x.code) : (shState.multi.indexOf(x.code) >= 0);
      return '<span class="lv-schip ' + (on ? 'on' : '') + '" data-code="' + x.code + '" style="' + (on ? 'color:' + x.color : '') + '">'
        + '<i class="dot2" style="background:' + (on ? x.color : '#cbd5e1') + '"></i>' + escHtml(x.short) + '</span>';
    }).join('');
    Array.prototype.forEach.call(bar.querySelectorAll('.lv-schip'), function(el){
      el.addEventListener('click', function(){
        var c = el.getAttribute('data-code');
        if (shState.view === 'day') {
          shState.one = c;
        } else {
          var i = shState.multi.indexOf(c);
          if (i >= 0) { if (shState.multi.length > 1) shState.multi.splice(i, 1); }
          else shState.multi.push(c);
          shState.multi.sort(function(a,b){ return listedOrder(a)-listedOrder(b); });
        }
        renderShAll();
      });
    });
  }

  function renderShChart(){
    var wrap = document.getElementById('sh-chart');
    if (!wrap || !nSh) return;
    var i0 = shWindowStartIdx();
    var subDates = shDates.slice(i0);
    var N = subDates.length;
    var W = 980, H = 340, L = 68, R = 34, T = 30, B = 44;
    var pw = W - L - R, ph = H - T - B;
    var vmin = Infinity, vmax = -Infinity;

    function seriesAt(c, localIdx){
      var gi = i0 + localIdx;
      if (shState.view === 'day') return shDeltaAt(c, gi);
      // 累计净增：从 i0 起每日增量累加（首日增量相对前一清算日计算，O(1) 前缀和差）
      return shCumRange(c, i0, gi);
    }

    if (shState.view === 'day') {
      var arrD = [];
      for (var i = i0; i < nSh; i++) {
        var v = shDeltaAt(shState.one, i);
        if (v !== null) { vmin = Math.min(vmin, v); vmax = Math.max(vmax, v); arrD.push(v); }
      }
      vmin = Math.min(0, isFinite(vmin) ? vmin : 0);
      vmax = Math.max(0, isFinite(vmax) ? vmax : 0);
      if (vmax === vmin) vmax = vmin + 0.1;
      var padD = (vmax - vmin) * 0.12;
      vmin -= (vmin < 0 ? padD : 0); vmax += (vmax > 0 ? padD : 0);
    } else {
      for (var li = i0; li < nSh; li++) {
        shState.multi.forEach(function(c){
          var v = seriesAt(c, li - i0);
          if (v !== null) { vmin = Math.min(vmin, v); vmax = Math.max(vmax, v); }
        });
      }
      if (!isFinite(vmin)) { vmin = -1; vmax = 1; }
      vmin = Math.min(0, vmin); vmax = Math.max(0, vmax);
      var padL = (vmax - vmin) * 0.08 || 1;
      vmin -= padL * 0.5; vmax += padL;
    }
    var tk = niceTicks(vmin, vmax, 4);
    vmin = tk.lo; vmax = tk.hi;
    var step = tk.step;
    if (shState.view === 'day') { vmin = Math.min(vmin, 0); vmax = Math.max(vmax, 0); }

    function xPos(i){ return L + (N <= 1 ? pw / 2 : (i + (shState.view === 'day' ? 0.5 : 0)) * pw / (shState.view === 'day' ? N : Math.max(1, N - 1))); }
    function yPos(v){ return T + (vmax - v) * ph / (vmax - vmin); }

    var svg = [];
    svg.push('<svg viewBox="0 0 ' + W + ' ' + H + '" id="sh-svg" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,PingFang SC,Microsoft YaHei,sans-serif">');
    for (var yv = vmin; yv <= vmax + step * 0.01; yv += step) {
      var yy = yPos(yv);
      var isZero = Math.abs(yv) < step * 0.05;
      svg.push('<line x1="' + L + '" y1="' + yy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + yy.toFixed(1) + '" stroke="' + (isZero ? '#64748b' : '#e6e9ef') + '" stroke-width="' + (isZero ? 1.3 : 1) + '" ' + (isZero ? '' : 'stroke-dasharray="0"') + '/>');
      svg.push('<text x="' + (L - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="#6b7280">' + tickStr(yv, step, '') + '</text>');
    }
    var tickCount = Math.min(7, N);
    for (var ti = 0; ti < tickCount; ti++) {
      var idx = tickCount <= 1 ? 0 : Math.round(ti * (N - 1) / (tickCount - 1));
      var ds = subDates[idx] || '';
      var lblX = (shState.range === '3m') ? ds.slice(5) : (shState.range === '3y' ? ds.slice(0, 7) : ds.slice(2, 7));
      var xx = xPos(idx);
      svg.push('<text x="' + xx.toFixed(1) + '" y="' + (H - B + 19) + '" text-anchor="middle" font-size="11" fill="#6b7280">' + lblX + '</text>');
    }
    svg.push('<line x1="' + L + '" y1="' + (H - B) + '" x2="' + (W - R) + '" y2="' + (H - B) + '" stroke="#cbd5e1"/>');
    svg.push('<text x="' + L + '" y="13" font-size="11" fill="#6b7280">单位：亿份' + (step < 0.01 ? '（0.01 亿份 = 100 万份）' : '') + '</text>');

    if (shState.view === 'day') {
      var bw = Math.max(1, Math.min(16, (pw / N) * 0.72));
      for (var bi = 0; bi < N; bi++) {
        var dv = shDeltaAt(shState.one, i0 + bi);
        if (dv === null) continue;
        var cx0 = xPos(bi), y0 = yPos(0), yv = yPos(dv);
        var top = Math.min(y0, yv), hh = Math.max(0.8, Math.abs(yv - y0));
        if (Math.abs(dv) > 1e-6) {
          svg.push('<rect x="' + (cx0 - bw/2).toFixed(2) + '" y="' + top.toFixed(2) + '" width="' + bw.toFixed(2) + '" height="' + hh.toFixed(2) + '" fill="' + (dv > 0 ? '#d94841' : '#0d9488') + '" opacity="0.88" rx="1"/>');
        }
      }
    } else {
      shState.multi.forEach(function(c){
        var meta = byCode[c] || {};
        var pts = [];
        for (var pi = 0; pi < N; pi++) pts.push(xPos(pi).toFixed(1) + ',' + yPos(seriesAt(c, pi)).toFixed(1));
        if (pts.length) svg.push('<polyline fill="none" stroke="' + (meta.color || '#2563eb') + '" stroke-width="2" stroke-linejoin="round" points="' + pts.join(' ') + '"/>');
      });
    }

    svg.push('<g id="sh-cross" style="display:none">'
      + '<line id="sh-cross-line" y1="' + T + '" y2="' + (H - B) + '" stroke="#475569" stroke-width="1" stroke-dasharray="3,3"/>'
      + '<g id="sh-cross-dots"></g></g>');
    svg.push('<rect id="sh-hit" x="' + L + '" y="' + T + '" width="' + pw + '" height="' + ph + '" fill="transparent"/>');
    svg.push('</svg>');
    wrap.innerHTML = svg.join('');

    function showShAt(localIdx){
      localIdx = Math.max(0, Math.min(N - 1, localIdx));
      var gi = i0 + localIdx;
      var ds = shDates[gi];
      var svgEl = document.getElementById('sh-svg');
      var rect = svgEl.getBoundingClientRect();
      var scaleX = W / rect.width;
      var cx = xPos(localIdx);
      document.getElementById('sh-cross').style.display = '';
      var cl = document.getElementById('sh-cross-line');
      cl.setAttribute('x1', cx); cl.setAttribute('x2', cx);
      var dots = [], tipRows = [];
      var codes = (shState.view === 'day') ? [shState.one] : shState.multi;
      codes.forEach(function(c){
        var meta = byCode[c] || {};
        var v = seriesAt(c, localIdx);
        if (v !== null && v !== undefined) {
          dots.push('<circle cx="' + cx.toFixed(1) + '" cy="' + yPos(v).toFixed(1) + '" r="3.5" fill="#fff" stroke="' + (meta.color || '#2563eb') + '" stroke-width="2"/>');
          tipRows.push('<div style="display:flex;justify-content:space-between;gap:14px"><span>' + escHtml(meta.short) + '</span><b>' + escHtml(fmtShShort(v)) + '</b></div>');
        }
      });
      document.getElementById('sh-cross-dots').innerHTML = dots.join('');
      var wrapBox = document.getElementById('sh-chart-wrap').getBoundingClientRect();
      var tip = document.getElementById('sh-tooltip');
      var c0 = shState.one;
      var extraHtml = '';
      if (shState.view === 'day') {
        var curV = shArr(c0)[gi];
        var dv0 = shDeltaAt(c0, gi);
        var pctChg = (dv0 !== null && curV !== null && (curV - dv0) !== 0) ? (dv0 / (curV - dv0) * 100) : null;
        var pm = premByDate[c0] ? premByDate[c0][ds] : undefined;
        extraHtml = '<div style="margin-top:4px;color:#cbd5e1;font-size:11.5px">份额总量 ' + (curV != null ? curV.toFixed(3) : '—') + ' 亿份'
          + (pctChg != null ? '（' + (pctChg >= 0 ? '+' : '') + pctChg.toFixed(3) + '%）' : '') + '</div>'
          + (pm !== undefined ? '<div style="color:#cbd5e1;font-size:11.5px">当日收盘对齐溢价 ' + (pm >= 0 ? '+' : '') + pm.toFixed(2) + '%</div>' : '');
      }
      tip.innerHTML = '<div style="font-weight:600;margin-bottom:4px">' + ds + '</div>' + tipRows.join('') + extraHtml;
      tip.style.display = 'block';
      var pxInWrap = (cx * scaleX) + (rect.left - wrapBox.left) + 14;
      var tw = tip.offsetWidth || 200;
      if (pxInWrap + tw > wrapBox.width - 10) pxInWrap = pxInWrap - tw - 28;
      tip.style.left = Math.max(4, pxInWrap) + 'px';
      tip.style.top = '12px';

      if (shState.view === 'day') {
        var dayV = shArr(shState.one)[gi], dayD = shDeltaAt(shState.one, gi);
        var pm2 = premByDate[shState.one] ? premByDate[shState.one][ds] : undefined;
        document.getElementById('sh-daybar').innerHTML = '<b>' + escHtml(byCode[shState.one].short) + ' · ' + ds + '</b> ｜ 场内份额 <b>'
          + (dayV != null ? dayV.toFixed(3) : '—') + '</b> 亿份 ｜ 当日新增 <b>' + escHtml(fmtShShort(dayD)) + '</b>'
          + (pm2 !== undefined ? ' ｜ 当日收盘对齐溢价 <b>' + (pm2 >= 0 ? '+' : '') + pm2.toFixed(2) + '%</b>' : '');
      } else {
        var cParts = shState.multi.map(function(c){
          return escHtml(byCode[c].short) + ' <b>' + escHtml(fmtShShort(seriesAt(c, localIdx))) + '</b>';
        }).join(' · ');
        document.getElementById('sh-daybar').innerHTML = '<b>' + ds + '</b> 区间累计新增（自区间前一日份额起算）：' + cParts;
      }
    }
    function hideShCross(){
      var g = document.getElementById('sh-cross');
      if (g) g.style.display = 'none';
      document.getElementById('sh-tooltip').style.display = 'none';
    }
    var hit = document.getElementById('sh-hit');
    hit.addEventListener('mousemove', function(ev){
      var r = hit.getBoundingClientRect();
      var frac = Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width));
      var li = shState.view === 'day' ? Math.floor(frac * N) : Math.round(frac * (N - 1));
      showShAt(li);
    });
    hit.addEventListener('mouseleave', hideShCross);
    hit.addEventListener('touchstart', function(ev){
      if (ev.touches && ev.touches[0]) {
        var r = hit.getBoundingClientRect();
        var frac = Math.max(0, Math.min(1, (ev.touches[0].clientX - r.left) / r.width));
        showShAt(shState.view === 'day' ? Math.floor(frac * N) : Math.round(frac * (N - 1)));
      }
    }, {passive:true});

    // 默认底部栏：区间最新份额日
    if (nSh > 0) {
      var lastI = nSh - 1, dsLast = shDates[lastI];
      if (shState.view === 'day') {
        var vLast = shArr(shState.one)[lastI], dLast = shDeltaAt(shState.one, lastI);
        var pmL = premByDate[shState.one] ? premByDate[shState.one][dsLast] : undefined;
        document.getElementById('sh-daybar').innerHTML = '最新清算日 <b>' + dsLast + '</b> ｜ ' + escHtml(byCode[shState.one].short)
          + ' 场内份额 <b>' + (vLast != null ? vLast.toFixed(3) : '—') + '</b> 亿份，当日新增 <b>' + escHtml(fmtShShort(dLast)) + '</b>'
          + (pmL !== undefined ? '，当日收盘对齐溢价 <b>' + (pmL >= 0 ? '+' : '') + pmL.toFixed(2) + '%</b>' : '')
          + '<br><span style="font-size:11.5px;color:#7c848e">红柱=当日份额净增，绿柱=净减；鼠标移入查看任意日期的新增与当日溢价对照。</span>';
      } else {
        var cP2 = shState.multi.map(function(c){ return escHtml(byCode[c].short) + ' <b>' + escHtml(fmtShShort(seriesAt(c, N - 1))) + '</b>'; }).join(' · ');
        document.getElementById('sh-daybar').innerHTML = '<b>' + dsLast + '</b> 区间累计新增（起点：' + shDates[i0] + ' 前一日份额）：' + cP2;
      }
    }
  }

  function renderShStats(){
    var body = document.getElementById('sh-stat-body');
    if (!body || !nSh) return;
    var i0 = shWindowStartIdx();
    var codes = (shState.view === 'day') ? [shState.one] : shState.multi;
    body.innerHTML = codes.map(function(c){
      var arr = shArr(c), meta = byCode[c] || {};
      var lastV = null, posDays = 0, totDays = 0;
      for (var i = i0; i < nSh; i++) {
        if (arr[i] !== null && arr[i] !== undefined) lastV = arr[i];
        var dv = shDeltaAt(c, i);
        if (dv !== null) { totDays++; if (dv > 1e-6) posDays++; }
      }
      var cum = (lastV !== null) ? shCumRange(c, i0, nSh - 1) : null;
      var baseV = (lastV !== null && cum !== null) ? (lastV - cum) : null;
      var pct = (baseV !== null && baseV !== 0 && cum !== null) ? (cum / baseV * 100) : null;
      var posRatio = totDays ? (posDays / totDays * 100) : 0;
      return '<tr><td style="text-align:left"><b style="color:' + (meta.color || '#333') + '">' + escHtml(meta.short) + '</b></td>'
        + '<td data-v="' + (lastV != null ? lastV : -1) + '">' + (lastV != null ? lastV.toFixed(2) : '—') + '</td>'
        + '<td data-v="' + (cum != null ? cum.toFixed(4) : 0) + '"><b>' + escHtml(fmtShShort(cum)) + '</b></td>'
        + '<td data-v="' + (pct != null ? pct.toFixed(4) : 0) + '">' + (pct != null ? (pct >= 0 ? '+' : '') + pct.toFixed(2) + '%' : '—') + '</td>'
        + '<td data-v="' + posRatio.toFixed(2) + '">' + (totDays ? (posDays + ' / ' + totDays + ' 天（' + posRatio.toFixed(1) + '%）') : '—') + '</td></tr>';
    }).join('');
  }

  function renderShDetail(resetCount){
    if (resetCount) shDetState.shown = 30;
    var sel = document.getElementById('sh-detail-code');
    if (!sel || !document.getElementById('sh-detail-body')) return;
    sel.value = shState.one;
    var c = sel.value || shState.one;
    shDetState.rendered = true;
    var i0 = shWindowStartIdx();
    var arr = shArr(c), rows = [];
    for (var i = nSh - 1; i >= i0; i--) if (arr[i] !== null && arr[i] !== undefined) rows.push(i);
    var shown = rows.slice(0, shDetState.shown);
    document.getElementById('sh-detail-body').innerHTML = shown.map(function(i){
      var v = arr[i], d = shDeltaAt(c, i), ds = shDates[i];
      var pct = (d !== null && (v - d) !== 0) ? (d / (v - d) * 100) : null;
      var pm = premByDate[c] ? premByDate[c][ds] : undefined;
      return '<tr><td>' + ds + '</td><td data-v="' + v.toFixed(4) + '">' + v.toFixed(4) + '</td>'
        + '<td data-v="' + (d != null ? d.toFixed(6) : 0) + '">' + fmtShShort(d) + '</td>'
        + '<td data-v="' + (pct != null ? pct.toFixed(5) : 0) + '">' + (pct != null ? (pct >= 0 ? '+' : '') + pct.toFixed(3) + '%' : '—') + '</td>'
        + '<td data-v="' + (pm !== undefined ? pm : -9999) + '">' + (pm !== undefined ? (pm >= 0 ? '+' : '') + pm.toFixed(2) + '%' : '—') + '</td></tr>';
    }).join('');
    document.getElementById('sh-detail-info').textContent = '当前图表时间范围内共 ' + rows.length + ' 个清算日，已显示 ' + Math.min(shown.length, rows.length) + ' 条';
    document.getElementById('sh-more-btn').style.display = shown.length < rows.length ? '' : 'none';
  }

  function renderShAll(){
    renderShChips();
    renderShChart();
    renderShStats();
    if (shDetState.rendered) renderShDetail(true);
  }

  Array.prototype.forEach.call(document.querySelectorAll('#sh-view-pills button'), function(b){
    b.addEventListener('click', function(){
      Array.prototype.forEach.call(document.querySelectorAll('#sh-view-pills button'), function(o){ o.classList.remove('on'); });
      b.classList.add('on');
      shState.view = b.getAttribute('data-v');
      renderShAll();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll('#sh-range-pills button'), function(b){
    b.addEventListener('click', function(){
      Array.prototype.forEach.call(document.querySelectorAll('#sh-range-pills button'), function(o){ o.classList.remove('on'); });
      b.classList.add('on');
      shState.range = b.getAttribute('data-r');
      renderShAll();
    });
  });
  if (document.getElementById('sh-detail-code')) {
    var scd = document.getElementById('sh-detail-code');
    if (shState.one) scd.value = shState.one;
    scd.addEventListener('change', function(){
      shState.one = scd.value;
      if (shState.view === 'day') renderShAll(); else renderShDetail(true);
    });
    document.getElementById('sh-more-btn').addEventListener('click', function(){ shDetState.shown += 50; renderShDetail(false); });
    var shDet = document.getElementById('sh-detail-details');
    if (shDet) shDet.addEventListener('toggle', function(){ if (shDet.open && !shDetState.rendered) renderShDetail(true); });
  }
  if (nSh > 0) renderShAll();
})();
</script>
"""


def build_script(fd):
    """构造精简的内嵌前端数据：剔除 HTML 已直出的字段、大数组按首个有效点截断、净值日期字典化。"""
    listed = fd.get("listed") or []
    hist = fd.get("history") or {}
    hdates = hist.get("dates") or []
    hseries = hist.get("series") or {}

    # 收集所有非空 nd（净值日期）去重表
    ndset = set()
    for s in hseries.values():
        for d in (s.get("nd") or []):
            if d:
                ndset.add(d)
    ndates = sorted(ndset)
    nd_idx = {d: i for i, d in enumerate(ndates)}

    h_out = {}
    for x in listed:
        c = x["code"]
        s = hseries.get(c) or {}
        ca = s.get("c") or []
        s0 = 0
        for i in range(min(len(hdates), len(ca))):
            if ca[i] is not None:
                s0 = i
                break
        nda = s.get("nd") or []

        def sl(key):
            arr = s.get(key) or []
            out = []
            for i in range(s0, len(hdates)):
                v = arr[i] if i < len(arr) else None
                if isinstance(v, float):
                    out.append(round(v, 4) if key == "n" else round(v, 4))
                else:
                    out.append(v)
            return out

        ni = []
        for i in range(s0, len(hdates)):
            d = nda[i] if i < len(nda) else None
            ni.append(nd_idx.get(d, -1) if d else -1)
        h_out[c] = {"s0": s0, "c": sl("c"), "n": sl("n"), "a": sl("a"), "b": sl("b"), "ni": ni}

    halts = []
    seen_h = set()
    for x in listed:
        for a in (x.get("risk_ann") or []):
            if a.get("kind") != "halt":
                continue
            key = (a.get("date"), x["code"], a.get("id"))
            if key in seen_h:
                continue
            seen_h.add(key)
            halts.append({"d": a.get("date"), "c": x["code"], "t": a.get("title") or "", "u": a.get("url") or ""})
    halts.sort(key=lambda z: z["d"] or "", reverse=True)

    sh = fd.get("shares") or {}
    compact = {
        "listed": [{"code": x["code"], "short": x.get("short") or x["code"], "color": x.get("color") or "#2563eb"} for x in listed],
        "halts": halts,
        "history": {"dates": hdates, "ndates": ndates, "series": h_out},
        "shares": {"dates": sh.get("dates") or [], "s": sh.get("s") or {}},
    }
    data_json = json.dumps(compact, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return PANEL_JS.replace("__DATA_JSON__", data_json)
