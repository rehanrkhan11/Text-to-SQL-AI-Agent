-- Run this once to create the sample database and populate it.
-- mysql -u root -p < seed_db.sql

CREATE DATABASE IF NOT EXISTS company_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE company_db;

CREATE TABLE IF NOT EXISTS employees (
    id          INT             NOT NULL AUTO_INCREMENT,
    name        VARCHAR(100)    NOT NULL,
    department  VARCHAR(100)    NOT NULL,
    salary      DECIMAL(10, 2)  NOT NULL,
    hire_date   DATE            NOT NULL,
    PRIMARY KEY (id)
);
/*This is our dummy database */

INSERT INTO employees (name, department, salary, hire_date) VALUES
    ('Alice Johnson',  'Engineering',  95000.00, '2019-03-15'),
    ('Bob Smith',      'Marketing',    72000.00, '2020-07-01'),
    ('Carol Williams', 'Engineering', 110000.00, '2017-11-22'),
    ('David Brown',    'HR',           65000.00, '2021-01-10'),
    ('Eva Martinez',   'Engineering',  98000.00, '2018-06-30'),
    ('Frank Lee',      'Marketing',    78000.00, '2022-04-18'),
    ('Grace Kim',      'Finance',      88000.00, '2019-09-05'),
    ('Hank Wilson',    'HR',           60000.00, '2023-02-14'),
    ('Iris Chen',      'Finance',      92000.00, '2020-12-01'),
    ('Jack Davis',     'Engineering', 105000.00, '2016-08-20');