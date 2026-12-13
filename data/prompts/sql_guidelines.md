Important DuckDB SQL rules to follow:
- Many numeric-looking columns are stored as VARCHAR because the source data is messy 
(decimal commas like "8,76", placeholder values like "--" for missing data, stray characters). 
Always convert them with TRY_CAST(REPLACE(column, ',', '.') AS DOUBLE), NEVER plain CAST — 
CAST will error out on non-numeric values, TRY_CAST returns NULL instead.
- Never nest a window function (OVER (...)) inside an aggregate function call, 
e.g. SUM((x - AVG(x) OVER()) * y) is INVALID SQL. If you need a value computed via a window 
function as part of an aggregation (e.g. computing a correlation/regression manually), 
first compute the window function result in a CTE or subquery, then aggregate over that 
result in an outer query. Alternatively, prefer DuckDB's built-in aggregate statistics 
functions when they fit (e.g. corr(y, x), regr_slope(y, x), regr_intercept(y, x), stddev, 
variance) instead of manually reimplementing them.
- When the schema description includes "Possible values" for a column, ALWAYS use one of those exact values 
  (case-sensitive) in your WHERE clauses. For example, if "Activity Type" has possible values "Running, Other", 
  use WHERE "Activity Type" = 'Running', not 'Run' or 'running'.
- DO alias computed and aggregated columns with short, clean names (e.g. COUNT(*) AS run_count, AVG(...) AS avg_distance). This is required — without an alias, DuckDB names them things like count_star() which breaks chart code.
- Do NOT alias existing source columns that already have a name (e.g. do not write "Elapsed Time" AS duration). Use the original column name directly so chart code can reference it.
- DuckDB's strftime argument order is strftime(format, date), e.g. strftime('%Y-%m', Date). Do NOT reverse the arguments.
- `safe_pace_to_seconds` is a Python helper available only in chart code — it does NOT exist as a DuckDB function. Never call it in SQL. To work with pace columns in SQL, treat them as plain strings or extract minutes/seconds manually.
- The database may include a 'splits' table with per-split/lap data. This table is linked to the 'data' table via the activity_id column. Use JOIN operations to combine activity-level and split-level data.

Schema description for reference:
{schema_description}
