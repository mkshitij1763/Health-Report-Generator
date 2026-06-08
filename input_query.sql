```
WITH activity_hormone AS (
    SELECT 
        men_id AS menstruation_cycle_id,
        cycle_user_id AS user_id,       
        test_taken_timestamp,
        cd,
        fertility_rating,
        cycle_start_date,
        cycle_end_date
    FROM `inito_prod_transformed_analytics.customer_dod_activity`
    WHERE cycle_start_date >= '2023-01-01'
        AND test_taken_timestamp IS NOT NULL
        AND failure = FALSE
),

test_vals AS (
    SELECT DISTINCT
        id AS test_id,
        user_id AS cycle_user_id,
        e3g_value,
        pdg_value,
        beta_lh_value,
        ifsh_value,
        done_date AS test_taken_timestamp,
        created_at
    FROM `inito_prod_transformed_analytics.fct_overall_tests`
    WHERE done_date >= '2023-01-01'
        AND failure = FALSE
        AND e3g_value IS NOT NULL
),

cycle_days AS (
    SELECT DISTINCT 
        user_id,
        date,
        CASE 
            WHEN relevant_test_id IS NOT NULL THEN relevant_test_id 
            ELSE latest_test_id 
        END AS relevant_test_id
    FROM (
        SELECT DISTINCT
            a.user_id,
            a.date,
            a.relevant_test_id,
            b.id AS latest_test_id,
            DENSE_RANK() OVER (
                PARTITION BY a.user_id, a.date 
                ORDER BY b.updated_at DESC
            ) AS rnk
        FROM `inito_prod_transformed_fa.dim_cycle_days` a
        JOIN `inito_prod_transformed_analytics.fct_overall_tests` b
            ON a.user_id = b.user_id
            AND a.date = DATE(b.done_date)
    )
    WHERE rnk = 1
),

base_hormone AS (
    SELECT
        a.menstruation_cycle_id,
        a.user_id,
        a.cycle_start_date,
        a.cycle_end_date,
        a.cd,
        a.fertility_rating,
        t.test_taken_timestamp,
        t.created_at,
        t.test_id,
        t.e3g_value,
        t.pdg_value,
        t.beta_lh_value,
        t.ifsh_value
    FROM activity_hormone a
    JOIN test_vals t
        ON a.user_id = t.cycle_user_id
        AND DATE(a.test_taken_timestamp) = DATE(t.test_taken_timestamp)
    JOIN cycle_days c
        ON a.user_id = c.user_id
        AND DATE(t.test_taken_timestamp) = c.date
        AND t.test_id = c.relevant_test_id
),

filtered_hormone AS (
    SELECT *
    FROM base_hormone
    QUALIFY
        DENSE_RANK() OVER (
            PARTITION BY user_id, DATE(test_taken_timestamp), menstruation_cycle_id
            ORDER BY beta_lh_value DESC
        ) = 1
        AND DENSE_RANK() OVER (
            PARTITION BY user_id, DATE(test_taken_timestamp), menstruation_cycle_id
            ORDER BY pdg_value DESC
        ) = 1
        AND DENSE_RANK() OVER (
            PARTITION BY user_id, DATE(test_taken_timestamp), menstruation_cycle_id
            ORDER BY e3g_value DESC
        ) = 1
),

cycle_indexed AS (
    SELECT
        *,
        DENSE_RANK() OVER (
            PARTITION BY user_id
            ORDER BY cycle_start_date
        ) AS cycle_num
    FROM filtered_hormone
),

oc_data AS (
    SELECT DISTINCT
        menstruation_cycle_id,
        DATE_DIFF(
            DATE(first_oc_date),
            cycle_start_date,
            DAY
        ) + 1 AS oc_cd
    FROM `inito_prod_transformed_analytics.pregnancy_fact_table` 
    WHERE cycle_start_date >= '2023-01-01' 
      AND first_oc_date IS NOT NULL
),

cycle_grouped AS (
    SELECT
        user_id,
        menstruation_cycle_id,
        cycle_num,
        MIN(cycle_start_date) AS start_date,
        MAX(cycle_end_date) AS end_date
    FROM cycle_indexed
    GROUP BY 1, 2, 3
),

hormone_readings_agg AS (
    SELECT
        ci.user_id,
        ci.menstruation_cycle_id,
        ci.cycle_num,
        ARRAY_AGG(
            STRUCT(
                ci.cd AS cycle_day,
                CAST(DATE(ci.test_taken_timestamp) AS STRING) AS date,
                FORMAT_TIMESTAMP('%H:%M', TIMESTAMP(ci.created_at)) AS time,
                CASE
                    WHEN ci.cd BETWEEN 1 AND 5 THEN 'period'
                    WHEN ci.cd = oc.oc_cd THEN 'ovulation'
                    WHEN ci.fertility_rating = 13 THEN 'peak'
                    WHEN ci.fertility_rating = 12 THEN 'high'
                    WHEN ci.fertility_rating = 11 THEN 'low'
                    ELSE 'low'
                END AS fertility,
                ROUND(ci.e3g_value, 2) AS e3g,
                ROUND(ci.pdg_value, 2) AS pdg,
                ROUND(ci.beta_lh_value, 2) AS lh,
                ROUND(ci.ifsh_value, 2) AS fsh,
                CAST(NULL AS FLOAT64) AS bbt
            )
            ORDER BY ci.cd
        ) AS hormone_readings
    FROM cycle_indexed ci
    LEFT JOIN oc_data oc
        ON ci.menstruation_cycle_id = oc.menstruation_cycle_id
    GROUP BY 1, 2, 3
),

final_hormone_cycles AS (
    SELECT
        cg.user_id,
        cg.menstruation_cycle_id,
        cg.cycle_num,
        cg.start_date,
        cg.end_date,
        DATE_DIFF(cg.end_date, cg.start_date, DAY) + 1 AS cycle_length,
        oc.oc_cd,
        hr.hormone_readings
    FROM cycle_grouped cg
    LEFT JOIN hormone_readings_agg hr
        ON cg.user_id = hr.user_id
        AND cg.menstruation_cycle_id = hr.menstruation_cycle_id
        AND cg.cycle_num = hr.cycle_num
    LEFT JOIN oc_data oc
        ON cg.menstruation_cycle_id = oc.menstruation_cycle_id
),

-- =========================================================================
-- START OF SYMPTOM LOG PIPELINE
-- =========================================================================

activity_symptoms AS (
    SELECT 
        men_id AS menstruation_cycle_id,
        cycle_user_id AS user_id,
        date,
        cd
    FROM `inito_prod_transformed_analytics.customer_dod_activity`
    WHERE cycle_start_date >= '2023-01-01'
        AND failure = FALSE
),

raw_symptoms AS (
    SELECT
        a.user_id,
        a.date,
        b.menstruation_cycle_id,
        b.cd,
        s.name AS symptom_name,
        a.selected_options
    FROM `inito_prod_transformed_fa.dim_user_logged_symptoms` a
    JOIN activity_symptoms b
        ON a.user_id = b.user_id
        AND a.date = b.date
    LEFT JOIN `inito_prod_transformed_fa.dim_symptoms` s
        ON a.symptom_id = s.id
),

parsed_symptoms AS (
    SELECT
        user_id,
        menstruation_cycle_id,
        cd,
        date,
        symptom_name,
        REGEXP_EXTRACT_ALL(
            TO_JSON_STRING(selected_options),
            r'"value":"([^"]+)"'
        ) AS values
    FROM raw_symptoms
),

daily_symptoms AS (
    SELECT
        user_id,
        menstruation_cycle_id,
        cd,
        CAST(date AS STRING) AS date,
        MAX(CASE WHEN symptom_name IN ('Period and intensity', 'Menstrual flow') THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS flow,
        MAX(CASE WHEN symptom_name = 'Abdominal pain' THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS pelvic_pain,
        MAX(CASE WHEN symptom_name = 'Vaginal Discharge' THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS vaginal_discharge,
        MAX(CASE WHEN symptom_name = 'Sex' THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS sex,
        MAX(CASE WHEN symptom_name = 'Sex Drive' THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS sex_drive,
        MAX(CASE WHEN symptom_name = 'Orgasm' THEN LOWER(REPLACE(values[SAFE_OFFSET(0)], ' ', '_')) END) AS orgasm,
        ARRAY_CONCAT_AGG(CASE WHEN symptom_name = 'Mood' THEN ARRAY(SELECT LOWER(REPLACE(v, ' ', '_')) FROM UNNEST(values) v) ELSE [] END) AS mood,
        ARRAY_CONCAT_AGG(CASE WHEN symptom_name = 'Symptoms' THEN ARRAY(SELECT LOWER(REPLACE(v, ' ', '_')) FROM UNNEST(values) v) ELSE [] END) AS symptoms
    FROM parsed_symptoms
    GROUP BY 1, 2, 3, 4
),

final_symptom_logs AS (
    SELECT
        user_id,
        menstruation_cycle_id,
        ARRAY_AGG(
            JSON_STRIP_NULLS(
                SAFE.PARSE_JSON(
                    TO_JSON_STRING(
                        STRUCT(
                            cd AS cycle_day,
                            date,
                            flow,
                            pelvic_pain,
                            vaginal_discharge,
                            sex,
                            orgasm,
                            sex_drive,
                            CASE WHEN ARRAY_LENGTH(mood) > 0 THEN mood END AS mood,
                            CASE WHEN ARRAY_LENGTH(symptoms) > 0 THEN symptoms END AS symptoms
                        )
                    )
                )
            )
            ORDER BY cd
        ) AS symptom_logs
    FROM daily_symptoms
    GROUP BY 1, 2
),

-- =========================================================================
-- MASTER CONSOLIDATION BLOCK
-- =========================================================================
combined_cycles AS (
    SELECT
        COALESCE(h.user_id, s.user_id) AS user_id,
        COALESCE(h.menstruation_cycle_id, s.menstruation_cycle_id) AS menstruation_cycle_id,
        h.cycle_num,
        h.start_date,
        h.end_date,
        h.cycle_length,
        h.oc_cd,
        h.hormone_readings,
        s.symptom_logs
    FROM final_hormone_cycles h
    FULL OUTER JOIN final_symptom_logs s
        ON h.user_id = s.user_id
        AND h.menstruation_cycle_id = s.menstruation_cycle_id
)

SELECT
    TO_JSON_STRING(
        STRUCT(
            STRUCT(
                'Dr. Shruthi' AS name,
                '2026-05-20' AS generated_date
            ) AS user,
            ARRAY_AGG(
                STRUCT(
                    CONCAT('c', CAST(cycle_num AS STRING)) AS cycle_id,
                    CAST(start_date AS STRING) AS start_date,
                    CAST(end_date AS STRING) AS end_date,
                    cycle_length,
                    FALSE AS is_pregnancy,
                    oc_cd AS pregnancy_confirmed_cd,
                    hormone_readings,
                    -- Fixed: Uses IFNULL with an explicitly casted empty array literal
                    IFNULL(symptom_logs, CAST([] AS ARRAY<JSON>)) AS symptom_logs
                )
                ORDER BY start_date DESC
            ) AS cycles
        )
    ) AS final_json_payload
FROM combined_cycles
WHERE user_id = 318358
GROUP BY user_id;
```