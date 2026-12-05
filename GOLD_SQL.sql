--1
SELECT c.*, l.loan_amount
FROM customers c
LEFT JOIN loans l ON c.customer_id = l.customer_id
WHERE c.city = 'Lake Devon';

--2
SELECT c.city, SUM(l.loan_amount) AS total_loan_amount
FROM customers c
JOIN loans l ON c.customer_id = l.customer_id
WHERE c.credit_score BETWEEN 400 AND 600
GROUP BY c.city
ORDER BY total_loan_amount DESC
LIMIT 10;

--3
SELECT a.account_id, c.first_name, c.last_name, c.credit_score, c.created_at
FROM customers c
JOIN accounts a ON c.customer_id = a.customer_id
ORDER BY c.created_at DESC, c.credit_score DESC
LIMIT 10;

--4
SELECT c.first_name, c.last_name, c.email, c.city, AVG(t.amount_usd) AS avg_transaction_amount
FROM customers c
JOIN accounts a ON c.customer_id = a.customer_id
JOIN transactions t ON a.account_id = t.account_id
GROUP BY c.customer_id, c.first_name, c.last_name, c.email, c.city
ORDER BY avg_transaction_amount DESC
LIMIT 10;

--5
SELECT * 
FROM accounts
ORDER BY open_date ASC
LIMIT 20;

--6
WITH biggest_loan_client AS (
    SELECT customer_id
    FROM loans
    ORDER BY loan_amount DESC
    LIMIT 1
)
SELECT t.amount_usd, t.transaction_date
FROM transactions t
JOIN accounts a ON t.account_id = a.account_id
JOIN biggest_loan_client blc ON a.customer_id = blc.customer_id
ORDER BY t.transaction_date ASC
LIMIT 1;


--7
SELECT city, COUNT(*) AS customer_count
FROM customers
GROUP BY city
ORDER BY customer_count DESC
LIMIT 5;


--8
SELECT
    c.customer_id,
    CONCAT_WS(' ', c.first_name, c.last_name) AS full_name,
    l.loan_id,
    l.loan_amount,
    l.start_date AS loan_start_date,
    a.account_id,
    a.balance_usd,
    a.open_date AS account_open_date
FROM loans l
JOIN customers c ON c.customer_id = l.customer_id
JOIN accounts a ON a.customer_id = l.customer_id
WHERE l.start_date = DATE '2019-02-12'
ORDER BY l.loan_amount DESC, l.loan_id ASC
LIMIT 1;


--9
SELECT
    t.transaction_id,
    t.amount_usd,
    t.transaction_date,
    c.customer_id,
    CONCAT_WS(' ', c.first_name, c.last_name) AS full_name
FROM transactions t
JOIN accounts a ON a.account_id = t.account_id
JOIN customers c ON c.customer_id = a.customer_id
WHERE t.transaction_date >= TIMESTAMP '2023-01-01 00:00:00'
  AND t.transaction_date < TIMESTAMP '2023-02-01 00:00:00'
ORDER BY t.amount_usd DESC, t.transaction_id ASC
LIMIT 10;

--10
SELECT m.city, SUM(t.amount_usd) AS total_transaction_amount
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
GROUP BY m.city
ORDER BY total_transaction_amount DESC
LIMIT 1;

--11
SELECT
    c.city,
    AVG(l.loan_amount) AS average_loan_amount
FROM loans l
JOIN customers c ON c.customer_id = l.customer_id
WHERE l.start_date >= DATE '2024-01-01'
  AND l.start_date < DATE '2025-01-01'
GROUP BY c.city
ORDER BY average_loan_amount DESC, c.city ASC;

--12
WITH account_spending AS (
    SELECT
        a.account_id,
        a.customer_id,
        a.account_type,
        SUM(t.amount_usd) AS total_spending
    FROM accounts a
    JOIN transactions t ON t.account_id = a.account_id
    WHERE t.transaction_date >= DATE '2022-01-01'
      AND t.transaction_date < DATE '2023-01-01'
    GROUP BY
        a.account_id,
        a.customer_id,
        a.account_type
)
SELECT
    c.customer_id,
    CONCAT_WS(' ', c.first_name, c.last_name) AS full_name,
    c.city AS home_city,
    s.account_type,
    s.total_spending
FROM account_spending s
JOIN customers c ON c.customer_id = s.customer_id
WHERE s.total_spending < (
    SELECT AVG(total_spending)
    FROM account_spending
)
ORDER BY s.total_spending ASC, c.customer_id ASC;

--13
WITH card_holders AS (
    SELECT
        c.city,
        COUNT(DISTINCT c.customer_id) AS credit_card_holders
    FROM customers c
    JOIN accounts a ON a.customer_id = c.customer_id
    JOIN cards cd ON cd.account_id = a.account_id
    WHERE cd.card_type = 'Credit'
    GROUP BY c.city
),
loan_averages AS (
    SELECT
        c.city,
        AVG(l.loan_amount) AS average_loan_amount
    FROM customers c
    JOIN loans l ON l.customer_id = c.customer_id
    GROUP BY c.city
)
SELECT
    ch.city,
    ch.credit_card_holders,
    la.average_loan_amount
FROM card_holders ch
LEFT JOIN loan_averages la ON la.city = ch.city
ORDER BY ch.city;

--14
SELECT
    t.*
FROM transactions t
JOIN accounts a ON a.account_id = t.account_id
JOIN customers c ON c.customer_id = a.customer_id
WHERE c.city = 'Amybury'
ORDER BY t.transaction_date ASC, t.transaction_id ASC;


--15
WITH loan_totals AS (
    SELECT
        SUM(loan_amount) FILTER (WHERE start_date >= DATE '2022-01-01' AND start_date < DATE '2023-01-01') AS total_2022,
        SUM(loan_amount) FILTER (WHERE start_date >= DATE '2023-01-01' AND start_date < DATE '2024-01-01') AS total_2023
    FROM loans
)
SELECT
    total_2022,
    total_2023,
    ROUND(100.0 * (total_2023 - total_2022) / NULLIF(total_2022, 0), 2) AS growth_rate_percentage
FROM loan_totals;

--16
SELECT
    EXTRACT(YEAR FROM open_date)::INTEGER AS year_started
FROM accounts
WHERE account_id = 'ACCT3UBMZFGJX88';

--17
SELECT
    c.customer_id,
    CONCAT_WS(' ', c.first_name, c.last_name) AS full_name,
    SUM(t.amount_usd) AS total_spending
FROM customers c
JOIN accounts a ON a.customer_id = c.customer_id
JOIN transactions t ON t.account_id = a.account_id
WHERE t.transaction_date >= DATE '2021-01-01'
  AND t.transaction_date < DATE '2022-01-01'
GROUP BY c.customer_id, c.first_name, c.last_name
ORDER BY total_spending ASC, c.customer_id ASC
LIMIT 1;

--18
SELECT DISTINCT
    m.city
FROM transactions t
JOIN merchants m ON m.merchant_id = t.merchant_id
WHERE t.transaction_date >= DATE '2024-08-01'
  AND t.transaction_date < DATE '2024-09-01'
ORDER BY m.city ASC;

--19
SELECT
    c.customer_id,
    CONCAT_WS(' ', c.first_name, c.last_name) AS full_name,
    SUM(CASE
        WHEN t.transaction_date >= DATE '2023-01-01'
         AND t.transaction_date < DATE '2024-01-01'
        THEN t.amount_usd ELSE 0
    END)
    -
    SUM(CASE
        WHEN t.transaction_date >= DATE '2024-01-01'
         AND t.transaction_date < DATE '2025-01-01'
        THEN t.amount_usd ELSE 0
    END) AS spending_decrease
FROM customers c
JOIN accounts a ON a.customer_id = c.customer_id
JOIN transactions t ON t.account_id = a.account_id
WHERE c.customer_id IN (
    SELECT a2.customer_id
    FROM accounts a2
    JOIN transactions t2 ON t2.account_id = a2.account_id
    WHERE t2.amount_usd = 22.06
      AND t2.transaction_date >= DATE '2025-08-30'
      AND t2.transaction_date < DATE '2025-08-31'
)
GROUP BY c.customer_id, c.first_name, c.last_name;


--20 
SELECT t.amount_usd
FROM transactions t
LEFT JOIN merchants m ON t.merchant_id=m.merchant_id
WHERE t.account_id='ACCKHKAFZ6TWR9O' 
AND m.merchant_name='Jones Group';


--SELECT COLUMN_NAME
--FROM information_schema.columns
--WHERE table_name = 'accounts'
