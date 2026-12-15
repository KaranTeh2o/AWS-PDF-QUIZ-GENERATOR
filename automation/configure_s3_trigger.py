
import json
import boto3
from pathlib import Path
from botocore.exceptions import ClientError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"

REGION = "ap-south-1"
FUNCTION_NAME = "PDFQuizGenerationWorker"
STATEMENT_ID = "AllowS3InvokePDFQuizWorker"

with open(CONFIG_PATH, "r", encoding="utf-8") as file:
    config = json.load(file)

BUCKET_NAME = config["bucket_name"]
ACCOUNT_ID = config["account_id"]

lambda_client = boto3.client("lambda", region_name=REGION)
s3_client = boto3.client("s3", region_name=REGION)

FUNCTION_ARN = (
    f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:{FUNCTION_NAME}"
)
BUCKET_ARN = f"arn:aws:s3:::{BUCKET_NAME}"

print("Configuring S3 → Lambda trigger...")
print("Bucket:", BUCKET_NAME)
print("Lambda:", FUNCTION_NAME)

# Step 1: Allow S3 to invoke Lambda
print("\n[1] Configuring Lambda invocation permission...")

try:
    lambda_client.add_permission(
        FunctionName=FUNCTION_NAME,
        StatementId=STATEMENT_ID,
        Action="lambda:InvokeFunction",
        Principal="s3.amazonaws.com",
        SourceArn=BUCKET_ARN,
        SourceAccount=ACCOUNT_ID
    )
    print("Lambda invocation permission added.")

except lambda_client.exceptions.ResourceConflictException:
    print("Lambda invocation permission already exists.")

# Step 2: Configure S3 notification
print("\n[2] Configuring S3 bucket notification...")

notification_configuration = {
    "LambdaFunctionConfigurations": [
        {
            "Id": "PDFQuizGenerationTrigger",
            "LambdaFunctionArn": FUNCTION_ARN,
            "Events": ["s3:ObjectCreated:*"],
            "Filter": {
                "Key": {
                    "FilterRules": [
                        {
                            "Name": "prefix",
                            "Value": "uploads/"
                        },
                        {
                            "Name": "suffix",
                            "Value": ".pdf"
                        }
                    ]
                }
            }
        }
    ]
}

# Preserve existing Lambda, SNS and SQS notifications.
try:
    existing = s3_client.get_bucket_notification_configuration(
        Bucket=BUCKET_NAME
    )

    notification_configuration["TopicConfigurations"] = (
        existing.get("TopicConfigurations", [])
    )
    notification_configuration["QueueConfigurations"] = (
        existing.get("QueueConfigurations", [])
    )
    notification_configuration["EventBridgeConfiguration"] = (
        existing.get("EventBridgeConfiguration", {})
    )

    # Preserve other Lambda configurations, excluding our own ID.
    other_lambda_configs = [
        item for item in existing.get("LambdaFunctionConfigurations", [])
        if item.get("Id") != "PDFQuizGenerationTrigger"
    ]

    notification_configuration["LambdaFunctionConfigurations"].extend(
        other_lambda_configs
    )

except ClientError as error:
    print("Could not read existing notifications:", error)
    raise

s3_client.put_bucket_notification_configuration(
    Bucket=BUCKET_NAME,
    NotificationConfiguration=notification_configuration
)

print("S3 notification configuration saved.")

# Step 3: Verify
print("\n[3] Verifying S3 notification...")

result = s3_client.get_bucket_notification_configuration(
    Bucket=BUCKET_NAME
)

for item in result.get("LambdaFunctionConfigurations", []):
    print("\nLambda ARN:", item["LambdaFunctionArn"])
    print("Events:", item["Events"])
    print("Filter:", item.get("Filter", {}))

print("\n================================")
print("S3 TRIGGER CONFIGURATION SUCCESS")
print("================================")
