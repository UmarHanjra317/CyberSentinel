
from pathlib import Path

files = [
    Path("dashboard/Home.py"),
    Path("dashboard/components/common.py"),
    Path("dashboard/pages/1_ETL_EDA.py"),
    Path("dashboard/pages/2_Docker_Monitoring.py"),
]

replacements = {
    "ðŸ›¡ï¸": ":material/security:",
    "ðŸ”„": "",
    "ðŸ“Š": ":material/analytics:",
    "ðŸ": ":material/developer_board:",
    "âš™ï¸": ":material/settings:",
    "â€”": "-",
    "â€¢": "|",
    "â†©": "Reset",
    "â¬‡ï¸": "Download",
}

for file in files:
    content = file.read_text(encoding="utf-8")

    for old, new in replacements.items():
        content = content.replace(old, new)

    file.write_text(content, encoding="utf-8", newline="\n")
    print(f"Repaired: {file}")

print("\nEncoding repair completed.")
