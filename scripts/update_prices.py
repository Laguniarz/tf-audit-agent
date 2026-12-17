"""Odświeża data/prices_eu-central-1.json z AWS Price List (bulk CSV). Boilerplate.

Użycie:
  curl -o /tmp/ec2.csv https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/eu-central-1/index.csv
  curl -o /tmp/rds.csv https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/eu-central-1/index.csv
  python scripts/update_prices.py /tmp/ec2.csv /tmp/rds.csv > src/tfaudit/data/prices_eu-central-1.json

EC2 CSV ma ok. 280 MB, dlatego w repo trzymamy tylko wyciąg (kilka KB).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys

EC2_FAMILIES = ("t3.", "t3a.", "t4g.", "m5.", "m6i.", "m7i.", "m6g.", "m7g.", "c5.", "c6i.", "r5.", "r6i.")
RDS_FAMILIES = ("db.t3.", "db.t4g.", "db.m5.", "db.m6g.", "db.m7g.", "db.r5.", "db.r6g.", "db.r7g.")
EBS_TYPES = ("gp2", "gp3", "io1", "io2", "st1", "sc1", "standard")


def rows(path: str):
    with open(path, newline="", encoding="utf-8") as f:
        for _ in range(5):  # 5 linii metadanych przed nagłówkiem
            f.readline()
        for r in csv.DictReader(f):
            if r["TermType"] == "OnDemand" and "multi-az" not in r["PriceDescription"]:
                yield r


def main(ec2_csv: str, rds_csv: str) -> dict:
    ec2, ebs_gb, ebs_iops = {}, {}, {}
    for r in rows(ec2_csv):
        pf = r["Product Family"]
        if (pf == "Compute Instance" and r["Tenancy"] == "Shared" and r["Operating System"] == "Linux"
                and r["Pre Installed S/W"] == "NA" and r["CapacityStatus"] == "Used"
                and r["License Model"] == "No License required" and r["Instance Type"].startswith(EC2_FAMILIES)):
            ec2[r["Instance Type"]] = float(r["PricePerUnit"])
        elif pf == "Storage" and r["Volume API Name"] in EBS_TYPES:
            ebs_gb[r["Volume API Name"]] = float(r["PricePerUnit"])
        elif (pf == "System Operation" and r["Volume API Name"] in ("io1", "io2", "gp3")
              and "IOPS" in r["usageType"] and r["StartingRange"] in ("", "0")):
            ebs_iops.setdefault(r["Volume API Name"], float(r["PricePerUnit"]))

    rds = {"single_az": {}, "multi_az": {}}
    rds_storage = {}
    names = {"General Purpose": "gp2", "General Purpose-GP3": "gp3", "Provisioned IOPS": "io1"}
    for r in rows(rds_csv):
        pf = r["Product Family"]
        if (pf == "Database Instance" and r["Database Engine"] == "PostgreSQL"
                and r["Instance Type"].startswith(RDS_FAMILIES)):
            key = {"Single-AZ": "single_az", "Multi-AZ": "multi_az"}.get(r["Deployment Option"])
            if key:
                rds[key][r["Instance Type"]] = float(r["PricePerUnit"])
        elif (pf == "Database Storage" and r["Database Engine"] in ("Any", "PostgreSQL")
              and r["Deployment Option"] == "Single-AZ" and r["Volume Type"] in names
              and float(r["PricePerUnit"] or 0) > 0):
            rds_storage.setdefault(names[r["Volume Type"]], float(r["PricePerUnit"]))

    return {
        "_source": "AWS Price List API (bulk CSV), eu-central-1, On-Demand, Linux, shared tenancy",
        "_generated": dt.date.today().isoformat(),
        "_hours_per_month": 730,
        "ec2_hourly": dict(sorted(ec2.items())),
        "ebs_gb_month": dict(sorted(ebs_gb.items())),
        "ebs_iops_month": dict(sorted(ebs_iops.items())),
        "ebs_gp3_free_iops": 3000,
        "rds_postgres_hourly": {k: dict(sorted(v.items())) for k, v in rds.items()},
        "rds_storage_gb_month": rds_storage,
    }


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2]), indent=1))
