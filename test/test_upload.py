import requests
import sys
from pathlib import Path

# Provide your PDF path as a command-line argument
pdf_path = Path(sys.argv[1])

if not pdf_path.exists() or pdf_path.suffix.lower() != ".pdf":
    raise SystemExit("Please provide a valid PDF file.")

# API Gateway endpoint
API_URL = "https://2f09ncbo20.execute-api.ap-south-1.amazonaws.com/dev/upload-url"

# Request a presigned upload URL
response = requests.post(
    API_URL,
    json={
        "filename": pdf_path.name,
        "content_type": "application/pdf"
    },
    timeout=30
)

response.raise_for_status()
data = response.json()

print("Quiz ID:", data["quiz_id"])
print("Generating S3 upload...")

# Upload PDF directly to S3
with pdf_path.open("rb") as pdf:
    upload_response = requests.post(
        data["upload_url"],
        data=data["fields"],
        files={"file": (pdf_path.name, pdf, "application/pdf")},
        timeout=120
    )

if upload_response.status_code == 204:
    print("\nSUCCESS: PDF uploaded to S3!")
    print("S3 Key:", data["s3_key"])
else:
    print("\nUPLOAD FAILED")
    print("Status:", upload_response.status_code)
    print(upload_response.text)