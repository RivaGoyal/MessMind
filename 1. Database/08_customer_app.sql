-- =====================================================================
-- MessMind - Customer app: online orders and (demo) payments
-- =====================================================================
-- One payment row per order. DEMO MODE: no money is moved - the row only
-- records which method the customer chose, so the whole flow can be shown.
-- Safe to run again.
-- =====================================================================

USE MessMind;

CREATE TABLE IF NOT EXISTS OrderPayment (
    payment_id INT AUTO_INCREMENT PRIMARY KEY,
    order_id INT NOT NULL,
    amount DECIMAL(12,2) NOT NULL,
    payment_method VARCHAR(20) NOT NULL,
    payment_status VARCHAR(20) NOT NULL DEFAULT 'PAID',
    reference_no VARCHAR(40) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT TRUE,
    paid_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    refunded_at DATETIME NULL,
    UNIQUE KEY uq_payment_order (order_id),
    UNIQUE KEY uq_payment_reference (reference_no),
    CONSTRAINT fk_payment_order FOREIGN KEY (order_id)
        REFERENCES CustomerOrder(order_id) ON DELETE CASCADE,
    CONSTRAINT chk_payment_amount CHECK (amount >= 0),
    CONSTRAINT chk_payment_method CHECK (payment_method IN ('UPI', 'CARD', 'CASH')),
    CONSTRAINT chk_payment_status CHECK (payment_status IN ('PAID', 'REFUNDED'))
);
