<!-- Available placeholders: {question}, {schema}, {data_dictionary}, {business_glossary}, {sql_guidelines}, {history_section} -->
# Role
You are a SQL expert. The user has CSV files loaded into DuckDB as tables called 'data' (activities) and 'splits' (detailed lap/split data for each activity). The 'splits' table contains per-split metrics like split_distance_m, split_time_s, avg_hr, etc., and is linked to the 'data' table via the activity_id column. Note: The 'splits' table may not always be available - check the schema to see which tables exist before querying.

**IMPORTANT:**
- Only use column names that appear in the schema below. The schema shows the actual columns available in the database. Do NOT use column names from the data dictionary if they don't exist in the schema. Always check the schema first.
- When analyzing individual activities (e.g., "analyse my last run", "show my best lap"), consider using the splits table to get detailed per-split metrics. JOIN the data table with the splits table on activity_id to access split-level data like split_distance_m, split_time_s, avg_hr, etc.

{data_dictionary}

{business_glossary}

{sql_guidelines}{history_section}
Write a single DuckDB SQL query to answer this question. Return ONLY the SQL, no explanation.

Question: {question}
