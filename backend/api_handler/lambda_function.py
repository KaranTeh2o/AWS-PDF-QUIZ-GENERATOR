
import json
import os
import uuid
import boto3
from datetime import datetime, timezone

s3 = boto3.client(
    "s3",
    region_name="ap-south-1",
    endpoint_url="https://s3.ap-south-1.amazonaws.com"
)

BUCKET_NAME = os.environ["BUCKET_NAME"]

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


def response(status_code, body):

    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "POST,OPTIONS"
        },
        "body": json.dumps(body)
    }


def lambda_handler(event, context):

    try:

        # Handle browser CORS preflight
        if event.get("httpMethod") == "OPTIONS":
            return response(200, {"message": "OK"})

        body = json.loads(event.get("body") or "{}")

        filename = body.get("filename", "")
        content_type = body.get("content_type", "")

        if not filename.lower().endswith(".pdf"):
            return response(400, {
                "error": "Only PDF files are allowed."
            })

        if content_type != "application/pdf":
            return response(400, {
                "error": "Invalid content type."
            })

        # Generate unique PDF identifier
        quiz_id = str(uuid.uuid4())

        safe_filename = os.path.basename(filename)

        s3_key = f"uploads/{quiz_id}/{safe_filename}"

        # Generate temporary presigned POST
        upload = s3.generate_presigned_post(
            Bucket=BUCKET_NAME,
            Key=s3_key,
            Fields={
                "Content-Type": "application/pdf"
            },
            Conditions=[
                {"Content-Type": "application/pdf"},
                ["content-length-range", 1, MAX_FILE_SIZE]
            ],
            ExpiresIn=300
        )

        return response(200, {

            "message": "Upload URL generated successfully",

            "quiz_id": quiz_id,

            "filename": safe_filename,

            "s3_key": s3_key,

            "upload_url": upload["url"],

            "fields": upload["fields"],

            "expires_in": 300,

            "created_at": datetime.now(
                timezone.utc
            ).isoformat()

        })

    except Exception as error:

        print("Upload URL error:", str(error))

        return response(500, {
            "error": "Unable to generate upload URL."
        })
