
import csv, sys
from pathlib import Path
from .ade import init_db, upsert_lead, normalize_phone

def import_csv(path: Path, source: str="Manual Import", deal_type: str="Wholesale"):
    """
    Import leads from a CSV you own/created (compliant).
    Columns accepted (any subset):
      name, phone, email, address, city, state, asking_price, url, notes, deal_type, status
    """
    init_db()
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        count_new = 0
        count_seen = 0
        for row in reader:
            lead = {
                "source": source,
                "deal_type": (row.get("deal_type") or deal_type).strip() if (row.get("deal_type") or deal_type) else deal_type,
                "name": (row.get("name") or "").strip(),
                "phone": normalize_phone(row.get("phone") or "") or (row.get("phone") or "").strip(),
                "email": (row.get("email") or "").strip(),
                "address": (row.get("address") or "").strip(),
                "city": (row.get("city") or "").strip(),
                "state": (row.get("state") or "").strip(),
                "asking_price": (row.get("asking_price") or "").strip(),
                "url": (row.get("url") or "").strip(),
                "notes": (row.get("notes") or "").strip(),
                "status": (row.get("status") or "New").strip(),
            }
            created, _ = upsert_lead(lead)
            if created:
                count_new += 1
            else:
                count_seen += 1
    print(f"Imported: {count_new} new, {count_seen} already-seen")

def main():
    if len(sys.argv) < 2:
        print("Usage: python -m app.importer <path_to_csv> [--source 'X'] [--deal-type Wholesale|Surplus|JV]")
        sys.exit(1)
    path = Path(sys.argv[1])
    source = "Manual Import"
    deal_type = "Wholesale"
    for i,a in enumerate(sys.argv):
        if a == "--source" and i+1 < len(sys.argv):
            source = sys.argv[i+1]
        if a == "--deal-type" and i+1 < len(sys.argv):
            deal_type = sys.argv[i+1]
    import_csv(path, source=source, deal_type=deal_type)

if __name__ == "__main__":
    main()
