"""
为中型在线零售商“UrbanCart”生成一个逼真的合成电子商务数据集。数据覆盖18个月，包含季节性、客户流失模式、地区差异以及一项营销A/B测试。
输出文件（位于.../data）:
        customers.csv
        products.csv
        orders.csv
        order_item.csv
        ab_test_campaign.csv
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta  # 处理日期加减

RNG = np.random.default_rng(42)  # default_rng(42):创建随机数生成器，种子固定为 42，保证每次运行结果完全一致（可复现）。
START_DATE = datetime(2024, 1, 1)
END_DATE = datetime(2025, 6, 30)
N_DAYS = (END_DATE - START_DATE).days  # 18个月的总天数，后面用来随机生成注册日期等。

# ---------------------------------------------------------------------------- #
#                             1.生成客户表 customers.csv                         #
# ---------------------------------------------------------------------------- #
N_CUSTOMERS = 4000  # 模拟4000个客户
REGIONS = ["Northeast", "Midwest", "South", "West"]
CHANNELS = ["Organic Search", "Paid Social", "Email", "Referral", "Direct"]   # 5个获客渠道：自然搜索、付费社媒、邮件渠道、引荐 / 外部外链、直接访问
CHANNEL_WEIGHTS = [0.32, 0.24, 0.14, 0.10, 0.20]  # 给渠道设定非均匀权重让数据尽可能真实

signup_offsets = RNG.integers(0, N_DAYS, size=N_CUSTOMERS)  #integers左闭右开区间。一共生成size个随机整数，一维数组。注册偏移量，用来模拟用来模拟每个客户是在周期内哪一天注册的
customers = pd.DataFrame({
    "customer_id": [f"CUST{i:05d}" for i in range(1, N_CUSTOMERS + 1)],
    "signup_date": [START_DATE + timedelta(days=int(d)) for d in signup_offsets],  # 起始日期 + 随机偏移天数，算出每个客户真实注册时间
    "region": RNG.choice(REGIONS, size=N_CUSTOMERS, p=[0.27, 0.22, 0.31, 0.20]),  # 从 REGIONS 里随机选，后面p是每个地区的抽样概率
    "acquisition_channel": RNG.choice(CHANNELS, size=N_CUSTOMERS, p=CHANNEL_WEIGHTS),  #获客渠道设置的概率分配渠道
})

# --------------- 给每个客户一个隐藏的"忠诚度"分数，赋予一个潜在的“忠诚度”评分，以驱动购买频率和流失风险 -------------- #
"""
RNG.normal(0.5, 0.2, N_CUSTOMERS):正态分布随机采样：均值 0.5，标准差 0.2,一共生成 N_CUSTOMERS 个值
np.clip(..., 0.02, 0.98):截断函数：把所有数值限制在 [0.02, 0.98] 之间,正态分布天然会生出小于 0 或者大于 1 的数，但是忠诚度分数我们希望落在 0~1 区间，不能极端到 0/1，所以夹住边界，防止后续算概率时出错。
ps: 这个分数不会出现在最终 CSV 里（因为它是"潜在变量"）
忠诚度分越高：后续模拟里，这个客户越不容易流失、下单越频繁；分数越低，越容易流失、很少下单。
"""
customers["loyalty_score"] = np.clip(RNG.normal(0.5, 0.2, N_CUSTOMERS), 0.02, 0.98)
customers = customers.sort_values("signup_date").reset_index(drop=True)  # 排序之后原来的行索引会乱掉；重置行号从 0 开始


# ---------------------------------------------------------------------------- #
#                             2.生成产品表 products.csv                          #
# ---------------------------------------------------------------------------- #

"""
6 个品类，每个品类给出价格区间（低, 高）。总共 150 个产品，平均分到 6 个品类 → 每类 25 个。
"""
CATEGORIES = {
    "Electronics":   (40, 500),
    "Home & Kitchen": (10, 150),
    "Apparel":        (12, 90),
    "Beauty":         (8, 60),
    "Sports & Outdoors": (15, 200),
    "Office":         (5, 80),
}
N_PRODUCTS = 150

prod_rows = []
pid = 1  # 商品自增编号，从1开始
for cat, (low, high) in CATEGORIES.items():  # cat品类名称
    n_in_cat = N_PRODUCTS // len(CATEGORIES)  # 计算每个品类分多少产品
    for _ in range(n_in_cat): # 内层循环：在当前品类下，循环生成 n_in_cat 个商品。'_'代表循环变量不用，只用来控制循环次数
        price = round(RNG.uniform(low, high), 2)
        cost = round(price * RNG.uniform(0.4, 0.65), 2)  # margin 35-60%。毛利率 35%~60%，符合零售业常见水平
        prod_rows.append({
            "product_id": f"PROD{pid:04d}",
            "category": cat,
            "unit_price": price,
            "unit_cost": cost,
        })
        pid += 1
products = pd.DataFrame(prod_rows)
products["product_name"] = products["category"].str.slice(0, 4).str.upper() + "-" + products["product_id"].str.slice(-4) # 产品名生成

# ---------------------------------------------------------------------------- #
#                               3.生成订单与订单明细（核心部分）                    #
# ---------------------------------------------------------------------------- #
order_rows = []  # 存放订单主表的每一行字典（订单维度：订单号、客户、日期、状态）
item_rows = []  # 存放订单明细行（一个订单可以有多条商品记录）
order_id_counter = 1 # 订单自增编号

# ----------------------------------- 季节性函数 ---------------------------------- #
def seasonality_multiplier(date):  # 用乘数表达业务规律。月份季节性系数
    month = date.month
    if month in (11, 12):
        return 1.8          # holiday spike 假日购物季，订单量 ×1.8
    if month in (7, 8):
        return 1.15         # back to school 返校季，×1.15
    if month in (1, 2):
        return 0.75         # post-holiday lull 节后低谷，×0.75
    return 1.0  # 其他月份：×1.0

# ---------------------------------- 逐客户模拟下单 --------------------------------- #
for _, cust in customers.iterrows():
    days_active = (END_DATE - cust["signup_date"]).days  # 客户从注册到整个仿真周期结束，一共拥有多少天可以下单
    if days_active <= 0:
        continue  # 如果注册日期已经晚于仿真结束日期，直接跳过这个客户，不生成订单
    expected_orders = max(1, RNG.poisson(2 + cust["loyalty_score"] * 10))  # 忠诚度 loyalty_score 越高，期望下单次数越高。模拟泊松分布

    # 客户注册后第几天流失。流失模拟
    churn_day = RNG.integers(low=30, high=days_active + 30) if RNG.random() > cust["loyalty_score"] else RNG.integers(30, max(60, days_active // 2 + 30))
    active_window = min(days_active, churn_day)  # 客户真正可以下单的有效天数 = 仿真周期剩余天数 和 流失天数取更小值。客户流失之后，就不再产生新订单。判断用户有无提前流失

    order_days = sorted(RNG.integers(0, max(active_window, 1), size=expected_orders)) # size：需要生成多少个整数
    for od in order_days:
        order_date = cust["signup_date"] + timedelta(days=int(od))  # 算出真实下单日期；如果下单日期超过整个仿真结束时间，直接跳过这条订单。
        if order_date > END_DATE:
            continue
        mult = seasonality_multiplier(order_date)  # mult 是季节系数：旺季 1.8、淡季 0.75

        """
        旺季 mult=1.8 → min 后 = 1 → 阈值 = 0.8，RNG.random ()>0.8 才会跳过，也就是只有 20% 概率丢掉订单，80% 保留
        淡季 mult=0.75 → 阈值 = 0.75*0.55+0.25=0.6625，RNG.random ()>0.6625 就丢掉订单，33.75% 概率丢掉订单，下单变少
        """
        if RNG.random() > min(mult, 1.0) * 0.55 + 0.25:
            continue  # seasonality thins out orders in low season

# ----------------------------------- 订单主表 ----------------------------------- #
        order_id = f"ORD{order_id_counter:06d}"
        order_id_counter += 1
        status = RNG.choice(["completed", "returned", "cancelled"],
                             p=[0.86, 0.08, 0.06])
        order_rows.append({
            "order_id": order_id,
            "customer_id": cust["customer_id"],
            "order_date": order_date.date().isoformat(),
            "status": status,
            "region": cust["region"],
            "acquisition_channel": cust["acquisition_channel"],
        })

# ----------------------------------- 订单明细 ----------------------------------- #
        n_items = int(RNG.integers(1, 5))  # 每个订单随机选 1~4 个不同商品
        chosen_products = products.sample(n=n_items, random_state=RNG)
        for _, prod in chosen_products.iterrows():
            qty = RNG.integers(1, 4)  # 每个商品购买数量随机：1~3 件
            item_rows.append({
                "order_id": order_id,
                "product_id": prod["product_id"],
                "quantity": int(qty),
                "unit_price": prod["unit_price"],
                "unit_cost": prod["unit_cost"],
            })
orders = pd.DataFrame(order_rows)
order_items = pd.DataFrame(item_rows)

# ---------------------------------------------------------------------------- #
#                                  4.营销 A/B 测试                               #
# ---------------------------------------------------------------------------- #

"""
模拟向部分客户发送的邮件主题实验。
方案B（个性化主题）实现了真实且适度的提升效果。
"""

ab_customers = customers.sample(n=1500, random_state=7).copy()  # copy:生成一份独立副本，避免后续修改 ab_customers改动污染原始customers表
ab_customers["grp"] = RNG.choice(["control", "variant"], size=len(ab_customers), p=[0.5, 0.5])  # 从全部客户里随机挑 1500 人作为 A/B 实验样本，再随机对半拆分，一半对照组、一半实验组，用来做 A/B 测试

base_conv_rate = 0.084  # 基础转化率 8.4%
lift = 0.021  # true lift for variant group 人为设定真实提升（true lift），后续假设检验环节，就是用来验证：能不能从样本数据里，检测出这个 2.1% 的提升。
conv_prob = np.where(ab_customers["grp"] == "control", base_conv_rate, base_conv_rate + lift) # np.where(条件, 满足条件的值, 不满足的值)
ab_customers["converted"] = RNG.binomial(1, conv_prob) # 二项分布抽样。只做 1 次伯努利试验（只看这一个客户有没有转化）

ab_customers["order_value"] = np.where(
    ab_customers["converted"] == 1,
    np.round(RNG.gamma(shape=3.0, scale=18, size=len(ab_customers)) + 15, 2),
    0.0
)  # Gamma 分布非常适合模拟订单金额、消费金额这类数据。增加 15 不会改变原始分布的方差和标准差，只会使整个分布向右平移
ab_test = ab_customers[["customer_id", "grp", "converted", "order_value"]].reset_index(drop=True)

# ---------------------------------------------------------------------------- #
#                                     保存csv                                   #
# ---------------------------------------------------------------------------- #

customers.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/customers.csv", index=False)
products.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/products.csv", index=False)
orders.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/orders.csv", index=False)
order_items.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/order_items.csv", index=False)
ab_test.to_csv("/Users/xlchen/Desktop/python/Urbancart_Data_Analysis-main_operate/data/ab_test_campaign.csv", index=False)

print(f"Customers:   {len(customers):,}")
print(f"Products:    {len(products):,}")
print(f"Orders:      {len(orders):,}")
print(f"Order items: {len(order_items):,}")
print(f"AB test rows:{len(ab_test):,}")
