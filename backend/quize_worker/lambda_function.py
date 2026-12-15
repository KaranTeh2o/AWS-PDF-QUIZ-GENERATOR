
import os
import json
import logging
import boto3
import fitz

from google import genai
from google.genai import types
from urllib.parse import unquote_plus

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# AWS clients
s3 = boto3.client("s3", region_name="ap-south-1")
secrets = boto3.client("secretsmanager", region_name="ap-south-1")
dynamodb = boto3.resource("dynamodb", region_name="ap-south-1")

BUCKET_NAME = os.environ["BUCKET_NAME"]
SECRET_NAME = os.environ["SECRET_NAME"]
TABLE_NAME = os.environ["TABLE_NAME"]

quiz_table = dynamodb.Table(TABLE_NAME)

MODEL_NAME = "gemini-3.5-flash-lite"



def get_gemini_client():
    """Retrieve and inspect Gemini API key securely."""
    response = secrets.get_secret_value(SecretId=SECRET_NAME)
    secret_value = response["SecretString"]

    logger.info("Secret retrieved successfully.")
    logger.info("Secret version stages: %s", response.get("VersionStages"))
    logger.info("Secret string length: %s", len(secret_value))

    try:
        secret_data = json.loads(secret_value)

        if isinstance(secret_data, dict):
            logger.info("Secret format: JSON object")
            logger.info("Secret field names: %s", list(secret_data.keys()))

            api_key = (
                secret_data.get("api_key")
                or secret_data.get("key")
                or secret_data.get("GEMINI_API_KEY")
                or secret_data.get("gemini_api_key")
            )
        else:
            logger.info("Secret format: %s", type(secret_data).__name__)
            api_key = None

    except json.JSONDecodeError:
        logger.info("Secret format: Plain text")
        api_key = secret_value.strip()

    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("Gemini API key missing or empty in secret.")

    return genai.Client(api_key=api_key.strip())



def extract_pdf_text(bucket, key):
    """Download PDF from S3 and extract its text."""

    response = s3.get_object(
        Bucket=bucket,
        Key=key
    )

    pdf_bytes = response["Body"].read()

    document = fitz.open(
        stream=pdf_bytes,
        filetype="pdf"
    )

    pages = []

    for page_number, page in enumerate(document, start=1):
        page_text = page.get_text()

        if page_text.strip():
            pages.append(
                f"Page {page_number}:\n{page_text}"
            )

    document.close()

    extracted_text = "\n\n".join(pages)

    if not extracted_text.strip():
        raise ValueError(
            "No readable text found in PDF. "
            "Scanned PDFs require OCR."
        )

    logger.info(
        "Extracted %s characters from PDF",
        len(extracted_text)
    )

    return extracted_text


def generate_quiz(pdf_text):
    """Generate multiple-choice questions using Gemini."""

    client = get_gemini_client()

    prompt = f"""
You are an educational quiz generation assistant.

Generate 10 multiple-choice questions using ONLY
the information in the provided PDF text.

Requirements:
1. Each question must have exactly four options.
2. Each question must have exactly one correct answer.
3. Include a short explanation for the correct answer.
4. Do not invent information outside the PDF.
5. Cover different topics from the document.

Return ONLY valid JSON in this format:

{{
  "title": "Quiz Title",
  "questions": [
    {{
      "question": "Question text",
      "options": [
        "Option A",
        "Option B",
        "Option C",
        "Option D"
      ],
      "correct_answer": "Option A",
      "explanation": "Explanation based on the PDF"
    }}
  ]
}}

PDF CONTENT:
{pdf_text}
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.3
        )
    )

    quiz = json.loads(response.text)

    if not isinstance(quiz, dict):
        raise ValueError("Invalid quiz response.")

    questions = quiz.get("questions")

    if not isinstance(questions, list) or len(questions) != 10:
        raise ValueError("Expected exactly 10 questions.")

    for question in questions:
        if (
            not isinstance(question, dict)
            or not isinstance(question.get("question"), str)
            or not isinstance(question.get("options"), list)
            or len(question["options"]) != 4
            or question.get("correct_answer") not in question["options"]
            or not isinstance(question.get("explanation"), str)
        ):
            raise ValueError("Invalid question structure.")

    return quiz

def save_quiz_to_dynamodb(quiz_id, pdf_filename, s3_key, quiz):
    """Save generated quiz details in DynamoDB."""

    from datetime import datetime, timezone

    item = {
        "quiz_id": quiz_id,
        "pdf_filename": pdf_filename,
        "s3_key": s3_key,
        "title": quiz.get("title", "Generated Quiz"),
        "questions": quiz["questions"],
        "status": "COMPLETED",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    quiz_table.put_item(Item=item)

    logger.info(
        "Quiz saved successfully in DynamoDB: %s",
        quiz_id
    )

    
def lambda_handler(event, context):
    """Process an S3 PDF upload event."""

    try:
        for record in event.get("Records", []):

            bucket = record["s3"]["bucket"]["name"]
            key = unquote_plus(record["s3"]["object"]["key"])

            logger.info("Processing PDF: %s", key)

            if not key.lower().endswith(".pdf"):
                logger.warning("Skipping non-PDF file: %s", key)
                continue

            pdf_text = extract_pdf_text(bucket, key)

            quiz = generate_quiz(pdf_text)

            logger.info(
                "Quiz generated successfully: %s questions",
                len(quiz["questions"])
            )

            # DynamoDB storage will be added in the next module.

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "PDF processed and quiz generated successfully."
            })
        }

    except Exception:
        logger.exception("Quiz generation failed.")
        raise
