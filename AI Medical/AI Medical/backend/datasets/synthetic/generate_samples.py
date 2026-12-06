"""Synthetic medical document dataset generator (100% synthetic educational data)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageDraw, ImageFilter

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "generated"


def _create_cbc_report_png(path: Path) -> dict[str, Any]:
    """Generate a synthetic CBC lab report image."""
    img = Image.new("RGB", (900, 680), color=(252, 250, 246))
    draw = ImageDraw.Draw(img)
    draw.rectangle([32, 28, 868, 118], outline=(30, 58, 95), width=3)
    draw.text((52, 46), "SYNTHETIC TEST SAMPLE - NOT REAL PATIENT DATA", fill=(180, 48, 36))
    draw.text((52, 76), "City Diagnostics Lab (Demo) - Complete Blood Count", fill=(20, 35, 60))

    rows = [
        ("Hemoglobin", "9.8", "g/dL", "12.0 - 16.0"),
        ("WBC Count", "7200", "cells/uL", "4000 - 11000"),
        ("Platelets", "240000", "/uL", "150000 - 450000"),
        ("Glucose (Fasting)", "108", "mg/dL", "70 - 99"),
    ]
    y = 165
    draw.text((52, 136), "Test Name                 Value        Unit          Reference Range", fill=(70, 70, 80))
    draw.line([52, 156, 848, 156], fill=(180, 180, 190), width=2)
    for name, val, unit, ref in rows:
        draw.text((52, y), f"{name:<24}  {val:<11}  {unit:<12}  {ref}", fill=(25, 25, 30))
        y += 56

    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "report",
        "expected_text": (
            "SYNTHETIC TEST SAMPLE NOT REAL PATIENT DATA "
            "Hemoglobin 9.8 g/dL WBC Count 7200 cells/uL Platelets 240000 /uL Glucose Fasting 108 mg/dL"
        ),
        "expected_tests": [
            {"test_name": "Hemoglobin", "value": 9.8, "unit": "g/dL"},
            {"test_name": "WBC Count", "value": 7200.0, "unit": "cells/uL"},
            {"test_name": "Platelets", "value": 240000.0, "unit": "/uL"},
            {"test_name": "Glucose (Fasting)", "value": 108.0, "unit": "mg/dL"},
        ],
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def _create_prescription_png(path: Path) -> dict[str, Any]:
    """Generate a synthetic prescription card with one crisp item and one blurred illegible field."""
    img = Image.new("RGB", (900, 620), color=(255, 253, 248))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, 870, 110], outline=(42, 42, 60), width=2)
    draw.text((50, 48), "SYNTHETIC RX SAMPLE - EDUCATIONAL DEMO ONLY", fill=(165, 42, 42))
    draw.text((50, 76), "Dr. Demo Clinic | Date: Synthetic-01", fill=(40, 40, 50))
    draw.text((50, 155), "Rx:", fill=(20, 20, 25))
    draw.text((70, 205), "1. Tab. Paracetamol 500 mg   -   1 tab twice daily x 5 days", fill=(25, 30, 65))
    draw.text((70, 270), "2. Tab. Amoxicillin [ILLEGIBLE DOSE BLUR]", fill=(25, 30, 65))

    # Apply light localized smudge/blur over the second dose region to simulate unclear handwriting.
    smudge_box = (310, 260, 660, 315)
    region = img.crop(smudge_box).filter(ImageFilter.GaussianBlur(radius=4.5))
    img.paste(region, smudge_box)

    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "prescription",
        "expected_text": "Tab. Paracetamol 500 mg 1 tab twice daily 5 days Tab. Amoxicillin",
        "expected_tests": [],
        "expected_medicines": [
            {"medicine_name": "Tab. Paracetamol", "dosage": "500 mg"},
            {"medicine_name": "Tab. Amoxicillin", "dosage": None},
        ],
        "expected_null_fields": ["medicines[1].dosage"],
    }


def _create_diagram_png(path: Path) -> dict[str, Any]:
    """Generate a synthetic labeled educational circulatory/oxygen flow diagram."""
    img = Image.new("RGB", (900, 620), color=(250, 252, 255))
    draw = ImageDraw.Draw(img)
    draw.text((40, 28), "SYNTHETIC EDUCATIONAL DIAGRAM - NOT A DIAGNOSTIC SCAN", fill=(150, 40, 40))

    boxes = [
        ((80, 140, 290, 250), "Lungs (O2 Uptake)"),
        ((355, 140, 565, 250), "Heart Pump"),
        ((630, 140, 840, 250), "Body Tissues"),
        ((355, 380, 565, 480), "Return Venous Flow"),
    ]
    for coords, label in boxes:
        draw.rectangle(coords, outline=(28, 92, 120), width=3, fill=(236, 247, 252))
        draw.text((coords[0] + 22, coords[1] + 45), label, fill=(20, 40, 65))

    # Flow arrows
    draw.line([290, 195, 355, 195], fill=(210, 75, 55), width=4)
    draw.line([565, 195, 630, 195], fill=(210, 75, 55), width=4)
    draw.line([735, 250, 565, 430], fill=(45, 95, 175), width=4)
    draw.line([355, 430, 185, 250], fill=(45, 95, 175), width=4)

    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "diagram",
        "expected_text": "Lungs O2 Uptake Heart Pump Body Tissues Return Venous Flow",
        "expected_tests": [],
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def _create_multipage_pdf(path: Path) -> dict[str, Any]:
    """Generate a 2-page synthetic PDF medical document using PyMuPDF."""
    doc = pymupdf.open()

    page1 = doc.new_page(width=595, height=842)
    page1.insert_text((50, 60), "SYNTHETIC MULTIPAGE REPORT - PAGE 1", fontsize=15)
    page1.insert_text((50, 110), "Hemoglobin: 13.4 g/dL (Ref: 12.0 - 16.0)", fontsize=12)
    page1.insert_text((50, 140), "Vitamin D: 22 ng/mL (Ref: 30 - 100)", fontsize=12)

    page2 = doc.new_page(width=595, height=842)
    page2.insert_text((50, 60), "SYNTHETIC EDUCATIONAL NOTES - PAGE 2", fontsize=15)
    page2.insert_text((50, 110), "Dietary & sunlight follow-up discussion note (educational).", fontsize=12)

    doc.save(path)
    doc.close()
    return {
        "file": path.name,
        "document_type": "report",
        "expected_text": "Hemoglobin 13.4 g/dL Vitamin D 22 ng/mL",
        "expected_tests": [
            {"test_name": "Hemoglobin", "value": 13.4, "unit": "g/dL"},
            {"test_name": "Vitamin D", "value": 22.0, "unit": "ng/mL"},
        ],
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def generate_samples(output_dir: Path | None = None) -> list[dict[str, Any]]:
    """Create all synthetic medical sample files plus a ground-truth manifest."""
    target_dir = output_dir or DEFAULT_OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    manifest = [
        _create_cbc_report_png(target_dir / "synthetic_cbc_report.png"),
        _create_prescription_png(target_dir / "synthetic_prescription.png"),
        _create_diagram_png(target_dir / "synthetic_diagram.png"),
        _create_multipage_pdf(target_dir / "synthetic_multipage_report.pdf"),
    ]
    manifest_path = target_dir / "synthetic_ground_truth.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    items = generate_samples()
    print(f"Generated {len(items)} synthetic sample files in {DEFAULT_OUTPUT_DIR}")
