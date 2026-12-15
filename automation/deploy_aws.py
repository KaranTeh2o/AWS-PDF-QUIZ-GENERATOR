
import boto3
import json
import getpass
from botocore.exceptions import ClientError

# ==========================================
# CONFIGURATION
# ==========================================

REGION = "ap-south-1"

TABLE_NAME = "PDFQuizDatabase"
SECRET_NAME = "pdf-quiz/gemini-api-key"
ROLE_NAME = "PDFQuizLambdaExecutionRole"

session = boto3.Session(region_name=REGION)

s3 = session.client("s3")
dynamodb = session.client("dynamodb")
iam = session.client("iam")
secrets = session.client("secretsmanager")
sts = session.client("sts")

account_id = sts.get_caller_identity()["Account"]

BUCKET_NAME = f"pdf-quiz-{account_id}-ap-south-1"

print("\n===================================")
print(" AWS PDF QUIZ GENERATOR DEPLOYMENT")
print("===================================")
print("Account:", account_id)
print("Region:", REGION)


# ==========================================
# 1. CREATE S3 BUCKET
# ==========================================

def create_s3_bucket():

    print("\n[1] Creating S3 bucket...")

    try:
        s3.head_bucket(Bucket=BUCKET_NAME)
        print("S3 bucket already exists.")

    except ClientError as e:

        code = e.response["Error"]["Code"]

        if code not in ["404", "NoSuchBucket", "NotFound"]:
            raise

        s3.create_bucket(
            Bucket=BUCKET_NAME,
            CreateBucketConfiguration={
                "LocationConstraint": REGION
            }
        )

        print("S3 bucket created.")

    # Block public access
    s3.put_public_access_block(
        Bucket=BUCKET_NAME,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True
        }
    )

    # Enable encryption
    s3.put_bucket_encryption(
        Bucket=BUCKET_NAME,
        ServerSideEncryptionConfiguration={
            "Rules": [{
                "ApplyServerSideEncryptionByDefault": {
                    "SSEAlgorithm": "AES256"
                }
            }]
        }
    )

    # Enable versioning
    s3.put_bucket_versioning(
        Bucket=BUCKET_NAME,
        VersioningConfiguration={
            "Status": "Enabled"
        }
    )

    # Frontend development CORS
    s3.put_bucket_cors(
        Bucket=BUCKET_NAME,
        CORSConfiguration={
            "CORSRules": [{
                "AllowedHeaders": ["*"],
                "AllowedMethods": ["POST", "PUT", "GET", "HEAD"],
                "AllowedOrigins": [
                    "http://localhost:5500",
                    "http://127.0.0.1:5500"
                ],
                "ExposeHeaders": ["ETag"],
                "MaxAgeSeconds": 3000
            }]
        }
    )

    print("S3 configured successfully.")


# ==========================================
# 2. CREATE DYNAMODB TABLE
# ==========================================

def create_dynamodb_table():

    print("\n[2] Creating DynamoDB table...")

    try:

        dynamodb.create_table(
            TableName=TABLE_NAME,

            KeySchema=[
                {
                    "AttributeName": "quiz_id",
                    "KeyType": "HASH"
                }
            ],

            AttributeDefinitions=[
                {
                    "AttributeName": "quiz_id",
                    "AttributeType": "S"
                }
            ],

            BillingMode="PAY_PER_REQUEST",

            Tags=[
                {
                    "Key": "Project",
                    "Value": "PDFQuizGenerator"
                }
            ]
        )

        print("DynamoDB table creation started.")

    except dynamodb.exceptions.ResourceInUseException:

        print("DynamoDB table already exists.")

    # Wait until table is active
    waiter = dynamodb.get_waiter("table_exists")

    waiter.wait(
        TableName=TABLE_NAME
    )

    print("DynamoDB table is ACTIVE.")


# ==========================================
# 3. STORE GEMINI API KEY
# ==========================================

def create_gemini_secret():

    print("\n[3] Configuring Gemini API secret...")

    api_key = getpass.getpass(
        "Enter your Gemini API key (input hidden): "
    ).strip()

    if not api_key:
        raise ValueError("Gemini API key cannot be empty.")

    secret_value = json.dumps({
        "GEMINI_API_KEY": api_key
    })

    try:

        secrets.describe_secret(
            SecretId=SECRET_NAME
        )

        secrets.put_secret_value(
            SecretId=SECRET_NAME,
            SecretString=secret_value
        )

        print("Existing Gemini secret updated.")

    except secrets.exceptions.ResourceNotFoundException:

        secrets.create_secret(
            Name=SECRET_NAME,
            Description="Gemini API key for PDF Quiz Generator",
            SecretString=secret_value
        )

        print("Gemini secret created.")

    secret_arn = secrets.describe_secret(
        SecretId=SECRET_NAME
    )["ARN"]

    return secret_arn


# ==========================================
# 4. CREATE LAMBDA IAM ROLE
# ==========================================

def create_iam_role(secret_arn):

    print("\n[4] Creating IAM execution role...")

    trust_policy = {
        "Version": "2012-10-17",

        "Statement": [{
            "Effect": "Allow",

            "Principal": {
                "Service": "lambda.amazonaws.com"
            },

            "Action": "sts:AssumeRole"
        }]
    }

    try:

        iam.get_role(
            RoleName=ROLE_NAME
        )

        print("IAM role already exists.")

    except iam.exceptions.NoSuchEntityException:

        iam.create_role(
            RoleName=ROLE_NAME,

            AssumeRolePolicyDocument=json.dumps(
                trust_policy
            ),

            Description="Lambda execution role for PDF Quiz Generator"
        )

        print("IAM role created.")

    role_arn = iam.get_role(
        RoleName=ROLE_NAME
    )["Role"]["Arn"]

    # Permissions for Lambda
    policy = {

        "Version": "2012-10-17",

        "Statement": [

            {
                "Effect": "Allow",

                "Action": [
                    "s3:PutObject",
                    "s3:GetObject"
                ],

                "Resource": [
                    f"arn:aws:s3:::{BUCKET_NAME}/uploads/*"
                ]
            },

            {
                "Effect": "Allow",

                "Action": [
                    "s3:ListBucket"
                ],

                "Resource": [
                    f"arn:aws:s3:::{BUCKET_NAME}"
                ],

                "Condition": {
                    "StringLike": {
                        "s3:prefix": ["uploads/*"]
                    }
                }
            },

            {
                "Effect": "Allow",

                "Action": [
                    "dynamodb:PutItem",
                    "dynamodb:GetItem",
                    "dynamodb:UpdateItem"
                ],

                "Resource": [
                    f"arn:aws:dynamodb:{REGION}:{account_id}:table/{TABLE_NAME}"
                ]
            },

            {
                "Effect": "Allow",

                "Action": [
                    "secretsmanager:GetSecretValue"
                ],

                "Resource": [
                    secret_arn
                ]
            },

            {
                "Effect": "Allow",

                "Action": [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents"
                ],

                "Resource": "*"
            }
        ]
    }

    iam.put_role_policy(
        RoleName=ROLE_NAME,

        PolicyName="PDFQuizLambdaPermissions",

        PolicyDocument=json.dumps(policy)
    )

    print("Lambda IAM permissions configured.")

    return role_arn


# ==========================================
# 5. SAVE CONFIGURATION
# ==========================================

def save_configuration(secret_arn, role_arn):

    print("\n[5] Saving project configuration...")

    config = {

        "region": REGION,

        "account_id": account_id,

        "bucket_name": BUCKET_NAME,

        "table_name": TABLE_NAME,

        "secret_name": SECRET_NAME,

        "secret_arn": secret_arn,

        "lambda_role_name": ROLE_NAME,

        "lambda_role_arn": role_arn
    }

    with open(
        "config/settings.json",
        "w"
    ) as file:

        json.dump(
            config,
            file,
            indent=4
        )

    print("Configuration saved.")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    try:

        create_s3_bucket()

        create_dynamodb_table()

        secret_arn = create_gemini_secret()

        role_arn = create_iam_role(secret_arn)

        save_configuration(
            secret_arn,
            role_arn
        )

        print("\n===================================")
        print(" AWS INFRASTRUCTURE READY!")
        print("===================================")

        print("S3 Bucket:", BUCKET_NAME)
        print("DynamoDB:", TABLE_NAME)
        print("IAM Role:", role_arn)
        print("Gemini Secret:", SECRET_NAME)

        print("\nNext: Lambda and API Gateway deployment.")

    except Exception as error:

        print("\nDEPLOYMENT FAILED!")
        print("Error:", error)

        raise
