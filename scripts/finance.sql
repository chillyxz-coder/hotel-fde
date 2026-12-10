CREATE DATABASE IF NOT EXISTS finance_mock;
USE finance_mock;
CREATE TABLE expenses (business_date DATE, category VARCHAR(32), amount DECIMAL(18,4), source_ref VARCHAR(64));
DELIMITER //
CREATE PROCEDURE seed() BEGIN
DECLARE i INT DEFAULT 0;
WHILE i<365 DO
INSERT INTO expenses VALUES (DATE_ADD('2026-01-01',INTERVAL i DAY),'labor',5000,CONCAT('L',i)),(DATE_ADD('2026-01-01',INTERVAL i DAY),'energy',IF(i<300,1000,1500),CONCAT('E',i));
SET i=i+1;
END WHILE;
END//
DELIMITER ;
CALL seed();
DROP PROCEDURE seed;
CREATE VIEW v_expenses AS SELECT * FROM expenses;
CREATE USER 'finance_reader'@'%' IDENTIFIED BY 'finance_demo';
GRANT SELECT ON finance_mock.v_expenses TO 'finance_reader'@'%';
