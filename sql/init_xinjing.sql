-- MySQL 8+ 建议。执行前请确保已能使用 root 登录本地实例。
-- mysql -u root -p < sql/init_xinjing.sql

CREATE DATABASE IF NOT EXISTS xinjing
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE xinjing;

CREATE TABLE IF NOT EXISTS upload_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  filename VARCHAR(512) NOT NULL,
  uploader VARCHAR(128) NULL,
  status VARCHAR(32) NOT NULL COMMENT 'pending|parsing|success|failed',
  success_rows INT UNSIGNED NOT NULL DEFAULT 0,
  fail_rows INT UNSIGNED NOT NULL DEFAULT 0,
  error_message TEXT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_upload_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS orders (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  order_id VARCHAR(64) NOT NULL,
  customer VARCHAR(255) NOT NULL,
  product_model VARCHAR(255) NOT NULL,
  order_qty INT NOT NULL,
  finished_qty INT NOT NULL,
  due_date DATE NOT NULL,
  daily_capacity DECIMAL(16,4) NOT NULL,
  inventory_qty INT NOT NULL,
  status VARCHAR(32) NOT NULL COMMENT '未完成|生产中|已完成',
  priority VARCHAR(16) NOT NULL COMMENT '高|中|低',
  risk_level VARCHAR(16) NOT NULL COMMENT '低|中|高',
  risk_score DECIMAL(18,8) NOT NULL,
  risk_reasons_json JSON NULL,
  calc_detail_json JSON NULL,
  upload_record_id BIGINT UNSIGNED NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_orders_order_id (order_id),
  KEY idx_orders_customer (customer),
  KEY idx_orders_product (product_model),
  KEY idx_orders_due_date (due_date),
  KEY idx_orders_risk_level (risk_level),
  KEY idx_orders_status (status),
  CONSTRAINT fk_orders_upload_record
    FOREIGN KEY (upload_record_id) REFERENCES upload_records (id)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
