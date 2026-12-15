
import boto3
import json
import zipfile
import io
import time
from pathlib import Path
from botocore.exceptions import ClientError

# Configuration
REGION = "ap-south-1"
FUNCTION_NAME = "PDFQuizUploadHandler"

ROOT = Path(__file__).resolve().parent.parent

CONFIG_FILE = ROOT / "config" / "settings.json"

LAMBDA_FILE = (
    ROOT / "backend" / "api_handler" / "lambda_function.py"
)

with open(CONFIG_FILE, "r") as file:
    config = json.load(file)

BUCKET_NAME = config["bucket_name"]
ROLE_ARN = config["lambda_role_arn"]

lambda_client = boto3.client(
    "lambda",
    region_name=REGION
)


def create_zip():

    print("\nPackaging Lambda function...")

    buffer = io.BytesIO()

    with zipfile.ZipFile(
        buffer,
        "w",
        zipfile.ZIP_DEFLATED
    ) as zip_file:

        zip_file.write(
            LAMBDA_FILE,
            arcname="lambda_function.py"
        )

    buffer.seek(0)

    print("Lambda ZIP package created.")

    return buffer.read()


def deploy_lambda():

    print("\nDeploying PDF Upload Lambda...")

    zip_bytes = create_zip()

    try:

        lambda_client.get_function(
            FunctionName=FUNCTION_NAME
        )

        print("Existing Lambda function found.")

        lambda_client.update_function_code(
            FunctionName=FUNCTION_NAME,
            ZipFile=zip_bytes,
            Publish=True
        )

        print("Lambda code updated.")

        waiter = lambda_client.get_waiter(
            "function_updated_v2"
        )
        waiter.wait(FunctionName=FUNCTION_NAME)

        lambda_client.update_function_configuration(
            FunctionName=FUNCTION_NAME,
            Environment={
                "Variables": {
                    "BUCKET_NAME": BUCKET_NAME
                }
            },
            Timeout=15,
            MemorySize=128
        )

        waiter.wait(FunctionName=FUNCTION_NAME)

    except lambda_client.exceptions.ResourceNotFoundException:

        print("Creating new Lambda function...")

        lambda_client.create_function(
            FunctionName=FUNCTION_NAME,
            Runtime="python3.12",
            Role=ROLE_ARN,
            Handler="lambda_function.lambda_handler",
            Code={
                "ZipFile": zip_bytes
            },
            Description="Generates secure PDF upload URLs",
            Timeout=15,
            MemorySize=128,
            Publish=True,
            Environment={
                "Variables": {
                    "BUCKET_NAME": BUCKET_NAME
                }
            }
        )

        waiter = lambda_client.get_waiter(
            "function_active_v2"
        )

        waiter.wait(
            FunctionName=FUNCTION_NAME
        )

        print("Lambda function created.")

    function = lambda_client.get_function(
        FunctionName=FUNCTION_NAME
    )

    print("\n================================")
    print("LAMBDA DEPLOYMENT SUCCESSFUL")
    print("================================")

    print("Function:", FUNCTION_NAME)
    print("Runtime:", "Python 3.12")
    print("Bucket:", BUCKET_NAME)
    print("Function ARN:", function["Configuration"]["FunctionArn"])


if __name__ == "__main__":

    try:
        deploy_lambda()

    except ClientError as error:
        print("\nAWS ERROR:")
        print(error)
        raise

    except Exception as error:
        print("\nDEPLOYMENT ERROR:")
        print(error)
        raise
