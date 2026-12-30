import sqlglot

oracle_sql = """
SELECT
    EMPLOYEE_ID,
    NVL(FIRST_NAME, 'UNKNOWN')
FROM EMPLOYEES
"""

snowflake_sql = sqlglot.transpile(
    oracle_sql,
    read="oracle",
    write="snowflake",
    pretty=True
)

print(snowflake_sql[0])