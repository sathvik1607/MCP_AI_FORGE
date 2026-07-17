"""
load_data.py — repeatable loader: Excel files (excel_files/) -> MySQL (hr_db).

What it does:
  1. Creates the `hr_db` database if it does not exist.
  2. (Re)creates the 5 HR tables with primary keys + secondary indexes.
  3. Loads each Excel sheet faithfully (no column drops, no value rewrites).

It is idempotent — running it again drops and reloads the tables from the
current contents of excel_files/. Foreign keys are intentionally NOT created
yet (parked decision); the schema is FK-ready when you want them.

Run:
    python load_data.py
"""
import os
import sys
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).parent.resolve()
load_dotenv(ROOT / ".env")

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_PORT = os.environ.get("DB_PORT", "3306")
TARGET_DB = "hr_db"          # this loader always targets hr_db, regardless of DB_NAME

EXCEL_DIR = ROOT / "excel_files"

# ── table -> (excel file, sheet name) ────────────────────────────────────────
SOURCES = {
    "employees":           ("1_Employees_Master.xlsx",     "Employees"),
    "attendance_leave":    ("2_Attendance_Leave.xlsx",     "Attendance_Leave"),
    "payroll":             ("3_Payroll_Compensation.xlsx", "Payroll"),
    "performance_reviews": ("4_Performance_Reviews.xlsx",  "Performance"),
    "attrition_exit":      ("5_Attrition_Exit.xlsx",       "Attrition_Exit"),
}

# columns that should land as SQL DATE (source is a datetime)
DATE_COLS = {"date_of_birth", "date_of_joining", "exit_date"}

# load parent (employees) first so FKs can be added later without reordering
LOAD_ORDER = ["employees", "attendance_leave", "payroll",
              "performance_reviews", "attrition_exit"]

# ── DDL — clean names, indexed on every join / filter / group column ──────────
DDL = {
    "employees": """
        CREATE TABLE employees (
            employee_id          VARCHAR(10)  NOT NULL,
            full_name            VARCHAR(120) NOT NULL,
            gender               VARCHAR(10),
            date_of_birth        DATE,
            age                  INT,
            date_of_joining      DATE,
            tenure_years         DECIMAL(5,1),
            department           VARCHAR(50),
            designation          VARCHAR(80),
            band                 VARCHAR(30),
            location_city        VARCHAR(50),
            location_state       VARCHAR(50),
            site_type            VARCHAR(50),
            employment_type      VARCHAR(30),
            highest_education    VARCHAR(50),
            marital_status       VARCHAR(20),
            annual_ctc_inr_lakhs DECIMAL(8,2),
            email                VARCHAR(150),
            reporting_manager_id VARCHAR(10),
            employment_status    VARCHAR(20),
            PRIMARY KEY (employee_id),
            INDEX idx_emp_department (department),
            INDEX idx_emp_band (band),
            INDEX idx_emp_designation (designation),
            INDEX idx_emp_location_city (location_city),
            INDEX idx_emp_employment_status (employment_status),
            INDEX idx_emp_manager (reporting_manager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "attendance_leave": """
        CREATE TABLE attendance_leave (
            employee_id         VARCHAR(10) NOT NULL,
            month               VARCHAR(8)  NOT NULL,
            working_days        INT,
            days_present        INT,
            casual_leave_taken  INT,
            sick_leave_taken    INT,
            earned_leave_taken  INT,
            leave_without_pay   INT,
            late_marks          INT,
            work_from_home_days INT,
            overtime_hours      DECIMAL(5,1),
            PRIMARY KEY (employee_id, month),
            INDEX idx_att_month (month)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "payroll": """
        CREATE TABLE payroll (
            employee_id          VARCHAR(10) NOT NULL,
            month                VARCHAR(8)  NOT NULL,
            basic_pay            INT,
            hra                  INT,
            special_allowance    INT,
            conveyance_allowance INT,
            medical_allowance    INT,
            gross_pay            INT,
            pf_deduction         INT,
            professional_tax     INT,
            income_tax_tds       INT,
            total_deductions     INT,
            incentive_bonus      INT,
            overtime_pay         INT,
            net_pay              INT,
            PRIMARY KEY (employee_id, month),
            INDEX idx_pay_month (month)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "performance_reviews": """
        CREATE TABLE performance_reviews (
            employee_id              VARCHAR(10) NOT NULL,
            review_period            VARCHAR(10) NOT NULL,
            kra_achievement_pct      DECIMAL(5,1),
            overall_rating           DECIMAL(3,1),
            rating_label             VARCHAR(40),
            potential_rating         VARCHAR(20),
            promotion_recommended    VARCHAR(5),
            training_hours_completed INT,
            manager_feedback_score   DECIMAL(3,1),
            PRIMARY KEY (employee_id, review_period),
            INDEX idx_perf_rating (overall_rating),
            INDEX idx_perf_label (rating_label)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "attrition_exit": """
        CREATE TABLE attrition_exit (
            employee_id              VARCHAR(10) NOT NULL,
            full_name                VARCHAR(120),
            department               VARCHAR(50),
            location_city            VARCHAR(50),
            band                     VARCHAR(30),
            date_of_joining          DATE,
            exit_date                DATE,
            tenure_months            DECIMAL(6,1),
            exit_type                VARCHAR(20),
            reason_for_exit          VARCHAR(80),
            last_drawn_ctc_inr_lakhs DECIMAL(8,2),
            last_performance_rating  DECIMAL(3,1),
            notice_period_served     VARCHAR(20),
            rehire_eligible          VARCHAR(5),
            exit_interview_score     DECIMAL(3,1),
            PRIMARY KEY (employee_id),
            INDEX idx_exit_department (department),
            INDEX idx_exit_type (exit_type),
            INDEX idx_exit_date (exit_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
}


def _server_url() -> str:
    return f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/"


def _db_url() -> str:
    return f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{TARGET_DB}"


def read_sheet(table: str) -> pd.DataFrame:
    fname, sheet = SOURCES[table]
    df = pd.read_excel(EXCEL_DIR / fname, sheet_name=sheet)
    # dates -> python date (drop the time component)
    for col in df.columns:
        if col in DATE_COLS:
            df[col] = pd.to_datetime(df[col]).dt.date
    # NaN/NaT -> None so they land as SQL NULL, not the string 'nan'
    df = df.astype(object).where(pd.notnull(df), None)
    return df


def main() -> None:
    print(f"Excel dir : {EXCEL_DIR}")
    print(f"Target DB : {TARGET_DB} @ {DB_HOST}:{DB_PORT}\n")

    # 1. create database
    with create_engine(_server_url()).begin() as conn:
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS {TARGET_DB} "
            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        ))
    print(f"[db]    ensured database `{TARGET_DB}`")

    engine = create_engine(_db_url(), pool_pre_ping=True)

    # 2. drop (reverse order) + recreate tables
    with engine.begin() as conn:
        for table in reversed(LOAD_ORDER):
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        for table in LOAD_ORDER:
            conn.execute(text(DDL[table].strip()))
            print(f"[ddl]   created table `{table}`")
    print()

    # 3. load data
    for table in LOAD_ORDER:
        df = read_sheet(table)
        df.to_sql(table, con=engine, if_exists="append", index=False, chunksize=1000)
        print(f"[load]  {table:<22} <- {SOURCES[table][0]:<28} {len(df):>4} rows")

    # 4. verify
    print("\nRow counts in hr_db:")
    with engine.connect() as conn:
        total = 0
        for table in LOAD_ORDER:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            total += n
            print(f"   {table:<22} {n:>4}")
        print(f"   {'TOTAL':<22} {total:>4}")

    print("\nDone.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)
