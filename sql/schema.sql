-- ============================================================
-- schema.sql
-- UrbanCart 分析型数据库建表脚本（MySQL 兼容版）
-- 
-- 说明：
-- 特性：幂等（可重复执行），每次执行会先清除旧表再重建。
-- ============================================================

-- 【重要】由于 MySQL 存在外键依赖，删表时必须先删子表（明细表），再删父表（主表）
DROP TABLE IF EXISTS ab_test_campaign;  -- 实验表（依赖 customers）
DROP TABLE IF EXISTS order_items;       -- 订单明细表（依赖 orders, products）
DROP TABLE IF EXISTS orders;            -- 订单表头（依赖 customers）
DROP TABLE IF EXISTS products;          -- 商品表（独立）
DROP TABLE IF EXISTS customers;         -- 客户表（独立）

-- ------------------------------------------------------------
-- 1. 客户维度表：记录客户基本信息、来源渠道与忠诚度
-- 粒度：一行 = 一个客户
-- ------------------------------------------------------------
CREATE TABLE customers (
    -- 【修改点】MySQL 中 TEXT 不能直接做主键（报错 1170），必须用 VARCHAR 并指定长度
    customer_id         VARCHAR(50) PRIMARY KEY COMMENT '客户唯一标识（主键）',
    signup_date         DATE COMMENT '客户注册日期',
    region              VARCHAR(50) COMMENT '客户所在地区',
    acquisition_channel VARCHAR(50) COMMENT '获客渠道（如广告/搜索/推荐）',
    loyalty_score       DOUBLE COMMENT '忠诚度评分'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='客户维度表';

-- ------------------------------------------------------------
-- 2. 商品维度表：记录商品品类、售价与成本
-- 粒度：一行 = 一个商品（SKU）
-- 注意：此处的 unit_price/unit_cost 为“当前”价格，历史成交价以 order_items 为准
-- ------------------------------------------------------------
CREATE TABLE products (
    product_id     VARCHAR(50) PRIMARY KEY COMMENT '商品唯一标识（主键）',
    category       VARCHAR(50) COMMENT '商品品类',
    -- 【修改点】金额推荐使用 DECIMAL 保证精度，避免浮点数计算误差
    unit_price     DECIMAL(10, 2) COMMENT '商品当前单价（售价）',
    unit_cost      DECIMAL(10, 2) COMMENT '商品当前单位成本',
    product_name   VARCHAR(255) COMMENT '商品名称'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='商品维度表';

-- ------------------------------------------------------------
-- 3. 订单事实表（表头）：一行 = 一个订单
-- 说明：region / acquisition_channel 为“下单当时”的快照冗余字段，
--       避免客户后续搬家或换渠道导致历史归因被改写
-- ------------------------------------------------------------
CREATE TABLE orders (
    order_id               VARCHAR(50) PRIMARY KEY COMMENT '订单唯一标识（主键）',
    customer_id            VARCHAR(50) COMMENT '外键：下单客户',
    order_date             DATE COMMENT '下单日期',
    status                 VARCHAR(50) COMMENT '订单状态（如已完成/取消/退货）',
    region                 VARCHAR(50) COMMENT '下单时的地区快照',
    acquisition_channel    VARCHAR(50) COMMENT '下单时的获客渠道快照',
    -- 【修改点】MySQL 的外键约束需要显式声明 CONSTRAINT
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订单事实表（表头）';

-- ------------------------------------------------------------
-- 4. 订单明细事实表（表体）：一行 = 订单中的一个商品
-- 说明：unit_price / unit_cost 为“成交时点”的价格与成本快照，
--       保证历史金额不随商品调价而变化
-- ------------------------------------------------------------
CREATE TABLE order_items (
    order_id      VARCHAR(50) COMMENT '外键：所属订单',
    product_id    VARCHAR(50) COMMENT '外键：购买的商品',
    quantity      INT COMMENT '购买数量',
    unit_price    DECIMAL(10, 2) COMMENT '成交时的单价（快照）',
    unit_cost     DECIMAL(10, 2) COMMENT '成交时的单位成本（快照）',
    CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES orders(order_id),
    CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='订单明细事实表（表体）';

-- ------------------------------------------------------------
-- 5. A/B 测试活动表：记录实验分组与转化结果
-- 粒度：一行 = 一个参与实验的客户
-- ------------------------------------------------------------
CREATE TABLE ab_test_campaign (
    customer_id   VARCHAR(50) COMMENT '外键：参与实验的客户',
    grp         VARCHAR(20) COMMENT '实验分组：control（对照）或 variant（实验）',
    converted     INT COMMENT '是否转化（0=否，1=是）',
    order_value   DECIMAL(10, 2) COMMENT '转化带来的订单金额',
    CONSTRAINT fk_ab_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A/B测试活动表';

-- ------------------------------------------------------------
-- 6. 索引：针对最常见的分析查询路径建立索引，提升查询性能
-- ------------------------------------------------------------
CREATE INDEX idx_orders_customer ON orders(customer_id);      -- 按客户查订单（客户分析）
CREATE INDEX idx_orders_date ON orders(order_date);            -- 按日期查订单（时间趋势分析）
CREATE INDEX idx_items_order ON order_items(order_id);         -- 订单 → 明细 的关联查询
CREATE INDEX idx_items_product ON order_items(product_id);     -- 商品 → 明细 的关联查询（商品分析）