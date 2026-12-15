
import boto3
import json
import time
from pathlib import Path
from botocore.exceptions import ClientError

# ==========================================
# CONFIGURATION
# ==========================================

REGION = "ap-south-1"
ACCOUNT_ID = "083773014914"

FUNCTION_NAME = "PDFQuizUploadHandler"
API_NAME = "PDFQuizGeneratorAPI"
STAGE_NAME = "dev"

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "settings.json"

session = boto3.Session(region_name=REGION)

apigateway = session.client("apigateway")
lambda_client = session.client("lambda")

with open(CONFIG_FILE, "r") as file:
    config = json.load(file)

FUNCTION_ARN = (
    f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:"
    f"function:{FUNCTION_NAME}"
)

INTEGRATION_URI = (
    f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/"
    f"functions/{FUNCTION_ARN}/invocations"
)


# ==========================================
# CREATE OR FIND REST API
# ==========================================

def get_or_create_api():

    print("\n[1] Creating API Gateway...")

    response = apigateway.get_rest_apis(
        limit=500
    )

    for api in response["items"]:

        if api["name"] == API_NAME:

            print("Existing API found:", api["id"])
            return api["id"]

    result = apigateway.create_rest_api(
        name=API_NAME,
        description="PDF Quiz Generator Upload API",
        endpointConfiguration={
            "types": ["REGIONAL"]
        }
    )

    api_id = result["id"]

    print("API created:", api_id)

    return api_id


# ==========================================
# GET OR CREATE RESOURCE
# ==========================================

def get_upload_resource(api_id):

    print("\n[2] Creating /upload-url resource...")

    resources = apigateway.get_resources(
        restApiId=api_id,
        limit=500
    )

    for resource in resources["items"]:

        if resource["path"] == "/upload-url":

            print("Upload resource already exists.")
            return resource["id"]

    root_id = next(
        resource["id"]
        for resource in resources["items"]
        if resource["path"] == "/"
    )

    result = apigateway.create_resource(
        restApiId=api_id,
        parentId=root_id,
        pathPart="upload-url"
    )

    print("Upload resource created.")

    return result["id"]


# ==========================================
# CONFIGURE POST METHOD
# ==========================================

def configure_post(api_id, resource_id):

    print("\n[3] Configuring POST method...")

    try:

        apigateway.get_method(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="POST"
        )

        print("POST method already exists.")

    except apigateway.exceptions.NotFoundException:

        apigateway.put_method(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="POST",
            authorizationType="NONE"
        )

    # Lambda proxy integration

    try:

        apigateway.put_integration(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="POST",
            type="AWS_PROXY",
            integrationHttpMethod="POST",
            uri=INTEGRATION_URI,
            timeoutInMillis=29000
        )

        print("Lambda integration configured.")

    except ClientError as error:
        print("Integration error:", error)
        raise


# ==========================================
# CONFIGURE OPTIONS FOR CORS
# ==========================================

def configure_options(api_id, resource_id):

    print("\n[4] Configuring OPTIONS method...")

    try:

        apigateway.put_method(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="OPTIONS",
            authorizationType="NONE"
        )

    except apigateway.exceptions.ConflictException:
        print("OPTIONS method already exists.")

    try:

        apigateway.put_integration(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="OPTIONS",
            type="MOCK",
            requestTemplates={
                "application/json": '{"statusCode": 200}'
            }
        )

    except ClientError as error:
        print("OPTIONS integration error:", error)
        raise

    try:

        apigateway.put_method_response(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="OPTIONS",
            statusCode="200",
            responseParameters={
                "method.response.header.Access-Control-Allow-Headers": True,
                "method.response.header.Access-Control-Allow-Methods": True,
                "method.response.header.Access-Control-Allow-Origin": True
            }
        )

    except apigateway.exceptions.ConflictException:
        pass

    try:

        apigateway.put_integration_response(
            restApiId=api_id,
            resourceId=resource_id,
            httpMethod="OPTIONS",
            statusCode="200",
            responseParameters={
                "method.response.header.Access-Control-Allow-Headers":
                    "'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token'",

                "method.response.header.Access-Control-Allow-Methods":
                    "'OPTIONS,POST'",

                "method.response.header.Access-Control-Allow-Origin":
                    "'http://localhost:5500'"
            },
            responseTemplates={
                "application/json": ""
            }
        )

    except apigateway.exceptions.ConflictException:
        pass

    print("OPTIONS CORS configured.")


# ==========================================
# ALLOW API GATEWAY TO INVOKE LAMBDA
# ==========================================

def allow_lambda_invocation(api_id):

    print("\n[5] Configuring Lambda permissions...")

    statement_id = f"AllowAPIGateway-{api_id}"

    try:

        lambda_client.add_permission(
            FunctionName=FUNCTION_NAME,
            StatementId=statement_id,
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=(
                f"arn:aws:execute-api:{REGION}:{ACCOUNT_ID}:"
                f"{api_id}/*/POST/upload-url"
            )
        )

        print("Lambda invocation permission added.")

    except lambda_client.exceptions.ResourceConflictException:

        print("Lambda invocation permission already exists.")


# ==========================================
# DEPLOY API
# ==========================================

def deploy_api(api_id):

    print("\n[6] Deploying API...")

    apigateway.create_deployment(
        restApiId=api_id,
        stageName=STAGE_NAME,
        description="PDF Quiz Generator API deployment"
    )

    api_url = (
        f"https://{api_id}.execute-api."
        f"{REGION}.amazonaws.com/{STAGE_NAME}"
    )

    config["api_gateway_id"] = api_id
    config["api_gateway_url"] = api_url

    with open(CONFIG_FILE, "w") as file:
        json.dump(config, file, indent=4)

    print("\n================================")
    print("API GATEWAY DEPLOYMENT SUCCESS")
    print("================================")

    print("API ID:", api_id)
    print("API URL:", api_url)
    print("Upload endpoint:", api_url + "/upload-url")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    try:

        api_id = get_or_create_api()

        resource_id = get_upload_resource(api_id)

        configure_post(api_id, resource_id)

        configure_options(api_id, resource_id)

        allow_lambda_invocation(api_id)

        deploy_api(api_id)

    except Exception as error:

        print("\nAPI DEPLOYMENT FAILED!")
        print(error)
        raise
