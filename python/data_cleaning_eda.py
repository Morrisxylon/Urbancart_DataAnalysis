"""加载原始CSV文件，执行数据质量检查与清洗，并生成收入趋势、品类结构和区域表现的探索性可视化图表。"""

import pandas as pd
import matplotlib
matplotlib.use("Agg")  # 设置 matplotlib 后端为 Agg，这是一个无 GUI、纯后台绘图引擎
import matplotlib.pyplot as plt
import seaborn as sns

# ========== 中文字体配置 ==========
plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Heiti SC', 'Arial Unicode MS', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

# sns.set_theme(style="whitegrid", palette="deep")  # 全局设置 seaborn 主题。
DATA = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/"
VIZ = "/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/visuals/"

# --------------------------------- 读取 4 张原始表 -------------------------------- #
orders = pd.read_csv(DATA + "orders.csv", parse_dates=["order_date"])  # parse_dates:自动识别成日期时间格式
order_items = pd.read_csv(DATA + "order_items.csv")
products = pd.read_csv(DATA + "products.csv")
customers = pd.read_csv(DATA + "customers.csv", parse_dates=["signup_date"])

# ---------------------------------------------------------------------------- #
#                                    数据质量检查                                #
# ---------------------------------------------------------------------------- #
print("=== Data Quality Report ===")
for name, df in [("orders", orders), ("order_items", order_items),
                  ("products", products), ("customers", customers)]:
    nulls = df.isnull().sum().sum()  # 统计空值
    dupes = df.duplicated().sum()  # 统计重复值
    print(f"{name:15s} | rows={len(df):>7,} | nulls={nulls:>4} | dupes={dupes:>4}")

bad_prices = (order_items["unit_price"] <= 0).sum()
bad_qty = (order_items["quantity"] <= 0).sum()  # 检查非法值
print(f"\nInvalid prices: {bad_prices}, invalid quantities: {bad_qty}")

# ---------------------------------------------------------------------------- #
#                                   构建分析就绪宽表                              #
# ---------------------------------------------------------------------------- #

completed = orders[orders["status"] == "completed"].copy()  # 只分析"已完成"的订单。采用“净成交口径”
line_level = completed.merge(order_items, on="order_id").merge(
    products[["product_id", "category", "product_name"]], on="product_id"
)  # 按order_id合并order订单主表与order_item明细表；然后按product_id合并
line_level["line_revenue"] = line_level["quantity"] * line_level["unit_price"]  # 计算行级营收

order_level = (
    line_level.groupby(["order_id", "customer_id", "order_date", "region", "acquisition_channel"])
    .agg(order_revenue=("line_revenue", "sum"))
    .reset_index()
) # 按 5 个维度分组：订单 ID、客户 ID、下单日期、区域、获客渠道
order_level.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/outputs/order_level_clean.csv", index=False)

print(f"\nCompleted orders: {len(completed):,} / {len(orders):,} "
      f"({len(completed)/len(orders):.1%})")
print(f"Total revenue: ${order_level['order_revenue'].sum():,.0f}")
print(f"Average order value: ${order_level['order_revenue'].mean():.2f}")

# ---------------------------------------------------------------------------- #
#                                  图 1：月度营收趋势                             #
# ---------------------------------------------------------------------------- #

monthly = order_level.set_index("order_date").resample("MS")["order_revenue"].sum()  #把日期设为索引，做时间重采样。求得每月营收求和
fig, ax = plt.subplots(figsize=(10, 5))
monthly.plot(ax=ax, marker="o", linewidth=2, color="#2b6777")
ax.set_title("月度营收趋势 — UrbanCart (2024–2025)", fontsize=14, fontweight="bold")
ax.set_xlabel("")
ax.set_ylabel("Revenue ($)")
ax.yaxis.set_major_formatter(lambda x, _: f"${x/1000:.0f}K")
plt.tight_layout()
plt.savefig(VIZ + "01_monthly_revenue_trend.png", dpi=150)
plt.close()

# ---------------------------------------------------------------------------- #
#                                 图 2：品类营收横向条形图                         #
# ---------------------------------------------------------------------------- #

cat_rev = line_level.groupby("category")["line_revenue"].sum().sort_values(ascending=True)
fig, ax = plt.subplots(figsize=(9, 5))
cat_rev.plot(kind="barh", ax=ax, color="#c94277")
ax.set_title("品类营收横向条形图", fontsize=14, fontweight="bold")
ax.set_xlabel("Revenue ($)")
ax.xaxis.set_major_formatter(lambda x, _: f"${x/1000:.0f}K")
plt.tight_layout()
plt.savefig(VIZ + "02_revenue_by_category.png", dpi=150)
plt.close()

# ---------------------------------------------------------------------------- #
#                                 区域 × 渠道营收热力图                           #
# ---------------------------------------------------------------------------- #

pivot = order_level.pivot_table(
    index="region", columns="acquisition_channel", values="order_revenue", aggfunc="sum"
) # 数据透视表
fig, ax = plt.subplots(figsize=(9, 5))
sns.heatmap(pivot / 1000, annot=True, fmt=".0f", cmap="YlGnBu", ax=ax,
            cbar_kws={"label": "Revenue ($K)"})
ax.set_title("按地区 × 获得渠道划分的营收收入", fontsize=14, fontweight="bold")
plt.tight_layout()
plt.savefig(VIZ + "03_region_channel_heatmap.png", dpi=150)
plt.close()

print("\n已保存3张图表到 /visuals，清洗后的订单级数据表已保存到 /outputs。")
