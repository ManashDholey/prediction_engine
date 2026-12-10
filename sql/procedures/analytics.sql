DELIMITER //
CREATE PROCEDURE sp_dashboard_summary(IN p_territory INT, IN p_rep INT)
BEGIN
    IF p_territory IS NULL OR p_rep IS NULL OR (p_territory = 0 AND p_rep = 0) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A territory or rep scope is required';
    END IF;
    SELECT COUNT(DISTINCT o.id) AS orders,
           COUNT(DISTINCT c.id) AS customers,
           COALESCE(SUM(
               i.quantity * i.unit_price - COALESCE((
                   SELECT SUM(r.refund_amount)
                   FROM sales_returns r
                   WHERE r.order_id = o.id AND r.product_id = i.product_id
               ), 0)
           ), 0) AS revenue
    FROM orders o
    JOIN customers c ON c.id = o.customer_id
    JOIN order_items i ON i.order_id = o.id
    WHERE (p_territory = 0 OR c.territory_id = p_territory)
      AND (p_rep = 0 OR c.sales_rep_id = p_rep);
END//

CREATE PROCEDURE sp_revenue_trend(IN p_territory INT, IN p_rep INT)
BEGIN
    IF p_territory IS NULL OR p_rep IS NULL OR (p_territory = 0 AND p_rep = 0) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A territory or rep scope is required';
    END IF;
    SELECT activity.month, SUM(activity.revenue) AS revenue
    FROM (
        SELECT DATE_FORMAT(o.ordered_at, '%Y-%m') AS month,
               SUM(i.quantity * i.unit_price) AS revenue
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        JOIN order_items i ON i.order_id = o.id
        WHERE (p_territory = 0 OR c.territory_id = p_territory)
          AND (p_rep = 0 OR c.sales_rep_id = p_rep)
        GROUP BY DATE_FORMAT(o.ordered_at, '%Y-%m')
        UNION ALL
        SELECT DATE_FORMAT(r.returned_at, '%Y-%m') AS month,
               -SUM(r.refund_amount) AS revenue
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        JOIN customers c ON c.id = o.customer_id
        WHERE (p_territory = 0 OR c.territory_id = p_territory)
          AND (p_rep = 0 OR c.sales_rep_id = p_rep)
        GROUP BY DATE_FORMAT(r.returned_at, '%Y-%m')
    ) AS activity
    GROUP BY activity.month
    ORDER BY activity.month;
END//

CREATE PROCEDURE sp_territory_performance(IN p_territory INT, IN p_rep INT)
BEGIN
    IF p_territory IS NULL OR p_rep IS NULL OR (p_territory = 0 AND p_rep = 0) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A territory or rep scope is required';
    END IF;
    SELECT c.territory_id,
           SUM(i.quantity * i.unit_price - COALESCE((
               SELECT SUM(r.refund_amount)
               FROM sales_returns r
               WHERE r.order_id = o.id AND r.product_id = i.product_id
           ), 0)) AS revenue
    FROM orders o
    JOIN customers c ON c.id = o.customer_id
    JOIN order_items i ON i.order_id = o.id
    WHERE (p_territory = 0 OR c.territory_id = p_territory)
      AND (p_rep = 0 OR c.sales_rep_id = p_rep)
    GROUP BY c.territory_id;
END//

CREATE PROCEDURE sp_customer_purchase_pattern(IN p_customer INT, IN p_territory INT, IN p_rep INT)
BEGIN
    IF p_customer IS NULL OR p_customer <= 0 OR p_territory IS NULL OR p_rep IS NULL
       OR (p_territory = 0 AND p_rep = 0) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A customer and territory or rep scope are required';
    END IF;
    SELECT activity.event_at AS ordered_at, SUM(activity.revenue) AS revenue
    FROM (
        SELECT o.customer_id, o.ordered_at AS event_at,
               SUM(i.quantity * i.unit_price) AS revenue
        FROM orders o
        JOIN order_items i ON i.order_id = o.id
        GROUP BY o.id, o.customer_id, o.ordered_at
        UNION ALL
        SELECT o.customer_id, r.returned_at AS event_at,
               -SUM(r.refund_amount) AS revenue
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        GROUP BY r.id, o.customer_id, r.returned_at
    ) AS activity
    JOIN customers c ON c.id = activity.customer_id
    WHERE c.id = p_customer
      AND (p_territory = 0 OR c.territory_id = p_territory)
      AND (p_rep = 0 OR c.sales_rep_id = p_rep)
    GROUP BY activity.event_at
    ORDER BY activity.event_at;
END//

CREATE PROCEDURE sp_win_back_candidates(IN p_territory INT, IN p_rep INT, IN p_days INT)
BEGIN
    IF p_territory IS NULL OR p_rep IS NULL OR (p_territory = 0 AND p_rep = 0)
       OR p_days IS NULL OR p_days <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A scope and positive inactivity period are required';
    END IF;
    SELECT c.id, MAX(o.ordered_at) AS last_order
    FROM customers c
    JOIN orders o ON o.customer_id = c.id
    WHERE (p_territory = 0 OR c.territory_id = p_territory)
      AND (p_rep = 0 OR c.sales_rep_id = p_rep)
    GROUP BY c.id
    HAVING DATEDIFF(CURRENT_DATE, MAX(o.ordered_at)) > p_days;
END//

CREATE PROCEDURE sp_refresh_customer_metrics()
BEGIN
    DELETE m
    FROM customer_metrics_daily m
    WHERE NOT EXISTS (
        SELECT 1
        FROM orders o
        JOIN order_items i ON i.order_id = o.id
        WHERE o.customer_id = m.customer_id
          AND DATE(o.ordered_at) = DATE(m.day)
    )
      AND NOT EXISTS (
        SELECT 1
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        WHERE o.customer_id = m.customer_id
          AND DATE(r.returned_at) = DATE(m.day)
    );
    INSERT INTO customer_metrics_daily(customer_id, day, revenue)
    SELECT activity.customer_id, activity.day, SUM(activity.revenue)
    FROM (
        SELECT o.customer_id, DATE(o.ordered_at) AS day,
               SUM(i.quantity * i.unit_price) AS revenue
        FROM orders o
        JOIN order_items i ON i.order_id = o.id
        GROUP BY o.customer_id, DATE(o.ordered_at)
        UNION ALL
        SELECT o.customer_id, DATE(r.returned_at) AS day,
               -SUM(r.refund_amount) AS revenue
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        GROUP BY o.customer_id, DATE(r.returned_at)
    ) AS activity
    GROUP BY activity.customer_id, activity.day
    ON DUPLICATE KEY UPDATE revenue = VALUES(revenue);
END//

CREATE PROCEDURE sp_refresh_monthly_sales_summary()
BEGIN
    DELETE s
    FROM sales_summary_monthly s
    WHERE NOT EXISTS (
        SELECT 1
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        JOIN order_items i ON i.order_id = o.id
        WHERE c.territory_id = s.territory_id
          AND DATE_FORMAT(o.ordered_at, '%Y-%m-01') = DATE_FORMAT(s.month, '%Y-%m-01')
    )
      AND NOT EXISTS (
        SELECT 1
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        JOIN customers c ON c.id = o.customer_id
        WHERE c.territory_id = s.territory_id
          AND DATE_FORMAT(r.returned_at, '%Y-%m-01') = DATE_FORMAT(s.month, '%Y-%m-01')
    );
    INSERT INTO sales_summary_monthly(territory_id, month, revenue)
    SELECT activity.territory_id, activity.month, SUM(activity.revenue)
    FROM (
        SELECT c.territory_id,
               DATE_FORMAT(o.ordered_at, '%Y-%m-01') AS month,
               SUM(i.quantity * i.unit_price) AS revenue
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        JOIN order_items i ON i.order_id = o.id
        GROUP BY c.territory_id, DATE_FORMAT(o.ordered_at, '%Y-%m-01')
        UNION ALL
        SELECT c.territory_id,
               DATE_FORMAT(r.returned_at, '%Y-%m-01') AS month,
               -SUM(r.refund_amount) AS revenue
        FROM sales_returns r
        JOIN orders o ON o.id = r.order_id
        JOIN customers c ON c.id = o.customer_id
        GROUP BY c.territory_id, DATE_FORMAT(r.returned_at, '%Y-%m-01')
    ) AS activity
    GROUP BY activity.territory_id, activity.month
    ON DUPLICATE KEY UPDATE revenue = VALUES(revenue);
END//
DELIMITER ;
