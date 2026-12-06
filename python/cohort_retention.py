"""
Cohort Retention（同期群留存）分析。“同期群”是指在同一时间段内发生相同行为的用户群体。在这里，我们把首次购买月份相同的客户划分为一个 Cohort。
留存分析比单纯的“总活跃用户数”更能真实反映产品的客户粘性

建立每月客户留存率表：对于在第M个月首次购买的客户，统计其在第M个月、M+1个月、M+2个月……等各个月份仍保持活跃的比例。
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

order_level = pd.read_csv(OUT + "order_level_clean.csv", parse_dates=["order_date"])

# ---------------------------------------------------------------------------- #
#                               定义 Cohort（找到首购月）                         #
# ---------------------------------------------------------------------------- #
# 生成订单月份，Period类型，适合cohort
order_level["order_month"] = order_level["order_date"].dt.to_period("M") # 把日期收拢到它所在的月份。赋值给新列order_month
# 每个客户首次下单月份 =  cohort_month
first_purchase = order_level.groupby("customer_id")["order_month"].min().rename("cohort_month")
order_level = order_level.merge(first_purchase, on="customer_id") # 把首购月份贴回到明细表中。每一行订单，都有一个对应的“该客户是在哪个月首次下单”的标签

# ---------------------------------------------------------------------------- #
#                             计算留存周期（Period Number）                       #
# ---------------------------------------------------------------------------- #
"""计算当前订单所在的月份，距离该客户首购月份，相差了几个月。"""
order_level["period_number"] = (
    (order_level["order_month"].dt.year - order_level["cohort_month"].dt.year) * 12
    + (order_level["order_month"].dt.month - order_level["cohort_month"].dt.month)
)

# ---------------------------------------------------------------------------- #
#                                 构建 Cohort 透视表                             #
# ---------------------------------------------------------------------------- #
"""
按 [Cohort月份, 留存周期] 分组，统计 customer_id 的去重数量。nunique去重：因为同一个客户在同一个月内可能下多单，但留存分析只看“这个客户本月是否活跃（买过）”，一人只算一次。
"""
cohort_data = (
    order_level.groupby(["cohort_month", "period_number"])["customer_id"]
    .nunique()
    .reset_index()
)
cohort_pivot = cohort_data.pivot(index="cohort_month", columns="period_number", values="customer_id") # 透视表：行是 Cohort 月份，列是留存周期（0, 1, 2...），值是人数。

cohort_sizes = cohort_pivot.iloc[:, 0] # 取透视表的第 0 列，即 period_number = 0 的客户数（也就是这群人的初始总人数）。
retention = cohort_pivot.divide(cohort_sizes, axis=0).round(3)  # 用透视表的每一列除以初始人数，得到留存率，保留 3 位小数

retention.to_csv(OUT + "cohort_retention.csv")

print("=== Retention Table (first 6 periods, %) ===")
print((retention.iloc[:, :6] * 100).round(1).to_string())

# ---------------------------- 计算所有 Cohort 的平均留存曲线 --------------------------- #
# 把多个不同月份新增的同期群合并，算出首购后第 N 个月的整体平均留存，用来看产品通用留存曲线，不单独看某一个月的新增用户。
avg_retention = retention.mean(axis=0) * 100
print("\n=== Average retention by month-since-signup ===")
print(avg_retention.head(6).round(1).to_string())

# ---------------------------------------------------------------------------- #
#                               可视化：Cohort 留存热力图                         #
# ---------------------------------------------------------------------------- #
fig, ax = plt.subplots(figsize=(13, 7))
sns.heatmap(retention.iloc[:, :12] * 100, annot=True, fmt=".0f", cmap="Blues",
            ax=ax, cbar_kws={"label": "% Retained"}, vmin=0, vmax=100)
ax.set_title("月度同期留存率 (%)", fontsize=14, fontweight="bold")
ax.set_xlabel("首次购买以来的月数")
ax.set_ylabel("同期批次注册月份")
plt.tight_layout()
plt.savefig(VIZ + "05_cohort_retention_heatmap.png", dpi=150)
plt.close()

m1_retention = avg_retention.get(1, np.nan)
m3_retention = avg_retention.get(3, np.nan)
print(f"\nKey insight: on average, {m1_retention:.0f}% of a cohort returns in month 1, "
      f"dropping to {m3_retention:.0f}% by month 3.")
