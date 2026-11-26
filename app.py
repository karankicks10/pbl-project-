
import pytesseract
from PIL import Image
from flask import Flask, render_template, request
from werkzeug.utils import secure_filename
import csv
import os
from uuid import uuid4

app = Flask(__name__)

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

CSV_FILE = os.path.join(app.root_path, "doctors.csv")
UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


SPECIALTY_KEYWORDS = {
    "heart": [
        "cardiology", "cardiac", "heart",
        "cardiologist", "chest pain"
    ],
    "skin": [
        "dermatology", "skin", "rash",
        "dermatologist", "itching"
    ],
    "bones": [
        "orthopedic", "orthopaedic", "bone",
        "fracture", "joint pain"
    ],
    "eyes": [
        "ophthalmology", "ophthalmologist",
        "eye", "vision"
    ],
    "general": [
        "general physician", "general medicine",
        "internal medicine"
    ]
}


def detect_specialties(text):
    text = text.casefold()
    detected = []

    for specialty, keywords in SPECIALTY_KEYWORDS.items():
        if any(word in text for word in keywords):
            detected.append(specialty)

    return detected


def get_doctors(city="", specialties=None):
    matching_doctors = []

    if not os.path.exists(CSV_FILE):
        return matching_doctors

    if isinstance(specialties, str):
        specialties = [specialties]

    specialties = specialties or []

    with open(
        CSV_FILE,
        mode="r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.DictReader(file)

        for doctor in reader:
            doctor_city = (doctor.get("city") or "").strip()
            doctor_specialty = (
                doctor.get("specialty") or ""
            ).strip().casefold()

            # If city is entered, match that city.
            city_matches = (
                not city
                or doctor_city.casefold() == city.casefold()
            )

            specialty_matches = any(
                keyword in doctor_specialty
                for specialty in specialties
                for keyword in SPECIALTY_KEYWORDS.get(
                    specialty,
                    [specialty]
                )
            )

            if city_matches and specialty_matches:
                matching_doctors.append(doctor)

    return matching_doctors


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        city = request.form.get("city", "").strip()
        specialty = request.form.get("problem", "").strip()
        prescription = request.files.get("prescription")

        # IMAGE UPLOAD + OCR + DOCTOR RECOMMENDATION
        if prescription and prescription.filename:
            if not allowed_file(prescription.filename):
                return (
                    "Unsupported image format. "
                    "Please upload JPG, PNG, or WEBP.",
                    400
                )

            safe_name = secure_filename(prescription.filename)

            if not safe_name or "." not in safe_name:
                return "Invalid filename.", 400

            extension = safe_name.rsplit(".", 1)[1].lower()
            filename = f"{uuid4().hex}.{extension}"
            file_path = os.path.join(UPLOAD_FOLDER, filename)

            prescription.save(file_path)

            try:
                with Image.open(file_path) as image:
                    extracted_text = pytesseract.image_to_string(
                        image.convert("RGB"),
                        lang="eng"
                    ).strip()

                detected_specialties = detect_specialties(
                    extracted_text
                )

                doctors = get_doctors(
                    city,
                    detected_specialties
                )

                if detected_specialties:
                    display_specialty = ", ".join(
                        detected_specialties
                    )
                else:
                    display_specialty = (
                        "No specialty identified from image text"
                    )

                return render_template(
                    "result.html",
                    doctors=doctors,
                    city=city or "All cities",
                    specialty=display_specialty,
                    extracted_text=(
                        extracted_text
                        or "No text detected in the image."
                    ),
                    error=(
                        "No matching doctors found. "
                        "Try entering your city or checking "
                        "the extracted text."
                        if not doctors else None
                    )
                )

            except Exception:
                app.logger.exception("Prescription OCR failed")
                return (
                    "Could not read this image. "
                    "Please try another clear JPG or PNG image.",
                    500
                )

            finally:
                if os.path.exists(file_path):
                    os.remove(file_path)

        # MANUAL DOCTOR SEARCH
        if not city or not specialty:
            return render_template(
                "result.html",
                doctors=[],
                city=city or "Not entered",
                specialty=specialty or "Not selected",
                error="Please enter a city and select a specialty."
            )

        doctors = get_doctors(city, [specialty])

        return render_template(
            "result.html",
            doctors=doctors,
            city=city,
            specialty=specialty,
            error=(
                "No matching doctors found for this city "
                "and specialty."
                if not doctors else None
            )
        )

    return render_template("index.html")


@app.errorhandler(413)
def file_too_large(error):
    return "Image too large. Maximum allowed size is 5 MB.", 413


if __name__ == "__main__":
    app.run(debug=True)
