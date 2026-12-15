"""Build the sample datasets in sample_data/ (fixed seed, so the files are always the same).

    python scripts/make_samples.py

- sales_2026.csv        1,248 orders of an electronics shop, Jan-Nov 2026
- students_marks.csv    70 students x 6 subjects (420 rows)
- company_hr.xlsx       Excel with two sheets: employees and departments (for JOIN questions)
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "sample_data"

PRODUCTS = [
    ("Wireless Earbuds", "Audio", 1499), ("Bluetooth Speaker", "Audio", 2199), ("Smart Watch", "Wearables", 2999),
    ("Fitness Band", "Wearables", 1799), ("Laptop Stand", "Accessories", 999), ("USB-C Hub", "Accessories", 899),
    ("Phone Case", "Accessories", 299), ("Power Bank", "Accessories", 1199), ("Mechanical Keyboard", "Computer", 3499),
    ("Wireless Mouse", "Computer", 699),
]
CITIES = ["Delhi", "Mumbai", "Bengaluru", "Pune", "Lucknow", "Jaipur", "Agra", "Noida"]


def sales(rng: random.Random) -> pd.DataFrame:
    rows = []
    start = date(2026, 1, 1)
    days = (date(2026, 11, 30) - start).days + 1
    weights = [16, 7, 9, 6, 9, 7, 12, 8, 4, 10]
    for i in range(1248):
        name, cat, price = rng.choices(PRODUCTS, weights=weights)[0]
        d = start + timedelta(days=rng.randrange(days))
        # Earbuds sell more in the last quarter, Laptop Stands grow through the year.
        qty = rng.choice([1, 1, 1, 2, 2, 3])
        if name == "Wireless Earbuds" and d.month >= 9:
            qty += 1
        if name == "Laptop Stand" and d.month >= 10:
            qty += rng.choice([0, 1])
        discount = rng.choice([0, 0, 0, 5, 10])
        unit_price = round(price * (100 - discount) / 100)
        rows.append({
            "Order ID": 10001 + i,
            "Order Date": d.isoformat(),
            "Product Name": name,
            "Category": cat,
            "City": rng.choices(CITIES, weights=[20, 18, 16, 12, 10, 9, 7, 8])[0],
            "Quantity": qty,
            "Unit Price": unit_price,
            "Customer Type": rng.choices(["New", "Returning"], weights=[45, 55])[0],
            "Payment Mode": rng.choices(["UPI", "Card", "Cash on Delivery"], weights=[60, 25, 15])[0],
        })
    df = pd.DataFrame(rows).sort_values(["Order Date", "Order ID"])
    df["Order ID"] = range(10001, 10001 + len(df))
    return df


FIRST = ["Aarav", "Vivaan", "Aditya", "Ishaan", "Kabir", "Rohan", "Arjun", "Yash", "Dev", "Karan", "Ananya", "Diya",
         "Priya", "Sneha", "Kavya", "Riya", "Meera", "Isha", "Pooja", "Nisha"]
LAST = ["Sharma", "Verma", "Singh", "Yadav", "Gupta", "Agarwal", "Mishra", "Khan", "Jain", "Chauhan"]
SUBJECTS = ["Maths", "Science", "English", "Hindi", "Social Science", "Computer"]


def students(rng: random.Random) -> pd.DataFrame:
    rows = []
    used = set()
    for sid in range(1, 71):
        while True:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        section = "10-" + "ABC"[(sid - 1) % 3]
        ability = rng.gauss(68, 12)
        attendance = round(min(99.0, max(55.0, rng.gauss(84, 8))), 1)
        for subj in SUBJECTS:
            bonus = {"Computer": 6, "Maths": -4, "Hindi": 3}.get(subj, 0)
            marks = round(min(100, max(18, rng.gauss(ability + bonus + (attendance - 84) * 0.4, 9))))
            rows.append({"Student ID": f"S{sid:03d}", "Student Name": name, "Section": section, "Subject": subj,
                         "Marks": marks, "Attendance %": attendance})
    return pd.DataFrame(rows)


def hr(rng: random.Random) -> tuple[pd.DataFrame, pd.DataFrame]:
    depts = pd.DataFrame([
        {"Dept ID": 1, "Department": "Engineering", "Location": "Noida", "Budget (Lakh)": 120},
        {"Dept ID": 2, "Department": "Sales", "Location": "Mumbai", "Budget (Lakh)": 80},
        {"Dept ID": 3, "Department": "Marketing", "Location": "Bengaluru", "Budget (Lakh)": 60},
        {"Dept ID": 4, "Department": "HR", "Location": "Noida", "Budget (Lakh)": 25},
        {"Dept ID": 5, "Department": "Finance", "Location": "Pune", "Budget (Lakh)": 40},
    ])
    base = {1: 900000, 2: 650000, 3: 600000, 4: 500000, 5: 700000}
    emps = []
    for i in range(1, 121):
        dept = rng.choices([1, 2, 3, 4, 5], weights=[40, 25, 15, 8, 12])[0]
        years = rng.randint(0, 12)
        salary = round(base[dept] * (1 + years * 0.07) * rng.uniform(0.85, 1.15), -3)
        joined = date(2026, 6, 1) - timedelta(days=years * 365 + rng.randrange(300))
        emps.append({"Emp ID": 1000 + i, "Name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "Dept ID": dept,
                     "Joining Date": joined.isoformat(), "Salary": int(salary),
                     "Rating": rng.choices([1, 2, 3, 4, 5], weights=[3, 10, 40, 35, 12])[0],
                     "Work Mode": rng.choices(["Office", "Hybrid", "Remote"], weights=[45, 40, 15])[0]})
    return pd.DataFrame(emps), depts


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rng = random.Random(2026)
    sales(rng).to_csv(OUT / "sales_2026.csv", index=False)
    students(rng).to_csv(OUT / "students_marks.csv", index=False)
    emps, depts = hr(rng)
    with pd.ExcelWriter(OUT / "company_hr.xlsx", engine="openpyxl") as xw:
        emps.to_excel(xw, sheet_name="Employees", index=False)
        depts.to_excel(xw, sheet_name="Departments", index=False)
    print("Wrote", ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
