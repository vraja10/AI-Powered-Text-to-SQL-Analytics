-- MySQL Schema & Seed Script for AI SQL Query Generator
-- Run: mysql -u root -p < mysql_seed.sql

CREATE DATABASE IF NOT EXISTS ecommerce_analytics
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ecommerce_analytics;

DROP TABLE IF EXISTS support_tickets;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS marketing_campaigns;

CREATE TABLE customers (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    segment ENUM('Enterprise', 'SMB', 'Consumer', 'VIP') NOT NULL,
    country VARCHAR(80) NOT NULL,
    city VARCHAR(80) NOT NULL,
    signup_date DATE NOT NULL,
    lifetime_value DECIMAL(12, 2) NOT NULL DEFAULT 0.00
);

CREATE TABLE products (
    product_id INT AUTO_INCREMENT PRIMARY KEY,
    sku VARCHAR(40) NOT NULL UNIQUE,
    product_name VARCHAR(150) NOT NULL,
    category VARCHAR(80) NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    cost_price DECIMAL(10, 2) NOT NULL,
    stock_quantity INT NOT NULL DEFAULT 0,
    rating DECIMAL(3, 2) NOT NULL DEFAULT 4.50
);

CREATE TABLE orders (
    order_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    order_date DATETIME NOT NULL,
    status ENUM('Delivered', 'Shipped', 'Processing', 'Cancelled', 'Refunded') NOT NULL,
    payment_method ENUM('Credit Card', 'UPI', 'PayPal', 'Wire Transfer') NOT NULL,
    sales_channel ENUM('Web', 'Mobile App', 'Partner', 'Direct Sales') NOT NULL,
    shipping_cost DECIMAL(8, 2) NOT NULL DEFAULT 0.00,
    total_amount DECIMAL(12, 2) NOT NULL,
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE order_items (
    order_item_id INT AUTO_INCREMENT PRIMARY KEY,
    order_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    discount_pct DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
    line_total DECIMAL(12, 2) NOT NULL,
    CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES orders(order_id),
    CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE support_tickets (
    ticket_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    order_id INT NULL,
    category ENUM('Billing', 'Shipping', 'Product Defect', 'Account', 'Feature Request') NOT NULL,
    priority ENUM('Low', 'Medium', 'High', 'Critical') NOT NULL,
    status ENUM('Open', 'In Progress', 'Resolved', 'Closed') NOT NULL,
    created_at DATETIME NOT NULL,
    resolution_hours DECIMAL(6, 2) NULL,
    satisfaction_score DECIMAL(3, 2) NULL,
    CONSTRAINT fk_tickets_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    CONSTRAINT fk_tickets_order FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE marketing_campaigns (
    campaign_id INT AUTO_INCREMENT PRIMARY KEY,
    campaign_name VARCHAR(140) NOT NULL,
    channel ENUM('Search Ads', 'Social Media', 'Email', 'Affiliate', 'Webinar') NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    budget DECIMAL(12, 2) NOT NULL,
    spend DECIMAL(12, 2) NOT NULL,
    conversions INT NOT NULL,
    attributed_revenue DECIMAL(12, 2) NOT NULL
);

-- Seed sample records (same dataset structure as built-in demo DB)
INSERT INTO customers (customer_id, full_name, email, segment, country, city, signup_date, lifetime_value) VALUES
(1, 'Aarav Sharma', 'aarav.sharma@example.com', 'Enterprise', 'India', 'Bengaluru', '2025-02-14', 18450.00),
(2, 'Maya Lin', 'maya.lin@example.com', 'VIP', 'United States', 'San Francisco', '2025-03-08', 14220.50),
(3, 'Liam O''Connor', 'liam.oconnor@example.com', 'SMB', 'United Kingdom', 'London', '2025-04-19', 6840.00),
(4, 'Sofia Rossi', 'sofia.rossi@example.com', 'Consumer', 'Germany', 'Berlin', '2025-05-22', 2390.75),
(5, 'Noah Takahashi', 'noah.takahashi@example.com', 'Enterprise', 'Japan', 'Tokyo', '2025-06-11', 21900.00),
(6, 'Priya Nair', 'priya.nair@example.com', 'VIP', 'India', 'Mumbai', '2025-07-03', 11340.25),
(7, 'Elena Vance', 'elena.vance@example.com', 'SMB', 'United States', 'Austin', '2025-08-15', 7420.00),
(8, 'Lucas Meyer', 'lucas.meyer@example.com', 'Consumer', 'Canada', 'Toronto', '2025-09-27', 1980.40);

INSERT INTO products (product_id, sku, product_name, category, unit_price, cost_price, stock_quantity, rating) VALUES
(1, 'SKU-CLD-01', 'CloudSync Pro License', 'SaaS & Licenses', 499.00, 95.00, 999, 4.85),
(2, 'SKU-DSK-02', 'ErgoFlow Standing Desk', 'Office Hardware', 649.00, 380.00, 42, 4.72),
(3, 'SKU-MON-03', 'UltraView 34 Curved Monitor', 'Electronics', 799.00, 490.00, 28, 4.80),
(4, 'SKU-KEY-04', 'MechType Wireless Keyboard', 'Accessories', 159.00, 68.00, 145, 4.64),
(5, 'SKU-AUD-05', 'StudioANC Headphones', 'Electronics', 299.00, 140.00, 76, 4.78),
(6, 'SKU-SEC-06', 'VaultGuard Hardware Key', 'Security', 89.00, 31.00, 310, 4.91),
(7, 'SKU-AI-07', 'DataPulse AI Analytics Add-on', 'SaaS & Licenses', 299.00, 45.00, 999, 4.88),
(8, 'SKU-DOC-08', 'ThunderDock Pro Hub', 'Accessories', 219.00, 98.00, 64, 4.55);

INSERT INTO marketing_campaigns (campaign_name, channel, start_date, end_date, budget, spend, conversions, attributed_revenue) VALUES
('Q1 Cloud Modernization', 'Search Ads', '2026-01-05', '2026-03-31', 25000.00, 23400.00, 312, 98400.00),
('Spring Hardware Refresh', 'Social Media', '2026-03-01', '2026-05-15', 18000.00, 17250.00, 198, 61200.00),
('Enterprise Security Summit', 'Webinar', '2026-04-10', '2026-06-20', 12000.00, 11400.00, 145, 74500.00),
('VIP Loyalty Retention', 'Email', '2026-06-01', '2026-08-31', 6500.00, 5980.00, 264, 83900.00),
('Partner Accelerator Q3', 'Affiliate', '2026-07-15', '2026-10-15', 15000.00, 13800.00, 176, 54300.00),
('Year-End AI Suite Push', 'Search Ads', '2026-10-01', '2026-12-10', 30000.00, 27100.00, 389, 132600.00);

INSERT INTO orders (order_id, customer_id, order_date, status, payment_method, sales_channel, shipping_cost, total_amount) VALUES
(1, 1, '2026-07-04 10:15:00', 'Delivered', 'Wire Transfer', 'Direct Sales', 0.00, 2495.00),
(2, 2, '2026-07-18 14:30:00', 'Delivered', 'Credit Card', 'Web', 25.00, 1448.00),
(3, 3, '2026-08-02 09:45:00', 'Delivered', 'PayPal', 'Web', 15.00, 958.00),
(4, 4, '2026-08-19 16:20:00', 'Cancelled', 'Credit Card', 'Mobile App', 0.00, 299.00),
(5, 5, '2026-09-05 11:05:00', 'Delivered', 'Wire Transfer', 'Direct Sales', 0.00, 3992.00),
(6, 6, '2026-09-21 18:10:00', 'Delivered', 'UPI', 'Mobile App', 12.00, 1098.00),
(7, 7, '2026-10-08 13:50:00', 'Shipped', 'Credit Card', 'Partner', 20.00, 1598.00),
(8, 8, '2026-10-25 15:40:00', 'Delivered', 'PayPal', 'Web', 10.00, 458.00),
(9, 1, '2026-11-11 09:15:00', 'Delivered', 'Wire Transfer', 'Direct Sales', 0.00, 2990.00),
(10, 2, '2026-11-28 17:25:00', 'Processing', 'Credit Card', 'Web', 0.00, 1098.00),
(11, 5, '2026-12-03 12:00:00', 'Shipped', 'Wire Transfer', 'Direct Sales', 0.00, 2394.00),
(12, 6, '2026-12-08 19:30:00', 'Processing', 'UPI', 'Mobile App', 15.00, 799.00);

INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_pct, line_total) VALUES
(1, 1, 5, 499.00, 0.00, 2495.00),
(2, 2, 1, 649.00, 0.00, 649.00),
(2, 3, 1, 799.00, 0.00, 799.00),
(3, 3, 1, 799.00, 0.00, 799.00),
(3, 4, 1, 159.00, 0.00, 159.00),
(4, 5, 1, 299.00, 0.00, 299.00),
(5, 1, 4, 499.00, 0.00, 1996.00),
(5, 7, 4, 499.00, 0.00, 1996.00),
(6, 3, 1, 799.00, 0.00, 799.00),
(6, 5, 1, 299.00, 0.00, 299.00),
(7, 3, 2, 799.00, 0.00, 1598.00),
(8, 5, 1, 299.00, 0.00, 299.00),
(8, 4, 1, 159.00, 0.00, 159.00),
(9, 7, 10, 299.00, 0.00, 2990.00),
(10, 3, 1, 799.00, 0.00, 799.00),
(10, 5, 1, 299.00, 0.00, 299.00),
(11, 7, 6, 299.00, 0.00, 1794.00),
(11, 5, 2, 299.00, 0.00, 598.00),
(12, 3, 1, 799.00, 0.00, 799.00);

INSERT INTO support_tickets (customer_id, order_id, category, priority, status, created_at, resolution_hours, satisfaction_score) VALUES
(2, 2, 'Shipping', 'Medium', 'Resolved', '2026-07-20 10:00:00', 14.5, 4.6),
(4, 4, 'Billing', 'High', 'Closed', '2026-08-20 09:30:00', 6.2, 4.2),
(3, 3, 'Product Defect', 'Low', 'Resolved', '2026-08-08 15:10:00', 28.0, 4.5),
(7, 7, 'Shipping', 'High', 'In Progress', '2026-10-12 11:45:00', NULL, NULL),
(1, 9, 'Feature Request', 'Medium', 'Open', '2026-11-15 16:00:00', NULL, NULL),
(6, 12, 'Account', 'Critical', 'In Progress', '2026-12-09 08:20:00', NULL, NULL);
