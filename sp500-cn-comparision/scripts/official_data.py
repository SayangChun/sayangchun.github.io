# -*- coding: utf-8 -*-
"""
标普500（市值加权）场内 ETF/LOF 与场外人民币份额：官方数据抓取与溢价计算
================================================================================
数据源原则：以基金公司公告 PDF 原文、天天基金官方净值披露接口（lsjz / pingzhongdata）、
F10 基本概况（费率/规模/成立日/业绩基准）、腾讯交易所行情（场内实时价与日 K 收盘价）、
标普500指数日线（东财 100.SPX，与腾讯 usINX 交叉核对）、在岸人民币 USDCNY（腾讯）为准。
参考站 ibyteai 的溢价序列只用于自动交叉核对，不作为主数据源。

溢价口径（关键：FSRQ=d 的 QDII 单位净值对应「美东 d 日收盘」，发生在北京 d+1 日凌晨）：
  1. aligned（默认历史口径）：A股收盘价(t) ÷ FSRQ 严格早于 t 的最近单位净值 - 1
     —— 对齐「昨夜已收盘美股」的精确净值锚点，不含未来函数（事后用已披露净值精确计算）。
  2. book（账面静态口径近似）：A股收盘价(t) ÷ 次新 FSRQ 单位净值 - 1
     —— 近似 A股 t 日 15:00 收盘时投资者 App 上能看到的最新已披露净值（含昨夜美股涨跌未入账的错位）。
  3. 实时修正溢价（顶部卡片，不进历史收盘曲线）：
     现价 ÷ 估算净值 - 1，估算净值 = 最新净值 × (最近已收盘美股 SPX ÷ 净值日 SPX) × (最新 USD/CNY ÷ 净值日 USDCNY)。
     美股休市时（如圣诞节）该式即精确锚点；美股盘中未收盘段另列 ES 期货涨跌供参考，不混进主指标。

用法：python scripts/official_data.py
输出：data/funds_premium.json（无实质变化时不重写）、更新 data/subscribe_status.json、
      维护增量公告缓存 data/official_ann_cache.json。
"""
import bisect
import hashlib
import io
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(ROOT, "data", "funds_premium.json")
SUB_JSON = os.path.join(ROOT, "data", "subscribe_status.json")
CACHE_JSON = os.path.join(ROOT, "data", "official_ann_cache.json")

BJT = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

def log(msg):
    print("[%s] %s" % (datetime.now(BJT).strftime("%H:%M:%S"), msg), flush=True)


# ---------------------------------------------------------------- 产品池（已核业绩基准/F10 跟踪标的）
# 仅跟踪「标普500市值加权指数」。排除美元份额（币种不同）与标普等权重/油气/消费/信息科技/生物科技/标普100。
LISTED = [
    {"code": "513500", "sym": "sh513500", "name": "博时标普500ETF", "short": "博时ETF",
     "kind": "ETF", "exchange": "SH", "color": "#2563eb", "family": "博时"},
    {"code": "513650", "sym": "sh513650", "name": "南方标普500ETF", "short": "南方ETF",
     "kind": "ETF", "exchange": "SH", "color": "#0d9488", "family": "南方"},
    {"code": "159655", "sym": "sz159655", "name": "华夏标普500ETF", "short": "华夏ETF",
     "kind": "ETF", "exchange": "SZ", "color": "#d97706", "family": "华夏"},
    {"code": "159612", "sym": "sz159612", "name": "国泰标普500ETF", "short": "国泰ETF",
     "kind": "ETF", "exchange": "SZ", "color": "#7c3aed", "family": "国泰"},
    {"code": "161125", "sym": "sz161125", "name": "易方达标普500LOF", "short": "易方达LOF",
     "kind": "LOF", "exchange": "SZ", "color": "#db2777", "family": "易方达"},
]

PDF_BASE = "https://pdf.dfcfw.com/pdf/H2_%s_1.pdf"


def ann_url(aid):
    return PDF_BASE % aid


# 场外人民币份额候选配置；purchase/sip 规则为人工逐条核读基金公司公告 PDF 后的基线（附公告 ID 与生效日）。
# lsjz 接口的 SGZT/SHZT 每次实时拉取并列展示；若接口检测到更晚的新业务公告，会再叠加醒目提醒。
OTC_SHARES = [
    {"code": "017641", "short": "摩根A", "share": "A", "family": "摩根",
     "full_hint": "摩根标普500指数(QDII)人民币A", "target_etf": None,
     "rule_status": "代销限额 1 元/日；直销暂停", "limit_num": 1, "limit_scope": "代销",
     "rule_detail": "申购（含定投及转换转入）按单账户单份额单日累计：代销机构合计限额 1 元（超额部分管理人有权拒绝），直销机构暂停申购。",
     "sip_rule": "代销限额内可定投（计入 1 元总额度）；直销暂停",
     "eff_date": "2026-12-18", "ann_id": "AN202612171832825313",
     "ann_title": "摩根基金关于旗下部分基金调整申购、定期定额投资及转换转入业务限制规则的公告"},
    {"code": "019305", "short": "摩根C", "share": "C", "family": "摩根",
     "full_hint": "摩根标普500指数(QDII)人民币C", "target_etf": None,
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "12-18 起全部渠道暂停申购（含定投及转换转入），此前 A/C 同限 10 元的规则已被本规则覆盖。",
     "sip_rule": "暂停定投", "eff_date": "2026-12-18", "ann_id": "AN202612171832825313",
     "ann_title": "摩根基金关于旗下部分基金调整申购、定期定额投资及转换转入业务限制规则的公告"},

    {"code": "050025", "short": "博时联接A", "share": "A", "family": "博时",
     "full_hint": "博时标普500ETF联接A", "target_etf": "513500",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-05-11 起暂停申购、转换转入、定期定额投资（2026-05-08 公告）。",
     "sip_rule": "暂停定投", "eff_date": "2026-05-11", "ann_id": "AN202605081822057674",
     "ann_title": "博时标普500ETF联接基金A、C两类份额暂停申购、转换转入、定期定额投资业务公告"},
    {"code": "006075", "short": "博时联接C", "share": "C", "family": "博时",
     "full_hint": "博时标普500ETF联接C", "target_etf": "513500",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-05-11 起暂停申购、转换转入、定期定额投资（2026-05-08 公告）。",
     "sip_rule": "暂停定投", "eff_date": "2026-05-11", "ann_id": "AN202605081822057674",
     "ann_title": "博时标普500ETF联接基金A、C两类份额暂停申购、转换转入、定期定额投资业务公告"},
    {"code": "018738", "short": "博时联接E", "share": "E", "family": "博时",
     "full_hint": "博时标普500ETF联接E(人民币)", "target_etf": "513500",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-08-19 起 E 类暂停申购、转换转入、定期定额投资（此前 5-08 公告 E 类未暂停，后被 8-19 公告暂停）。博时 2026-12-30 公告再次明确自 2027-01-01 起 E 类继续暂停申购、转换转入、定投，赎回与转换转出正常（与既有暂停状态一致）。",
     "sip_rule": "暂停定投", "eff_date": "2026-08-19", "ann_id": "AN202608191828129205",
     "ann_title": "博时标普500ETF联接基金E类份额暂停申购、转换转入、定期定额投资业务公告",
     "extra_url": ann_url("AN202612301833336303")},
    {"code": "031837", "short": "博时联接T", "share": "T", "family": "博时",
     "full_hint": "博时标普500ETF联接T(人民币)", "target_etf": "513500", "advisory_only": True,
     "rule_status": "暂停申购（投顾T类）", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "T 类为投顾业务专属份额（2026-12-07 生效）：12-07 起初始不开申购，12-15 短暂开放，12-16 起再次暂停申购（赎回正常）。恢复时间另行公告。",
     "sip_rule": "12-04 开通公告中 T 类定投一栏即为「否」，后续开放安排以公告为准",
     "eff_date": "2026-12-16", "ann_id": "AN202612151832714678",
     "ann_title": "博时标普500ETF联接基金T类份额暂停申购业务公告",
     "extra_url": ann_url("AN202612041832358969"),
     "fee_note": "标准销售服务费 0.20%；2026-12-07 至 2026-12-31（含）推广期优惠至 0%（12-04 公告）；直销及销售子公司计提部分赎回时返还。仅投顾渠道可买。",
     "promo_fee_rate": 0.0},

    {"code": "161125", "short": "易方达LOF场外A", "share": "A", "family": "易方达",
     "full_hint": "易方达标普500指数人民币A（LOF，场内外同码）", "target_etf": "161125",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-03-19 起 A/C 人民币份额暂停申购及定期定额投资，赎回照常；场内二级市场份额（161125）照常实时交易。",
     "sip_rule": "暂停定投", "eff_date": "2026-03-19", "ann_id": "AN202603181820618457",
     "ann_title": "易方达标普500指数证券投资基金(LOF)暂停申购及定期定额投资业务的公告"},
    {"code": "012860", "short": "易方达LOF场外C", "share": "C", "family": "易方达",
     "full_hint": "易方达标普500指数人民币C（LOF联接属性份额）", "target_etf": "161125",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-03-19 起 A/C 人民币份额暂停申购及定期定额投资，赎回照常。",
     "sip_rule": "暂停定投", "eff_date": "2026-03-19", "ann_id": "AN202603181820618457",
     "ann_title": "易方达标普500指数证券投资基金(LOF)暂停申购及定期定额投资业务的公告"},

    {"code": "007721", "short": "天弘FOF A", "share": "A", "family": "天弘",
     "full_hint": "天弘标普500发起(QDII-FOF)A", "target_etf": None,
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-09-21 起 A、C 类暂停申购及定期定额投资（9-01 曾短暂恢复并限 100 元，9-18 公告再度暂停）。",
     "sip_rule": "暂停定投", "eff_date": "2026-09-21", "ann_id": "AN202609181829580336",
     "ann_title": "天弘标普500发起(QDII-FOF)A类、C类基金份额暂停申购及定期定额投资业务的公告"},
    {"code": "007722", "short": "天弘FOF C", "share": "C", "family": "天弘",
     "full_hint": "天弘标普500发起(QDII-FOF)C", "target_etf": None,
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2026-09-21 起 A、C 类暂停申购及定期定额投资。",
     "sip_rule": "暂停定投", "eff_date": "2026-09-21", "ann_id": "AN202609181829580336",
     "ann_title": "天弘标普500发起(QDII-FOF)A类、C类基金份额暂停申购及定期定额投资业务的公告"},
    {"code": "022523", "short": "天弘FOF D", "share": "D", "family": "天弘",
     "full_hint": "天弘标普500发起(QDII-FOF)D", "target_etf": None,
     "rule_status": "限大额：100 元/日", "limit_num": 100, "limit_scope": "全部渠道（基金限额）",
     "rule_detail": "9-18 公告明确 D 类不随 A/C 暂停，继续按 9-01 规则限制：单笔 100 元以上（不含 100 元）暂停，单账户单日累计不得超过 100 元，超限管理人有权拒绝。",
     "sip_rule": "定投同样计入 100 元/日上限", "eff_date": "2026-09-21", "ann_id": "AN202609181829580336",
     "ann_title": "天弘标普500发起(QDII-FOF)A类、C类暂停申购公告（第3款明确D类100元限额）",
     "extra_url": ann_url("AN202609011828844257")},
    {"code": "031530", "short": "天弘FOF T", "share": "T", "family": "天弘",
     "full_hint": "天弘标普500发起(QDII-FOF)T", "target_etf": None, "advisory_only": True,
     "rule_status": "限大额：1,000 元/日（投顾T类）", "limit_num": 1000, "limit_scope": "全部渠道（基金限额）",
     "rule_detail": "T 类为投顾业务专属份额（2026-11-30 增设，仅通过基金投顾业务渠道申购）。11-30 增设公告限额表：自 12-01 起单笔 1000 元以上（不含 1000 元）暂停申购（含定投），单账户单日累计不超过 1000 元（原文边界括号表述为「不含1000元」，实际卡控以渠道校验为准）。lsjz 显示「限制大额申购」。",
     "sip_rule": "定投同样计入 1,000 元/日上限（且须投顾渠道支持）",
     "eff_date": "2026-12-01", "ann_id": "AN202611301832171556",
     "ann_title": "天弘基金关于旗下基金增设T类基金份额的公告（附T类限额表）",
     "extra_url": ann_url("AN202612011832237153"),
     "fee_note": "管理费 0.36% + 托管 0.20% + 标准销售服务费 0.20%；通过基金管理人直销申购不收取销售服务费（产品资料概要）。仅投顾渠道可买。增设初期按主代码 A 净值披露，故单位净值与 A 相同。"},

    {"code": "018064", "short": "华夏联接A", "share": "A", "family": "华夏",
     "full_hint": "华夏标普500ETF发起式联接(QDII)A人民币", "target_etf": "159655",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2025-11-24 起人民币 A/C 暂停申购及定期定额申购；后续仅有直销电子交易平台的限制/暂停公告，全渠道暂停状态未解除。",
     "sip_rule": "暂停定投", "eff_date": "2025-11-24", "ann_id": "AN202511221785999863",
     "ann_title": "华夏标普500ETF发起式联接(QDII)暂停申购及定期定额申购业务的公告"},
    {"code": "018065", "short": "华夏联接C", "share": "C", "family": "华夏",
     "full_hint": "华夏标普500ETF发起式联接(QDII)C", "target_etf": "159655",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2025-11-24 起人民币 A/C 暂停申购及定期定额申购。",
     "sip_rule": "暂停定投", "eff_date": "2025-11-24", "ann_id": "AN202511221785999863",
     "ann_title": "华夏标普500ETF发起式联接(QDII)暂停申购及定期定额申购业务的公告"},

    {"code": "017028", "short": "国泰联接A", "share": "A", "family": "国泰",
     "full_hint": "国泰标普500ETF发起联接(QDII)A人民币", "target_etf": "159612",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2025-10-17 起 A/C 暂停申购、定期定额投资。部分第三方网页仍显示旧的「上限 1 万元」（10-15 旧限额公告残留），已被 10-17 暂停公告覆盖。",
     "sip_rule": "暂停定投", "eff_date": "2025-10-17", "ann_id": "AN202510171763661096",
     "ann_title": "国泰标普500ETF发起联接(QDII)暂停申购、定期定额投资业务的公告"},
    {"code": "017030", "short": "国泰联接C", "share": "C", "family": "国泰",
     "full_hint": "国泰标普500ETF发起联接(QDII)C人民币", "target_etf": "159612",
     "rule_status": "暂停申购及定投", "limit_num": 0, "limit_scope": "全部渠道",
     "rule_detail": "2025-10-17 起 A/C 暂停申购、定期定额投资（覆盖 10-15 的 1 万元限额旧规）。",
     "sip_rule": "暂停定投", "eff_date": "2025-10-17", "ann_id": "AN202510171763661096",
     "ann_title": "国泰标普500ETF发起联接(QDII)暂停申购、定期定额投资业务的公告"},
]

# 只统计普通个人投资者可买的份额：排除仅限基金投顾渠道申购的 T 类（031837、031530），共 14 只场外份额
OTC_SHARES = [x for x in OTC_SHARES if x.get("share") != "T"]

# ---------------------------------------------------------------- 2027-01-01 费率基线（逐份核读 PDF 原文）
# 背景：为落实《公开募集证券投资基金销售费用管理规定》及配套《通知》，各公司于 2026-12-26~31 发布修订公告，
# 新基金合同/招募说明书/产品资料概要自 2027-01-01 起生效（一年过渡期届满）。
# 为什么不能只信 F10：
#   1) F10 更新滞后：截至 2027-01-02，019305（摩根C）F10 仍显 0.30%（合同已改 0.20%），022523（天弘D）F10 仍显 0.25%（已改 0.20%）；
#   2) F10 把「优惠价」当费率展示：018738（博时联接E）F10 显 0.01%，而合同档自 2023 年起始终为 0.10%，
#      0.01% 是优惠价且未列入博时 12-30 取消优惠公告（16 只）名单，博时官网仍标示优惠后 0.01%。
# 因此下方同时固化 service_fee_std（合同档）与 service_fee_now（当前执行档，默认等于合同档）；
# 未来若发布新费率公告，脚本下方「费率新规自动监测」会亮红字提醒人工复核本表，避免被 F10 静默覆盖或漏更。
FEE_CHECKED_DATE = "2027-01-02"
FEE_EFF_DATE = "2027-01-01"

_EX_LINK = "联接投自家目标 ETF 部分免征本层管托费。"
_EX_DIRECT = "直接持股指数基金，单层收管托费。"
_EX_LOF = "LOF 直接持股（非联接基金），单层收管托费；C 类为同一只基金的 C 份额。"
_EX_FOF = "QDII-FOF 投资全市场基金，无目标 ETF 管托豁免（底层费用已从净值扣除）。"

_LISTED_COMMON_RED = "ETF 一级市场申赎按交易所及代办券商规则执行；二级市场交易佣金以证券公司实际收取为准（不是二级市场买卖佣金调整）。"

LISTED_FEE_INFO = {
    "513500": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612251833147773", "fee_ann_label": "费率公告",
        "fee_note": "管理费 0.60% + 托管费 0.20% 合同费率未变；一级市场申购、赎回代办券商佣金上限自 2027-01-01 起调整为不超过 0.3%。",
        "sub_fee_text": "ETF 一级申购通过申购赎回代理券商办理，佣金不超过 0.3%（2027-01-01 起）；二级市场买入按券商交易佣金。",
        "red_fee_text": "ETF 一级赎回代办券商佣金不超过 0.3%（2027-01-01 起，具体标准以代办券商规则为准）；二级市场卖出按券商交易佣金。",
        "rebate_text": _EX_DIRECT + "业绩比较基准仅规范表述，要素与权重未实质变更。",
    },
    "513650": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612281833233280", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60% + 托管费 0.15% 合同费率未变；2026-12 更新概要载明申购、赎回代理券商佣金标准不超过 0.2%。",
        "sub_fee_text": "ETF 一级申购代理券商佣金不超过 0.2%（2026-12 更新概要）；二级市场买入按券商交易佣金。",
        "red_fee_text": "ETF 一级赎回代理券商佣金不超过 0.2%（2026-12 更新概要）；二级市场卖出按券商交易佣金。",
        "rebate_text": _EX_DIRECT + "概要中「运作综合费率（年化）0.76%」含审计费、信息披露费等固定费用摊算，非管托费率上调。",
    },
    "159655": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612301833396861", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60% + 托管费 0.15% 合同费率未变；一级市场申购赎回代理机构佣金上限不超过 0.3%。",
        "sub_fee_text": "ETF 一级申购代理机构佣金不超过 0.3%（2026-12-30 编制概要）；二级市场买入按券商交易佣金。",
        "red_fee_text": "ETF 一级赎回代理机构佣金不超过 0.3%；二级市场卖出按券商交易佣金。",
        "rebate_text": _EX_DIRECT + "概要中「运作综合费率（年化）0.76%」含审计费、信披费摊算，非管托费率上调。",
    },
    "159612": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612311833523434", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60% + 托管费 0.15% 合同费率未变；一级市场申赎代理券商佣金上限不超过 0.30%（含交易所、登记机构费用）。",
        "sub_fee_text": "ETF 一级申购代理券商佣金不超过 0.30%（含交易所、登记机构相关费用）；二级市场买入按券商交易佣金。",
        "red_fee_text": "ETF 一级赎回代理券商佣金不超过 0.30%（含交易所、登记机构相关费用）；二级市场卖出按券商交易佣金。",
        "rebate_text": _EX_DIRECT + "概要中「运作综合费率（年化）0.78%」含审计费、信披费摊算，非管托费率上调。",
    },
    "161125": {
        "mgmt_fee": 0.80, "cust_fee": 0.20, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612281833225396", "fee_ann_label": "费率公告",
        "fee_note": "管理费 0.80% + 托管费 0.20% 不变；2027-01-01 起场内申购费率不再执行 0，调整为与场外一致（易方达费率公告（二）第 3 款及附件一）。",
        "sub_fee_text": "自 2027-01-01 起场内 A 类人民币申购费率与场外一致：M<500 万元 0.30%、M≥500 万元 1000 元/笔（原场内申购费率为 0 的 LOF 同步调整；按通过其他销售机构场内申购口径）。",
        "red_fee_text": "场内、场外 A 类人民币赎回费率相同：个人持有 0–6 天 1.50%、≥7 天 0.00%（机构 7–29 天 1.00%、30–179 天 0.50%、≥180 天 0%）。二级市场买入 LOF 份额按公告以 2027-01-04（T+1 确认）/ 2027-01-05（T+2 确认）为界适用新旧孰低或新费率。",
        "rebate_text": _EX_LOF + "二级市场买入后赎回才涉及上述赎回费；二级市场卖出只收券商交易佣金。",
    },
}

OTC_FEE_INFO = {
    "017641": {
        "mgmt_fee": 0.50, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612311833444289", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.50%、托管费 0.15%、A 类销售服务费 0% 均未变；A 类代销申购费上限档位调整为 0.30%，个人赎回满 7 天免赎回费。",
        "sub_fee_text": "代销机构 M<1000 万元 0.30%、M≥1000 万元 1000 元/笔；通过基金管理人（直销）申购不收取申购费。",
        "red_fee_text": "个人持有 7 日以内 1.5%、≥7 日 0%（非个人 7–30 日 1%、30–180 日 0.5%、≥180 日 0%）；2027 前申购存量份额按新旧赎回费率孰低。",
        "rebate_text": "A 类不收销售服务费；" + _EX_DIRECT,
    },
    "019305": {
        "mgmt_fee": 0.50, "cust_fee": 0.15, "service_fee_std": 0.20,
        "fee_ann_id": "AN202612311833444292", "fee_ann_label": "概要PDF",
        "fee_note": "C 类销售服务费合同费率 0.30% → 0.20%（2027-01-01 起），并自 2027-01-01 起取消旗下销售服务费费率优惠活动（摩根 12-31 公告）。天天基金 F10 曾滞后显示 0.30%，本页以 12-31 送出概要与更新招募书 0.20% 为准。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人持有 7 日以内 1.5%、≥7 日 0%（非个人 7–30 日 1%、30–180 日 0.5%、≥180 日 0%）；2027 前申购存量份额按新旧赎回费率孰低。",
        "rebate_text": "销服费先收后返：直销自 2027-01-01 起计提部分于赎回或合同终止时返还；代销自 2027-01-01 起且持续持有超过一年（365 天）后继续计提的部分返还（招募书口径）。" + _EX_DIRECT,
    },
    "050025": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612291833274812", "fee_ann_label": "招募书",
        "fee_note": "管理费 0.60%、托管费 0.20%、A 类销服费 0% 不变；A 类代销申购费上限调至 0.30% 档，个人赎回满 7 天免费（原 A 类 7 日–2 年 0.50% 等下调）。",
        "sub_fee_text": "其他销售机构 M<500 万元 0.30%、M≥500 万元 1000 元/笔；直销渠道（含销售子公司）申购不收申购费。",
        "red_fee_text": "个人持有 <7 日 1.50%、≥7 日 0.00%（机构 7–30 日 1.00%、30–180 日 0.50%、≥180 日 0.00%）；2027-01-01 前申购存量按新旧费率孰低。原赎回费优惠活动 2026-12-31 结束，赎回费全额计入基金财产。",
        "rebate_text": "A 类不收销售服务费；" + _EX_LINK,
    },
    "006075": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.20,
        "fee_ann_id": "AN202612291833274812", "fee_ann_label": "招募书",
        "fee_note": "C 类销售服务费合同费率 0.35% → 0.20%（2027-01-01 起新合同及招募书）；管理费 0.60%、托管费 0.20% 不变。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人持有 <7 日 1.50%、≥7 日 0.00%（机构 7–30 日 1.00%、30–180 日 0.50%、≥180 日 0.00%）；存量份额赎回按新旧费率孰低。",
        "rebate_text": "销服费先收后返：直销保有份额自 2027-01-01 起计提部分返还；其他销售机构持续持有超过 365 天的部分（01-01 前已满一年的自 01-01 起计提部分）返还。" + _EX_LINK,
    },
    "018738": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.10, "service_fee_now": 0.01,
        "fee_ann_url": "https://www.bosera.com/fund/018738.html", "fee_ann_label": "官网费率",
        "fee_note": "合同档销售服务费始终为 0.10%；0.01% 是 2023-07-03 起的费率优惠（非合同费率）。博时 12-30《取消销售服务费率优惠的公告》仅列 16 只债券/红利 C 类份额，不含本 E 类；2027-01-02 博时官网费率页仍注明「原 0.10% 折后 0.01%」，F10 亦显示 0.01%。故当前执行档按 0.01% 列示（合计 0.81%），合同名义档为 0.10%（合同合计 0.90%），优惠后续去留以博时另行公告为准。",
        "sub_fee_text": "E 类不收取申购费（0%）；自 2027-01-01 起继续暂停申购（基线自 2026-08-19 已暂停），存量可正常赎回。",
        "red_fee_text": "个人持有 N<7 天 1.50%、N≥7 天 0.00%（机构 N<7 天 1.50%、7–30 天 1.00%、30 天–6 个月 0.50%、≥6 个月 0%，见博时官网实时费率表）；存量按新旧孰低。",
        "rebate_text": "销服费返还：直销保有份额自 2027-01-01 起计提部分全额返还；其他销售机构持续持有超过 365 天后继续计提的部分返还。" + _EX_LINK,
    },
    "161125": {
        "mgmt_fee": 0.80, "cust_fee": 0.20, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612301833405892", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.80%、托管费 0.20%、A 类销服费 0% 不变；A 类场外代销申购费上限调至 0.30% 档，个人赎回满 7 天免费。",
        "sub_fee_text": "其他销售机构场外申购 A 类人民币 M<500 万元 0.30%、M≥500 万元 1000 元/笔；通过基金管理人或其基金销售子公司场外申购不收申购费（场内申购规则见场内行说明）。",
        "red_fee_text": "个人持有 0–6 天 1.50%、≥7 天 0.00%（机构 7–29 天 1.00%、30–179 天 0.50%、≥180 天 0%）；2026-12-31 前申购存量按新旧费率孰低。",
        "rebate_text": "A 类不收销售服务费；" + _EX_LOF,
    },
    "012860": {
        "mgmt_fee": 0.80, "cust_fee": 0.20, "service_fee_std": 0.20,
        "fee_ann_id": "AN202612281833225396", "fee_ann_label": "费率公告",
        "fee_note": "C 类销售服务费合同费率 0.35% → 0.20%（易方达 12-29 费率公告对照表第 124 项明示）；管理费 0.80%、托管费 0.20% 不变。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人持有 0–6 天 1.50%、≥7 天 0.00%（机构 7–29 天 1.00%、30–179 天 0.50%、≥180 天 0%）；2026-12-31 前申购存量按新旧费率孰低。",
        "rebate_text": "销服费返还：通过基金管理人或其基金销售子公司投资计提的销服费、其他销售机构持续持有超过一年（365 天）后继续计提的销服费，按规定在赎回或合同终止时返还（转换转出时划转至转入基金）。" + _EX_LOF,
    },
    "007721": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.0,
        "fee_ann_id": "AN202701011833546652", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60%、托管费 0.20%、A 类销服费 0% 不变；A 类代销申购费由 1.00% 档降至 0.30% 档，个人赎回满 7 天免费（原 7–180 天 0.50%、180–365 天 0.25%）。",
        "sub_fee_text": "其他销售机构 M<500 万元 0.30%、M≥500 万元 1000 元/笔；通过基金管理人（直销）申购不收取申购费。",
        "red_fee_text": "个人 N<7 天 1.50%、≥7 天 0%（机构 7–30 天 1.00%、30–180 天 0.50%、≥180 天 0%）；2027-01-01 前投资存量按原费率与调整后的孰低收取。",
        "rebate_text": "A 类不收销售服务费；" + _EX_FOF + "天弘公告明确本次涉及修订销售费率的存量基金自 2027-01-01 起取消原销售服务费、赎回费费率优惠。",
    },
    "007722": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.20,
        "fee_ann_id": "AN202701011833546651", "fee_ann_label": "概要PDF",
        "fee_note": "C 类销售服务费合同费率 0.25% → 0.20%（2027-01-01 生效招募书及 01-01 送出概要均为 0.20%，旧概要与旧合同为 0.25%）；管理 0.60%、托管 0.20% 不变。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人 N<7 天 1.50%、N≥7 天 0%（C 类原满 7 天已为 0%；机构 7–30 天 1.00%、30–180 天 0.50%、≥180 天 0%）；存量按新旧孰低。",
        "rebate_text": "销服费先收后返：直销自 2027-01-01 起计提部分、其他销售机构持续持有超 365 天后继续计提部分（01-01 前已满一年的自 01-01 起）在赎回或合同终止时返还。" + _EX_FOF,
    },
    "022523": {
        "mgmt_fee": 0.60, "cust_fee": 0.20, "service_fee_std": 0.20,
        "fee_ann_id": "AN202701011833546650", "fee_ann_label": "概要PDF",
        "fee_note": "D 类销售服务费合同费率 0.25% → 0.20%（2027-01-01 生效招募书及 01-01 送出概要均为 0.20%；天天基金 F10 截至 2027-01-02 仍滞后显示 0.25%，本页已按 PDF 覆盖）；管理 0.60%、托管 0.20% 不变。",
        "sub_fee_text": "D 类不收取申购费（0%）。",
        "red_fee_text": "个人 N<7 天 1.50%、N≥7 天 0%（原 D 类 7–30 天 1.00% 降至 0%；机构 7–30 天 1.00%、30–180 天 0.50%、≥180 天 0%）；存量按新旧费率孰低。",
        "rebate_text": "销服费先收后返：直销自 2027-01-01 起计提部分、其他销售机构持续持有超 365 天后继续计提部分（01-01 前已满一年的自 01-01 起）在赎回或合同终止时返还。" + _EX_FOF,
    },
    "018064": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202612311833437952", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60%、托管费 0.15%、A 类销服费 0% 不变；A 类其他代销申购费降至 0.30% 档，个人赎回满 7 天免费。",
        "sub_fee_text": "除华夏财富外的其他代销机构 M<1000 万元 0.30%、M≥1000 万元 1000 元/笔；通过基金管理人直销机构或华夏财富（销售子公司）申购不收前后端申购费。",
        "red_fee_text": "个人 N<7 天 1.50%、N≥7 天 0.00%（机构 7–30 天 1.00%、30–180 天 0.50%、≥180 天 0%）；2027 前认购/申购存量按新旧赎回费率孰低。赎回费全额计入基金财产。",
        "rebate_text": "A 类不收销售服务费；" + _EX_LINK,
    },
    "018065": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.20,
        "fee_ann_id": "AN202612311833437951", "fee_ann_label": "概要PDF",
        "fee_note": "C 类销售服务费合同费率 0.30% → 0.20%（12-31 送出概要与 12-29 招募书均为 0.20%）；管理 0.60%、托管 0.15% 不变。概要注④明确该费率为最新合同费率、不含费率优惠。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人 N<7 天 1.50%、N≥7 天 0.00%（机构 7–30 天 1.00%、30–180 天 0.50%、≥180 天 0%）；存量份额按新旧赎回费率孰低。",
        "rebate_text": "销服费返还：通过基金管理人直销机构或华夏财富持有的份额计提销服费按合同/公告规则返还；其他代销机构持续持有超一年（365 天）后继续计提部分于赎回或合同终止时返还。" + _EX_LINK,
    },
    "017028": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.0,
        "fee_ann_id": "AN202701011833545740", "fee_ann_label": "概要PDF",
        "fee_note": "管理费 0.60%、托管费 0.15%、A 类销服费 0% 不变；A 类代销申购费调至 0.30% 上限分档（100 万以上固定 100 元/笔为 2027 招募书原文），个人赎回满 7 天免费。",
        "sub_fee_text": "其他销售机构 M<50 万元 0.30%、50 万元≤M<100 万元 0.20%、M≥100 万元按笔收取 100 元/笔（招募书 2027 年第一号原文）；直销机构申购不支付申购费。",
        "red_fee_text": "个人 N<7 日 1.50%、N≥7 日 0.00%（机构 7–30 日 1.00%、30–180 日 0.50%、≥180 日 0.00%）；2026-12-31 及之前申购存量赎回按本次修订前后费率较低值收取，赎回费全额计入基金财产。",
        "rebate_text": "A 类不收销售服务费；" + _EX_LINK,
    },
    "017030": {
        "mgmt_fee": 0.60, "cust_fee": 0.15, "service_fee_std": 0.20,
        "fee_ann_id": "AN202701011833546098", "fee_ann_label": "概要PDF",
        "fee_note": "C 类销售服务费合同费率 0.30% → 0.20%（01-01 送出概要与 2027 第一号招募书均为 0.20%）；管理 0.60%、托管 0.15% 不变。",
        "sub_fee_text": "C 类不收取申购费（0%）。",
        "red_fee_text": "个人 N<7 日 1.50%、N≥7 日 0.00%（机构 7–30 日 1.00%、30–180 日 0.50%、≥180 日 0.00%）；存量份额赎回按新旧费率较低值收取。",
        "rebate_text": "销服费先收后返：直销机构计提的销服费、其他销售机构持续持有超一年（365 天）后继续计提的销服费，在赎回或合同终止时随赎回款（或清算款）一并返还。" + _EX_LINK,
    },
}


SVC_CHANGE_SHORT = {
    "017641": "0%（不变）", "019305": "0.30% → 0.20%", "050025": "0%（不变）",
    "006075": "0.35% → 0.20%", "018738": "合同 0.10% / 优惠执行 0.01%",
    "161125": "0%（不变）", "012860": "0.35% → 0.20%",
    "007721": "0%（不变）", "007722": "0.25% → 0.20%", "022523": "0.25% → 0.20%",
    "018064": "0%（不变）", "018065": "0.30% → 0.20%",
    "017028": "0%（不变）", "017030": "0.30% → 0.20%",
}


def build_fee_fields(f10_before, code, kind):
    """用官方 PDF 核定的费率基线覆盖 F10 滞后值/优惠价混用值，返回应合并进输出行的费率字段与差异说明。"""
    info = (LISTED_FEE_INFO if kind == "listed" else OTC_FEE_INFO).get(code)
    if not info:
        return {}, None
    mg = info["mgmt_fee"]
    cu = info["cust_fee"]
    s_std = info["service_fee_std"]
    s_now = info.get("service_fee_now", s_std)
    f10_diffs = []
    for key, ref in (("mgmt_fee", mg), ("cust_fee", cu), ("service_fee", s_std)):
        fv = (f10_before or {}).get(key)
        # ETF 无销服费，F10 常返回 None，与合同档 0.0 视为一致
        if fv is None and key == "service_fee" and ref == 0.0:
            continue
        if fv is None or abs(fv - ref) > 1e-9:
            f10_diffs.append("%s(%s)%s F10=%s vs PDF核定=%s" % (code, kind, key, fv, ref))
    fields = {
        "mgmt_fee": mg, "cust_fee": cu,
        "service_fee": s_std,
        "service_fee_std": s_std,
        "service_fee_now": s_now,
        "fee_std_total": round(mg + cu + s_std, 4),
        "fee_now_total": round(mg + cu + s_now, 4),
        "fee_change_short": (SVC_CHANGE_SHORT.get(code, "") if kind == "otc" else "管托不变"),
        "fee_eff_date": FEE_EFF_DATE,
        "fee_checked_date": FEE_CHECKED_DATE,
        "fee_ann_url": info.get("fee_ann_url") or ann_url(info["fee_ann_id"]),
        "fee_ann_label": info.get("fee_ann_label") or "费率文件",
        "fee_note": info["fee_note"],
        "sub_fee_text": info["sub_fee_text"],
        "red_fee_text": info["red_fee_text"],
        "rebate_text": info["rebate_text"],
    }
    return fields, ("; ".join(f10_diffs) if f10_diffs else None)


# 未来费率调整公告自动监测（已核读 2027 批次已在 KNOWN_RULE_IDS 与 FEE_EFF_DATE 日期边界内排除）
FEE_RULE_TITLE = re.compile(
    r"(调整|下调|降低|调低)[^。]{0,20}(管理费率|托管费率|销售服务费率|销售服务费|管理费用|托管费用|销售费用|费率标准|费率)"
    r"|(管理费率|托管费率|销售服务费率|销售服务费)[^。]{0,12}(调整|下调|降低|调低|变更)"
    r"|取消[^。]{0,15}销售服务费[^。]{0,10}优惠")
FEE_RULE_NOISE = re.compile(
    r"节假日|休市|系统|停机|维护|升级|银行卡|港股通|季度报告|年度报告|中期报告|基金经理|高级管理人员|"
    r"风险提示|停牌|复牌|费率优惠及停止|平台.*优惠|转换补差")


def find_new_fee_candidates(jjgg_items, since_date, code):
    """筛出晚于费率基线生效日的费率调整公告候选（宁可在「旗下部分基金」泛公告上提醒人工核读，不漏报真降费/涨价）。"""
    out = []
    for a in jjgg_items or []:
        if a["id"] in KNOWN_RULE_IDS or a["date"] < since_date:
            continue
        t = a["title"]
        if FEE_RULE_NOISE.search(t) or not FEE_RULE_TITLE.search(t):
            continue
        # 排除仅针对非本跟踪方向的明显无关行业/主题基金专属公告
        if "标普" not in t and "旗下" not in t and "部分基金" not in t:
            continue
        out.append(a)
        if len(out) >= 2:
            break
    return out


def verify_fee_candidates(cands):
    out = []
    for a in cands:
        pdf = cached_pdf(a["id"])
        ptxt = re.sub(r"\s+", "", pdf.get("text") or "")
        if ptxt and "标普" in a["title"] and "标普" not in ptxt:
            continue
        out.append({"date": a["date"], "title": a["title"], "url": a["url"],
                    "id": a["id"], "kind": "fee", "snippet": ""})
    return out


ALL_OTC_BY_CODE = {x["code"]: x for x in OTC_SHARES}
LISTED_BY_CODE = {x["code"]: x for x in LISTED}
ALL_META_CODES = list(dict.fromkeys([x["code"] for x in LISTED] + [x["code"] for x in OTC_SHARES]))
UNIVERSE_SET = set(ALL_META_CODES)

# 已人工核读、不触发「未知新规」提醒的公告 ID
KNOWN_RULE_IDS = {
    "AN202612171832825313", "AN202605081822057674", "AN202608191828129205",
    "AN202612151832714678", "AN202612141832680470", "AN202612041832358969",
    "AN202611291832156862", "AN202603181820618457", "AN202609181829580336",
    "AN202609011828844257", "AN202511301832171556", "AN202611301832171556",
    "AN202511221785999863", "AN202510171763661096", "AN202607241827315718",
    "AN202512301811048823", "AN202605291822984235", "AN202604071821035242",
    "AN202603311820889170", "AN202612301833336303",
    # 2027-01-01 销售费用/合同修订批次（已逐份核读并落入下方 FEE 基线，不再重复标红「新规提醒」）
    "AN202612251833147773", "AN202612281833233600", "AN202612281833241426",
    "AN202612301833395632", "AN202612281833225396", "AN202612281833230142",
    "AN202612311833420754", "AN202612281833229290", "AN202612281833241954",
}

RULE_NOISE = re.compile(
    r"节假日|休市|境外主要|非交易日|系统|停机|维护|升级|支付|电子交易|服务提示|港股通|银行卡|"
    r"估值调整|停牌股票|法律文件|托管协议|招募说明书|资料概要|季度报告|年度报告|中期报告|"
    r"基金经理|高级管理人员|费率优惠及停止|债券账户|增值税|印花税|反洗钱|提示性公告\(.*风险")


# ---------------------------------------------------------------- HTTP 与工具
T_START = time.time()


def time_budget_exceeded():
    return (time.time() - T_START) > 210


def http_get(url, referer="", timeout=15, retries=2, binary=False):
    """curl 优先（独立 connect-timeout 防挂死 + 递增退避防并发限流）；urllib 兜底。"""
    cmd_base = ["curl", "-sS", "-L", "--connect-timeout", "8", "--max-time", str(timeout), "-A", UA]
    if referer:
        cmd_base += ["-H", "Referer: " + referer]
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    for i in range(retries):
        try:
            p = subprocess.run(cmd_base + [url], capture_output=True, timeout=timeout + 8)
            if p.returncode == 0 and p.stdout:
                return p.stdout if binary else p.stdout.decode("utf-8", "ignore")
        except Exception:
            pass
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if raw:
                    return raw if binary else raw.decode("utf-8", "ignore")
        except Exception:
            pass
        if i < retries - 1:
            time.sleep(0.8 * (i + 1) + random.random() * 0.5)
    log("GET 多次失败已跳过: %s" % url[:110])
    return b"" if binary else ""


def get_json(url, referer="", **kw):
    txt = http_get(url, referer=referer, **kw)
    if not txt:
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def strip_html(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&")
         .replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", s).strip()


def fmt_date_cn(m, d):
    return "%s-%02d-%02d" % (m, int(d)) if len(m) == 4 else "%02d-%02d" % (int(m), int(d))


def norm_ts_ymd(s):
    s = re.sub(r"\D", "", str(s or ""))
    if len(s) == 14:
        return "%s-%s-%s %s:%s:%s" % (s[0:4], s[4:6], s[6:8], s[8:10], s[10:12], s[12:14])
    return str(s or "")


def a_share_phase(now_bjt):
    hm = now_bjt.hour * 100 + now_bjt.minute
    wd = now_bjt.weekday()
    if wd >= 5:
        return "周末休市"
    if hm < 930:
        return "盘前"
    if 930 <= hm < 1130:
        return "盘中"
    if 1130 <= hm < 1300:
        return "午间休市"
    if 1300 <= hm < 1500:
        return "盘中"
    return "已收盘"


# ---------------------------------------------------------------- 净值 / 费率规模 / 行情
def fetch_pingzhong(code):
    v = str(int(time.time() * 1000)) + str(random.randint(100, 999))
    txt = http_get("https://fund.eastmoney.com/pingzhongdata/%s.js?v=%s" % (code, v),
                   referer="https://fund.eastmoney.com/%s.html" % code)
    nav, acc = {}, {}
    m = re.search(r"Data_netWorthTrend\s*=\s*(\[.*?\]);", txt, re.S)
    if m:
        try:
            for x in json.loads(m.group(1)):
                if x.get("y") is not None:
                    d = datetime.fromtimestamp(x["x"] / 1000, BJT).strftime("%Y-%m-%d")
                    nav[d] = float(x["y"])
        except Exception as e:
            log("pingzhong nav 解析失败 %s: %s" % (code, e))
    mc = re.search(r"Data_ACWorthTrend\s*=\s*(\[.*?\]);", txt, re.S)
    if mc:
        try:
            for p in json.loads(mc.group(1)):
                if isinstance(p, list) and len(p) >= 2 and p[1] is not None:
                    d = datetime.fromtimestamp(p[0] / 1000, BJT).strftime("%Y-%m-%d")
                    acc[d] = float(p[1])
        except Exception:
            pass
    return code, nav, acc


def fetch_lsjz(code):
    url = ("https://api.fund.eastmoney.com/f10/lsjz?fundCode=%s&pageIndex=1&pageSize=6" % code)
    j = get_json(url, referer="https://fundf10.eastmoney.com/jjjz_%s.html" % code)
    rows = ((j or {}).get("Data") or {}).get("LSJZList") or []
    out = []
    for r in rows:
        try:
            out.append({
                "date": r.get("FSRQ"), "nav": float(r.get("DWJZ")),
                "chg": (float(r["JZZZL"]) if r.get("JZZZL") not in (None, "", "--") else None),
                "sgzt": r.get("SGZT"), "shzt": r.get("SHZT"),
            })
        except (TypeError, ValueError):
            continue
    return code, out


def fetch_jbgk(code):
    html = http_get("https://fundf10.eastmoney.com/jbgk_%s.html" % code,
                    referer="https://fundf10.eastmoney.com/")
    def th_td(label):
        m = re.search(r"<th>\s*" + re.escape(label) + r"\s*</th>\s*<td[^>]*>(.*?)</td>", html, re.S)
        return strip_html(m.group(1)) if m else None

    def num_pct(s):
        if not s:
            return None
        m = re.search(r"([\d.]+)\s*%", s)
        return float(m.group(1)) if m else None

    ms = re.search(r"净资产规模：\s*<span>\s*([\d.]+)\s*亿元\s*（截止至：([\d-]+)）\s*</span>", html)
    me = re.search(r"成立日期：\s*<span>([\d-]+)</span>", html)
    mm = re.search(r"基金经理：.*?<a[^>]*>(.*?)</a>", html, re.S)
    mc = re.search(r"管理人：\s*<a[^>]*>(.*?)</a>", html, re.S)
    mt = re.search(r"类型：\s*<span>(.*?)</span>", html, re.S)
    scale_yi = float(ms.group(1)) if ms else None
    scale_date = ms.group(2) if ms else None
    return code, {
        "mgmt_fee": num_pct(th_td("管理费率")),
        "cust_fee": num_pct(th_td("托管费率")),
        "service_fee": num_pct(th_td("销售服务费率")),
        "scale_yi": scale_yi, "scale_date": scale_date,
        "est_date": me.group(1) if me else None,
        "manager": strip_html(mm.group(1)) if mm else None,
        "company": strip_html(mc.group(1)) if mc else None,
        "benchmark": th_td("业绩比较基准"), "target_index": th_td("跟踪标的"),
        "fund_type": strip_html(mt.group(1)) if mt else None,
    }


def fetch_quotes_all():
    syms = [x["sym"] for x in LISTED] + ["hf_ES", "usINX", "whUSDCNY"]
    p = subprocess.run(["curl", "-sS", "--max-time", "25", "-A", UA,
                        "https://qt.gtimg.cn/q=" + ",".join(syms)], capture_output=True)
    btxt = p.stdout.decode("gbk", "ignore")
    quotes = {}
    es, spx_q, fx = {}, {}, {}
    for m in re.finditer(r'v_(\w+)="([^"]*)"', btxt):
        sym, body = m.group(1), m.group(2)
        a = body.split(",") if sym == "hf_ES" else body.split("~")
        if sym == "hf_ES":
            if len(a) > 13 and a[0]:
                es = {"price": float(a[0]), "chg_pct": float(a[1] or 0), "time_raw": a[6],
                      "prev_settle": float(a[7]) if a[7] else None, "date": a[12], "name": a[13]}
        elif sym == "usINX":
            if len(a) > 32 and a[3]:
                spx_q = {"close": float(a[3]), "prev_close": float(a[4] or 0), "time": a[30],
                         "chg_pct": float(a[32] or 0)}
        elif sym == "whUSDCNY":
            if len(a) > 13 and a[3]:
                fx = {"price": float(a[3]), "time": norm_ts_ymd(a[5]),
                      "chg_pct": float(a[13] or 0)}
        else:
            if len(a) > 37 and a[3]:
                quotes[sym] = {
                    "price": float(a[3]), "prev_close": float(a[4] or 0),
                    "time": norm_ts_ymd(a[30]), "chg_pct": float(a[32] or 0),
                    "vol_hand": float(a[36] or 0),
                    "amount_wan": float(a[37] or 0),  # 万元
                    "high": float(a[33] or 0) if len(a) > 33 and a[33] else None,
                    "low": float(a[34] or 0) if len(a) > 34 and a[34] else None,
                }
    return quotes, es, spx_q, fx


def _kline_urls(param):
    # web.ifzq.gtimg.cn 偶发被腾讯 WAF 拦截（501 JS 挑战页），proxy.finance.qq.com 同路径更稳定
    return [
        "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get?param=" + param,
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=" + param,
    ]


def fetch_klines(sym, start_year, end_year):
    """腾讯不复权日 K（day 字段，不用 qfq 前复权），分段拉全历史。返回 {date: close}"""
    out = {}
    for y in range(start_year, end_year + 1, 3):
        s = "%d-01-01" % y
        e = "%d-12-31" % min(end_year, y + 2)
        rows = []
        for url in _kline_urls("%s,day,%s,%s,900," % (sym, s, e)):
            j = get_json(url, timeout=15, retries=2)
            node = ((j or {}).get("data") or {}).get(sym) or {}
            rows = node.get("day") or []
            if rows:
                break
        for r in rows:
            try:
                out[r[0]] = float(r[2])
            except (IndexError, ValueError, TypeError):
                pass
        time.sleep(0.25)
    return out


def fetch_spx_daily():
    """标普500现货日收盘：优先腾讯美股指数日 K（usfqkline 带 qfq 参数，返回完整日线），东财 push2his 兜底。"""
    j = None
    for host in ("https://proxy.finance.qq.com/ifzqgtimg", "https://web.ifzq.gtimg.cn"):
        j = get_json(host + "/appstock/app/usfqkline/get?param=usINX,day,,,60,qfq", timeout=15, retries=2)
        if ((j or {}).get("data") or {}).get("usINX"):
            break
    node = ((j or {}).get("data") or {}).get("usINX") or {}
    rows = node.get("day") or node.get("qfqday") or []
    out = {}
    for r in rows:
        try:
            out[r[0]] = float(r[2])
        except (IndexError, ValueError, TypeError):
            pass
    if len(out) >= 10:
        return out
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=100.SPX"
           "&fields1=f1,f2&fields2=f51,f53&klt=101&fqt=0&end=20500101&lmt=40")
    for attempt in range(3):
        j = get_json(url, timeout=15, retries=1)
        for line in (((j or {}).get("data") or {}).get("klines") or []):
            p = line.split(",")
            if len(p) >= 2:
                try:
                    out[p[0]] = float(p[1])
                except ValueError:
                    pass
        if out:
            return out
        time.sleep(2.0 * (attempt + 1))
    return {}


def fetch_fx_daily():
    j = None
    for url in _kline_urls("whUSDCNY,day,,,40,"):
        j = get_json(url, timeout=15, retries=2)
        if ((j or {}).get("data") or {}).get("whUSDCNY", {}).get("day"):
            break
    node = ((j or {}).get("data") or {}).get("whUSDCNY") or {}
    out = {}
    for r in node.get("day") or []:
        try:
            out[r[0]] = float(r[2])
        except (IndexError, ValueError, TypeError):
            pass
    return out


def window_return(acc_map, days):
    if not acc_map:
        return None
    ks = sorted(acc_map)
    end_d = date.fromisoformat(ks[-1])
    target = (end_d - timedelta(days=days)).isoformat()
    prior = [k for k in ks if k <= target]
    if not prior:
        return None  # 成立时间不足窗口，不硬凑
    v0 = acc_map[prior[-1]]
    v1 = acc_map[ks[-1]]
    return round((v1 / v0 - 1) * 100, 2) if v0 else None


# ---------------------------------------------------------------- 公告与 PDF
CACHE = {}


def load_cache():
    global CACHE
    try:
        CACHE = json.load(open(CACHE_JSON, encoding="utf-8"))
    except Exception:
        CACHE = {}


def save_cache():
    # 公告 ID 前缀含日期序号（ANYYYYMMDDHH...），字典序倒序基本即时间倒序；保留最近 260 份正文缓存
    keys = sorted(CACHE.keys(), reverse=True)[:260]
    slim = {}
    for k in keys:
        item = CACHE[k]
        slim[k] = {"text": (item.get("text") or "")[:6000], "tables": (item.get("tables") or [])[:8],
                   "tables_done": bool(item.get("tables_done"))}
    os.makedirs(os.path.dirname(CACHE_JSON), exist_ok=True)
    tmp = CACHE_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False)
    os.replace(tmp, CACHE_JSON)


def extract_pdf(url, max_pages=3, need_tables=False):
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is None:
        return {"text": "", "tables": [], "no_pdf_lib": True, "ok": False, "tables_done": need_tables}
    raw = http_get(url, referer="https://data.eastmoney.com/", timeout=20, retries=2, binary=True)
    if not isinstance(raw, (bytes, bytearray)) or not raw.startswith(b"%PDF"):
        return {"text": "", "tables": [], "ok": False, "tables_done": need_tables}
    texts, tables = [], []
    ok = True
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for p in pdf.pages[:max_pages]:
                texts.append(p.extract_text() or "")
                if need_tables:
                    for tb in (p.extract_tables() or []):
                        clean = [[re.sub(r"\s+", "", (c or "")) for c in row] for row in tb]
                        if any(any(r) for r in clean):
                            tables.append(clean)
    except Exception as e:
        ok = False
        texts.append("PDF_PARSE_ERR " + str(e))
    text = re.sub(r"[ \t]+", " ", "\n".join(texts))
    return {"text": text, "tables": tables, "ok": ok and bool(text.strip()), "tables_done": need_tables}


def cached_pdf(aid, need_tables=False):
    c = CACHE.get(aid)
    # 缓存中已有非空正文的条目才可直接复用；历史遗留或缺库产生的空文本占位一律视为未缓存，允许重提
    c_valid = bool(c) and bool((c.get("text") or "").strip())
    if c_valid and (not need_tables or c.get("tables_done")):
        return c
    if time_budget_exceeded():
        # 超出软时间预算：只用已有非空缓存，不再下载新 PDF
        return c if c_valid else {"text": "", "tables": [], "ok": False}
    res = extract_pdf(ann_url(aid), max_pages=3 if not need_tables else 5, need_tables=need_tables)
    if (res.get("text") or "").strip():
        CACHE[aid] = res
        return res
    # 失败/空结果绝不写入 CACHE，避免随 official_ann_cache.json 持久化后卡死后续 CI 重试
    return c if c_valid else res


def fetch_jjgg(code, pages=1, page_size=100):
    out, seen = [], set()
    for pg in range(1, pages + 1):
        url = ("https://api.fund.eastmoney.com/f10/JJGG?fundCode=%s&pageIndex=%d&pageSize=%d&type=0"
               % (code, pg, page_size))
        j = get_json(url, referer="https://fundf10.eastmoney.com/jjgg_%s.html" % code)
        batch = (j or {}).get("Data") or []
        if not isinstance(batch, list) or not batch:
            break
        for a in batch:
            aid = a.get("ID")
            if aid and aid not in seen:
                seen.add(aid)
                out.append({"id": aid, "date": (a.get("PUBLISHDATE") or "")[:10],
                            "title": a.get("TITLE") or "", "url": ann_url(aid)})
        if len(batch) < page_size:
            break
        time.sleep(0.25)
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def parse_halt_window(pdf_text, default_year):
    """从停复牌公告文本提取停牌起止时间；文本为空或未提及停牌时返回 (None, None, None)，不杜撰默认时间。"""
    t = re.sub(r"\s+", "", pdf_text or "")
    if not t or "停牌" not in t:
        return None, None, None
    dates = re.findall(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", t)
    h_date = None
    if dates:
        h_date = "%04d-%02d-%02d" % (int(dates[0][0]), int(dates[0][1]), int(dates[0][2]))
    start_hm, end_hm = None, None
    m = re.search(r"开市起至当日(\d{1,2})[：:](\d{2})停牌.*?(\d{1,2})[：:](\d{2})(?:起)?复牌", t)
    if m:
        start_hm = "09:30"
        end_hm = "%02d:%s" % (int(m.group(3)), m.group(4))
    else:
        # 兼容「自当日10:30起复牌」「2026年12月25日10:30起复牌」「10:30复牌」等写法
        m2 = re.search(r"开市起停牌.{0,70}?(\d{1,2})[：:](\d{2})(?:起)?复牌", t)
        if m2:
            start_hm = "09:30"
            end_hm = "%02d:%s" % (int(m2.group(1)), m2.group(2))
        else:
            m3 = re.search(r"开市起至当日(\d{1,2})[：:](\d{2})停牌", t)
            if m3:
                start_hm = "09:30"
            m4 = re.search(r"(\d{1,2})[：:](\d{2})(?:起)?复牌", t)
            if m4:
                end_hm = "%02d:%s" % (int(m4.group(1)), m4.group(2))
    if not h_date and default_year:
        h_date = default_year
    return h_date, start_hm, end_hm


def next_weekday_iso(iso_d):
    d = date.fromisoformat(iso_d) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def annual_holiday_covers(pdf_data, year):
    """解析年度节假日公告（表格 [月份,日期] / [2026年12月25日] 或纯文本日期列表均可）。"""
    md_set = set()
    tables = pdf_data.get("tables") or []
    for tb in tables:
        for row in tb:
            if not row:
                continue
            joined = "".join(row)
            mfull = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", joined)
            if mfull:
                if int(mfull.group(1)) == year:
                    md_set.add("%d-%d" % (int(mfull.group(2)), int(mfull.group(3))))
            elif len(row) >= 2 and re.fullmatch(r"\d{1,2}", row[0]) and re.fullmatch(r"\d{1,2}", row[1]):
                head = "".join(tb[0]) if tb else ""
                if ("月份" in head and "日期" in head) or ("节假日" in head):
                    mm, dd = int(row[0]), int(row[1])
                    if 1 <= mm <= 12 and 1 <= dd <= 31:
                        md_set.add("%d-%d" % (mm, dd))
    # 纯文本日期列表（落款常用中文数字「二〇二六年」，且排除末段落款区避免混入公告送出日）
    compact = re.sub(r"\s+", "", pdf_data.get("text") or "")
    body = compact[:int(len(compact) * 0.85)]
    for m in re.finditer(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", body):
        if int(m.group(1)) == year:
            md_set.add("%d-%d" % (int(m.group(2)), int(m.group(3))))
    return md_set


def covered_dates_in_holiday_pdf(text):
    """提取公告正文中涉及的假期暂停日期（仅限今天前后 15 天窗口内的日期，防跨年份误判）。"""
    today = date.fromisoformat(datetime.now(BJT).strftime("%Y-%m-%d"))
    lo, hi = today - timedelta(days=10), today + timedelta(days=20)
    t = re.sub(r"\s+", "", text[:4500])
    covered = set()
    # 形如 2026年12月24日至12月25日 或 2026年12月24日至2026年12月25日
    for m in re.finditer(r"(20\d{2})年(\d{1,2})月(\d{1,2})日(?:至|—|-)(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日", t):
        y1, m1, d1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y2 = int(m.group(4) or y1)
        m2, d2 = int(m.group(5)), int(m.group(6))
        try:
            a, b = date(y1, m1, d1), date(y2, m2, d2)
        except ValueError:
            continue
        cur = a
        while cur <= b and cur <= hi:
            if cur >= lo:
                covered.add(cur.isoformat())
            cur += timedelta(days=1)
    # 形如 2026年12月25日 单日（排除紧跟「恢复」语义的恢复日）
    for m in re.finditer(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", t):
        ctx = t[max(0, m.start() - 6):m.end() + 6]
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dt = date(y, mo, d)
        except ValueError:
            continue
        if lo <= dt <= hi:
            # 若日期后紧跟「恢复」且前面不是暂停日期，仍可能是区间内恢复日；保留覆盖日由「暂停」上下文过滤
            covered.add(dt.isoformat())
    resume = None
    mr = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日(?:起)?恢复", t)
    if mr:
        resume = "%s-%02d-%02d" % (mr.group(1), int(mr.group(2)), int(mr.group(3)))
        covered.discard(resume)
    # 剔除紧跟「恢复」字样的日期
    for m in re.finditer(r"(20\d{2})年(\d{1,2})月(\d{1,2})日[^。；]{0,8}恢复", t):
        covered.discard("%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))))
    return covered, resume


def title_applies_to_share(title, share):
    """若标题只针对特定份额类别（如 E类、A/C类、T类），判断该类别集合是否包含当前份额。"""
    classes = set(re.findall(r"([ACDETI])(?:类|两类)", title))
    m2 = re.search(r"([ACDETI])类[、/]([ACDETI])类", title)
    if m2:
        classes.update(m2.groups())
    if not classes:
        return True
    return share in classes


# ---------------------------------------------------------------- 主流程
# ---------------------------------------------------------------- 场内份额（每日清算后份额）抓取
# 口径说明：
# - 场内份额 = 交易所每日清算后披露的基金份额（A股收盘后晚间清算，通常最新可得为上一交易日 T-1）。
# - 深市 ETF 直接用深交所官方「基金规模」接口（scsj_fund_jjgm，jjlb=ETF）；
# - 深市 LOF 161125 用深交所官方 jjlb=LOF：该口径为「场内上市份额」（不含场外份额，已与行情系统场内股本核对一致），
#   因此 LOF 的「场内新增份额」不会被场外份额变动污染。
# - 沪市 ETF（513500/513650）历史序列用东财 RPT_ETF_SCALE_CHANGE（NEWTYPE=1 日度），
#   并严格截断到上交所官方最新清算日期（sse_latest）以内，再以最近几个交易日的上交所官方
#   「ETF 规模 TOT_VOL」逐日覆盖核对，杜绝混入盘中未清算行。

SZSE_SCALE_REF = {
    "ETF": "https://www.szse.cn/market/fund/volume/etf/index.html",
    "LOF": "https://www.szse.cn/market/fund/volume/lof/index.html",
}


def _sse_etf_scale_by_date(stat_date=""):
    url = ("https://query.sse.com.cn/commonQuery.do?sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L"
           "&isPagination=true&pageHelp.pageSize=1000&pageHelp.pageNo=1&pageHelp.beginPage=1"
           "&pageHelp.cacheSize=1&pageHelp.endPage=1&STAT_DATE=" + stat_date)
    j = get_json(url, referer="https://www.sse.com.cn/market/funddata/volume/etf/", timeout=15, retries=2)
    rows = (j or {}).get("result") or []
    out = {}
    sd = stat_date
    for r in rows:
        sc = r.get("SEC_CODE")
        try:
            v = float(str(r.get("TOT_VOL") or "0").replace(",", "")) / 10000.0  # 万份 -> 亿份
        except Exception:
            continue
        sd = r.get("STAT_DATE") or stat_date
        if sc and v > 0 and sd:
            out.setdefault(sc, {})[sd] = round(v, 6)
    return out, (sd if rows else (stat_date or None))


def _em_etf_daily_shares(secucode):
    filt = urllib.parse.quote('(SECUCODE="%s")(NEWTYPE="1")' % secucode)
    url = ("https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_ETF_SCALE_CHANGE"
           "&columns=SECUCODE,TRADE_DATE,SHAREEND&filter=%s&pageNumber=1&pageSize=1000"
           "&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB" % filt)
    j = get_json(url, referer="https://data.eastmoney.com/", timeout=20, retries=2)
    rows = (((j or {}).get("result") or {}).get("data")) or []
    out = {}
    for r in rows:
        d = (r.get("TRADE_DATE") or "")[:10]
        v = r.get("SHAREEND")
        if d and isinstance(v, (int, float)) and v > 0:
            out[d] = round(float(v), 6)
    return out


def _fetch_szse_window(code, jjlb, ws, we):
    ref = SZSE_SCALE_REF.get(jjlb, SZSE_SCALE_REF["ETF"])
    base = ("https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=scsj_fund_jjgm"
            "&jjlb=%s&txtDm=%s&txtStart=%s&txtEnd=%s" % (jjlb, code, ws, we))
    j1 = get_json(base + "&PAGENO=1", referer=ref, timeout=15, retries=2)
    if not j1 or not isinstance(j1, list) or not j1:
        return []
    try:
        rc = int(j1[0].get("metadata", {}).get("recordcount") or len(j1[0].get("data") or []))
    except Exception:
        rc = len(j1[0].get("data") or [])
    rows = list(j1[0].get("data") or [])
    pages = min(max(1, math.ceil(rc / 20.0)), 6)
    for p in range(2, pages + 1):
        jp = get_json(base + "&PAGENO=%d" % p, referer=ref, timeout=15, retries=2)
        if jp and isinstance(jp, list) and jp and jp[0].get("data"):
            rows.extend(jp[0]["data"])
    out = []
    for r in rows:
        d = r.get("size_date")
        raw = (r.get("current_size") or "").replace(",", "").strip()
        try:
            v = float(raw) / 10000.0  # 万份 -> 亿份
        except Exception:
            continue
        if d and v > 0:
            out.append((d, round(v, 6)))
    return out


def _date_windows(start_iso, end_iso, step_days=88):
    s0 = datetime.strptime(start_iso, "%Y-%m-%d").date()
    e0 = datetime.strptime(end_iso, "%Y-%m-%d").date()
    wins = []
    cur = s0
    while cur <= e0:
        wend = min(e0, cur + timedelta(days=step_days))
        wins.append((cur.isoformat(), wend.isoformat()))
        cur = wend + timedelta(days=1)
    return wins


def fetch_share_history(prev_shares, today_str, hist_dates, warnings):
    prev_s = ((prev_shares or {}).get("s")) or {}
    prev_dates = (prev_shares or {}).get("dates") or []

    def prev_map_for(code):
        arr = prev_s.get(code) or []
        return {prev_dates[i]: float(arr[i]) for i in range(min(len(prev_dates), len(arr)))
                if arr[i] is not None and isinstance(arr[i], (int, float))}

    result_maps = {}
    sh_codes = ["513500", "513650"]
    sh_today = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(_em_etf_daily_shares, c + ".SH"): ("em", c) for c in sh_codes}
        futs[ex.submit(_sse_etf_scale_by_date, "")] = ("sse_latest", None)
        for f in as_completed(futs):
            kind, c = futs[f]
            try:
                val = f.result()
            except Exception:
                val = {} if kind == "em" else ({}, None)
            if kind == "em":
                sh_today[c] = val
            else:
                sse_latest_map, sse_latest = val

    # 校验上交所最新清算日期合理性（应在近 10 个自然日内）
    if not sse_latest or sse_latest > today_str:
        sse_latest = None
    else:
        try:
            d_ssel = datetime.strptime(sse_latest, "%Y-%m-%d").date()
            d_td = datetime.strptime(today_str, "%Y-%m-%d").date()
            if (d_td - d_ssel).days > 10:
                sse_latest = None
        except Exception:
            sse_latest = None

    # 取 <= sse_latest 的最近 4 个 A股交易日做上交所官方逐日覆盖与交叉核对
    sse_official_map = {}
    if sse_latest:
        check_dates = [d for d in hist_dates if d <= sse_latest][-4:]
        if sse_latest not in check_dates:
            check_dates.append(sse_latest)
            check_dates = sorted(set(check_dates))[-4:]
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(_sse_etf_scale_by_date, d): d for d in check_dates}
            for f in as_completed(futs):
                try:
                    mp, _ = f.result()
                    # mp 结构为 {code: {date: val}}，必须按 code 内层合并，不能整只覆盖
                    for sc, dm in (mp or {}).items():
                        sse_official_map.setdefault(sc, {}).update(dm)
                except Exception:
                    pass

    for c in sh_codes:
        fresh_em = sh_today.get(c) or {}
        # 始终以历史缓存为底、本轮东财增量覆盖，避免东财偶发只回近段时丢掉缓存
        m = dict(prev_map_for(c))
        m.update(fresh_em)
        if len(fresh_em) < 300:
            warnings.append("%s 东财日度份额本次返回偏少（%d 天），已用历史缓存与上交所官方规模补齐" % (c, len(fresh_em)))
        matched = total = 0
        sse_m = sse_official_map.get(c) or {}
        for d in sorted(sse_m):
            v = sse_m[d]
            total += 1
            em_v = m.get(d)
            if em_v is not None and abs(em_v - v) <= 0.0002:
                matched += 1
            m[d] = v  # 官方交易所值覆盖最近日期
        if sse_latest:
            # 严格只保留已清算的官方日期（剔除东财当日盘中未清算行）
            m = {d: v for d, v in m.items() if d <= sse_latest}
        else:
            m = {d: v for d, v in m.items() if d < today_str}
        result_maps[c] = m
        if len(m) < 200:
            warnings.append("%s 场内份额有效日期偏少（%d 天），请留意后续定时更新回补" % (c, len(m)))
        log("场内份额 %s：%d 天（至 %s），上交所近端核对 %d/%d 一致" % (
            c, len(m), max(m) if m else None, matched, total))

    # 深市：纯深交所官方基金规模接口（ETF 全部份额即场内份额；LOF 为纯场内份额）
    end_d = datetime.strptime(today_str, "%Y-%m-%d").date()
    # 以第 800 个 A 股交易日为锚：缓存最早日期晚于该日才需要深回填，否则只做近 170 天增量
    need_start = (hist_dates[-800] if len(hist_dates) >= 800
                  else (end_d - timedelta(days=1260)).isoformat())
    deep_days = max(1260, (end_d - datetime.strptime(need_start, "%Y-%m-%d").date()).days + 20)
    sz_tasks = []
    for c, kind in [("159655", "ETF"), ("159612", "ETF"), ("161125", "LOF")]:
        pm = prev_map_for(c)
        need_deep = (not pm) or (min(pm) > need_start)
        days_back = deep_days if need_deep else 170
        start_d = end_d - timedelta(days=days_back)
        wins = _date_windows(start_d.isoformat(), end_d.isoformat(), step_days=88)
        for ws, we in wins:
            sz_tasks.append((c, kind, ws, we, len(pm)))

    fetched_sz = {c: {} for c in ["159655", "159612", "161125"]}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_fetch_szse_window, c, kind, ws, we) for c, kind, ws, we, _ in sz_tasks]
        for (c, kind, ws, we, _), f in zip(sz_tasks, futs):
            try:
                for d, v in f.result():
                    fetched_sz[c][d] = v
            except Exception:
                pass

    for c in ["159655", "159612", "161125"]:
        m = prev_map_for(c)
        m.update(fetched_sz[c])
        if len(fetched_sz[c]) == 0 and m:
            warnings.append("%s 深交所场内份额本轮未刷新，沿用上次缓存（最新 %s）" % (c, max(m)))
        # 排除任何异常晚于今天且未经官方确认的日期（官方接口一般只到 T-1）
        m = {d: v for d, v in m.items() if d <= today_str}
        result_maps[c] = m
        log("场内份额 %s（深交所官方）：%d 天（至 %s）" % (c, len(m), max(m) if m else None))

    # 汇总为紧凑平行数组（仅保留最近 ~3.2 年，约 780 个交易日）
    all_dates_set = set()
    for m in result_maps.values():
        all_dates_set.update(m.keys())
    all_dates = sorted(all_dates_set)[-800:]
    s_out = {}
    for x in LISTED:
        c = x["code"]
        m = result_maps.get(c) or {}
        arr = []
        for d in all_dates:
            v = m.get(d)
            arr.append(round(v, 6) if isinstance(v, (int, float)) else None)
        s_out[c] = arr

    asof_vals = [max(m.keys()) for m in result_maps.values() if m]
    return {
        "unit": "亿份",
        "dates": all_dates,
        "s": s_out,
        "asof": max(asof_vals) if asof_vals else None,
        "sse_latest": sse_latest,
    }


def main():
    load_cache()
    now_bjt = datetime.now(BJT)
    today_str = now_bjt.strftime("%Y-%m-%d")
    log("开始抓取官方数据：当前北京时间 %s" % now_bjt.strftime("%Y-%m-%d %H:%M:%S"))

    # 预加载上次成功快照，用于海外源瞬时失败时的非空回退（绝不把缺失填成 0）
    prev = None
    if os.path.exists(OUT_JSON):
        try:
            prev = json.load(open(OUT_JSON, encoding="utf-8"))
        except Exception:
            prev = None
    prev_lmap = {x["code"]: x for x in ((prev or {}).get("listed") or [])}
    prev_omap = {x["code"]: x for x in ((prev or {}).get("otc") or [])}
    F10_KEYS = ("mgmt_fee", "cust_fee", "service_fee", "scale_yi", "scale_date", "est_date",
                "manager", "company", "benchmark", "target_index", "fund_type")
    warnings = []
    fee_f10_diffs = []
    fee_new_notices_all = []

    def fill_f10_from_prev(f10, prev_row, code):
        if not prev_row:
            return f10
        for k in F10_KEYS:
            if f10.get(k) is None and prev_row.get(k) is not None:
                f10[k] = prev_row[k]
        return f10

    # 1. 净值历史（20 个唯一代码）与 lsjz 最新状态（合并 lsjz 最新净值防 CDN 缓存滞后）
    nav_maps, acc_maps, lsjz_map = {}, {}, {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_pingzhong, c) for c in ALL_META_CODES]
        for f in as_completed(futs):
            c, nav, acc = f.result()
            if nav:
                nav_maps[c] = nav
                acc_maps[c] = acc
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_lsjz, c) for c in ALL_META_CODES]
        for f in as_completed(futs):
            c, rows = f.result()
            lsjz_map[c] = rows
            for r in rows:
                if r["date"] and r["nav"] is not None:
                    nav_maps.setdefault(c, {})[r["date"]] = r["nav"]
    log("净值历史与 lsjz 完成（%.1fs）：pingzhong 有效 %d/%d，lsjz 有效 %d/%d" % (
        time.time() - T_START, sum(1 for v in nav_maps.values() if len(v) > 100), len(ALL_META_CODES),
        sum(1 for v in lsjz_map.values() if v), len(ALL_META_CODES)))

    # 2. F10 基本概况（费率、规模、成立日、业绩基准）
    f10_map = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_jbgk, c) for c in ALL_META_CODES]
        for f in as_completed(futs):
            c, d = f.result()
            f10_map[c] = d
    log("F10 基本概况完成（%.1fs）：%d/%d" % (time.time() - T_START, len([1 for v in f10_map.values() if v.get("mgmt_fee") is not None]), len(ALL_META_CODES)))
    log("F10 基本概况完成：%d/%d" % (len([1 for v in f10_map.values() if v.get("mgmt_fee") is not None]), len(ALL_META_CODES)))

    # 3. 实时行情 + SPX 现货日线 + USDCNY 汇率日线
    quotes, es, spx_q, fx_rt = fetch_quotes_all()
    spx_daily = fetch_spx_daily()
    prev_spx_obj = (prev or {}).get("spx") or {}
    if prev_spx_obj.get("daily"):
        for dk, dv in prev_spx_obj["daily"].items():
            spx_daily.setdefault(dk, dv)
    fx_daily = fetch_fx_daily()
    log("行情：%s；SPX 最新日线 %s=%s；腾讯指数快照 %s；汇率 %s" % (
        len(quotes), max(spx_daily) if spx_daily else None,
        spx_daily.get(max(spx_daily)) if spx_daily else None, spx_q.get("close"), fx_rt.get("price")))

    # 4. 公告索引：5 只场内（2 页，覆盖近期溢价/停复牌历史）+ 14 只场外（1 页）
    jjgg_by_code = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_jjgg, c, 2 if c in LISTED_BY_CODE else 1, 100): c for c in ALL_META_CODES}
        for f in as_completed(futs):
            c = futs[f]
            try:
                jjgg_by_code[c] = f.result()
            except Exception:
                jjgg_by_code[c] = []

    # 5. ETF 停复牌事件：历史事件只用公告日期（来自 JJGG JSON，无需下 PDF）；仅当日停复牌读 PDF 获取几点复牌
    halt_ann_by_listed = {}
    today_str_bjt = today_str
    for item in LISTED:
        c = item["code"]
        evs = []
        for a in jjgg_by_code.get(c, []):
            t = a["title"]
            if "溢价" in t or "停复牌" in t or "停牌" in t:
                kind = "halt" if ("停复牌" in t or "停牌" in t) else "warn"
                ev = {"date": a["date"], "title": t, "url": a["url"], "id": a["id"], "kind": kind}
                if kind == "halt":
                    ev["halt_date"] = a["date"]
                    if a["date"] == today_str_bjt:
                        pdf = cached_pdf(a["id"])
                        ptxt = pdf.get("text") or ""
                        if ptxt.strip():
                            hd, hs, he = parse_halt_window(ptxt, a["date"])
                            compact = re.sub(r"\s+", "", ptxt)
                            mbody = re.search(r"(?:将于|于)(20\d{2})年(\d{1,2})月(\d{1,2})日[^。]{0,25}停牌", compact)
                            if mbody:
                                hd = "%s-%02d-%02d" % (mbody.group(1), int(mbody.group(2)), int(mbody.group(3)))
                            if hd and hd != today_str_bjt:
                                # 若正文里停牌日期不是今天，则不计入今日停复牌（但保留公告本身）
                                ev["halt_date"] = hd
                            elif hd == today_str_bjt and (hs or he):
                                ev.update({"halt_date": hd, "halt_start": hs, "halt_end": he, "halt_verified": True})
                            else:
                                ev["halt_unverified"] = True
                evs.append(ev)
        evs.sort(key=lambda x: (x["date"], x["id"]), reverse=True)
        halt_ann_by_listed[c] = evs
        today_halts = [e for e in evs if e.get("halt_date") == today_str_bjt]
        log("  %s 今日停复牌记录 %d 条，近页公告共 %d 条" % (c, len(today_halts), len(evs)))

    # 6. 场外今日节假日临时暂停申赎/赎回检测（提示性公告日期区间 + 年度节假日公告表格双通道）
    holiday_today = {}
    fam_rep = {"摩根": "017641", "博时": "050025", "易方达": "161125", "天弘": "007721",
               "华夏": "018064", "国泰": "017028"}
    # 为每家代表代码补拉 200 条公告索引（2 页 × 100），确保 1 月发布的「年度节假日安排」也能命中
    fam_jj_all = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_jjgg, code, 2, 100): fam for fam, code in fam_rep.items()}
        for f in as_completed(futs):
            fam_jj_all[futs[f]] = f.result()

    fam_annual = {}
    fam_recent = {}
    for fam, code in fam_rep.items():
        ann_list = fam_jj_all.get(fam) or jjgg_by_code.get(code, [])
        annuals = []
        for a in ann_list:
            t = a["title"]
            if ("节假日" in t and "暂停" in t and ("境外" in t or "投资" in t)) and "申购" in t:
                # 年度安排公告：含 2026年境外…节假日 或 2026 年节假日
                if re.search(r"2026\s*年", t) and not re.search(r"12月\d{1,2}日.*暂停|10月\d{1,2}日.*暂停", t):
                    annuals.append(a)
        fam_annual[fam] = annuals[:2]
        recs = []
        for a in ann_list:
            t = a["title"]
            if ("暂停申购、赎回" in t or ("节假日" in t and "暂停" in t)) and a["date"] >= (now_bjt.date() - timedelta(days=35)).isoformat():
                if "T类份额暂停" in t or "暂停大额" in t or "大额申购" in t:
                    continue
                recs.append(a)
        fam_recent[fam] = recs[:4]

    all_cand_ids = []
    for mp in (fam_annual, fam_recent):
        for cand in mp.values():
            for a in cand:
                if a["id"] not in all_cand_ids:
                    all_cand_ids.append(a["id"])
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(cached_pdf, aid) for aid in all_cand_ids]
        for f in as_completed(futs):
            f.result()

    def add_holiday(code, pause_sub, pause_red, resume_iso, a):
        rec = holiday_today.setdefault(code, {
            "pause_subscribe": False, "pause_redeem": False, "resume": resume_iso, "sources": []
        })
        rec["pause_subscribe"] = rec["pause_subscribe"] or pause_sub
        rec["pause_redeem"] = rec["pause_redeem"] or pause_red
        if resume_iso and (not rec.get("resume") or resume_iso > rec["resume"]):
            rec["resume"] = resume_iso
        if not any(s["id"] == a["id"] for s in rec["sources"]):
            rec["sources"].append({"id": a["id"], "title": a["title"], "date": a["date"], "url": a["url"]})

    # 6a. 年度节假日表（按 月-日 匹配今天，如 12-25）
    today_md = "%d-%d" % (now_bjt.month, now_bjt.day)
    for fam, cand in fam_annual.items():
        for a in cand:
            pdf = cached_pdf(a["id"], need_tables=True)
            text = pdf.get("text") or ""
            if not text or "暂停" not in text:
                continue
            md_set = annual_holiday_covers(pdf, now_bjt.year)
            if today_md not in md_set:
                continue
            compact = re.sub(r"\s+", "", text)
            next_open = next_weekday_iso(today_str)
            codes_in_pdf = set(re.findall(r"(?<!\d)(\d{6})(?!\d)", compact)) & UNIVERSE_SET
            fam_codes = {x["code"] for x in OTC_SHARES if x["family"] == fam}
            # 若公告写明「新增份额类别也暂停」则覆盖全部当前场外份额；否则按 PDF 出现的代码
            if "新增份额类别" in compact and "暂停" in compact:
                targets = fam_codes
            else:
                targets = codes_in_pdf & fam_codes
            for code in targets:
                add_holiday(code, True, True, next_open, a)

    # 6b. 临时节假日提示公告（按起止日期区间匹配今天）
    for fam, cand in fam_recent.items():
        for a in cand:
            text = cached_pdf(a["id"]).get("text") or ""
            if not text or "暂停" not in text:
                continue
            covered, resume = covered_dates_in_holiday_pdf(text)
            if today_str not in covered:
                continue
            compact = re.sub(r"\s+", "", text)
            if not re.search(r"(境外|节假日|休市|非交易日|投资市场|纽约证券交易所)", compact):
                continue
            pause_sub = "暂停申购" in compact
            pause_red = "暂停赎回" in compact or ("申购、赎回" in compact and "暂停" in compact)
            codes_in_pdf = set(re.findall(r"(?<!\d)(\d{6})(?!\d)", compact)) & UNIVERSE_SET
            for code in codes_in_pdf:
                if ALL_OTC_BY_CODE.get(code, {}).get("family") == fam:
                    add_holiday(code, pause_sub, pause_red, resume, a)

    log("今日节假日暂停申赎覆盖场外份额：%s" % sorted(holiday_today.keys()))

    # 7. 判断美股状态与实时估算净值锚点
    spx_dates = sorted(spx_daily)
    spx_last_date = spx_dates[-1] if spx_dates else None
    spx_last_close = spx_daily.get(spx_last_date) if spx_last_date else spx_q.get("close")
    # ES 期货报价新鲜度（判断美股期货是否正在活跃交易）
    es_active = False
    es_quote_dt = None
    if es.get("date") and es.get("time_raw"):
        es_quote_dt = "%s %s" % (es["date"], es["time_raw"])
        try:
            qdt = datetime.strptime(es_quote_dt, "%Y-%m-%d %H:%M:%S").replace(tzinfo=BJT)
            age_min = (now_bjt - qdt).total_seconds() / 60.0
            es_active = -5 <= age_min <= 20
            es["age_min"] = round(age_min, 1)
        except Exception:
            pass
    es["quote_time"] = es_quote_dt
    es["active"] = es_active
    us_market_status = "open" if (es_active and now_bjt.weekday() < 5) else ("closed_holiday" if holiday_today and a_share_phase(now_bjt) in ("盘中", "午间休市") else "closed")
    fx_now = fx_rt.get("price")
    fx_dates = sorted(fx_daily)

    # 8. 组装场内产品（含实时溢价与历史序列）
    listed_out = []
    klines_map = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(fetch_klines, item["sym"], 2013, now_bjt.year): item["code"] for item in LISTED}
        for f in as_completed(futs):
            c = futs[f]
            klines_map[c] = f.result()
            log("场内日K %s: %d 个交易日（%s ~ %s）" % (c, len(klines_map[c]), min(klines_map[c]) if klines_map[c] else "-", max(klines_map[c]) if klines_map[c] else "-"))

    common_dates = sorted(set().union(*[set(klines_map.get(x["code"], {})) for x in LISTED]))
    # 剔除尚未收盘完成的当日 K 线？保留：腾讯日 K 当日 bar 盘中随现价变化，因此历史收盘序列只保留「今日之前」的已完成交易日，避免把盘中价混进日频历史曲线！
    closed_dates = [d for d in common_dates if d < today_str]
    aligned_by_code = {}

    prev_hist = (prev or {}).get("history") or {}
    prev_h_dates = prev_hist.get("dates") or []

    for item in LISTED:
        c = item["code"]
        q = quotes.get(item["sym"], {})
        prev_r = prev_lmap.get(c) or {}
        nav_map = nav_maps.get(c, {})
        nav_dates = sorted(nav_map)
        price = q.get("price")
        quote_time = q.get("time")
        last_nav_date = max(nav_dates) if nav_dates else None
        last_nav = nav_map.get(last_nav_date) if last_nav_date else None
        if price is None and prev_r.get("price") is not None:
            price = prev_r["price"]
            quote_time = prev_r.get("quote_time")
            warnings.append("%s 实时行情本次未取到，沿用上次行情快照（%s）" % (c, quote_time))
        if last_nav is None and prev_r.get("nav") is not None:
            last_nav = prev_r["nav"]
            last_nav_date = prev_r.get("nav_date")
            warnings.append("%s 最新单位净值本次未取到，沿用上次净值（FSRQ %s）" % (c, last_nav_date))
        lrows = lsjz_map.get(c, [])
        sgzt = lrows[0]["sgzt"] if lrows else prev_r.get("sgzt")
        shzt = lrows[0]["shzt"] if lrows else prev_r.get("shzt")
        f10 = fill_f10_from_prev(dict(f10_map.get(c, {})), prev_r, c)
        fee_f, fdiff = build_fee_fields(f10, c, "listed")
        if fdiff:
            fee_f10_diffs.append(fdiff)
        listed_fee_notices = verify_fee_candidates(find_new_fee_candidates(jjgg_by_code.get(c, []), FEE_EFF_DATE, c))
        fee_new_notices_all.extend([{**n, "code": c} for n in listed_fee_notices])

        # 实时修正（对齐最近已收盘美股现货 SPX + 汇率）
        prior_spx_ds = sorted(d for d in spx_daily if (last_nav_date and d <= last_nav_date))
        spx_base = spx_daily[prior_spx_ds[-1]] if prior_spx_ds else None
        # 兜底：若净值日就是最近已收盘美股日（比值 1），或用腾讯快照昨收（净值日比最近收盘早一个交易日时）
        if spx_base is None and last_nav_date and spx_last_date and last_nav_date == spx_last_date and spx_last_close:
            spx_base = spx_last_close
        if spx_base is None and last_nav_date and spx_last_date and last_nav_date < spx_last_date and spx_q.get("prev_close"):
            spx_base = spx_q["prev_close"]
        fx_base = None
        if last_nav_date and fx_dates:
            prior_fx = [d for d in fx_dates if d <= last_nav_date]
            if prior_fx:
                fx_base = fx_daily[prior_fx[-1]]
        est_nav = None
        prem_rt = None
        r_cash = None
        r_fx = None
        if last_nav and spx_base and spx_last_close:
            r_cash = spx_last_close / spx_base - 1
            r_fx = (fx_now / fx_base - 1) if (fx_now and fx_base) else 0.0
            est_nav = last_nav * (1 + r_cash) * (1 + r_fx)
            if price:
                prem_rt = round((price / est_nav - 1) * 100, 2)

        # 历史日频（仅已完成交易日 t < today）
        c_arr, n_arr, a_arr, b_arr = [], [], [], []
        n_date_arr = []
        for t in closed_dates:
            close_t = klines_map.get(c, {}).get(t)
            if close_t is None:
                c_arr.append(None); n_arr.append(None); a_arr.append(None); b_arr.append(None); n_date_arr.append(None)
                continue
            i1 = bisect.bisect_left(nav_dates, t) - 1
            n1 = nav_map[nav_dates[i1]] if i1 >= 0 else None
            d1 = nav_dates[i1] if i1 >= 0 else None
            i2 = i1 - 1
            n2 = nav_map[nav_dates[i2]] if i2 >= 0 else None
            av = round((close_t / n1 - 1) * 100, 2) if n1 else None
            bv = round((close_t / n2 - 1) * 100, 2) if n2 else None
            c_arr.append(round(close_t, 3))
            n_arr.append(n1)
            a_arr.append(av)
            b_arr.append(bv)
            n_date_arr.append(d1)
        # 若净值长历史本次抓取过短（如 pingzhong 超时只剩 lsjz 几条），从上次历史序列按日期重对齐补齐
        if sum(1 for v in a_arr if v is not None) < 200 and (prev_hist.get("series") or {}).get(c):
            ps = prev_hist["series"][c]
            idx_map = {d: i for i, d in enumerate(prev_h_dates)}
            re_aligned = []
            for arr in (ps.get("c") or [], ps.get("n") or [], ps.get("a") or [], ps.get("b") or [], ps.get("nd") or []):
                na = [arr[idx_map[t]] if (t in idx_map and idx_map[t] < len(arr)) else None for t in closed_dates]
                re_aligned.append(na)
            c_arr, n_arr, a_arr, b_arr, n_date_arr = re_aligned
            warnings.append("%s 净值长历史本次未取全，历史曲线沿用上次完整序列重对齐" % c)
        aligned_by_code[c] = (c_arr, n_arr, a_arr, b_arr, n_date_arr)

        # 昨收（A股上一交易日收盘）与昨日对齐溢价（从日 K 取 t=today 前最后一个交易日）
        prev_td_list = [d for d in closed_dates if d in klines_map.get(c, {})]
        last_td = prev_td_list[-1] if prev_td_list else None
        last_close = klines_map[c][last_td] if last_td else q.get("prev_close")
        last_close_prem_aligned = a_arr[-1] if a_arr and a_arr[-1] is not None else None

        # 今日停复牌窗口与当前交易状态
        today_halts = []
        seen_th = set()
        for e in halt_ann_by_listed.get(c, []):
            if e.get("halt_date") == today_str:
                key = (e.get("halt_start"), e.get("halt_end"), e["id"])
                if key not in seen_th:
                    seen_th.add(key)
                    today_halts.append(e)
        mphase = a_share_phase(now_bjt)
        if mphase == "盘中" and today_halts:
            hm = now_bjt.hour * 100 + now_bjt.minute
            for h in today_halts:
                hs = h.get("halt_start") or "09:30"
                he = h.get("halt_end")
                if he:
                    hs_i = int(hs[:2]) * 100 + int(hs[3:])
                    he_i = int(he[:2]) * 100 + int(he[3:])
                    if hs_i <= hm < he_i:
                        mphase = "临时停牌中（%s–%s）" % (hs, he)

        # 收益率（累计净值口径）
        acc = acc_maps.get(c, {})
        ret_1m, ret_1y = window_return(acc, 30), window_return(acc, 365)

        listed_out.append({
            **item, "nav": last_nav, "nav_date": last_nav_date,
            "nav_chg": (lrows[0]["chg"] if lrows and lrows[0]["date"] == last_nav_date else None),
            "sgzt": sgzt, "shzt": shzt,
            "price": price, "prev_close": q.get("prev_close") or last_close,
            "last_close": last_close, "last_close_date": last_td,
            "quote_time": quote_time, "quote_chg_pct": (q.get("chg_pct") if q.get("chg_pct") is not None else prev_r.get("quote_chg_pct")),
            "amount_wan": q.get("amount_wan"), "market_phase": mphase,
            "today_halts": [{"start": h.get("halt_start"), "end": h.get("halt_end"),
                             "verified": bool(h.get("halt_verified")) and not h.get("halt_unverified"),
                             "title": h["title"], "url": h["url"], "date": h["date"]} for h in today_halts],
            "risk_count_recent": sum(1 for e in halt_ann_by_listed.get(c, [])[:40] if e["kind"] == "warn"),
            "risk_ann": halt_ann_by_listed.get(c, [])[:120],
            "est_nav": round(est_nav, 4) if est_nav else None,
            "prem_rt": prem_rt,
            "prem_naive": round((price / last_nav - 1) * 100, 2) if (price and last_nav) else None,
            "prem_last_close_aligned": last_close_prem_aligned,
            "r_cash_pct": round(r_cash * 100, 3) if r_cash is not None else None,
            "r_fx_pct": round(r_fx * 100, 3) if r_fx is not None else None,
            "ret_1m": ret_1m, "ret_1y": ret_1y,
            **f10,
            **fee_f, "fee_new_notices": listed_fee_notices,
        })

    # 为每只场内计算最新价相对「实时修正溢价」与「昨收对齐溢价」
    # 组装场外产品（14 只普通个人投资者可买份额）
    listed_prem_rt_map = {x["code"]: x["prem_rt"] for x in listed_out}
    listed_price_map = {x["code"]: x["price"] for x in listed_out}
    otc_out = []
    new_rule_notices_all = []
    for sh in OTC_SHARES:
        c = sh["code"]
        prev_r = prev_omap.get(c) or {}
        nav_map = nav_maps.get(c, {})
        acc = acc_maps.get(c, {})
        last_nav_date = max(nav_map) if nav_map else None
        last_nav = nav_map.get(last_nav_date) if last_nav_date else None
        if last_nav is None and prev_r.get("nav") is not None:
            last_nav = prev_r["nav"]
            last_nav_date = prev_r.get("nav_date")
            warnings.append("场外 %s 最新净值本次未取到，沿用上次净值（FSRQ %s）" % (c, last_nav_date))
        lrows = lsjz_map.get(c, [])
        sgzt = lrows[0]["sgzt"] if lrows else prev_r.get("sgzt")
        shzt = lrows[0]["shzt"] if lrows else prev_r.get("shzt")
        f10 = fill_f10_from_prev(dict(f10_map.get(c, {})), prev_r, c)
        fee_f, fdiff = build_fee_fields(f10, c, "otc")
        if fdiff:
            fee_f10_diffs.append(fdiff)

        # 核对最新业务规则公告：抓该基金自身 JJGG 前 60 条（已在 jjgg_by_code 拉前 100 条）
        new_notices = []
        cand_new = []
        for a in jjgg_by_code.get(c, [])[:60]:
            t = a["title"]
            if a["id"] in KNOWN_RULE_IDS:
                continue
            if a["date"] < sh["eff_date"]:
                continue  # 早于基线生效日的旧公告不视为新规
            if RULE_NOISE.search(t) or ("直销" in t and "平台" in t):
                continue
            if "提示性公告" in t or "暂停申购、赎回" in t or re.search(r"20\d{2}年\d{1,2}月\d{1,2}日", t):
                continue  # 节假日/日期型全业务暂停提示，不属于长期限购规则变更
            if not re.search(r"暂停.*申购|恢复.*申购|限制大额|大额申购|调整.*申购.*(限制|上限)|暂停.*定期定额|开放.*申购", t):
                continue
            if not title_applies_to_share(t, sh["share"]):
                continue
            if "标普500" not in t and "旗下部分基金" not in t:
                continue
            cand_new.append(a)
        # 对候选公告做 PDF 代码核验（仅最新 3 份，走缓存）
        for a in cand_new[:3]:
            pdf = cached_pdf(a["id"])
            ptxt = re.sub(r"\s+", "", pdf.get("text") or "")
            if ptxt and "旗下部分基金" in a["title"] and c not in ptxt:
                continue
            # 对非「旗下部分」的专属公告，若正文明确给了分级代码列表且不含本代码，也跳过
            if ptxt and "分级基金的交易代码" in ptxt and c not in ptxt:
                continue
            notice = {"date": a["date"], "title": a["title"], "url": a["url"], "id": a["id"], "snippet": ""}
            new_notices.append(notice)
            new_rule_notices_all.append({**notice, "code": c})

        # 费率新规监测：基线生效日之后出现的新费率调整公告，叠加进行内「新规提醒」
        fee_new_notices = verify_fee_candidates(find_new_fee_candidates(jjgg_by_code.get(c, []), FEE_EFF_DATE, c))
        fee_new_notices_all.extend([{**n, "code": c} for n in fee_new_notices])
        have_ids = {n["id"] for n in new_notices}
        for n in fee_new_notices:
            if n["id"] not in have_ids:
                new_notices.append(n)
                have_ids.add(n["id"])
        new_notices.sort(key=lambda z: (z.get("date") or "", z.get("id") or ""), reverse=True)

        # 成立以来收益（累计净值）
        ret_inc = None
        if acc:
            aks = sorted(acc)
            if len(aks) > 1 and acc[aks[0]]:
                ret_inc = round((acc[aks[-1]] / acc[aks[0]] - 1) * 100, 2)

        ht = holiday_today.get(c)
        today_holiday_note = None
        holiday_sources = []
        if ht:
            parts = []
            if ht["pause_subscribe"]:
                parts.append("暂停申购/定投")
            if ht["pause_redeem"]:
                parts.append("暂停赎回")
            if parts:
                today_holiday_note = "今日境外休市：" + "、".join(parts) + ("（预计 %s 恢复）" % ht["resume"] if ht.get("resume") else "")
            holiday_sources = ht.get("sources", [])[:2]

        target_etf = sh.get("target_etf")
        target_ref_prem = listed_prem_rt_map.get(target_etf) if target_etf else None

        otc_out.append({
            **sh, "ann_url": ann_url(sh["ann_id"]),
            "target_etf_short": (LISTED_BY_CODE[target_etf]["short"] if target_etf and target_etf in LISTED_BY_CODE else ("易方达LOF场内" if target_etf == "161125" else None)),
            "target_prem_rt": target_ref_prem,
            "target_price": listed_price_map.get(target_etf) if target_etf else None,
            "nav": last_nav, "nav_date": last_nav_date,
            "nav_chg": (lrows[0]["chg"] if lrows and lrows[0]["date"] == last_nav_date else None),
            "sgzt": sgzt, "shzt": shzt,
            "ret_1m": window_return(acc, 30), "ret_1y": window_return(acc, 365), "ret_inc": ret_inc,
            **f10,
            **fee_f,
            "holiday_sources": holiday_sources,
            "today_holiday_note": today_holiday_note,
            "holiday_resume": (ht or {}).get("resume"),
            "fee_new_notices": fee_new_notices,
            "new_rule_notices": new_notices[:3],
        })

    # 抽样交叉核对：参考站 ibyteai 513500 近 1 年 premium-series（公式应为 aligned）
    cross_check = None
    try:
        ib = get_json("https://backend.ibyteai.cn/api/funds/513500/premium-series?range=1y", timeout=25)
        pts = (ib or {}).get("points") or []
        if pts:
            _, _, a513, _, _ = aligned_by_code["513500"]
            map_a = dict(zip(closed_dates, a513))
            total = matched = 0
            diffs = []
            for p in pts:
                dt, v = p.get("date"), p.get("value")
                if dt in map_a and map_a[dt] is not None and isinstance(v, (int, float)):
                    total += 1
                    diff = abs(map_a[dt] - v)
                    diffs.append((diff, dt, map_a[dt], v))
                    if diff <= 0.011:
                        matched += 1
            max_d = max([x[0] for x in diffs]) if diffs else None
            cross_check = {"code": "513500", "source": "ibyteai premium-series 1y",
                           "total": total, "matched": matched, "max_abs_diff_pp": round(max_d, 4) if max_d is not None else None,
                           "note": "自算「收盘价÷严格早于当日的最近 FSRQ 净值」序列与参考站近 1 年序列逐日核对"}
            log("交叉核对 ibyteai 513500：%d/%d 一致，最大差 %s pp" % (matched, total, cross_check["max_abs_diff_pp"]))
    except Exception as e:
        log("交叉核对跳过：%s" % e)
    if (not cross_check or (cross_check.get("total") or 0) < 100) and prev and prev.get("cross_check"):
        cross_check = prev["cross_check"]
        warnings.append("本轮与参考站抽样核对源未刷新，沿用上次交叉核对结果（%s/%s 天一致）" % (cross_check.get("matched"), cross_check.get("total")))

    # 口径纠错实例（11-19 博时 ETF 三种口径对比，用真实计算值）
    err_examples = []
    _, _, a513, b513, _ = aligned_by_code["513500"]
    a_map = dict(zip(closed_dates, a513))
    b_map = dict(zip(closed_dates, b513))
    px513 = klines_map.get("513500", {})
    nav513 = nav_maps.get("513500", {})
    for d in ["2026-11-19", "2026-12-23", "2026-12-24"]:
        if d in px513:
            nsame = nav513.get(d)
            same_v = round((px513[d] / nsame - 1) * 100, 2) if nsame else None
            err_examples.append({
                "date": d, "close": px513[d], "nav_same_fsrq": nsame,
                "wrong_same_day": same_v, "aligned": a_map.get(d), "book": b_map.get(d),
            })

    # 组装历史序列对象（压缩为共享日期 + 各产品平行数组）。
    # 安全保护：正常新交易日序列只会变长（+1 个已完成交易日），若本次算出的日期数短于上次快照，说明日 K 源异常丢数据，整体沿用上次完整历史。
    if prev_hist.get("dates") and len(closed_dates) < len(prev_hist["dates"]):
        warnings.append("本次日 K 历史日期数（%d）异常少于上次（%d），历史曲线整体沿用上次完整快照" % (len(closed_dates), len(prev_hist["dates"])))
        history = prev_hist
    else:
        history = {"dates": closed_dates, "series": {}}
        latest_closed = max([x["last_close_date"] for x in listed_out if x.get("last_close_date")] or [None])
        prev_series = prev_hist.get("series") or {}
        for item in listed_out:
            c = item["code"]
            ca, na, aa, ba, nda = aligned_by_code[c]
            # 单只产品日 K 若缺尾（例如部分分段被 WAF 拦截但并集长度没缩水），该代码序列单独回退到上次完整快照
            idx_valid = [i for i, v in enumerate(aa) if v is not None]
            last_ok_d = closed_dates[idx_valid[-1]] if idx_valid else None
            ps = prev_series.get(c) or {}
            pa = ps.get("a") or []
            if latest_closed and (last_ok_d is None or last_ok_d < latest_closed) and pa and ps.get("nd"):
                warnings.append("%s 日 K 最新有效历史日期（%s）落后于场内最新交易日（%s），该代码历史序列沿用上次完整快照" % (c, last_ok_d, latest_closed))
                history["series"][c] = ps
            else:
                history["series"][c] = {"c": ca, "n": na, "a": aa, "b": ba, "nd": nda}

    # 场内份额（交易所每日清算后口径），带缓存与回退保护
    try:
        shares = fetch_share_history((prev or {}).get("shares"), today_str, closed_dates, warnings)
        # 若本轮份额日期数异常少于上次，回退上次完整份额缓存
        prev_sh = (prev or {}).get("shares") or {}
        if prev_sh.get("dates") and len(shares.get("dates") or []) < int(len(prev_sh["dates"]) * 0.85):
            warnings.append("场内份额日期数异常缩水（%d → %d），已回退上次份额快照" % (
                len(prev_sh["dates"]), len(shares.get("dates") or [])))
            shares = prev_sh
    except Exception as e:
        log("场内份额抓取异常：%s" % e)
        shares = (prev or {}).get("shares") or {"unit": "亿份", "dates": [], "s": {}, "asof": None}
        warnings.append("场内份额抓取异常（%s），沿用上次份额快照" % str(e)[:80])

    payload_core = {
        "nav_asof": max([x["nav_date"] for x in listed_out if x["nav_date"]] or [None]),
        "today": today_str,
        "us_market_status": us_market_status,
        "spx": {"last_date": spx_last_date, "last_close": spx_last_close, "daily": spx_daily,
                "base_date_for_nav": listed_out[0]["nav_date"] if listed_out else None,
                "spx_chg_since_nav_pct": listed_out[0]["r_cash_pct"] if listed_out else None,
                "tx_snapshot_close": spx_q.get("close"), "tx_snapshot_time": spx_q.get("time")},
        "fx": {**fx_rt, "nav_date_close": (fx_daily.get(listed_out[0]["nav_date"]) if listed_out and listed_out[0]["nav_date"] else None)},
        "es_futures": es,
        "a_share_phase": a_share_phase(now_bjt),
        "listed": listed_out, "otc": otc_out, "history": history, "shares": shares,
        "cross_check": cross_check, "err_examples": err_examples,
        "new_rule_notices_count": len(new_rule_notices_all),
        "fee_checked_date": FEE_CHECKED_DATE,
        "fee_f10_diffs": fee_f10_diffs,
        "fee_new_notices_count": len(fee_new_notices_all),
        "warnings": warnings[:20],
    }
    content_hash = hashlib.sha256(json.dumps(payload_core, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    if prev and prev.get("content_hash") == content_hash:
        log("核心数据无变化，保留原 generated_at，不重写 funds_premium.json（避免触发无意义 Pages 部署）")
        save_cache()
        # 仍刷新 subscribe_status.json（若场外状态变化也会体现在 content_hash，此处为双保险）
        update_subscribe_json(lsjz_map)
        return prev

    payload = dict(payload_core)
    payload["generated_at"] = now_bjt.strftime("%Y-%m-%d %H:%M:%S")
    payload["content_hash"] = content_hash

    tmp = OUT_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT_JSON)
    update_subscribe_json(lsjz_map)
    save_cache()
    log("已写出 %s（%.1f KB）" % (OUT_JSON, os.path.getsize(OUT_JSON) / 1024))
    return payload


def update_subscribe_json(lsjz_map):
    """同步旧「推荐排名」页签的申购状态列（原文件停留在 9 月快照）。"""
    subs = {}
    if os.path.exists(SUB_JSON):
        try:
            subs = json.load(open(SUB_JSON, encoding="utf-8"))
        except Exception:
            subs = {}
    changed = False
    for t_code in ("031837", "031530"):
        if t_code in subs:
            subs.pop(t_code, None)
            changed = True
    for c, rows in lsjz_map.items():
        if not rows:
            continue
        r = rows[0]
        new_v = {"date": r["date"], "nav": r["nav"], "sgzt": r["sgzt"], "shzt": r["shzt"],
                 "fetched_at": datetime.now(BJT).strftime("%Y-%m-%d %H:%M")}
        old_v = subs.get(c)
        if old_v and old_v.get("sgzt") == new_v["sgzt"] and old_v.get("shzt") == new_v["shzt"] and old_v.get("nav") == new_v["nav"]:
            new_v["fetched_at"] = old_v.get("fetched_at", new_v["fetched_at"])
        else:
            changed = True
        subs[c] = new_v
    if changed:
        with open(SUB_JSON, "w", encoding="utf-8") as f:
            json.dump(subs, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
