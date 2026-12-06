"""
分析 UrbanCart 邮件主题行 A/B 测试：
控制组 = 通用主题行
实验组 = 个性化主题行
检验转化率差异是否具有统计显著性，并量化其带来的收入影响。
"""

import pandas as pd
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ========== 中文字体配置 ==========
plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Heiti SC', 'Arial Unicode MS', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

DATA = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/"
OUT = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/outputs/"
VIZ = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/visuals/"

df = pd.read_csv(DATA + "ab_test_campaign.csv")

# ---------------------------------- 基础描述性统计 --------------------------------- #
summary = df.groupby("grp").agg(
    n=("customer_id", "count"),
    conversions=("converted", "sum"),
    avg_order_value=("order_value", "mean"),
).reset_index()  # 本组平均订单金额；没转化的 order_value 是 0，也会参与这个均值计算
summary["conversion_rate"] = summary["conversions"] / summary["n"]  # 转化率

# ---------------------------------------------------------------------------- #
#                                  双样本比例 Z 检验                              #
# ---------------------------------------------------------------------------- #
# -------------- 提取两组的数据，计算各自的样本量 n1, n2、转化数 x1, x2 和转化率 p1, p2 -------------- #
control = df[df["grp"] == "control"]
variant = df[df["grp"] == "variant"]

n1, n2 = len(control), len(variant)
x1, x2 = control["converted"].sum(), variant["converted"].sum()
p1, p2 = x1 / n1, x2 / n2

p_pool = (x1 + x2) / (n1 + n2)
se = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
z_stat = (p2 - p1) / se
p_value = 2 * (1 - stats.norm.cdf(abs(z_stat)))

"""
合并比例 p_pool：假设两组本质上没区别，把他们混在一起算一个总的转化率。
标准误 se：基于合并比例算出两组差异的“标准波动范围”。
Z 统计量 z_stat：实际差异 (p2 - p1) 除以标准误。Z 值越大，说明差异越显著（偏离零假设越远）。
P 值 p_value：stats.norm.cdf 是正态分布的累积分布函数。乘 2 是因为我们要做双侧检验（只关心有没有差异，不关心谁高谁低）。P 值代表“如果两组真没区别，纯靠运气出现这么大差异的概率”。

P 值越小：“运气能解释这个差异” 这件事越不可能 → 越支持两组确实有区别
P 值越大：现在看到的差别，很大可能只是随机碰出来的，两组极有可能无差异。
"""

# ---------------------------------------------------------------------------- #
#                                 95% 置信区间（CI）                             #
# ---------------------------------------------------------------------------- #
se_diff = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
ci_low = (p2 - p1) - 1.96 * se_diff  # 置信区间下界
ci_high = (p2 - p1) + 1.96 * se_diff  # 置信区间上界

"""
这里的标准误 se_diff 是不合并方差算出来的（因为我们不在零假设下，要用各自样本的方差）。
1.96 是正态分布下 95% 置信水平的临界值（经验法则）。
结果代表：我们有 95% 的把握认为，两组真实转化率的差值落在这个 [ci_low, ci_high] 区间内。如果这个区间不包含 0，说明差异是真实存在的
"""

print(f"\nControl conversion rate: {p1:.2%} (n={n1})")
print(f"Variant conversion rate: {p2:.2%} (n={n2})")
print(f"Absolute lift: {(p2 - p1):.2%}  (relative lift: {(p2/p1 - 1):.1%})")
print(f"Z-statistic: {z_stat:.3f}")
print(f"P-value: {p_value:.4f}")
print(f"95% CI for difference: [{ci_low:.2%}, {ci_high:.2%}]")
alpha = 0.05
result = "statistically significant" if p_value < alpha else "not statistically significant"
print(f"Result at alpha=0.05: {result}")

# ---------------------------------------------------------------------------- #
#                                 业务价值估算（量化收益）                         #
# ---------------------------------------------------------------------------- #
avg_value_when_converted = df[df["converted"] == 1]["order_value"].mean()
full_base = 4000  # total customer base size
incremental_conversions_per_1000 = (p2 - p1) * 1000
projected_incremental_revenue = (p2 - p1) * full_base * avg_value_when_converted
"""
这里的逻辑是：如果我们将实验组的策略推给全量 4000 个用户，能多赚多少钱
avg_value_when_converted：只算转化了的人的平均客单价（之前未转化的人 order_value 是 0，不能混在一起算）
incremental_conversions_per_1000：每 1000 个发信人里，能多转化多少个（绝对提升量）
projected_incremental_revenue：绝对提升率 × 总人数 × 转化者平均客单价 = 预计带来的增量营收。
"""

print(f"\nAvg order value when converted: ${avg_value_when_converted:.2f}")
print(f"Incremental conversions per 1,000 customers emailed: {incremental_conversions_per_1000:.1f}")
print(f"Projected incremental revenue if rolled out to all {full_base:,} customers: "
      f"${projected_incremental_revenue:,.0f}")

# ----------------------------------- 保存结果 ----------------------------------- #
results = pd.DataFrame([{
    "control_n": n1, "variant_n": n2,
    "control_conv_rate": round(p1, 4), "variant_conv_rate": round(p2, 4),
    "absolute_lift": round(p2 - p1, 4), "relative_lift_pct": round((p2/p1 - 1) * 100, 2),
    "z_stat": round(z_stat, 3), "p_value": np.round(p_value, 4),
    "ci_95_low": round(ci_low, 4), "ci_95_high": round(ci_high, 4),
    "significant_at_05": p_value < alpha,
    "projected_incremental_revenue": round(projected_incremental_revenue, 0),
}])
results.to_csv(OUT + "ab_test_results.csv", index=False)

# ---------------------------------------------------------------------------- #
#                                 可视化：转化率与CI的比较                         #
# ---------------------------------------------------------------------------- #

fig, ax = plt.subplots(figsize=(7, 5.5))
rates = [p1 * 100, p2 * 100]
errs = [1.96 * np.sqrt(p1 * (1 - p1) / n1) * 100, 1.96 * np.sqrt(p2 * (1 - p2) / n2) * 100]
bars = ax.bar(["Control\n(generic subject\n通用主题)", "Variant\n(personalized subject\n个性化主题)"], rates,
              yerr=errs, capsize=8, color=["#8d99ae", "#e07a5f"])
ax.set_ylabel("Conversion Rate (%)")
ax.set_title(f"A/B测试：电子邮件主题行 \np = {p_value:.4f} ({result})",
             fontsize=13, fontweight="bold")
for bar, rate in zip(bars, rates):
    ax.text(bar.get_x() + bar.get_width()/2, rate + 0.4, f"{rate:.2f}%",
            ha="center", fontweight="bold")
plt.tight_layout()
plt.savefig(VIZ + "06_ab_test_conversion.png", dpi=150)
plt.close()

print("\nSaved results to outputs/ab_test_results.csv and chart to visuals/06_ab_test_conversion.png")
