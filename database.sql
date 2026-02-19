-- ============================================================
-- Pet Marketplace Database Schema
-- Run: mysql -u root -p < database.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS pet_marketplace
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE pet_marketplace;

-- ─── Users ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(100) UNIQUE NOT NULL,
    email         VARCHAR(255) UNIQUE NULL,
    password_hash VARCHAR(255) NOT NULL DEFAULT '',
    google_id     VARCHAR(100) UNIQUE NULL,       -- set for Google OAuth users
    role          VARCHAR(20)  DEFAULT 'user',   -- 'user' | 'admin'
    is_blocked    TINYINT(1)   DEFAULT 0,
    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- ─── Pets ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS pets (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    user_id         INT NOT NULL,
    pet_type        VARCHAR(20)    NOT NULL,          -- 'Dog' | 'Cat'
    pet_name        VARCHAR(100)   NOT NULL,
    gender          VARCHAR(20),                      -- 'Male' | 'Female'
    price           DECIMAL(10,2)  DEFAULT 0.00,
    negotiable      TINYINT(1)     DEFAULT 0,
    adoption_type   VARCHAR(20),                      -- 'Sell' | 'Free Adoption'
    description     TEXT,
    contact_number  VARCHAR(20),
    whatsapp_number VARCHAR(20),
    pincode         VARCHAR(10),
    latitude        DECIMAL(10,7)  NULL,
    longitude       DECIMAL(10,7)  NULL,
    address         TEXT,
    created_at      TIMESTAMP      DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ─── Pet Images ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS pet_images (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    pet_id           INT NOT NULL,
    image_filename   VARCHAR(255) NOT NULL,
    FOREIGN KEY (pet_id) REFERENCES pets(id) ON DELETE CASCADE
);

-- ─── Favorites ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS favorites (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT NOT NULL,
    pet_id     INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_fav (user_id, pet_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (pet_id)  REFERENCES pets(id)  ON DELETE CASCADE
);

-- ─── Reports ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS reports (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    pet_id     INT NOT NULL,
    reporter_name VARCHAR(100) DEFAULT NULL,   -- optional
    reason     TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pet_id) REFERENCES pets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    pet_id      INT NOT NULL,
    sender_id   INT NOT NULL,
    receiver_id INT NOT NULL,
    message     TEXT NOT NULL,
    is_read     TINYINT(1) DEFAULT 0,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pet_id)      REFERENCES pets(id)  ON DELETE CASCADE,
    FOREIGN KEY (sender_id)   REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (receiver_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ─── Password Reset Tokens ───────────────────────────────────
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT          NOT NULL,
    token      VARCHAR(100) NOT NULL UNIQUE,
    expires_at DATETIME     NOT NULL,
    used       TINYINT(1)   NOT NULL DEFAULT 0,
    created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ─── Default Admin User ──────────────────────────────────────
-- Password: admin123  (change immediately after first login)
-- Generated with: werkzeug.security.generate_password_hash('admin123')
-- Uncomment to insert a default admin:
-- INSERT INTO users (username, password_hash, role)
-- VALUES ('admin', 'pbkdf2:sha256:600000$...', 'admin');
