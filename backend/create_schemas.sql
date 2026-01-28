-- staging and warehouse SQL (Postgres)
-- NOTE: Django creates these tables in public schema, not separate schemas

-- Staging table for raw uploads
CREATE TABLE IF NOT EXISTS staging_raw (
    id SERIAL PRIMARY KEY,
    filename VARCHAR(255),
    source VARCHAR(128) DEFAULT 'upload',
    data JSONB,
    upload_time TIMESTAMP DEFAULT now()
);

-- Rejected uploads tracking
CREATE TABLE IF NOT EXISTS staging_rejected_upload (
    id SERIAL PRIMARY KEY,
    filename VARCHAR(255),
    source VARCHAR(128) DEFAULT 'upload',
    error_file VARCHAR(500),
    total_rows INT,
    rejected_rows INT,
    created_at TIMESTAMP DEFAULT now()
);

-- Warehouse Dimension: Farmers
CREATE TABLE IF NOT EXISTS warehouse_dim_farmer (
    farmer_key SERIAL PRIMARY KEY,
    farmer_id INT,
    name VARCHAR(150),
    phone VARCHAR(20),
    account_status VARCHAR(20)
);

-- Warehouse Dimension: Users
CREATE TABLE IF NOT EXISTS warehouse_dim_user (
    user_key SERIAL PRIMARY KEY,
    user_id INT,
    name VARCHAR(150),
    role VARCHAR(50)
);

-- Warehouse Dimension: Dates
CREATE TABLE IF NOT EXISTS warehouse_dim_date (
    date_key DATE PRIMARY KEY,
    year INT,
    month INT,
    day INT
);

-- Warehouse Fact: Deliveries
CREATE TABLE IF NOT EXISTS warehouse_fact_delivery (
    fact_id SERIAL PRIMARY KEY,
    farmer_key INT REFERENCES warehouse_dim_farmer(farmer_key),
    operator_key INT REFERENCES warehouse_dim_user(user_key),
    date DATE,
    quantity DECIMAL(10,2),
    quality_grade VARCHAR(1),
    amount DECIMAL(10,2)
);
