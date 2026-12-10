DELIMITER //
CREATE PROCEDURE sp_dashboard_summary(IN p_territory INT, IN p_rep INT)
BEGIN SELECT COUNT(DISTINCT o.id) AS orders, COALESCE(SUM(i.quantity*i.unit_price),0) AS revenue FROM orders o JOIN customers c ON c.id=o.customer_id JOIN order_items i ON i.order_id=o.id WHERE (p_territory IS NULL OR c.territory_id=p_territory) AND (p_rep IS NULL OR c.sales_rep_id=p_rep); END//
CREATE PROCEDURE sp_revenue_trend(IN p_territory INT, IN p_rep INT)
BEGIN SELECT DATE_FORMAT(o.ordered_at,'%Y-%m') AS month,SUM(i.quantity*i.unit_price) AS revenue FROM orders o JOIN customers c ON c.id=o.customer_id JOIN order_items i ON i.order_id=o.id WHERE (p_territory IS NULL OR c.territory_id=p_territory) AND (p_rep IS NULL OR c.sales_rep_id=p_rep) GROUP BY month ORDER BY month; END//
CREATE PROCEDURE sp_territory_performance(IN p_territory INT, IN p_rep INT)
BEGIN SELECT c.territory_id,SUM(i.quantity*i.unit_price) AS revenue FROM orders o JOIN customers c ON c.id=o.customer_id JOIN order_items i ON i.order_id=o.id WHERE (p_territory IS NULL OR c.territory_id=p_territory) AND (p_rep IS NULL OR c.sales_rep_id=p_rep) GROUP BY c.territory_id; END//
CREATE PROCEDURE sp_customer_purchase_pattern(IN p_customer INT, IN p_territory INT, IN p_rep INT)
BEGIN SELECT o.ordered_at,SUM(i.quantity*i.unit_price) AS revenue FROM orders o JOIN customers c ON c.id=o.customer_id JOIN order_items i ON i.order_id=o.id WHERE c.id=p_customer AND (p_territory IS NULL OR c.territory_id=p_territory) AND (p_rep IS NULL OR c.sales_rep_id=p_rep) GROUP BY o.id,o.ordered_at ORDER BY o.ordered_at; END//
CREATE PROCEDURE sp_win_back_candidates(IN p_territory INT, IN p_rep INT, IN p_days INT)
BEGIN SELECT c.id,MAX(o.ordered_at) AS last_order FROM customers c JOIN orders o ON o.customer_id=c.id WHERE (p_territory IS NULL OR c.territory_id=p_territory) AND (p_rep IS NULL OR c.sales_rep_id=p_rep) GROUP BY c.id HAVING DATEDIFF(CURRENT_DATE,MAX(o.ordered_at))>p_days; END//
CREATE PROCEDURE sp_refresh_customer_metrics()
BEGIN INSERT INTO customer_metrics_daily(customer_id,day,revenue) SELECT o.customer_id,DATE(o.ordered_at),SUM(i.quantity*i.unit_price) FROM orders o JOIN order_items i ON i.order_id=o.id GROUP BY o.customer_id,DATE(o.ordered_at) ON DUPLICATE KEY UPDATE revenue=VALUES(revenue); END//
CREATE PROCEDURE sp_refresh_monthly_sales_summary()
BEGIN INSERT INTO sales_summary_monthly(territory_id,month,revenue) SELECT c.territory_id,DATE_FORMAT(o.ordered_at,'%Y-%m-01'),SUM(i.quantity*i.unit_price) FROM orders o JOIN customers c ON c.id=o.customer_id JOIN order_items i ON i.order_id=o.id GROUP BY c.territory_id,DATE_FORMAT(o.ordered_at,'%Y-%m-01') ON DUPLICATE KEY UPDATE revenue=VALUES(revenue); END//
DELIMITER ;
