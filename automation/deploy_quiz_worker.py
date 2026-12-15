
import json
import boto3
from pathlib import Path
from botocore.exceptions import ClientError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ZIP_PATH = PROJECT_ROOT / "backend" / "quiz_worker.zip"
CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"

REGION = "ap-south-1"
FUNCTION_NAME = "PDFQuizGenerationWorker"
RUNTIME = "python3.12"
HANDLER = "lambda_function.lambda_handler"

MEMORY_SIZE = 1024
TIMEOUT = 300

print("Loading deployment configuration...")

with open(CONFIG_PATH, "r", encoding="utf-8") as file:
    config = json.load(file)

if not ZIP_PATH.exists():
    raise FileNotFoundError(f"Worker ZIP not found: {ZIP_PATH}")

lambda_client = boto3.client("lambda", region_name=REGION)

role_arn = config["lambda_role_arn"]
bucket_name = config["bucket_name"]
secret_name = config["secret_name"]

environment = {
    "Variables": {
        "BUCKET_NAME": bucket_name,
        "SECRET_NAME": secret_name
    }
}

print("\nPreparing Quiz Worker deployment...")
print("Function:", FUNCTION_NAME)
print("Runtime:", RUNTIME)
print("Memory:", MEMORY_SIZE, "MB")
print("Timeout:", TIMEOUT, "seconds")

try:
    lambda_client.get_function(FunctionName=FUNCTION_NAME)

    print("\nExisting Lambda function found.")
    print("Updating function configuration...")

    lambda_client.update_function_configuration(
        FunctionName=FUNCTION_NAME,
        Role=role_arn,
        Runtime=RUNTIME,
        Handler=HANDLER,
        Timeout=TIMEOUT,
        MemorySize=MEMORY_SIZE,
        Environment=environment
    )

    print("Waiting for configuration update...")
    lambda_client.get_waiter("function_updated").wait(
        FunctionName=FUNCTION_NAME
    )

    print("Uploading updated deployment package...")

    with open(ZIP_PATH, "rb") as zip_file:
        lambda_client.update_function_code(
            FunctionName=FUNCTION_NAME,
            ZipFile=zip_file.read()
        )

except lambda_client.exceptions.ResourceNotFoundException:
    print("\nCreating new Lambda function...")

    with open(ZIP_PATH, "rb") as zip_file:
        lambda_client.create_function(
            FunctionName=FUNCTION_NAME,
            Runtime=RUNTIME,
            Role=role_arn,
            Handler=HANDLER,
            Code={"ZipFile": zip_file.read()},
            Timeout=TIMEOUT,
            MemorySize=MEMORY_SIZE,
            Environment=environment,
            Publish=True
        )

print("\nWaiting for Lambda function to become active...")

lambda_client.get_waiter("function_active_v2").wait(
    FunctionName=FUNCTION_NAME
)

function = lambda_client.get_function(
    FunctionName=FUNCTION_NAME
)

print("\n================================")
print("QUIZ WORKER DEPLOYMENT SUCCESS")
print("================================")
print("Function:", FUNCTION_NAME)
print("Runtime:", function["Configuration"]["Runtime"])
print("Memory:", function["Configuration"]["MemorySize"], "MB")
print("Timeout:", function["Configuration"]["Timeout"], "seconds")
print("ARN:", function["Configuration"]["FunctionArn"])
