"""
构建RFM（最近性、频率、货币）模型，将客户划分为可操作的群体：冠军客户、忠诚客户、高风险客户、沉睡客户、新客户等。
R = Recency 最近一次消费（距离现在多久，值越小越好）
F = Frequency 消费频率（下单次数，越大越好）
M = Monetary 消费金额（总消费，越大越好）
"""
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

# ========== 中文字体配置 ==========
plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Heiti SC', 'Arial Unicode MS', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

OUT = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/outputs/"
VIZ = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/visuals/"

order_level = pd.read_csv(OUT + "order_level_clean.csv", parse_dates=["order_date"])  #  RFM 是基于实际成交计算的

snapshot_date = order_level["order_date"].max() + pd.Timedelta(days=1)  # 算出数据里最后一笔订单的日期，再加 1 天作为观测日

# ----------------------------------- 按客户聚合 ---------------------------------- #
rfm = order_level.groupby("customer_id").agg(
    recency=("order_date", lambda x: (snapshot_date - x.max()).days),
    frequency=("order_id", "nunique"),
    monetary=("order_revenue", "sum"),
).reset_index()

"""
按客户 customer_id 分组，计算三个值：
Recency：用 snapshot_date 减去该客户的最大订单日期（x.max()），得到天数。数值越小，说明购买越近。
Frequency：用 nunique 算去重后的订单数。（如果宽表里有跨行情况，用 nunique 比较稳妥）
Monetary：把该客户的所有 order_revenue 加总，得到累计消费金额。
"""

# ------------------------------- RFM 打分（1-4 分） ------------------------------ #
# 使用四分位数对每个维度进行评分，范围为1（最差）到4（最好）
rfm["r_score"] = pd.qcut(rfm["recency"], 4, labels=[4, 3, 2, 1]).astype(int)
rfm["f_score"] = pd.qcut(rfm["frequency"].rank(method="first"), 4, labels=[1, 2, 3, 4]).astype(int)
rfm["m_score"] = pd.qcut(rfm["monetary"], 4, labels=[1, 2, 3, 4]).astype(int)
rfm["rfm_sum"] = rfm[["r_score", "f_score", "m_score"]].sum(axis=1)
"""
pd.qcut（分位数切割） 把客户分成 4 等份，每组占 25%。得分 1-4，4 最好
R 打分：标签顺序是 [4, 3, 2, 1]。因为 Recency 越小（最近买过）越好，所以数值最小的 25% 给 4 分，数值最大的给 1 分
F 打分：用了 .rank(method="first")。因为很多客户的购买次数完全一样（比如都只买过 1 次），直接 qcut 会在边界处报错（无法切分）。rank(method="first") 先把相同的值按出现顺序强制排个序，保证能顺利切成 4 份。
M 打分：正常按金额从小到大切，标签 [1, 2, 3, 4]

把三个分数相加，范围 3-12 分。这是一个极其粗略的客户价值总分，后续分组没有直接用它，但留着可以用于排序或快速筛选。
"""

# ---------------------------------------------------------------------------- #
#                             规则化客户分群（Segmentation）                      #
# ---------------------------------------------------------------------------- #
def segment(row):
    r, f, m = row["r_score"], row["f_score"], row["m_score"]
    if r >= 3 and f >= 3 and m >= 3:
        return "Champions"  # 冠军客户
    if r >= 3 and f >= 2:
        return "Loyal Customers"  # 忠诚用户
    if r >= 3 and f <= 2:
        return "Promising / New"  # 潜在用户
    if r == 2 and f >= 2:
        return "Needs Attention"  # 需关注用户
    if r <= 2 and f >= 3:
        return "At Risk"          # 高风险客户
    if r <= 1 and f <= 2:
        return "Hibernating / Lost"  # 沉睡 / 流失用户
    return "Other"

rfm["segment"] = rfm.apply(segment, axis=1)  # 按行传入函数

# ---------------------------------------------------------------------------- #
#                                   汇总分析与指标计算                            #
# ---------------------------------------------------------------------------- #
# --------------------- 按 segment 分组，计算每组：人数、平均R/F/M、总营收 --------------------- #
summary = (
    rfm.groupby("segment")
    .agg(customers=("customer_id", "count"),
         avg_recency_days=("recency", "mean"),
         avg_frequency=("frequency", "mean"),
         avg_monetary=("monetary", "mean"),
         total_revenue=("monetary", "sum"))
    .round(1)
    .sort_values("total_revenue", ascending=False)
)

# ---------------------------- 计算两个占比：人数占比 和 营收占比。 --------------------------- #
summary["pct_of_customers"] = (summary["customers"] / summary["customers"].sum() * 100).round(1)
summary["pct_of_revenue"] = (summary["total_revenue"] / summary["total_revenue"].sum() * 100).round(1)

print("=== RFM Segment Summary ===")
print(summary.to_string())
rfm.to_csv(OUT + "rfm_segments.csv", index=False)
summary.to_csv(OUT + "rfm_segment_summary.csv")


# ---------------------------------------------------------------------------- #
#                               可视化：细分市场规模与收入贡献对比                   #
# ---------------------------------------------------------------------------- #
fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))

order = summary.index
colors = sns.color_palette("viridis", len(order))

axes[0].barh(order, summary["pct_of_customers"], color=colors)
axes[0].set_title("按细分市场划分的客户份额", fontweight="bold")
axes[0].set_xlabel("% of customers")
axes[0].invert_yaxis()

axes[1].barh(order, summary["pct_of_revenue"], color=colors)
axes[1].set_title("各客户分层收入占比", fontweight="bold")
axes[1].set_xlabel("% of revenue")
axes[1].invert_yaxis()
axes[1].set_yticklabels([])

plt.suptitle("RFM Segmentation: Customer Count vs. Revenue Concentration", fontsize=14, fontweight="bold")
plt.tight_layout()
plt.savefig(VIZ + "04_rfm_segments.png", dpi=150)
plt.close()

# ---------------------------------------------------------------------------- #
#                           汇总分析与指标计算                                  #
# ---------------------------------------------------------------------------- #
from pathlib import Path

# 确保输出文件夹存在
Path(OUT).mkdir(parents=True, exist_ok=True)
Path(VIZ).mkdir(parents=True, exist_ok=True)

# 按客户分组汇总
# 注意：先保留原始精度，计算占比之后再处理显示格式
summary = (
    rfm.groupby("segment")
    .agg(
        customers=("customer_id", "count"),
        avg_recency_days=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
        total_revenue=("monetary", "sum"),
    )
    .sort_values("total_revenue", ascending=False)
)

total_customers = summary["customers"].sum()
total_revenue = summary["total_revenue"].sum()

if total_customers == 0:
    raise ValueError("没有可用于 RFM 分析的客户，请检查输入数据。")

# 客户人数占比
summary["pct_of_customers"] = (
    summary["customers"] / total_customers * 100
)

# 营收占比：总营收为 0 时无法计算，使用 NaN 表示
summary["pct_of_revenue"] = (
    summary["total_revenue"] / total_revenue * 100
    if total_revenue != 0
    else np.nan
)

# ---------------------------------------------------------------------------- #
#                      整理成目标表格：仅保留四列                               #
# ---------------------------------------------------------------------------- #

# 按示例中的顺序展示；如果出现 Other，也保留，避免遗漏客户
segment_order = [
    "Champions",
    "Needs Attention",
    "At Risk",
    "Loyal Customers",
    "Hibernating / Lost",
    "Promising / New",
    "Other",
]

# 只展示实际存在的分组，不凭空添加没有客户的分组
display_order = [
    name for name in segment_order
    if name in summary.index
]

table_numeric = (
    summary.loc[
        display_order,
        ["pct_of_customers", "pct_of_revenue", "avg_recency_days"]
    ]
    .rename(columns={
        "pct_of_customers": "% of customers",
        "pct_of_revenue": "% of revenue",
        "avg_recency_days": "Avg. days since last order",
    })
    .rename_axis("Segment")
    .reset_index()
)

# 单独创建展示用表格，避免百分号字符串影响原有绘图和计算
table_display = table_numeric.copy()

table_display["% of customers"] = (
    table_display["% of customers"].map(lambda x: f"{x:.1f}%")
)

table_display["% of revenue"] = (
    table_display["% of revenue"].map(
        lambda x: f"{x:.1f}%" if pd.notna(x) else "N/A"
    )
)

table_display["Avg. days since last order"] = (
    table_display["Avg. days since last order"]
    .map(lambda x: f"{x:.0f}")
)

# 控制台打印目标表格
print("\n=== RFM Segment Summary ===")
print(table_display.to_string(index=False))

# 保存客户级分群明细
rfm.to_csv(
    Path(OUT) / "rfm_segments.csv",
    index=False,
    encoding="utf-8-sig",
)

# 保存完整汇总，保留数值类型，便于后续分析
summary.round(2).to_csv(
    Path(OUT) / "rfm_segment_summary.csv",
    encoding="utf-8-sig",
)

# 保存四列展示表，格式与目标表格一致
table_display.to_csv(
    Path(OUT) / "rfm_segment_table.csv",
    index=False,
    encoding="utf-8-sig",
)


# 先拿到营收占比最高的分组名称
top_segment = summary['pct_of_revenue'].idxmax()
# 取出该分组对应的客户占比，at专门用来【单索引+单列】取单个值
top_customer_pct = summary.at[top_segment, 'pct_of_customers']
# 取出最高营收占比数值
top_revenue_pct = summary['pct_of_revenue'].max()

print(f"\nKey insight: '{top_segment}' segment is {top_customer_pct}% of customers, but drives {top_revenue_pct}% of revenue.")
